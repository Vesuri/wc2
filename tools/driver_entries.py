#!/usr/bin/env python3
"""Print the entry tables of WC2's and PC WC1's TM.DRV and SUPERTM.DRV (docs/wc1-cross-reference.md).

  driver_entries.py [--wc2 ref/WING2/GAMEDAT] [--wc1 tmp/wc1-unpacked]

For each driver file: its container's entry offsets (a dword size, then dword entry
offsets with flags in the high byte, docs/drivers.md), then each entry's table of near
words (word 0 is 0; TM.DRV has 26 words, words 23-24 the callback slot; SUPERTM.DRV
6). A word is entry-relative: the file offset is the word plus the entry's offset.
Evidence only: no WC1 byte enters the port.
"""
import argparse
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORDS = {"TM.DRV": 26, "SUPERTM.DRV": 6}


def entries(data: bytes) -> list[int]:
    first = struct.unpack("<I", data[4:8])[0] & 0xFFFFFF
    return [struct.unpack("<I", data[4 + 4 * i:8 + 4 * i])[0] & 0xFFFFFF for i in range((first - 4) // 4)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wc2", type=Path, default=ROOT / "ref/WING2/GAMEDAT")
    ap.add_argument("--wc1", type=Path, default=ROOT / "tmp/wc1-unpacked")
    args = ap.parse_args()
    for game, folder in (("WC2", args.wc2), ("WC1", args.wc1)):
        for name, n in WORDS.items():
            data = (folder / name).read_bytes()
            offs = entries(data)
            print(f"{game} {name} {len(data)} bytes, entries at {' '.join(f'{o:X}' for o in offs)}")
            for e, o in enumerate(offs):
                words = struct.unpack(f"<{n}H", data[o:o + 2 * n])
                print(f"  entry {e}: " + " ".join(f"{i}:{w:04X}" for i, w in enumerate(words)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
