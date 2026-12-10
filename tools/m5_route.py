#!/usr/bin/env python3
"""Re-find m5's hand-flown keys: the Nav 2 leg through the asteroid field and the aim at Nav 3.

  m5_route.py [--write]

m5 (reference/milestones.csv) flies mission 1 from the debug quarters start; Nav 2 lies in
an asteroid field where the autopilot refuses ("Hazard Near"), and the open-loop keys that
cross it depend on the run's exact timing, so a re-record (new poll points) can need new
ones. This keeps the row's keys up to the first held Backspace (the stop after the Nav 1
autopilots) and from the first `kpplus*30000000` on (full speed, the autopilot and Alt-Ins
cycles home, the landing request), and searches the keys between:

- aim: stopped, each candidate turn (left, right, up, down held 3, 8 or 20 M instructions;
  1.5, 3 or 5 M near the target) is a probe; the one whose radar destination cross lies
  nearest the aimed position wins, until within 2 pixels;
- fly: 250 kps (keypad + held 20 M, the manual's asteroid speed), guns held (Space) for
  100, 200, 300 or 450 ticks in presses of at most 150 (guns()), Backspace, A (the navigation VDU back); the shortest leg
  that completes Nav 2 (the VDU's destination digit changes), else the longest whose
  cross stays within 10 pixels;
- then the aim at Nav 3.

The tail's landing request depends on the route, so the keys after C are chosen from a
probe 20 ticks after it (comms()): with Shadow alive C lists the recipients (1 Shadow,
2 Caernarvon, 3 Never mind), so 2 then 1; without him C opens Caernarvon's options at
once (1 Request landing, 2 Never mind), so 1 (both MEASURED 2026-12-10 on probes after
C; the direct menu's line positions INFERRED). Any other screen, such as the comms
failure an asteroid hit can cause, stops the search.

Every probe is tools/reference.py's own pc_run.py command for the row (its launch, stage,
services log and poll points), with one snapshot 40 ticks (aim) or 60 ticks (fly) after
the keys (each search starts with an empty probe cache, tmp/m5-route: the poll points
change between searches). WC2_JOBS probes at a time (Makefile JOBS), at nice 10. Prints the keys; --write
puts them in the row. Then `make reference`'s m5 and its host lockstep settle them.
Radar facts (MEASURED on the probes): the destination cross is the white (255,255,255)
pixels within 26 of (92,137); aimed, it sits at (+1,+2).
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

import reference as R

REPO = Path(__file__).resolve().parent.parent
TABLE = REPO / "reference/milestones.csv"
OUT = REPO / "tmp/m5-route"
CENTRE, AIMED = (92, 137), (1.0, 2.0)
TICK = 190_000                         # instructions a flight tick (MEASURED, 183-190 K)
STOP, FULL = "backspace*1500000", "kpplus*30000000"
LEGS = (100, 200, 300, 450)
GUN_PRESS = 150                        # ticks a Space press at most (guns())


def guns(ticks: int) -> list[str]:
    """Space held for TICKS flight ticks as presses of at most GUN_PRESS ticks, each
    released before the next: the typematic repeats of one long hold beat against IRQ0
    until a timer interrupt lands inside the keyboard intercept, which the host
    lockstep fails (tests/host_run.py; MEASURED 2026-12-10, a 450-tick hold, the
    repeats' leads over IRQ0 falling 1,177, 759, 449, 99 instructions)."""
    out = []
    while ticks > 0:
        n = min(ticks, GUN_PRESS)
        out.append(f"WC2.EXE+fd10#{30 if not out else 2}=space*{n * TICK}")
        ticks -= n
    return out


def row() -> dict:
    return next(r for r in csv.DictReader(TABLE.open()) if r["name"] == "m5")


def probe(m: dict, name: str, keys: list[str], after: int) -> Path | None:
    png = OUT / f"{name}.png"
    if png.exists():
        return png
    spec = dict(m, keys=";".join(keys), snapshots=f"WC2.EXE+fd10#{after}", name=name, time_limit="600")
    run = f"m5r-{name}"
    subprocess.run(["nice", "-n", "10"] + R.command(spec, run), cwd=REPO, capture_output=True)
    snap = REPO / f"tmp/pc-runs/{run}/trace/snap-{name}-0"
    if not (snap / "vram.bin").exists():
        print(f"  {name}: no snapshot", flush=True)
        return None
    OUT.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(REPO / "tools/snap_png.py"), str(snap), "-o", str(png)], check=True)
    return png


