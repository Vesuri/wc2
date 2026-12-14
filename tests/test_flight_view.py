#!/usr/bin/env python3
"""The player's view between world steps (src/runtime/flight_view_math.c, P7.13 I4.3)
against the original's rotation on Unicorn (tools/guest_call.py, m5f's world snapshot).

  test_flight_view.py [--sabotage]

flight_view_math.c is compiled for the host (cc) and driven through ctypes. A picture
between steps draws the guest's basis turned by the elapsed fraction of the next step
(flight_turn by flight_angle of the guest's sine and cosine of the step, +0EAB1, +0EB0D);
at the step the world turns the authoritative basis by its own rotation. So, for each
start basis (the identity and four the guest's own rotation made):
- at a fraction of 0 the picture is the guest's basis exactly;
- the whole step against the guest's turn of one axis (WC2.EXE+0CF1F, +0CF50, +0CF81:
  DS:60D6h, 6162h, 61EEh, slot 0) for each step of -30..30, and of all three (the
  per-slot rotation +47C06): each vector's direction within the guest's own spread
  (how far its rebuild moves its own basis, a step of 0) + its rounding's bias at the
  step (MEASURED: a step of 1 turns 0.59-1.00 degrees, 0.90 its sine and cosine's) of
  5 of 256 an axis and 7 the three, the jump a picture shows at a step;
- the fractions 0/6..6/6 turn monotonically, keep each vector's length to within 1 of
  256, and 6/6 is the whole step.
- under the burner's action 1 (which the view owns) the guest's rate map and rotation
  give what they give under none; action 8 changes the steps (the positive control).
Pass: FLIGHT_VIEW_DONE.

--sabotage: the plants, each of which must fail: the pairs' order swapped, the sine's
sign reversed, the angle halved, the cosine and sine swapped, the atan's sense reversed.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from guest_call import Guest  # noqa: E402

SOURCE = ROOT / "src/runtime/flight_view_math.c"
SNAP = ROOT / "tmp/pc-runs/i1-m5f-world/trace/snap-m5f-0"
VECTORS = (0x4D26, 0x506E, 0x53B6)
AXES = (("60D6", "WC2.EXE+0CF1F"), ("6162", "WC2.EXE+0CF50"), ("61EE", "WC2.EXE+0CF81"))
STEP_ADDR = (0x60D6, 0x6162, 0x61EE)
TURN = 1 << 24

PLANTS = {
    "pairs-swapped": ("{{1, 2}, {2, 0}, {0, 1}}", "{{2, 1}, {0, 2}, {1, 0}}"),
    "sine-sign": ("a[k] = (ak * c - bk * s", "a[k] = (ak * c + bk * s"),
    "angle-halved": ("turn_pair(out->v[pair[k][0]], out->v[pair[k][1]], angle[k]);",
                     "turn_pair(out->v[pair[k][0]], out->v[pair[k][1]], angle[k] / 2);"),
    "cos-sin-swapped": ("    *c = (x + (1L << 13)) >> 14;\n    *s = (y + (1L << 13)) >> 14;",
                        "    *s = (x + (1L << 13)) >> 14;\n    *c = (y + (1L << 13)) >> 14;"),
    "atan-sense": ("        if (y > 0) {", "        if (y < 0) {"),
}


class Basis(ctypes.Structure):
    _fields_ = [("v", (ctypes.c_int32 * 3) * 3)]


def build(text, tmp):
    src = Path(tmp) / "flight_view_math.c"
    src.write_text(text)
    lib = Path(tmp) / "flight_view.so"
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-I", str(ROOT / "src/runtime"),
                    "-o", str(lib), str(src)], check=True)
    lib = ctypes.CDLL(str(lib))
    lib.flight_angle.restype = ctypes.c_int32
    lib.flight_angle.argtypes = (ctypes.c_int32, ctypes.c_int32)
    return lib


def q8_array(q):
    return (ctypes.c_int32 * 9)(*q)


def native_turn(lib, start, angles):
    b, out = Basis(), Basis()
    lib.flight_from_q8(ctypes.byref(b), q8_array(start))
    lib.flight_turn(ctypes.byref(out), ctypes.byref(b), (ctypes.c_int32 * 3)(*angles))
    q = (ctypes.c_int32 * 9)()
    lib.flight_to_q8(q, ctypes.byref(out))
    return list(q), out


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def direction(want, got):
    """The largest difference of the three vectors' directions, 256 a unit: the guest's
    normalise (WC2.EXE+0C74E) is approximate (its vectors' lengths 254-258), the native
    one exact, so lengths are not compared."""
    worst = 0.0
    for k in range(3):
        w, g = want[3 * k:3 * k + 3], got[3 * k:3 * k + 3]
        nw, ng = sum(x * x for x in w) ** 0.5, sum(x * x for x in g) ** 0.5
        worst = max(worst, max(abs(x / nw - y / ng) * 256 for x, y in zip(w, g)))
    return worst


class Oracle:
    """The guest on the snapshot: its trig and rotations of slot 0."""

    def __init__(self):
        self.g = Guest(SNAP)
        self.trig = {s: (s16(self.g.call("WC2.EXE+0EAB1", (s,))), s16(self.g.call("WC2.EXE+0EB0D", (s,))))
                     for s in range(-89, 90)}

    def set_basis(self, q):
        for k, base in enumerate(VECTORS):
            for j in range(3):
                self.g.w32(base + 4 * j, q[3 * k + j] & 0xFFFFFFFF)

    def basis(self):
        return [self.g.r32(base + 4 * j) for base in VECTORS for j in range(3)]

    def axis(self, start, k, s):
        self.set_basis(start)
        self.g.call(AXES[k][1], (s, 0))
        return self.basis()

    def slot(self, start, steps):
        self.set_basis(start)
        for a, s in zip(STEP_ADDR, steps):
            self.g.w16(a, s & 0xFFFF)
        self.g.call("WC2.EXE+47C06", (0,))
        return self.basis()


AXIS_JUMP, WHOLE_JUMP = 5, 7


def burner_as_none():
    """The view owns the burner's action 1 (src/runtime/flight_view.c): the guest's rate map
    (WC2.EXE+04769) and slot 0's rotation (+47C06) must give the same steps and basis
    under it as under none (-1); action 8 must not (the positive control: the rate map's
    own branch). A fresh snapshot each run."""
    def run(action, ramps, steps):
        g = Guest(SNAP)
        g.w16(0x6752, action)
        for a, v in zip((0x440E, 0x4410, 0x4412), ramps):
            g.w16(a, v & 0xFFFF)
        g.call("WC2.EXE+04769", ())
        got = tuple(g.r16(a, signed=True) for a in STEP_ADDR)
        if steps is not None:
            for a, v in zip(STEP_ADDR, steps):
                g.w16(a, v & 0xFFFF)
        g.call("WC2.EXE+47C06", (0,))
        return got, tuple(g.r32(b + 4 * j) for b in VECTORS for j in range(3))
    failures = []
    for ramps in ((0, 0, 0), (5, -3, 2), (9, 9, 9), (-9, 4, -7), (1, -1, 0)):
        for steps in (None, (3, -2, 1), (20, 15, -10)):
            if run(0xFFFF, ramps, steps) != run(1, ramps, steps):
                failures.append(f"action 1 differs from none: ramps {ramps} steps {steps}")
    if run(8, (5, -3, 2), None)[0] == run(0xFFFF, (5, -3, 2), None)[0]:
        failures.append("action 8's steps equal none's: the comparison sees no action")
    return failures


def length(q, k):
    return sum(x * x for x in q[3 * k:3 * k + 3]) ** 0.5


def check(lib, oracle):
    failures = []
    angle = {s: lib.flight_angle(*oracle.trig[s]) for s in range(-89, 90)}
    starts = [[256, 0, 0, 0, 256, 0, 0, 0, 256]]
    for steps in ((7, -3, 11), (-13, 5, 2), (29, 17, -23), (1, -1, 1)):
        starts.append(oracle.slot(starts[-1], steps))
    for n, start in enumerate(starts):
        got, _ = native_turn(lib, start, [0, 0, 0])
        if got != start:
            failures.append(f"start {n}: a fraction of 0 draws {got}, not the guest's {start}")
    noise = max(direction(start, oracle.axis(start, k, 0)) for start in starts for k in range(3))
    print(f"the guest's rebuild of its own basis: directions move {noise:.2f} of 256")
    worst = 0
    for n, start in enumerate(starts):
        for k in range(3):
            for s in range(-30, 31):
                want = oracle.axis(start, k, s)
                a = [0, 0, 0]
                a[k] = angle[s]
                got, _ = native_turn(lib, start, a)
                d = direction(want, got)
                worst = max(worst, d)
                if d > noise + AXIS_JUMP:
                    failures.append(f"start {n} axis {AXES[k][0]} step {s}: {got} for {want} (off {d:.2f})")
    print(f"axis steps: {len(starts)} starts x 3 axes x 61 steps, the jump at a step at most {worst:.2f} of 256")
    worst = 0
    for n, start in enumerate(starts):
        for steps in ((3, 4, 5), (-9, 0, 9), (20, -20, 1), (0, 0, -30), (30, 30, 30)):
            want = oracle.slot(start, steps)
            got, _ = native_turn(lib, start, [angle[s] for s in steps])
            d = direction(want, got)
            worst = max(worst, d)
            if d > noise + WHOLE_JUMP:
                failures.append(f"start {n} steps {steps}: {got} for {want} (off {d:.2f})")
    print(f"whole steps: the jump at a step at most {worst:.2f} of 256")
    for n, start in enumerate(starts):
        whole = [angle[s] for s in (17, -8, 4)]
        full, _ = native_turn(lib, start, whole)
        prev = None
        for f in range(7):
            got, _ = native_turn(lib, start, [a * f // 6 for a in whole])
            for k in range(3):
                if abs(length(got, k) - length(start, k)) > 1:
                    failures.append(f"start {n} fraction {f}/6: vector {k} of length {length(got, k):.1f}, "
                                    f"from {length(start, k):.1f}")
            if prev is not None and direction(got, prev) == 0:
                failures.append(f"start {n} fraction {f}/6: no turn from {f - 1}/6")
            if prev is not None and f >= 2 and direction(got, start) <= direction(prev, start):
                failures.append(f"start {n} fraction {f}/6: not further from the start than {f - 1}/6")
            prev = got
        if prev != full:
            failures.append(f"start {n}: 6/6 of a step {prev} is not the whole step {full}")
    return failures


def main() -> int:
    text = SOURCE.read_text()
    oracle = Oracle()
    with tempfile.TemporaryDirectory() as tmp:
        if "--sabotage" in sys.argv:
            missed = 0
            for name, (old, new) in PLANTS.items():
                assert text.count(old) == 1, f"plant {name}: its line moved"
                with tempfile.TemporaryDirectory() as t2:
                    caught = check(build(text.replace(old, new), t2), oracle)
                print(f"plant {name}: {'caught: ' + caught[0] if caught else 'MISSED'}")
                missed += not caught
            print(f"FLIGHT_VIEW_SABOTAGE {len(PLANTS) - missed} of {len(PLANTS)} caught")
            return 1 if missed else 0
        failures = burner_as_none() + check(build(text, tmp), oracle)
    for f in failures[:20]:
        print("FAIL", f)
    if failures:
        print(f"{len(failures)} failures")
        return 1
    print("FLIGHT_VIEW_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
