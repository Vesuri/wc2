#!/usr/bin/env python3
"""List the CD32 WC1 routines called in an address range of hunk 0, with their callers
(docs/wc1-cross-reference.md, "TM.DRV and SUPERTM.DRV entries").

  cd32_callers.py --cd32 PATH/wing.english [--lo 2cbd8] [--hi 32600] [--callers 6]

Decodes hunk 0 of the CD32 English executable (the Wing Commander project's
data/wing.english, its SHA-256 checked; hunk 0 starts at file offset 2Ch) linearly with Capstone in 68020 mode, skipping data,
and counts every JSR/BSR with an absolute target. For each target in [LO, HI): its
call count and its first CALLERS call sites, as E:x offsets. The default range is the
drawing library. A linear decode can mistake data for code: a target is a call seen,
not a proved routine start. Evidence only: no WC1 code enters the port.
"""
import argparse
import collections
import hashlib
import re
import struct
from pathlib import Path

import capstone


PINNED = "093505483aed4c9dbd1b97484c3336e92fdb156be9c15a67ed0199bd4dade657"   # the project's inputs


def hunk0(path: Path) -> bytes:
    d = path.read_bytes()
    if hashlib.sha256(d).hexdigest() != PINNED:
        raise SystemExit(f"{path}: not the pinned CD32 English executable (SHA-256 {PINNED[:4]}…{PINNED[-4:]})")
    assert struct.unpack(">I", d[0:4])[0] == 0x3F3, "not an Amiga hunk executable"
    first, last = struct.unpack(">II", d[12:20])
    off = 20 + 4 * (last - first + 1)
    kind, longs = struct.unpack(">II", d[off:off + 8])
    assert kind & 0x3FFFFFFF == 0x3E9, f"hunk 0 is {kind:#x}, not code"
    assert off + 8 == 0x2C, f"hunk 0 at file offset {off + 8:#x}, not 2Ch"
    return d[off + 8:off + 8 + longs * 4]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cd32", type=Path, required=True)
    ap.add_argument("--lo", type=lambda s: int(s, 16), default=0x2CBD8)
    ap.add_argument("--hi", type=lambda s: int(s, 16), default=0x32600)
    ap.add_argument("--callers", type=int, default=6)
    args = ap.parse_args()
    md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_BIG_ENDIAN | capstone.CS_MODE_M68K_020)
    md.skipdata = True
    callers = collections.defaultdict(list)
    for i in md.disasm(hunk0(args.cd32), 0):
        if i.mnemonic.split(".")[0] in ("jsr", "bsr"):
            m = re.fullmatch(r"\$([0-9a-f]+)(\.[lw])?", i.op_str)
            if m:
                callers[int(m.group(1), 16)].append(i.address)
    for t in sorted(t for t in callers if args.lo <= t < args.hi):
        cs = sorted(callers[t])
        print(f"{t:05x} calls {len(cs):3d} from {' '.join(f'{c:05x}' for c in cs[:args.callers])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