def cross(png: Path | None):
    if png is None:
        return None
    px = Image.open(png).convert("RGB").load()
    pts = [(x, y) for x in range(CENTRE[0] - 26, CENTRE[0] + 27) for y in range(CENTRE[1] - 25, CENTRE[1] + 26)
           if px[x, y] == (255, 255, 255)]
    if not pts:
        return None
    return (sum(p[0] for p in pts) / len(pts) - CENTRE[0], sum(p[1] for p in pts) / len(pts) - CENTRE[1])


def radius(png: Path | None) -> float:
    c = cross(png)
    return 99.0 if c is None else math.hypot(c[0] - AIMED[0], c[1] - AIMED[1])


def destination(png: Path) -> list[bool]:          # the VDU's "Nav N" line
    return [p[1] > 150 for p in Image.open(png).convert("RGB").crop((138, 113, 156, 122)).getdata()]


THIRD = ["##.", ".#.", "..#", "###"]                # the third option line's digit
SECOND = ["###", "..#", ".#.", "###"]


def comms(png: Path | None) -> list[str] | None:
    """The keys after C that request landing: with Shadow alive C lists the recipients
    (1 Shadow, 2 Caernarvon, 3 Never mind), so 2 then 1; with Shadow gone it opens
    Caernarvon's options at once (1 Request landing, 2 Never mind), so 1. None for
    anything else, such as the comms failure an asteroid hit can cause."""
    if png is None:
        return None
    im = Image.open(png).convert("RGB")
    glyph = ["".join("#" if im.getpixel((x, y))[1] > 150 else "." for x in range(124, 127))
             for y in range(142, 146)]
    return ["2", "1"] if glyph == THIRD else ["1"] if glyph == SECOND else None


def aim(m, pool, tag, keys, png):
    for i in range(10):
        r0 = radius(png)
        print(f"{tag} aim {i}: r={r0:.1f}", flush=True)
        if r0 <= 2.0:
            break
        holds = (3_000_000, 8_000_000, 20_000_000) if r0 >= 5 else (1_500_000, 3_000_000, 5_000_000)
        moves = [f"{d}*{h}" for d in ("left", "right", "up", "down") for h in holds]
        futs = [pool.submit(probe, m, f"{tag}-a{i}-{j:02d}", keys + [f"WC2.EXE+fd10#30={mv}"], 40)
                for j, mv in enumerate(moves)]
        r, mv, best = min((radius(f.result()), mv, f.result()) for f, mv in zip(futs, moves))
        if r >= r0:
            break
        keys, png = keys + [f"WC2.EXE+fd10#30={mv}"], best
    return keys, png


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    m = row()
    old = m["keys"].split(";")
    stop = next(i for i, k in enumerate(old) if k.endswith("=" + STOP))
    full = next(i for i, k in enumerate(old) if k.endswith("=" + FULL))
    keys, tail = old[:stop + 1], old[full:]
    pool = ThreadPoolExecutor(int(os.environ.get("WC2_JOBS", "4")))
    shutil.rmtree(OUT, ignore_errors=True)      # probes are cached within one search only
    png = probe(m, "base", keys, 40)
    nav2 = destination(png)
    for step in range(40):
        keys, png = aim(m, pool, f"s{step:02d}", keys, png)
        legs = [keys + ["WC2.EXE+fd10#30=kpplus*20000000"] + guns(n) +
                [f"WC2.EXE+fd10#10={STOP}", "WC2.EXE+fd10#20=a*1500000"] for n in LEGS]
        futs = [pool.submit(probe, m, f"s{step:02d}-fly{n}", k, 60) for n, k in zip(LEGS, legs)]
        out = [(n, k, f.result()) for n, k, f in zip(LEGS, legs, futs)]
        done = [(k, p) for n, k, p in out if cross(p) is not None and destination(p) != nav2]
        if done:
            keys, png = done[0]
            print(f"Nav 2 done at step {step}", flush=True)
            break
        good = [(k, p) for n, k, p in out if radius(p) <= 10.0]
        keys, png = good[-1] if good else (out[0][1], out[0][2])
    else:
        print("Nav 2 not reached", flush=True)
        return 1
    keys, png = aim(m, pool, "n3", keys, png)
    if radius(png) > 2.0:
        print("Nav 3 aim not found", flush=True)
        return 1
    tail = tail[:next(i for i, k in enumerate(tail) if k.endswith("=c*1500000")) + 1]
    menu = comms(probe(m, "comms", keys + tail, 20))
    if menu is None:
        print("comms menu not recognised (damaged comms? see the probe)", flush=True)
        return 1
    new = keys + tail + [f"WC2.EXE+fd10#40={d}*1500000" for d in menu]
    print(";".join(new))
    if args.write:
        rows = list(csv.DictReader(TABLE.open()))
        for r in rows:
            if r["name"] == "m5":
                r["keys"] = ";".join(new)
        with TABLE.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
