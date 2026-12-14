#!/usr/bin/env python3
"""P7 menu fixture: the main menu's opening animation on an Amiga image (docs/perf-method.md).

  perf_menu.py OUT [--exe amiga/out/Wc2.exe] [--elf amiga/out/Wc2.elf] [--fields 1000]
               [--cpu 68030] [--profile [--profile-fields 100]] [--scene menu|intro] [--timeline]

The game's title, then the menu: from BUTTONS.V00's open (the KEYS script's `fBUTTONS.V00`
step, src/platform/amiga/amiga_platform.c) the game draws its background and the space
debris every frame (TM.DRV+00E93) with its fixed delay (WC2.EXE+10618) until the buttons
appear. No key is pressed: the window is the same guest work in every build. The KEYS
script marks at the open and FIELDS fields later; amiga/perf_menu.gdb takes the field at
each published frame between them (frames.json: the intervals, their median and mean in
ms, the frames in the window), or with --profile an instruction profile (--profile-fields, at most 100) from the
first mark (profile.txt by tools/profile_report.py; tree.txt and tree.json by
tools/profile_tree.py; the capture deleted unless --keep-capture). Emulated fields, never wall time;
the 68030 model as tools/perf_flight.py (its emulator check and set-up).

--scene intro: a new game's opening instead (amiga/play_walk.sh's route): Esc through the
title's opening to BUTTONS.V00, Start New Game clicked until CAMPAIGN.S00 opens, the mark
at the intro's MUSIC.A00 open (the music starts; then the starfield and ORIGIN PRESENTS).
The intro's scene groups each open MUSIC.A00 (the reference: ORIGIN PRESENTS at 0 s, the
space station at 24.95 s, the emperor at 92.03 s): --scene titles marks at the first and the
second (the ORIGIN PRESENTS group's length; frames mode, --fields unused); --scene starfield
marks 300 fields (--at) after the first (the group's frames); --scene station
presses Enter until the second opens, marks 50 fields after SHIP.V08 opens (the ships);
--scene emperor as station, then Enter 100 fields after SHIP.V08 and the mark 50 fields after
PEOPLE.V13 opens (the emperor's close-up; the Enter does not skip the station shot). The
frame and the DAC at the first mark: mark-frame.bin (A0000h order) and mark-dac.bin.
"""
import argparse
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
sys.path.insert(0, str(ROOT / "tools"))
import perf_flight  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--exe", type=Path, default=ROOT / "amiga/out/Wc2.exe")
    ap.add_argument("--elf", type=Path, default=ROOT / "amiga/out/Wc2.elf")
    ap.add_argument("--fields", type=int, default=1000)
    ap.add_argument("--cpu", default="68030", choices=("68030", "68040", "68060"))
    ap.add_argument("--profile", action="store_true")
    ap.add_argument("--keep-capture", action="store_true", help="keep profile.bin (about 2 GB)")
    ap.add_argument("--profile-fields", type=int, default=100, choices=range(1, 101), metavar="1-100")
    ap.add_argument("--scene", choices=("menu", "intro", "titles", "starfield", "station", "emperor"),
                    default="menu")
    ap.add_argument("--timeline", action="store_true",
                    help="frames mode: also the field at each file open and read (frames.json files) and each present's rectangles and pixels (rects)")
    ap.add_argument("--at", type=int, default=300,
                    help="--scene starfield: the mark this many fields after the group's MUSIC.A00 open")
    ap.add_argument("--draws", action="store_true",
                    help="with the timeline, each image drawer call's arguments and clip (frames.json draws)")
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()
    emulator = perf_flight.check_emulator()
    out = args.out.resolve()
    if (out / "gdb.log").exists():
        sys.exit(f"{out} already measured; never overwrite a measurement")
    run = out / "run"
    run.mkdir(parents=True, exist_ok=True)
    capture = out / "profile.bin"
    text = (ROOT / "amiga/perf_menu.gdb").read_text().replace("@FIELDS@", str(args.fields))
    text = text.replace("@PROFILE@", "1" if args.profile else "0")
    text = text.replace("@TIMELINE@", "1" if args.timeline or args.draws else "0")
    text = text.replace("@DRAWS@", "1" if args.draws else "0")
    text = text.replace("@PFIELDS@", str(args.profile_fields))
    text = text.replace("@SHOTDIR@", os.path.relpath(out, ROOT / "amiga"))
    text = text.replace("@OUT@", os.path.relpath(capture, ROOT / "amiga"))
    (out / "fixture.gdb").write_text(text)
    keys = f"fBUTTONS.V00:shot,d{args.fields}:shot"
    if args.scene == "intro":   # the title pointer at (318,159); my-20 is on Start New Game
        keys = (f"uBUTTONS.V00:esc*10,fTEMPGLOB.000:mx+0,d300:my-20,uCAMPAIGN.S00:lmb,"
                f"fMUSIC.A00:shot,d{args.fields}:shot")
    start = "uBUTTONS.V00:esc*10,fTEMPGLOB.000:mx+0,d300:my-20,uCAMPAIGN.S00:lmb,fMUSIC.A00:mx+0,"
    if args.scene == "titles":
        keys = start.replace("fMUSIC.A00:mx+0,", "fMUSIC.A00:shot,") + "fMUSIC.A00:shot"
    if args.scene == "starfield":   # --at (300) fields into the ORIGIN PRESENTS group: its frames
        keys = start + f"d{args.at}:shot,d{args.fields}:shot"
    if args.scene == "station":
        keys = start + f"uMUSIC.A00:enter,fSHIP.V08:mx+0,d50:shot,d{args.fields}:shot"
    if args.scene == "emperor":
        keys = start + f"uMUSIC.A00:enter,fSHIP.V08:mx+0,d100:enter,fPEOPLE.V13:mx+0,d50:shot,d{args.fields}:shot"
    with socket.socket() as s:      # its own gdb stub port: fixtures may run side by side
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, DEBUG_PORT=str(port), FSUAE_PORT_PINNED="1",
               FSUAE_RUN=os.path.relpath(run, ROOT / "amiga"), FSUAE_CLAIM_STRICT="1",
               AMIGA_CPU=args.cpu, AMIGA_SETUP=f"a1200-0{args.cpu[3:5]}", JOY0="none", JOY1="none",
               WC2_ELF=str(args.elf.resolve()), WC2_WORKBENCH="1", WC2_TOOLTYPES=f"KEYS={keys}",
               EXTRA_ARGS="--uae_mmu_model=0")
    for k in ("CPU", "FAST_KB", "FAST_MEMORY"):
        env.pop(k, None)
    with (out / "gdb.log").open("w") as log:
        # its own process group (tests/amiga_replay.py's): on a time limit or an error the
        # group goes, the emulator and gdb with it (a plain run's timeout killed only the
        # shell and left both running)
        proc = subprocess.Popen(["nice", "-n", "10", "bash", str(ROOT / "amiga/debug.sh"), "",
                                 str(out / "fixture.gdb"), str(args.exe.resolve())], env=env, stdout=log,
                                stderr=subprocess.STDOUT, cwd=ROOT / "amiga", start_new_session=True)
        try:
            r = subprocess.CompletedProcess(proc.args, proc.wait(timeout=args.timeout))
        except BaseException:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            raise
    lines = (out / "gdb.log").read_text().splitlines()
    shutil.rmtree(run, ignore_errors=True)
    if r.returncode or "WC2_PERF_OK" not in lines:
        print("\n".join(lines[-15:]))
        sys.exit(f"perf_menu: no window (exit {r.returncode}); see {out / 'gdb.log'}")
    mark = next(int(x.split()[2]) for x in lines if x.startswith("WINDOW_MARK "))
    if args.profile:
        rep = subprocess.run([sys.executable, str(ROOT / "tools/profile_report.py"), str(capture),
                              str(args.elf)], capture_output=True, text=True)
        (out / "profile.txt").write_text(rep.stdout + rep.stderr)
        if rep.returncode:
            print(rep.stderr[-2000:])
            sys.exit("profile_report failed (capture kept)")
        tree = subprocess.run([sys.executable, str(ROOT / "tools/profile_tree.py"), str(args.elf), str(capture),
                               "--json", str(out / "tree.json")], capture_output=True, text=True)
        (out / "tree.txt").write_text(tree.stdout + tree.stderr)
        if tree.returncode:
            sys.exit("profile_tree failed (capture kept)")
        if not args.keep_capture:
            capture.unlink()
        print(f"profile from field {mark}: {out / 'profile.txt'}, {out / 'tree.txt'}, {out / 'tree.json'}")
        return 0
    end = next(int(x.split()[2]) for x in lines if x.startswith("WINDOW_END "))
    fields = [int(x.split()[3]) for x in lines if x.startswith("FRAME ")]
    iv = [b - a for a, b in zip(fields, fields[1:])]
    if len(iv) < 2:
        sys.exit(f"perf_menu: {len(fields)} frames in the window; no rate")
    res = {"exe": str(args.exe), "cpu": args.cpu, "fs-uae": emulator, "fields": args.fields,
           "mark_field": mark, "end_field": end, "frames": len(fields), "frame_fields": fields,
           "intervals": iv, "median_ms": statistics.median(iv) * 20,
           "mean_ms": round(sum(iv) / len(iv) * 20, 1), "min_ms": min(iv) * 20, "max_ms": max(iv) * 20}
    if args.timeline:   # each frame's [rectangles, pixels]; files: [field, "open", name] and [field, "read", bytes] in order
        res["rects"] = [[int(x.split()[1]), int(x.split()[3])] for x in lines if x.startswith("RECTS ")]
        res["files"] = [[int(x.split()[2]), "open", x.split(None, 3)[3]] if x.startswith("OPEN ")
                        else [int(x.split()[2]), "read", int(x.split()[4])]
                        for x in lines if x.startswith(("OPEN field ", "READ field "))]
    if args.draws:      # [field, driver, x, y, image, index, dest, table, xmin, ymin, xmax, ymax]
        res["draws"] = []
        for x in lines:
            if x.startswith("DRAW field "):
                f = x.split()
                res["draws"].append([int(f[2]), f[3], int(f[5]), int(f[7]), f[9], int(f[11]), f[13], f[15],
                                     *map(int, f[17:21])])
    (out / "frames.json").write_text(json.dumps(res, indent=1) + "\n")
    print(f"menu: {len(fields)} frames in fields {mark}-{end}: interval median {res['median_ms']} ms, "
          f"mean {res['mean_ms']} ms, {res['min_ms']}-{res['max_ms']} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
