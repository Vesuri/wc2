#!/usr/bin/env python3
"""P7 frames fixtures: quiet flight and the Nav 1 fight on an Amiga image (docs/perf-method.md).

  perf_flight.py OUT [--scene quiet|fight|fire|turn|burner|brake|pause|comms|autopilot] [--exe amiga/out/Wc2.exe]
                 [--elf amiga/out/Wc2.elf] [--frames 60] [--no-profile] [--cpu 68030]

From X-Wing's tools/perf_film.py (0d20bcd). The non-release image starts from its icon
under amiga/debug.sh (WC2_WORKBENCH: the tool types carry the script) with a KEYS
script (src/platform/amiga/amiga_platform.c). The default launch is the game's own
single-mission start (owner 2026-12-08, open-work 50): `WC2 Origin s1 m0 l` (ARGS, the
command tail) with the installed STARTGLB.000 copied to GAMEDAT/TEMPGLOB.000 (the globals
`l` reads), straight into the first flight's Nav 1 leg without the opening, the pilot
file or the briefing; debug mode writes LOGFILE.TXT at loads only (none between the
first and the 50th flight frame, MEASURED under DOSBox-X). --launch plain keeps
amiga/play_walk.sh's keyed route through the opening, the pilot file and the briefing
(the plain game). From the anchor (MESSAGE.V00's one open in both launches) its
steps count published frames (`nN`, the guest's plat_present calls), so the window
starts at the same point of the flight in every build. quiet: SCENES' frames after the
launch, before any fight. fight: the autopilot (A) from there, which drops out at Nav 1
into the Sartha attack (docs/feasibility.md "Combat frame cost"), and the mark
inside the fight. amiga/perf_flight.gdb takes the field and the objects drawn at each
of the next FRAMES visits to the flight frame label from the mark, then a 100-field
profile, which tools/profile_report.py reports and which is then deleted.

Output OUT/: gdb.log, fixture.gdb, frames.json (fields per frame, the frame-interval
median and spread in ms, objects per frame), profile.txt. Emulated fields, never wall
time; the 68030 model: the shared cycle-exact preset a1200-030 (50 MHz 68030, data
cache) without its MMU (--uae_mmu_model=0): FS-UAE's profiler records nothing on the MMU
core (AmigaXDev docs/reference/measurement-method.md); the game uses no MMU.
"""
import argparse
import hashlib
import json
import os
import shutil
import signal
import socket
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# amiga/play_walk.sh's route to the briefing's Esc, without its stick steps; its waits
# end on mx+0 (no motion) where it marks, so the first mark is the window's. One Esc
# after CAMPAIGN.S00, then the personnel screen's OPTIONS.V00 waited for with no key:
# the one Esc skips to it (OPTIONS.V00 59 fields later; MEASURED, the opens and presses
# logged). The old uOPTIONS.V00:esc step stalled on the title menu in 3 of 8 runs
# (MEASURED, the stalled frame); its second Esc, 60 fields after the first, meeting the
# load is DERIVED from those timings. This route marked in 6 of 6 runs (MEASURED).
ROUTE = ("uBUTTONS.V00:esc*10,d300:my-20,uCAMPAIGN.S00:lmb,d3:esc*10,fOPTIONS.V00:mx+0,t1000:mx+0,"
         "w:shift+c,t150:a,t50:enter,t100:b,t50:enter,t100:d,t50:enter,fMUSIC.A00:mx+0,"
         "uCAMPAIGN.S00:lmb,uMESSAGE.V00:esc*10")
