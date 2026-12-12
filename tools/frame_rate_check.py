#!/usr/bin/env python3
"""Frame-rate dependencies of the flight world, reproduced on the original (interpolation-plan I2.3).

  frame_rate_check.py [SNAPSHOT] [--case FR-01,...] [--sabotage]

Each case runs one of the original's routines (tools/guest_call.py: its bytes on Unicorn
from a reference snapshot at the world wrapper's entry, m5f's 200th pass by default) with
controlled state, as many times as one second of world time takes at four steady step
rates (10, 15, 20, 50 a second) and across a rate change both ways (10→50 and 50→10 at
half a second), and measures one outcome per second of world time. A frame-rate
dependency shows as outcomes that differ between the rates: each case asserts that
(`reproduced`). When the fix of an item lands, its case flips to asserting equal
outcomes; until then an equal outcome fails the case.

--sabotage: the negative controls, two a case, each of which must fail the case: `idle`
takes no step, and `clocked` takes the steps of a fixed 10 Hz clock whatever the rate (D's
world clock, so it also shows what a flipped check will see). A check that cannot tell
either from the defect is caught as MISSED.

Cases (WC1's FR ids, docs/framerate-audit.md):
  FR-01 translation: the motion `+47C91` on the player (slot 0): displacement;
  FR-02 orientation: the rotation `+47C06` on slot 0 with a held step: degrees turned;
  FR-04 action-1 timer: `+47C91` in action 1 with `670C[0]` set to 10: world time to zero;
  FR-05 object life: the lifecycle's `+47424` on a slot with life 100: life left;
  FR-07 shield regeneration: `+2E4E8` with the update counter advancing: shield gained;
  FR-09 AI stagger: `+3D66B` on slot 1 with a reload of 3: decisions (returns of 0);
  FR-16 message duration: `+0806A` with `B17A` set to 200 (one call a drawn frame): left.
  FR-15 draw-coupled emission: `+48109` on a damaged ship, the world at 10 Hz and the
        case's rate the draw rate: emissions;
  FR-17 encounter poll: `+0421D` a step: the region search `+0586B`'s runs;
  FR-06, FR-07b, FR-10, FR-10b–e, FR-16b: the lifecycle `+4744B`'s countdowns, one call a
        step: the missile byte `5EEC[5]`, the gun cooldown `CD6C[1]`, the action hold
        `70BC[1]`, the action age `70D0[1]`, the AI timers `C9DA[1]` and `C9B2[1]`, the heat
        `7152[1]`, the hit flash `C406[1]`: left after one second.
A case prints its outcome per rate; the run ends with `FRAME_RATE_DONE` and its count of
reproduced cases.
"""
import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from guest_call import Guest, GuestStop  # noqa: E402

RATES = (10, 15, 20, 50)
SNAP = ROOT / "tmp/pc-runs/i1-m5f-world/trace/snap-m5f-0"


def vec(g, base, slot):
    return [g.r32(base + 12 * slot + 4 * k) for k in range(3)]


def basis(g, slot, array=0x506E):
    """One of slot's three basis vectors: arrays at 4D26, 506E, 53B6, 3 longs, 8 fraction bits."""
    return vec(g, array, slot)


def angle(a, b):
    dot = sum(x * y for x, y in zip(a, b)) / ((math.hypot(*a) * math.hypot(*b)) or 1)
    return math.degrees(math.acos(max(-1, min(1, dot))))


# Each case: (setup(g) -> context, step(g, ctx, k), outcome(g, ctx) -> float)
def fr01():
    def setup(g):
        return vec(g, 0x56FE, 0)

    def step(g, c, t):
        g.call("WC2.EXE+47C91", [0])

    def outcome(g, c):
        return math.dist(vec(g, 0x56FE, 0), c)
    return setup, step, outcome


