#!/usr/bin/env python3
"""The flight scheduler's clock (src/runtime/flight_clock.c, P7.13 I4) against an
independent ledger; the Wing Commander project's timing_clock_check.py is the model.

  test_flight_clock.py [--sabotage]

flight_clock.c is compiled for the host (cc, -I src/runtime) and driven through ctypes
with the game's 60 Hz count at each picture's pass; a pass that holds the draw is
followed by the next at the same count (its world steps take no count here). Schedules, each 120 s of the count:
normal (a pass every tick), the game's own pace (a pass every frame duration), slowed
(3 frame durations a pass: within the batch), overloaded (6: past it, so steps drop), one PAL field a
pass (6/5 ticks), jitter (passes 0-9 ticks apart from a fixed LCG), a stall (a 5 s gap),
the count wrapping at 2^32, and a frame duration change (6 to 4 at 60 s). The ledger:
the steps run must equal the nominal steps of the count's elapsed time at the period, to
within one step, unless steps were due past the batch (then run + dropped equals
nominal, and no picture is followed by more than 4 steps), and a stall's steps are
dropped, never run; every pass is a tick or a draw, and a tick pass that holds the draw
leaves a step queued. Pass: FLIGHT_CLOCK_DONE.

--sabotage: the plants, each of which must fail: a batch of 5, no stall rule, the
remainder dropped (no carry), a hold with nothing queued.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/runtime/flight_clock.c"

PLANTS = {
    "batch-5": ("#define FLIGHT_BATCH 4", "#define FLIGHT_BATCH 5"),
    "no-stall": ("if (delta > FLIGHT_STALL) {", "if (0) {"),
    "no-carry": ("c->debt %= period;", "c->debt = 0;"),
    "hold-empty": ("if (c->queued && c->batch < FLIGHT_BATCH) {", "if (c->batch < FLIGHT_BATCH) {"),
}


class Clock(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in
                ("last", "debt", "queued", "batch", "issued", "dropped", "rebases", "pictures", "period")]


def build(source_text, tmp):
    src = Path(tmp) / "flight_clock.c"
    src.write_text(source_text)
    lib = Path(tmp) / "flight_clock.so"
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-I", str(ROOT / "src/runtime"),
                    "-o", str(lib), str(src)], check=True)
    return ctypes.CDLL(str(lib))


def run(lib, counts, periods):
    clock = Clock.in_dll(lib, "rt_flight_clock")
    ctypes.memmove(ctypes.addressof(clock), bytes(ctypes.sizeof(Clock)), ctypes.sizeof(Clock))
    for name in ("rt_flight_ready", "rt_flight_tick", "rt_flight_hold"):
        ctypes.c_uint8.in_dll(lib, name).value = 0
    tick = ctypes.c_uint8.in_dll(lib, "rt_flight_tick")
    hold = ctypes.c_uint8.in_dll(lib, "rt_flight_hold")
    steps_since_picture, worst = 0, 0
    errors = []
    for k, (n, p) in enumerate(zip(counts, periods)):
        for _ in range(16):             # held passes start at the same count: no draw
            lib.rt_flight_clock_pass(ctypes.c_uint32(n & 0xFFFFFFFF), ctypes.c_uint16(p))
            if hold.value and not tick.value:
                errors.append(f"picture {k}: a hold without a step")
            if hold.value and clock.queued == 0:
                errors.append(f"picture {k}: a hold with nothing queued")
            steps_since_picture += tick.value
            if not hold.value:
                break
        else:
            errors.append(f"picture {k}: 16 held passes")
        worst = max(worst, steps_since_picture)
        steps_since_picture = 0
    return clock, worst, errors


def nominal(counts, periods, stalls=()):
    """Steps the count's elapsed time holds at the period in force, a stall's excluded."""
    total, debt = 0, 0
    for k in range(1, len(counts)):
        d = (counts[k] - counts[k - 1]) & 0xFFFFFFFF
        if k in stalls:
            debt = 0
            continue
        debt += d
        total += debt // periods[k]
        debt %= periods[k]
    return total


def schedules():
    secs = 120 * 60
    out = {}
    out["normal"] = (list(range(0, secs)), [6] * secs, (), False)
    out["pace"] = (list(range(0, secs, 6)), [6] * (secs // 6), (), False)
    out["slowed"] = (list(range(0, secs, 18)), [6] * (secs // 18), (), False)
    out["overloaded"] = (list(range(0, secs, 36)), [6] * (secs // 36), (), True)
    field = [k * 6 // 5 for k in range(secs * 5 // 6)]
    out["field"] = (field, [6] * len(field), (), False)
    c, x, seq = 0, 12345, []
    while c < secs:
        seq.append(c)
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        c += (x >> 16) % 10
    out["jitter"] = (seq, [6] * len(seq), (), False)
    st = list(range(0, 60 * 60, 3)) + list(range(65 * 60, secs, 3))
    out["stall"] = (st, [6] * len(st), (60 * 20,), False)
    w0 = 0xFFFFFFFF - 30 * 60
    wr = [w0 + k for k in range(0, secs, 2)]
    out["wrap"] = (wr, [6] * len(wr), (), False)
    ch = list(range(0, secs, 2))
    out["period"] = (ch, [6 if n < 60 * 60 else 4 for n in ch], (), False)
    return out


def check(lib):
    failures = []
    for name, (counts, periods, stalls, over) in schedules().items():
        clock, worst, errors = run(lib, counts, periods)
        want = nominal(counts, periods, stalls)
        if errors:
            failures.append(f"{name}: {errors[0]}")
        if worst > 4:
            failures.append(f"{name}: {worst} steps between two pictures")
        if over:
            if clock.issued + clock.dropped + clock.queued + 1 < want or clock.issued + clock.dropped > want + 1:
                failures.append(f"{name}: run {clock.issued} + dropped {clock.dropped} against {want}")
            if clock.dropped == 0:
                failures.append(f"{name}: nothing dropped")
        elif abs(clock.issued + clock.queued - want) > 1:
            failures.append(f"{name}: run {clock.issued} (queued {clock.queued}) against {want}")
        if stalls and clock.rebases != 1 + len(stalls):
            failures.append(f"{name}: {clock.rebases} epochs, not {1 + len(stalls)}")
        print(f"{name:10s} run {clock.issued:6d} dropped {clock.dropped:5d} nominal {want:6d} "
              f"pictures {clock.pictures:6d} epochs {clock.rebases} worst {worst}")
    return failures


def main() -> int:
    text = SOURCE.read_text()
    with tempfile.TemporaryDirectory() as tmp:
        if "--sabotage" in sys.argv:
            missed = 0
            for name, (old, new) in PLANTS.items():
                assert text.count(old) == 1, f"plant {name}: its line moved"
                with tempfile.TemporaryDirectory() as t2:
                    caught = check(build(text.replace(old, new), t2))
                print(f"plant {name}: {'caught: ' + caught[0] if caught else 'MISSED'}")
                missed += not caught
            print(f"FLIGHT_CLOCK_SABOTAGE {len(PLANTS) - missed} of {len(PLANTS)} caught")
            return 1 if missed else 0
        failures = check(build(text, tmp))
    for f in failures:
        print("FAIL", f)
    if failures:
        return 1
    print("FLIGHT_CLOCK_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