# From the briefing's Esc, in published frames, the window mark (shot). MEASURED on the
# 68030 model (2026-11-24): the first flight frame 8 frames after the Esc, 4 or fewer
# objects a frame before the autopilot; the autopilot held 30 fields 301 frames after
# the Esc drops out at Nav 1 after about 60 frames, and its next 190 frames draw 8 to 13.
# The frame duration is 6 ticks from the start (D33, src/runtime/machine.c); the route
# once pressed Alt+keypad + twice here (D27), and these no-motion steps keep its timing.
PACE = "n20:mx+0,n10:mx+0,"
# The single-mission launch: no keys until MESSAGE.V00's open, the plain route's anchor.
DEBUG_ROUTE = "fMESSAGE.V00:mx+0"
DEBUG_ARGS = "Origin s1 m0 l"
DEBUG_STAGE = "GAMEDAT/STARTGLB.000=GAMEDAT/TEMPGLOB.000"
# The interpolation windows (interpolation-plan I1.1, WC1 phase 7's tapes): from the
# fight's point the mark, then one field later a control held across the window and the
# profile (*400: 400 fields; the script takes its next step only after a held key's
# release, so a hold before the mark would move the mark) or pressed once: Space fire,
# left turn, Tab ($42) afterburner, Backspace ($41) brake, P pause, C then 1 comms; and
# the autopilot's fly-by (A from quiet flight, the mark one frame later). pause: the
# game's pause (WC2.EXE+50950, a key wait inside input) took the first P in 1 of 5 runs
# and the second in the others (MEASURED, 2026-12-15, held 5 and 10 fields), so a third
# key, Enter, ends a pause the second P began; either pause lasts about 45 fields, under
# the clock's 60-count stall (interpolation-plan I4.5).
FIGHT = PACE + "n270:mx+0,n1:a*30,n100:shot,d1:"
SCENES = {"quiet": PACE + "n170:shot", "fight": PACE + "n270:mx+0,n1:a*30,n100:shot",
          "fire": FIGHT + "space*400", "turn": FIGHT + "left*400",
          "burner": FIGHT + "$42*400", "brake": FIGHT + "$41*400",
          "pause": FIGHT + "p*10,d45:p*10,d45:enter", "comms": FIGHT + "c,d10:1",
          "autopilot": PACE + "n170:a*30,n1:shot"}


def check_emulator() -> str:
    """The FS-UAE build every P7 figure comes from (manifest/perf-tools.sha256, relative
    to ~/.local/share/amiga): the fs-uae on PATH must be it."""
    share = Path(os.environ.get("AMIGA_SHARE") or Path.home() / ".local/share/amiga")
    digest, name = (ROOT / "manifest/perf-tools.sha256").read_text().split()
    found = shutil.which(os.environ.get("FSUAE") or "fs-uae")
    if not found or Path(found).resolve() != (share / name).resolve():
        sys.exit(f"fs-uae on PATH is {found}, not {share / name} (source amiga/env.sh)")
    if hashlib.sha256(Path(found).read_bytes()).hexdigest() != digest:
        sys.exit(f"{found} differs from manifest/perf-tools.sha256")
    return digest



