#!/usr/bin/env python3
"""Renderer-only prediction's arithmetic and continuity rules (interpolation-plan I5.2,
I5.3; src/runtime/flight_predict_math.c, the Wing Commander project's timing_scene.s).

  test_flight_predict.py [--sabotage]

flight_predict_math.c is compiled for the host (cc) and driven through ctypes against an
independent oracle written here from the rules (not from the C):

- flight_scale(v, num, den) = v * num / den truncated toward zero, exactly, for 0 <= num <=
  den, over the longword extremes and random values (den the frame durations 1-12);
- flight_continues(old, now): 0 unless the class and model are equal, the lifetime (a
  signed word) did not rise, the action is equal or both are thrust actions (-1, 1), and
  per axis |(now - old position) - old velocity| <= 4 |old velocity| + 25,600 with no
  32-bit overflow and |old velocity| < 2^28. Each rule has edge cases on both sides of
  its bound, and random slots.

Pass: FLIGHT_PREDICT_DONE.

--sabotage: one plant per rule (and the scale's remainder dropped); each must fail.
"""
import ctypes
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/runtime/flight_predict_math.c"
I32_MIN, I32_MAX = -2 ** 31, 2 ** 31 - 1

PLANTS = {
    "scale-no-remainder": ("return q * num + r * num / den;", "return q * num;"),
    "class-ignored": ("if (now->cls != old->cls || now->model != old->model)",
                      "if (now->model != old->model)"),
    "model-ignored": ("if (now->cls != old->cls || now->model != old->model)",
                      "if (now->cls != old->cls)"),
    "reload-ignored": ("if ((int16_t)now->life > (int16_t)old->life)\n        return 0;", ""),
    "reload-unsigned": ("if ((int16_t)now->life > (int16_t)old->life)", "if (now->life > old->life)"),
    "any-action": ("if (now->action != old->action && !(thrust(now->action) && thrust(old->action)))",
                   "if (0)"),
    "no-thrust": ("if (now->action != old->action && !(thrust(now->action) && thrust(old->action)))",
                  "if (now->action != old->action)"),
    "jump-8x": ("(uint32_t)speed * 4 + 25600", "(uint32_t)speed * 8 + 25600"),
    "jump-no-margin": ("(uint32_t)speed * 4 + 25600", "(uint32_t)speed * 4"),
    "overflow-ignored": ("|| __builtin_sub_overflow(moved, old->vel[k], &d))\n            return 0;",
                         "|| __builtin_sub_overflow(moved, old->vel[k], &d))\n            ;"),
    "speed-unbounded": ("if (ovf || speed >= 0x10000000)", "if (ovf)"),
}


class Slot(ctypes.Structure):
    _fields_ = [("pos", ctypes.c_int32 * 3), ("vel", ctypes.c_int32 * 3), ("cls", ctypes.c_uint16),
                ("life", ctypes.c_uint16), ("action", ctypes.c_uint16), ("model", ctypes.c_uint8)]


def build(text, tmp):
    src = Path(tmp) / "flight_predict_math.c"
    src.write_text(text)
    lib = Path(tmp) / "flight_predict.so"
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-I", str(ROOT / "src/runtime"),
                    "-o", str(lib), str(src)], check=True)
    lib = ctypes.CDLL(str(lib))
    lib.flight_scale.restype = ctypes.c_int32
    lib.flight_scale.argtypes = (ctypes.c_int32, ctypes.c_int32, ctypes.c_int32)
    lib.flight_continues.restype = ctypes.c_int
    lib.flight_continues.argtypes = (ctypes.POINTER(Slot), ctypes.POINTER(Slot))
    return lib