def fr02():
    def setup(g):
        return {"turn": 0.0}

    def step(g, c, t):
        g.w16(0x60D6, 0x20)         # slot 0's first angular step (+47C11 tests it, +47C21 turns
        before = basis(g, 0)        # by it), held: the input sets it again each pass
        g.call("WC2.EXE+47C06", [0])
        c["turn"] += angle(before, basis(g, 0))

    def outcome(g, c):
        return c["turn"]
    return setup, step, outcome


def fr04():
    def setup(g):
        g.w16(0x6752, 1)            # action 1: +47D43 takes the timer branch
        g.w16(0x6FFE, 0)            # +47D26 skips the branch for 1
        g.w16(0x670C, 10)
        return {"zero_at": None}

    def step(g, c, t):
        g.call("WC2.EXE+47C91", [0])
        if c["zero_at"] is None and g.r16(0x670C) in (0, 0xFFFF):
            c["zero_at"] = t

    def outcome(g, c):
        return -1 if c["zero_at"] is None else c["zero_at"]
    return setup, step, outcome


def fr05(slot=20):
    def setup(g):
        g.w16(0x5D8E + 2 * slot, 100)
        return None

    def step(g, c, t):
        g.call("WC2.EXE+47424", [slot], far=False)

    def outcome(g, c):
        return g.r16(0x5D8E + 2 * slot, signed=True)
    return setup, step, outcome


def fr07():
    def setup(g):
        g.w16(0x6680, 0)             # player's shield (DERIVED: +2E588 adds 1)
        return None

    def step(g, c, t):
        g.call("WC2.EXE+2E4E8", [0])
        g.w16(0x43C3, g.r16(0x43C3) + 1)   # the world wrapper's count after each step

    def outcome(g, c):
        return g.r16(0x6680, signed=True)
    return setup, step, outcome


def fr09(slot=1):
    def setup(g):
        g.w16(0x6752 + 2 * slot, 0)  # not action 9 (+3D676 answers 1)
        g.w16(0x64AA + 2 * slot, 0xE)  # class past 0xD: no other gate (+3D691, +3D6C6)
        g.w8(0x6770 + slot, 3)       # the reload: a decision every 4th call
        g.w8(0x6766 + slot, 3)
        return {"offers": 0}

    def step(g, c, t):
        c["offers"] += 0 if g.call("WC2.EXE+3D66B", [slot]) & 0xFFFF else 1

    def outcome(g, c):
        return c["offers"]
    return setup, step, outcome


def fr16():
    def setup(g):
        g.w16(0xB17A, 200)           # above a second at 50: +080BA never reaches the end
        return None

    def step(g, c, t):
        if g.r16(0xB17A) not in (0, 0xFFFF):
            g.call("WC2.EXE+0806A", [])

    def outcome(g, c):
        return g.r16(0xB17A, signed=True)
    return setup, step, outcome


def lifecycle(base, slot, value, byte=False):
    """A countdown the lifecycle `+4744B` (all slots, once a world step) owns: left after 1 s."""
    def make():
        def setup(g):
            (g.w8 if byte else g.w16)(base + (1 if byte else 2) * slot, value)

        def step(g, c, t):
            g.call("WC2.EXE+4744B", [])

        def outcome(g, c):
            return (g.r8 if byte else g.r16)(base + (1 if byte else 2) * slot, signed=True)
        return setup, step, outcome
    return make


def fr15(slot=1):
    """The case's rate is the draw rate here; the world steps at 10 Hz. Damaged ship's
    emissions (`+48109` allocates at `+48174` only on draw counts 0 mod 4)."""
    def setup(g):
        g.w16(0x6306 + 2 * slot, 0x7FFF)     # past half the hull (+4816B)
        g.w16(0x4768 + 2 * slot, 0)          # not 8001h (+481AC skips)
        g.w16(0x43C5, 0)
        return {"emit": g.watch("WC2.EXE+4817B", lambda g: g._reg("ax") != 0xFFFF), "world": 0}

    def step(g, c, t):
        g.w16(0x43C5, g.r16(0x43C5) + 1)     # this draw's count (+056D8)
        while c["world"] < int(10 * t + 1e-9):
            c["world"] += 1
            g.w16(0x4768 + 2 * slot, 0)
            g.call("WC2.EXE+48109", [slot])

    def outcome(g, c):
        return c["emit"][0]
    return setup, step, outcome


