"""Align a WC2 driver's code with PC WC1's file of the same name (P7.10).

  wc1_driver_diff.py WC2_DRIVER WC1_DRIVER [--entry N] [--listing build/gen/X.s]

Reads WC2's entry N (the Origin container: a dword size, then dword entry offsets
with flags in the high byte, docs/drivers.md) and aligns its bytes with the whole
WC1 file (difflib, no junk heuristic). Prints the identical runs of 32 bytes or more
with their shift, each differing span with both sides' bytes, and, with --listing,
each WC2 routine (split after every ret/retf in the generated listing) with the share
of its bytes inside identical runs of 8 bytes or more. Evidence only: no WC1 byte
enters the port (docs/wc1-cross-reference.md).
"""
from __future__ import annotations

import argparse
import difflib
import re
import struct
from pathlib import Path


def entry(data: bytes, n: int) -> tuple[int, int]:
    first = struct.unpack("<I", data[4:8])[0] & 0xFFFFFF
    offs = [struct.unpack("<I", data[4 + 4 * i:8 + 4 * i])[0] & 0xFFFFFF for i in range((first - 4) // 4)]
    ends = [o for o in offs if o > offs[n]] + [len(data)]
    return offs[n], min(ends)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wc2", type=Path)
    ap.add_argument("wc1", type=Path)
    ap.add_argument("--entry", type=int, default=0)
    ap.add_argument("--listing", type=Path)
    args = ap.parse_args()
    w2, w1 = args.wc2.read_bytes(), args.wc1.read_bytes()
    lo, hi = entry(w2, args.entry)
    code = w2[lo:hi]
    sm = difflib.SequenceMatcher(None, code, w1, autojunk=False)
    runs = [(i + lo, j, n) for i, j, n in sm.get_matching_blocks() if n >= 32]
    same = sum(n for _, _, n in runs)
    print(f"{args.wc2.name} entry {args.entry}: +{lo:05X}..{hi - 1:05X}, {len(code)} bytes; "
          f"in identical runs of 32 B or more: {same} ({100 * same / len(code):.1f}%)")
    for i, j, n in runs:
        print(f"  same  +{i:05X}..{i + n - 1:05X} = WC1 +{j:05X} ({n} B, shift {j - i:+d})")
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal" and i2 > i1 and i2 - i1 < 400:
            print(f"  {tag:7s} +{i1 + lo:05X}..{i2 + lo - 1:05X} ({i2 - i1} B) WC1 +{j1:05X} ({j2 - j1} B): "
                  f"{code[i1:i2][:16].hex()} / {w1[j1:j2][:16].hex()}")
    if args.listing:
        cov = bytearray(len(w2))
        for i, j, n in sm.get_matching_blocks():
            if n >= 8:
                cov[i + lo:i + lo + n] = b"\1" * n
        ins = [(int(m.group(1), 16), m.group(2)) for m in
               (re.match(r"^[A-Z]+_([0-9A-F]{5}):\t; \S+ (.*)$", line) for line in args.listing.open()) if m]
        starts = sorted({lo} | {ins[k + 1][0] for k in range(len(ins) - 1)
                                if re.match(r"retf?\b", ins[k][1]) and ins[k + 1][0] < hi}) + [hi]
        for s, e in zip(starts, starts[1:]):
            print(f"  routine +{s:05X} {e - s:5d} B  {100 * sum(cov[s:e]) / (e - s):5.1f}% in identical runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