def launch(out: Path, keys: str, cpu="68030", tooltypes="", exe=ROOT / "amiga/out/Wc2.exe",
           elf=ROOT / "amiga/out/Wc2.elf", timeout=7200, debug=True) -> subprocess.CompletedProcess:
    """One fixture run: the image under amiga/debug.sh with OUT/fixture.gdb and the KEYS
    script, its log OUT/gdb.log (tools/flight_state_check.py runs its arms through this)."""
    run = out / "run"
    run.mkdir(parents=True, exist_ok=True)
    with socket.socket() as s:      # its own gdb stub port: fixtures may run side by side
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, DEBUG_PORT=str(port), FSUAE_PORT_PINNED="1", FSUAE_RUN=os.path.relpath(run, ROOT / "amiga"), FSUAE_CLAIM_STRICT="1",
               AMIGA_CPU=cpu, AMIGA_SETUP=f"a1200-0{cpu[3:5]}", JOY0="none", JOY1="none",
               WC2_ELF=str(Path(elf).resolve()), WC2_WORKBENCH="1", WC2_TOOLTYPES=f"{tooltypes} KEYS={keys}".strip(),
               EXTRA_ARGS="--uae_mmu_model=0")
    if debug:
        env.update(WC2_GAME_ARGS=DEBUG_ARGS, WC2_STAGE=DEBUG_STAGE)
    else:
        env.pop("WC2_GAME_ARGS", None)
        env.pop("WC2_STAGE", None)
    for k in ("CPU", "FAST_KB", "FAST_MEMORY"):
        env.pop(k, None)
    with (out / "gdb.log").open("w") as log:
        # its own process group (tests/amiga_replay.py's): on a time limit or an error the
        # group goes, the emulator and gdb with it (a plain run's timeout killed only the
        # shell and left both running)
        proc = subprocess.Popen(["nice", "-n", "10", "bash", str(ROOT / "amiga/debug.sh"), "",
                                 str(out / "fixture.gdb"), str(Path(exe).resolve())], env=env, stdout=log,
                                stderr=subprocess.STDOUT, cwd=ROOT / "amiga", start_new_session=True)
        try:
            r = subprocess.CompletedProcess(proc.args, proc.wait(timeout=timeout))
        except BaseException:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            raise
    shutil.rmtree(run, ignore_errors=True)
    return r

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--scene", choices=sorted(SCENES), default="fight")
    ap.add_argument("--exe", type=Path, default=ROOT / "amiga/out/Wc2.exe")
    ap.add_argument("--elf", type=Path, default=ROOT / "amiga/out/Wc2.elf")
    ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--cpu", default="68030", choices=("68030", "68040", "68060"))
    ap.add_argument("--no-profile", action="store_true")
    ap.add_argument("--keep-capture", action="store_true",
                    help="keep the capture (for tools/cost_meter.py --calibrate)")
    ap.add_argument("--timeout", type=int, default=7200)
    ap.add_argument("--tooltypes", default="",
                    help="more tool types, space separated (ORIGINALFRAMES: the original pass)")
    ap.add_argument("--launch", choices=("debug", "plain"), default="debug",
                    help="debug: WC2 Origin s1 m0 l (default); plain: the keyed route")
    args = ap.parse_args()
    emulator = check_emulator()
    out = args.out.resolve()
    if (out / "gdb.log").exists():
        sys.exit(f"{out} already measured; never overwrite a measurement")
    out.mkdir(parents=True, exist_ok=True)
    capture = out / "profile.bin"
    text = (ROOT / "amiga/perf_flight.gdb").read_text().replace("@FRAMES@", str(args.frames))
    profile_line = f'monitor profile 100 "" "{os.path.relpath(capture, ROOT / "amiga")}"\n'
    text = text.replace('monitor profile 100 "" "@OUT@"\n', "" if args.no_profile else profile_line)
    (out / "fixture.gdb").write_text(text)
    keys = f"{ROUTE if args.launch == 'plain' else DEBUG_ROUTE},{SCENES[args.scene]}"
    r = launch(out, keys, cpu=args.cpu, tooltypes=args.tooltypes, exe=args.exe, elf=args.elf,
               timeout=args.timeout, debug=args.launch == "debug")
    lines = (out / "gdb.log").read_text().splitlines()
    if r.returncode or "WC2_PERF_OK" not in lines:
        print("\n".join(lines[-15:]))
        sys.exit(f"perf_flight: no window (exit {r.returncode}); see {out / 'gdb.log'}")
    frames = [x.split() for x in lines if x.startswith("FRAME ")]
    fields, objects = [int(f[3]) for f in frames], [int(f[5]) for f in frames]
    actions = sorted({int(f[7]) for f in frames})    # the player's action DS:6752h at each frame
    mark = next(int(x.split()[2]) for x in lines if x.startswith("WINDOW_MARK "))
    iv = [b - a for a, b in zip(fields, fields[1:])]
    # The pictures: the frames that drew objects (counted since the previous visit).
    # In the reference every visit draws (its 66.7 ms frame); on the 68030 model every
    # other one draws nothing in both scenes (MEASURED 2026-11-24), so the picture rate
    # is the drawn frames'.
    drawn = [f for f, o in zip(fields[1:], objects[1:]) if o]
    div = [b - a for a, b in zip(drawn, drawn[1:])]
    if len(div) < 2:
        sys.exit(f"perf_flight: {len(drawn)} frames drew objects; no picture rate")
    res = {"exe": str(args.exe), "scene": args.scene, "launch": args.launch, "cpu": args.cpu, "fs-uae": emulator,
           "frames": args.frames, "mark_field": mark, "fields": fields, "objects": objects,
           "intervals": iv, "median_ms": statistics.median(iv) * 20,
           "mean_ms": round(sum(iv) / len(iv) * 20, 1), "min_ms": min(iv) * 20, "max_ms": max(iv) * 20,
           "window_fields": fields[-1] - fields[0], "drawn_intervals": div,
           "drawn_median_ms": statistics.median(div) * 20, "drawn_mean_ms": round(sum(div) / len(div) * 20, 1)}
    clock = {x.split()[0]: dict(zip(x.split()[1::2], map(int, x.split()[2::2])))
             for x in lines if x.startswith(("CLOCK_START ", "CLOCK_END "))}
    if len(clock) == 2:
        a, b = clock["CLOCK_START"], clock["CLOCK_END"]
        span = b["field"] - a["field"]
        res["clock"] = {k: b[k] - a[k] for k in a} | {
            "world_hz": round((b["issued"] - a["issued"]) * 50 / span, 3) if span else None,
            "count_hz": round(((b["last"] - a["last"]) & 0xFFFFFFFF) * 50 / span, 3) if span else None,
            "period": (a["period"], b["period"]),
            "steps_per_due": round((b["issued"] - a["issued"]) * b["period"]
                                   / max(1, (b["last"] - a["last"]) & 0xFFFFFFFF), 4)}
        print(f"world {res['clock']['world_hz']} Hz over {span} fields (the 60 Hz count at "
              f"{res['clock']['count_hz']} Hz), {res['clock']['dropped']} steps dropped, "
              f"{res['clock']['pictures']} pictures, {res['clock']['rebases']} rebases "
              f"({res['clock']['modal']} after a modal loop); frame duration {res['clock']['period']}, "
              f"{res['clock']['steps_per_due']} steps run per step due")
        if res["clock"]["period"] != (6, 6):    # D33's start value
            (out / "frames.json").write_text(json.dumps(res, indent=1) + "\n")
            sys.exit(f"perf_flight: the window's frame duration is {res['clock']['period']}, not 6: "
                     "the start value (machine.c) or an Alt+keypad press changed it")
    calls = [x.split() for x in lines if x.startswith("CALLS ")]
    if calls and "clock" in res:
        res["calls"] = {"input": int(calls[0][2]), "world": int(calls[0][4])}
        print(f"input ran {res['calls']['input']} times, the world {res['calls']['world']}, "
              f"over {res['clock']['issued']} steps")
    view = [int(x.split()[2]) for x in lines if x.startswith(("VIEW_START ", "VIEW "))]
    if len(view) == 2 and "clock" in res:
        res["view_copies"] = view[1] - view[0]
        print(f"{res['view_copies']} of {res['clock']['pictures']} pictures drew the player's view between steps")
        log = sorted((tuple(map(int, x.split()[1:])) for x in lines if x.startswith("VIEWLOG ")
                      and x.split()[1] != "0"), key=lambda r: (r[0], r[1]))
        # within one step's pictures (the same steps run, debt rising) the copy's forward
        # vector moves away from the world's, which stays put
        moved = still = 0
        for a, b in zip(log, log[1:]):
            if a[0] == b[0] and b[1] > a[1] and a[2:5] == b[2:5]:
                da = sum((x - y) ** 2 for x, y in zip(a[5:], a[2:5]))
                db = sum((x - y) ** 2 for x, y in zip(b[5:], b[2:5]))
                moved += db > da
                still += db <= da
        res["view_turning"] = {"further": moved, "not": still}
        print(f"within a step, {moved} later pictures turned further than the one before, {still} not")
    geo = [int(x.split()[1]) for x in lines if x.startswith(("GEOMETRY_START ", "GEOMETRY "))]
    if len(geo) == 2 and "view_copies" in res:
        # interpolation-plan I5.1: the world-read projections rebuilt before the step after
        # a picture drawn from a staged pose, at most one a step
        res["geometry_rebuilds"] = geo[1] - geo[0]
        print(f"{res['geometry_rebuilds']} geometry rebuilds after {res['view_copies']} staged pictures, "
              f"over {res['clock']['issued']} steps")
    back = [int(x.split()[1]) for x in lines if x.startswith(("RESTORE_START ", "RESTORE "))]
    if len(back) == 2 and "clock" in res:
        # interpolation-plan I5.4: every scheduled picture's slot writes taken back
        res["restores"] = back[1] - back[0]
        print(f"{res['restores']} pictures' slot writes taken back, of {res['clock']['pictures']} pictures")
    snap = [list(map(int, x.split()[1:4])) for x in lines if x.startswith(("SNAPSHOT_START ", "SNAPSHOT "))]
    if len(snap) == 2 and "clock" in res:
        # interpolation-plan I5.2: a snapshot a step, its occupied slots and those that
        # continue the previous step's object and motion (the predictable ones)
        n, occ, cont = (b - a for a, b in zip(snap[0], snap[1]))
        res["snapshots"] = {"steps": n, "occupied": occ, "continued": cont}
        print(f"{n} snapshots over {res['clock']['issued']} steps: {cont} of {occ} occupied slots "
              f"continued their motion")
    (out / "frames.json").write_text(json.dumps(res, indent=1) + "\n")
    print(f"{args.scene}: {len(iv)} frame intervals from the mark: median {res['median_ms']} ms, "
          f"mean {res['mean_ms']} ms, {res['min_ms']}-{res['max_ms']} ms, {res['window_fields']} "
          f"fields; {len(div)} between frames that drew: median {res['drawn_median_ms']} ms, mean "
          f"{res['drawn_mean_ms']} ms; objects a frame {min(objects)}-{max(objects)}; the player's actions {actions}")
    if capture.exists():
        rep = subprocess.run([sys.executable, str(ROOT / "tools/profile_report.py"), str(capture),
                              str(args.elf), "--count", "R_0813C"], capture_output=True, text=True)
        (out / "profile.txt").write_text(rep.stdout + rep.stderr)
        if rep.returncode:
            print(rep.stderr[-2000:])
            sys.exit("profile_report failed (capture kept)")
        if not args.keep_capture:
            capture.unlink()
        print(f"profile: {out / 'profile.txt'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