def fr17():
    """The 32-pass poll `43C3 & 1Fh` in `+0421D` (`+0426A` → the region search `+0586B`)."""
    def setup(g):
        g.w16(0x43C3, 0)
        return {"polls": g.watch("WC2.EXE+0586B")}

    def step(g, c, t):
        g.call("WC2.EXE+0421D", [])
        g.w16(0x43C3, g.r16(0x43C3) + 1)

    def outcome(g, c):
        return c["polls"][0]
    return setup, step, outcome


CASES = {"FR-01": fr01, "FR-02": fr02, "FR-04": fr04, "FR-05": fr05, "FR-07": fr07,
         "FR-09": fr09, "FR-16": fr16, "FR-15": fr15, "FR-17": fr17,
         "FR-06": lifecycle(0x5EEC, 5, 100, byte=True), "FR-07b": lifecycle(0xCD6C, 1 * 3, 100),
         "FR-10": lifecycle(0x70BC, 1, 100), "FR-10b": lifecycle(0x70D0, 1, 0),
         "FR-10c": lifecycle(0xC9DA, 1, 100), "FR-10d": lifecycle(0xC9B2, 1, 100),
         "FR-10e": lifecycle(0x7152, 1, 100), "FR-16b": lifecycle(0xC406, 1, 100)}


def one_second(snap, case, rate, plant=None, change=None):
    """The outcome after one second of world time at `rate` steps a second, or with
    `change` = (first, second) the rate switching at half a second. Plants: `idle` takes no
    step; `clocked` takes the steps a fixed 10 Hz clock gives, whatever the rate (D's world)."""
    g = Guest(snap)
    setup, step, outcome = CASES[case]()
    ctx = setup(g)
    steps = [rate] * rate if change is None else [change[0]] * (change[0] // 2) + [change[1]] * (change[1] // 2)
    t, ticks = 0.0, 0
    for r in steps:
        t += 1 / r
        if plant == "idle":
            continue
        if plant == "clocked":
            while ticks < int(10 * t + 1e-9):
                ticks += 1
                step(g, ctx, ticks / 10)
            continue
        step(g, ctx, round(t, 6))
    return outcome(g, ctx)


def check(snap, case, plant=None):
    out = {r: one_second(snap, case, r, plant) for r in RATES}
    out["10→50"] = one_second(snap, case, None, plant, (10, 50))
    out["50→10"] = one_second(snap, case, None, plant, (50, 10))
    values = list(out.values())
    reproduced = max(values) != min(values)
    return reproduced, out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("snapshot", nargs="?", type=Path, default=SNAP)
    ap.add_argument("--case", default=",".join(CASES))
    ap.add_argument("--sabotage", action="store_true")
    a = ap.parse_args()
    bad, done, total = 0, 0, 0
    for case in a.case.split(","):
        for plant in (("idle", "clocked") if a.sabotage else (None,)):
            total += 1
            try:
                rep, out = check(a.snapshot, case, plant)
            except GuestStop as e:
                print(f"{case}: STOPPED {e}")
                bad += 1
                continue
            text = "  ".join(f"{k}: {round(v, 2) if isinstance(v, float) else v}" for k, v in out.items())
            if plant:
                ok = not rep
                print(f"{case} {plant}: {'caught' if ok else 'MISSED'}  {text}")
            else:
                ok = rep
                print(f"{case}: {'reproduced' if rep else 'NOT REPRODUCED'}  {text}")
            bad += not ok
            done += ok
    print(f"FRAME_RATE_DONE {done} of {total}" + (" caught" if a.sabotage else " reproduced"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
