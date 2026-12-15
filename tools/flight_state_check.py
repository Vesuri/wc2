#!/usr/bin/env python3
"""The flight state check: interpolation-plan I4's gate, matched state at equal world ticks.

  flight_state_check.py OUT [--scene quiet|fire] [--exe amiga/out/Wc2.exe] [--last 400]
  flight_state_check.py OUT --compare-only     (the dumps of an earlier run)
  flight_state_check.py --sabotage OUT         (the comparator's plants on OUT's dumps)

Three arms of the same image and key script (tools/perf_flight.py's launch), each dumping
DGROUP at the flight_draw row's entry the first time the world's update counter DS:43C3h
shows each multiple of 10 (amiga/flight_state.gdb: after that world step, before its draw):
  normal   the scheduler (D32) on the 68030 model;
  fast     the scheduler on the 68040 model: more pictures a world step;
  original ORIGINALFRAMES on the 68030 model: the original's pass, one picture a step, the
           pass the host lockstep holds to the original under DOSBox-X (tests/host_run.py).
The scenes' flight keys are timed in world steps (the key script's sN, rt_flight_worlds),
so every arm reads each key at the same step: quiet has none; fire engages the autopilot
at step 80 (its fly-by drops out at Nav 1, the Sartha attack) and holds fire from 20
steps later to the end.

The comparison, per tick both arms dumped, by state (docs/flight-timing.md "State"):
  slots   per slot 0-69: position 56FE, velocity 5A46, basis 4D26/506E/53B6, class 64AA,
          model 4B3C, angular steps 60D6/6162/61EE, action 6752, lifetime 5D8E, the
          spawn stamp C432;
  rng     the three generators: A904 (congruential), 0B12 (shift register), ABBA (rand);
  other   every other DGROUP byte below the stack (FE00), as ranges.
normal and fast (the gate): the gameplay RNG equal at every tick, and every slot equal but
the residual slots: 40-54 (W-01's recycle band, framerate-audit.md) and a slot whose spawn
stamp differs (W-01's spawns at a picture), both W-01's world work a picture until I5.5.
normal and original: recorded (positions, velocities, classes, actions and the rest by
slot, with the first tick each differs); the RNG differs by design (the draw's private
seeds, I4.4). Pass: FLIGHT_STATE_DONE. Exit 1 on a gate difference.

--sabotage: on OUT's dumps, each plant must fail the gate: a position byte of slot 1
changed in fast's last dump, the congruential generator's state changed, a slot-10 class
word changed.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import perf_flight  # noqa: E402

EVERY = 10
SLOTS = 70
FIELDS = {"position": (0x56FE, 12), "velocity": (0x5A46, 12), "basis-r": (0x4D26, 12),
          "basis-u": (0x506E, 12), "basis-f": (0x53B6, 12), "class": (0x64AA, 2),
          "model": (0x4B3C, 1), "step-p": (0x60D6, 2), "step-y": (0x6162, 2),
          "step-r": (0x61EE, 2), "action": (0x6752, 2), "lifetime": (0x5D8E, 2),
          "spawn": (0xC432, 2)}
RNG = {"lcg": (0xA904, 4), "lfsr": (0x0B12, 4), "rand": (0xABBA, 4)}
W01_BAND = range(40, 55)
STACK = 0xFE00
SCENES = {"quiet": "", "fire": "s80:a*30,s20:space*20000"}
ARMS = {"normal": ("68030", ""), "fast": ("68040", ""), "original": ("68030", "ORIGINALFRAMES")}


def dumps(d: Path) -> dict:
    out = {}
    for f in d.glob("t*.bin"):
        b = f.read_bytes()
        if len(b) == 0x10000:
            out[int(f.stem[1:])] = bytes(reversed(b))     # index: the DS offset
    return out


def owned():
    """DS offset -> (kind, name, slot) for the slot fields and the generators."""
    m = {}
    for name, (base, size) in FIELDS.items():
        for s in range(SLOTS):
            for k in range(size):
                m[base + s * size + k] = ("slot", name, s)
    for name, (base, size) in RNG.items():
        for k in range(size):
            m[base + k] = ("rng", name, None)
    return m


OWNED = owned()


def compare(a: dict, b: dict) -> dict:
    """Per tick: slot -> fields differing, rng names differing, other offsets."""
    res = {}
    for t in sorted(set(a) & set(b)):
        x, y = a[t], b[t]
        slots, rng, other = {}, set(), set()
        for i in range(STACK):
            if x[i] == y[i]:
                continue
            o = OWNED.get(i)
            if o is None:
                other.add(i)
            elif o[0] == "rng":
                rng.add(o[1])
            else:
                slots.setdefault(o[2], set()).add(o[1])
        base = FIELDS["spawn"][0]
        stamps = [(int.from_bytes(x[base + 2 * k:base + 2 * k + 2], "little"),
                   int.from_bytes(y[base + 2 * k:base + 2 * k + 2], "little")) for k in range(SLOTS)]
        res[t] = (slots, rng, other, stamps)
    return res


def spawns_diverge(res: dict):
    """The first tick a spawn stamp outside W-01's recycle band differs: W-01's spawns at a
    picture (its zone list, its spawner 1764:00A2 stamping C432 with DS:43C3h) part there."""
    return next((t for t, (slots, _, _, _) in sorted(res.items())
                 if any("spawn" in f for k, f in slots.items() if k not in W01_BAND)), None)


def residuals(res: dict) -> dict:
    """Per tick, the slots that are W-01's residual: the recycle band; and, once the spawns
    have parted (spawns_diverge), a slot whose stamp has differed by then or which either
    arm spawned at or after the dump before the parting (the slots spawned since are not
    the same objects). Slots spawned before stay strict."""
    d = spawns_diverge(res)
    out, parted = {}, set()
    for t, (slots, _, _, stamps) in sorted(res.items()):
        for k, f in slots.items():
            if "spawn" in f:
                parted.add(k)
        r = set(W01_BAND)
        if d is not None and t >= d:
            r |= parted | {k for k, (a, b) in enumerate(stamps) if max(a, b) >= d - EVERY}
        out[t] = r
    return out


def gate(res: dict) -> list:
    bad = []
    rs = residuals(res)
    for t, (slots, rng, _, _) in res.items():
        if rng:
            bad.append(f"tick {t}: the gameplay RNG differs ({', '.join(sorted(rng))})")
        for k, f in sorted(slots.items()):
            if k not in rs[t]:
                bad.append(f"tick {t}: slot {k} differs ({', '.join(sorted(f))})")
    return bad


def summary(res: dict) -> list:
    first = {}
    rs = residuals(res)
    w01 = set()
    for t, (slots, rng, other, _) in sorted(res.items()):
        w01 |= {k for k in slots if k in rs[t]}
        for s, f in slots.items():
            for n in f:
                first.setdefault(("slot", s, n), t)
        for n in rng:
            first.setdefault(("rng", None, n), t)
    d = spawns_diverge(res)
    lines = [f"  spawns outside the recycle band part at tick {d}" if d is not None else
             "  the spawns outside the recycle band never part"]
    by_slot = {}
    for (k, s, n), t in first.items():
        if k == "slot":
            by_slot.setdefault(s, []).append((t, n))
    for s in sorted(by_slot):
        tag = " (W-01)" if s in w01 else ""
        lines.append(f"  slot {s}{tag}: " + ", ".join(f"{n} from {t}" for t, n in sorted(by_slot[s])))
    rng = sorted((t, n) for (k, s, n), t in first.items() if k == "rng")
    if rng:
        lines.append("  rng: " + ", ".join(f"{n} from {t}" for t, n in rng))
    runs = []
    for i in sorted(set().union(*(o for _, _, o, _ in res.values()))):
        if runs and i <= runs[-1][1] + 4:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    if runs:
        lines.append(f"  other: {len(runs)} ranges, " + " ".join(
            (f"{lo:04X}-{hi:04X}" if lo != hi else f"{lo:04X}") for lo, hi in runs))
    return lines


def run_arm(out: Path, arm: str, scene: str, last: int, exe: Path, timeout: int):
    d = (out / arm).resolve()
    if (d / "gdb.log").exists():
        sys.exit(f"{d} already measured; never overwrite a measurement")
    d.mkdir(parents=True, exist_ok=True)
    text = (ROOT / "amiga/flight_state.gdb").read_text().replace("@EVERY@", str(EVERY)).replace(
        "@LAST@", str(last)).replace("@DIR@", os.path.relpath(d, ROOT / "amiga"))
    (d / "fixture.gdb").write_text(text)
    cpu, tooltypes = ARMS[arm]
    keys = f"{perf_flight.DEBUG_ROUTE},{scene}" if scene else perf_flight.DEBUG_ROUTE
    r = perf_flight.launch(d, keys, cpu=cpu, tooltypes=tooltypes, exe=exe, timeout=timeout)
    lines = (d / "gdb.log").read_text().splitlines()
    if r.returncode or "WC2_STATE_OK" not in lines:
        print("\n".join(lines[-15:]))
        sys.exit(f"flight_state_check: arm {arm} did not reach tick {last} (exit {r.returncode})")
    n = sum(x.startswith("DUMP ") for x in lines)
    print(f"{arm}: {n} dumps to tick {last}; " + next(x for x in reversed(lines) if x.startswith("DUMP ")))


def evaluate(out: Path, quiet=False) -> int:
    arms = {a: dumps(out / a) for a in ARMS}
    for a, d in arms.items():
        if len(d) < 5:
            sys.exit(f"flight_state_check: arm {a} has {len(d)} dumps")
    g = compare(arms["normal"], arms["fast"])
    o = compare(arms["normal"], arms["original"])
    bad = gate(g)
    if not quiet:
        print(f"normal against fast: {len(g)} ticks compared ({min(g)}-{max(g)})")
        print("\n".join(summary(g)) or "  identical")
        print(f"normal against original: {len(o)} ticks compared ({min(o)}-{max(o)})")
        print("\n".join(summary(o)) or "  identical")
    for b in bad[:20]:
        print("FAIL", b)
    return 1 if bad else 0


def sabotage(out: Path) -> int:
    arms = {a: dumps(out / a) for a in ("normal", "fast")}
    last = max(set(arms["normal"]) & set(arms["fast"]))
    plants = {"position": FIELDS["position"][0] + 1 * 12 + 1, "rng": RNG["lcg"][0],
              "class": FIELDS["class"][0] + 10 * 2}
    missed = 0
    for name, off in plants.items():
        fast = dict(arms["fast"])
        b = bytearray(fast[last])
        b[off] ^= 0x01
        fast[last] = bytes(b)
        caught = gate(compare(arms["normal"], fast))
        print(f"plant {name}: {'caught: ' + caught[0] if caught else 'MISSED'}")
        missed += not caught
    print(f"FLIGHT_STATE_SABOTAGE {len(plants) - missed} of {len(plants)} caught")
    return 1 if missed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--scene", choices=sorted(SCENES), default="fire")
    ap.add_argument("--exe", type=Path, default=ROOT / "amiga/out/Wc2.exe")
    ap.add_argument("--last", type=int, default=400, help="the last tick dumped")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--compare-only", action="store_true")
    ap.add_argument("--sabotage", action="store_true")
    args = ap.parse_args()
    out = args.out.resolve()
    if args.sabotage:
        return sabotage(out)
    if not args.compare_only:
        perf_flight.check_emulator()
        for arm in ARMS:
            run_arm(out, arm, SCENES[args.scene], args.last, args.exe, args.timeout)
    rc = evaluate(out)
    if rc == 0:
        print("FLIGHT_STATE_DONE")
    return rc


if __name__ == "__main__":
    sys.exit(main())