def trunc_div(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def scale_oracle(v, num, den):
    return trunc_div(v * num, den)


def s16(x):
    return x - 0x10000 if x & 0x8000 else x


def continues_oracle(old, now):
    if now["cls"] != old["cls"] or now["model"] != old["model"]:
        return 0
    if s16(now["life"]) > s16(old["life"]):
        return 0
    thrust = (0xFFFF, 1)
    if now["action"] != old["action"] and not (now["action"] in thrust and old["action"] in thrust):
        return 0
    for k in range(3):
        moved = now["pos"][k] - old["pos"][k]
        if not I32_MIN <= moved <= I32_MAX:
            return 0
        d = moved - old["vel"][k]
        if not I32_MIN <= d <= I32_MAX or d == I32_MIN or old["vel"][k] == I32_MIN:
            return 0
        speed = abs(old["vel"][k])
        if speed >= 1 << 28:
            return 0
        if abs(d) > 4 * speed + 25600:
            return 0
    return 1


def mk(**kw):
    s = {"pos": [0, 0, 0], "vel": [0, 0, 0], "cls": 12, "life": 0xFFFF, "action": 0xFFFF, "model": 5}
    s.update(kw)
    return s


def to_c(s):
    return Slot((ctypes.c_int32 * 3)(*s["pos"]), (ctypes.c_int32 * 3)(*s["vel"]), s["cls"], s["life"],
                s["action"], s["model"])


def continuity_cases(rng):
    """(name, old, now) pairs on both sides of every rule."""
    base_v = [1000, -2000, 300]
    old = mk(pos=[10_000, 20_000, -30_000], vel=base_v)
    moved = [old["pos"][k] + base_v[k] for k in range(3)]
    out = [("steady", old, mk(pos=moved, vel=base_v))]
    out.append(("class", old, mk(pos=moved, vel=base_v, cls=11)))
    out.append(("model", old, mk(pos=moved, vel=base_v, model=6)))
    for a, b in ((0xFFFF, 0xFFFF), (5, 4), (5, 5), (0xFFFF, 5), (4, 5), (0xFFFF, 0xFFFE), (0, 0xFFFF),
                 (0x7FFF, 0x8000), (0x8000, 0x7FFF)):
        out.append((f"life {a:04x}->{b:04x}", mk(pos=old["pos"], vel=base_v, life=a),
                    mk(pos=moved, vel=base_v, life=b)))
    for a, b in ((0xFFFF, 1), (1, 0xFFFF), (1, 1), (0xFFFF, 8), (8, 0xFFFF), (8, 9), (9, 9), (3, 0xFFFF)):
        out.append((f"action {a:04x}->{b:04x}", mk(pos=old["pos"], vel=base_v, action=a),
                    mk(pos=moved, vel=base_v, action=b)))
    for k in range(3):
        bound = 4 * abs(base_v[k]) + 25600
        for extra in (bound, bound + 1, -bound, -bound - 1):
            p = list(moved)
            p[k] += extra
            out.append((f"jump axis {k} {extra:+d}", old, mk(pos=p, vel=base_v)))
    for v in ((1 << 28) - 1, 1 << 28, -(1 << 28) + 1, -(1 << 28), I32_MIN, I32_MAX):
        o = mk(pos=[0, 0, 0], vel=[v, 0, 0])
        p = [max(I32_MIN, min(I32_MAX, v)), 0, 0]
        out.append((f"speed {v}", o, mk(pos=p, vel=[v, 0, 0])))
    out.append(("overflow moved", mk(pos=[I32_MIN, 0, 0], vel=[0, 0, 0]), mk(pos=[I32_MAX, 0, 0])))
    out.append(("overflow deviation", mk(pos=[0, 0, 0], vel=[(1 << 28) - 1, 0, 0]),
                mk(pos=[I32_MIN, 0, 0], vel=[0, 0, 0])))
    out.append(("overflow at the bound", mk(pos=[I32_MAX - 5, 0, 0], vel=[-10, 0, 0]),
                mk(pos=[I32_MIN + 5, 0, 0], vel=[-10, 0, 0])))
    for i in range(4000):
        v = [rng.randint(-60000, 60000) for _ in range(3)]
        o = mk(pos=[rng.randint(-2 ** 30, 2 ** 30) for _ in range(3)], vel=v,
               life=rng.choice((0xFFFF, rng.randint(0, 40))), action=rng.choice((0xFFFF, 1, 8, 9)),
               cls=rng.choice((4, 8, 12)), model=rng.randint(0, 3))
        n = mk(pos=[o["pos"][k] + v[k] + rng.choice((0, rng.randint(-300000, 300000))) for k in range(3)],
               vel=v, life=rng.choice((o["life"], (o["life"] - 1) & 0xFFFF, rng.randint(0, 40))),
               action=rng.choice((o["action"], 0xFFFF, 1, 8)), cls=rng.choice((o["cls"],) * 6 + (4,)),
               model=rng.choice((o["model"],) * 6 + (0,)))
        out.append((f"random {i}", o, n))
    return out


def scale_cases(rng):
    out = []
    for v in (0, 1, -1, 5, -5, 255, -255, I32_MAX, I32_MIN, I32_MAX - 1, I32_MIN + 1, 2 ** 28, -(2 ** 28)):
        for den in (1, 2, 5, 6, 7, 12):
            for num in range(den + 1):
                out.append((v, num, den))
    for _ in range(20000):
        den = rng.randint(1, 12)
        out.append((rng.randint(I32_MIN, I32_MAX), rng.randint(0, den), den))
    return out


def check(lib):
    rng = random.Random(52)
    bad = [(v, n, d, lib.flight_scale(v, n, d), scale_oracle(v, n, d)) for v, n, d in scale_cases(rng)
           if lib.flight_scale(v, n, d) != scale_oracle(v, n, d)]
    assert not bad, f"flight_scale: {len(bad)} cases differ, first {bad[0]}"
    cases = continuity_cases(rng)
    wrong = []
    yes = 0
    for name, o, n in cases:
        a, b = to_c(o), to_c(n)
        got, want = lib.flight_continues(ctypes.byref(a), ctypes.byref(b)), continues_oracle(o, n)
        yes += want
        if bool(got) != bool(want):
            wrong.append((name, got, want))
    assert not wrong, f"flight_continues: {len(wrong)} of {len(cases)} cases differ, first {wrong[:3]}"
    assert 0 < yes < len(cases), "the cases never cut, or never continue"
    return len(cases), yes


def main() -> int:
    text = SRC.read_text()
    with tempfile.TemporaryDirectory() as tmp:
        if "--sabotage" in sys.argv:
            missed = []
            for i, (name, (old, new)) in enumerate(PLANTS.items()):
                assert text.count(old) == 1, f"plant {name}: its text is not in the source once"
                d = Path(tmp) / str(i)
                d.mkdir()
                try:
                    check(build(text.replace(old, new), d))
                except AssertionError as e:
                    print(f"plant {name}: caught ({str(e)[:110]})")
                    continue
                missed.append(name)
                print(f"plant {name}: MISSED")
            print(f"FLIGHT_PREDICT_SABOTAGE {len(PLANTS) - len(missed)} of {len(PLANTS)} caught")
            return 1 if missed else 0
        n, yes = check(build(text, tmp))
        print(f"flight_scale exact; flight_continues {n} cases ({yes} continue, {n - yes} cut)")
    print("FLIGHT_PREDICT_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
