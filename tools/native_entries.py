#!/usr/bin/env python3
"""DOSBox-X entry snapshots for a native row's oracle (tools/compute_oracle.py).

  native_entries.py TAG MODULE+HEX HITS [--milestones m1,...]

Copied from Secret Weapons of the Luftwaffe's tools/native_entries.py by way of X-Wing
(its f7219dc and 0307b1e) and adapted to WC2's milestone table: one tools/pc_run.py run
per milestone of reference/milestones.csv, built as tools/reference.py builds the
milestone's own run (its keys, launch, missing files, joystick, key hold, the services
log, from which the oracle's EMS frame mapping comes, and the translator's poll points,
build/gen/poll-points.csv, make gen), with the milestone's snapshots replaced: it
snapshots entry0, entry1, ... at MODULE+HEX (HITS: comma-separated execution counts,
each counted as pc_run.py counts snapshot triggers: after the key script, then after the
previous snapshot); the run ends at the last. Output:
tmp/pc-runs/native-TAG-MILESTONE/trace/snap-entryK (tools/compute_oracle.py load_entry).
A milestone that never reaches a hit fails the run (pc_run.py's time limit is never
success).
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from pathlib import Path

import reference as R

REPO = Path(__file__).resolve().parent.parent
TABLE = REPO / "reference/milestones.csv"


def capture(tag: str, target: str, hits: list[int], m: dict) -> int:
    names = [f"entry{k}" for k in range(len(hits))]
    cmd = R.command(m, f"native-{tag}-{m['name']}")
    if "--polls" not in cmd:
        raise SystemExit(f"{R.POLLS.relative_to(REPO)} has no poll points: make gen")
    for flag, value in (("--snapshots", ",".join(f"{n}@{target}#{h}" for n, h in zip(names, hits))),
                        ("--exit-after", names[-1])):
        cmd[cmd.index(flag) + 1] = value
    return subprocess.run(cmd, stdout=subprocess.DEVNULL).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tag")
    ap.add_argument("target", help="MODULE+HEX")
    ap.add_argument("hits", help="comma-separated execution counts")
    ap.add_argument("--milestones", default="m1")
    args = ap.parse_args()
    hits = [int(h) for h in args.hits.split(",")]
    if min(hits) < 1:
        ap.error("hits are 1-based")
    if not R.POLLS.exists():
        ap.error(f"{R.POLLS.relative_to(REPO)} missing: make gen")
    with TABLE.open() as f:
        rows = {r["name"]: r for r in csv.DictReader(f)}
    failed = 0
    for name in args.milestones.split(","):
        if name not in rows:
            raise SystemExit(f"no milestone {name}")
        status = capture(args.tag, args.target, hits, rows[name])
        print(f"native-{args.tag}-{name}: {'ok' if status == 0 else f'run status {status}'}", flush=True)
        failed |= status != 0
    return failed


if __name__ == "__main__":
    sys.exit(main())
