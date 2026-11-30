"""R30 (seg-repeat.csv) keeps a segment load whole where it has the EMS check.

A DS or SS load outside listed code (ems-ds.csv) brings the frame pages its
window meets in (lower.putseg: rt_ems_seg). A repeat of the value DS already
holds still needs that: DS back from listed code, whose guarded accesses leave
the pages in the store. Compare-first skipped it (the Amiga fight fixture,
2026-11-30: a far return read stale frame bytes as CS:IP). Each case lowers
the load with seg_repeat set and checks the hot path; listed code's DS and
the model without EMS still compare first (positive controls); the old
lowering, planted, must fail.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from translator import flags as F, lower as L  # noqa: E402
from translator.decode import decode  # noqa: E402
from translator.lower import Ctx  # noqa: E402

LOADS = {"mov ds, dx": b"\x8e\xda", "mov ss, ax": b"\x8e\xd0", "pop ds": b"\x1f",
         "pop ss": b"\x17", "lds si, [bx]": b"\xc5\x37"}


def lowered(code: bytes, **ctx) -> tuple[list[str], list[str], Counter]:
    insns = [decode(code + b"\x90", 0x100, 0)]
    insns.append(decode(code + b"\x90", insns[0].next_ip, insns[0].size))
    stats = Counter()
    out, cold = [], []
    for k, lw in enumerate(F.plan(insns, F.seq_lives(insns), set(),
                                  lambda k: Ctx(cs="$1000", label=f"t_{k}", **ctx))):
        if k == 0:
            out, cold = lw.out, lw.cold
            stats.update(lw.stats)
    return out, cold, stats


def problems() -> list[str]:
    bad = []
    for name, code in LOADS.items():
        seg = name.split()[1].rstrip(",")
        out, cold, st = lowered(code, ems=True, seg_repeat=True)
        if not any("#$d001" in x for x in out) or any("_gx" in x for x in out):
            bad.append(f"{name}: EMS model, a repeat skips the EMS check")
        if not st["segment load not compared first (EMS check)"]:
            bad.append(f"{name}: not counted as kept whole")
        if seg == "ds":     # listed code: DS accesses guarded, no EMS check to keep
            out, cold, st = lowered(code, ems=True, ems_ds=True, seg_repeat=True)
            if not st["segment load compared first"] or any("#$d001" in x for x in out):
                bad.append(f"{name}: listed code no longer compares first")
        out, cold, st = lowered(code, seg_repeat=True)
        if not st["segment load compared first"]:
            bad.append(f"{name}: without EMS no longer compares first")
    return bad


def old_lowering(real):
    """The lowering before the fix: the compare-first gate never saw the EMS check."""
    def putseg_repeat(self, *a, **kw):
        first, checked = [True], L.Lowering.ems_checked

        def once(self2, s):
            if first[0]:
                first[0] = False
                return False
            return checked(self2, s)
        L.Lowering.ems_checked = once
        try:
            return real(self, *a, **kw)
        finally:
            L.Lowering.ems_checked = checked
    return putseg_repeat


def main() -> int:
    bad = problems()
    real = L.Lowering.putseg_repeat
    L.Lowering.putseg_repeat = old_lowering(real)
    try:
        planted = problems()
    finally:
        L.Lowering.putseg_repeat = real
    for b in bad:
        print("FAIL", b)
    if not planted:
        print("FAIL the planted old lowering was not caught")
        bad.append("plant")
    print(f"seg-repeat EMS: {len(LOADS)} loads, {len(bad)} problems; plant caught: {len(planted)} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
