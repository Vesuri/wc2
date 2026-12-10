#!/usr/bin/env python3
"""Does a reference still hold after the poll points changed (open-work 46)?

The trace patch delivers hardware interrupts only at the translator's poll points
(build/gen/poll-points.csv, `pc_run.py --polls`), so a poll point the reference run
never executed cannot have changed it: neither one added nor one removed. A
reference recorded with other poll points therefore still holds when none of the
changed rows (added, removed or of another kind) is at an offset its executed
bitmaps (trace/executed-MODULE.bin, a byte per module offset) mark. The run keeps
the poll file it used (trace/polls.csv, pc_run.py), matched to the digest the
trace patch wrote (summary.txt `polls`); without it the reference is stale.

MEASURED 2026-12-09 on the host references m1b, m2, m5 and m6: every poll point
at which the reference took a hardware interrupt is marked executed.

  poll_change.py TRACE...   prints each trace's verdict; exit 1 if any is stale
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
POLLS = REPO / "build/gen/poll-points.csv"  # make gen


def fnv(data: bytes) -> int:
    """FNV-1a 64 of the poll file, as the trace patch digests it (summary.txt polls)."""
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def rows(data: bytes) -> set[tuple[str, ...]]:
    return {tuple(r) for r in csv.reader(io.StringIO(data.decode())) if r and r[0] != "module"}


def executed(trace: Path, module: str, offset: int) -> bool:
    path = trace / f"executed-{module}.bin"
    if not path.exists():
        return False
    with path.open("rb") as f:
        f.seek(offset)
        return f.read(1) not in (b"", b"\0")


def stale(trace: Path, polls: bytes | None = None) -> tuple[bool, str]:
    """(stale, why) of the reference in `trace` against the poll file `polls`
    (default: the current one)."""
    polls = POLLS.read_bytes() if polls is None else polls
    summary = dict(kv.split("=", 1) for kv in (trace / "summary.txt").read_text().split())
    want = int(summary.get("polls", "0"), 16)
    if want == fnv(polls):
        return False, "recorded with the current poll points"
    kept = trace / "polls.csv"
    if not kept.exists() or fnv(kept.read_bytes()) != want:
        return True, "recorded with other poll points (no matching trace/polls.csv)"
    changed = sorted(rows(polls) ^ rows(kept.read_bytes()))
    hit = [r for r in changed if executed(trace, r[0], int(r[1], 16))]
    if hit:
        return True, (f"recorded with other poll points: {len(hit)} of the {len(changed)} changed "
                      f"executed in it, first {hit[0][0]}+{int(hit[0][1], 16):05X}")
    return False, f"recorded with other poll points: none of the {len(changed)} changed executed in it"


def main() -> int:
    bad = False
    for t in sys.argv[1:]:
        s, why = stale(Path(t))
        bad |= s
        print(f"{t}: {'stale' if s else 'holds'}: {why}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
