#!/usr/bin/env python3
"""The FM note timing on Paula (make test-amiga-onsets): the production image on
the 68030 model, started from the Shell, runs the opening's music for FIELDS field
tasks (Audio::service), then reports the OPL key-on edges (rt_opl_keyon), the Paula
restarts and the shared backend's counts (src/audio/paula_out.c po_stats): key-on
restarts started at their time (their IRQ0 tick, rt_opl_keyon_at, plus the delay),
those whose time had passed when the field task met them (late), those with no tick
kept (untimed), and the latest a timed start came after its time.

Pass: key-on edges and restarts above 0, at least MIN_ON at their time, at most 1
late for 4 at it (the late ones: the field task, which runs at a poll point, met the
key-on past its time), none untimed, and no timed start more than half a tick
(LINES_MAX) after its time: a start comes at the first interrupt at or after its
time, the tick's own when that runs on time (MEASURED on the opening's music: 45
timed, 0 late, at most 103 lines after their time; INFERRED: a tick entered late,
held by a masked section). The plant (--plant, make t-sab-amiga-onsets) runs an
image built with WC2_PLANT_FIELD_ONSETS, no key-on's tick known, and must fail.

Exit 0 on PASS (or, with --plant, on the plant caught).
Usage: tests/amiga_onsets.py [--plant DIR] [--fields N] [--keep]
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 900               # wall seconds; a timeout fails
MIN_ON = 20
LINES_MAX = 130             # half a 60 Hz tick: a start that slips to the next tick is 260

FIXTURE = r'''set pagination off
set confirm off
break plat_exit
commands
  silent
  printf "WC2_ONSETS_EXIT\n"
  quit 1
end
break *rt_stop
commands
  silent
  x/s *(char **)($sp+4)
  printf "WC2_ONSETS_STOP a=%x b=%x\n", *(unsigned *)($sp+8), *(unsigned *)($sp+12)
  quit 1
end
break amiga_start_return
commands
  silent
  printf "WC2_PROGRAM_RETURNED %d\n", *(int *)($sp+4)
  quit 1
end
break amiga_audio_service
ignore $bpnum @FIELDS@
continue
set $keyons = 0
set $k = 0
while $k < 9
  set $keyons = $keyons + rt_opl_keyon[$k]
  set $k = $k + 1
end
printf "WC2_AUDIO ticks=%u irq0=%u keyons=%u restarts=%u\n", amiga_ticks, rt_irq0_runs, $keyons, po_stats.restarts
printf "WC2_ONSETS timed=%u late=%u untimed=%u lines_max=%u stale=%u\n", po_stats.timed, po_stats.late, po_stats.untimed, po_stats.lines_max, po_stats.stale
quit 0
'''


def verdict(log: str) -> tuple[list[str], int]:
    """The problems and the count on their tick (-1: no report)."""
    a = re.search(r'^WC2_AUDIO ticks=(\d+) irq0=(\d+) keyons=(\d+) restarts=(\d+)$', log, re.M)
    o = re.search(r'^WC2_ONSETS timed=(\d+) late=(\d+) untimed=(\d+) lines_max=(\d+) stale=(\d+)$', log, re.M)
    if not a or not o:
        return ['no report: ' + ' | '.join(log.splitlines()[-12:])], -1
    print(a.group(0))
    print(o.group(0))
    keyons, restarts = int(a.group(3)), int(a.group(4))
    on, late, untimed, lines = int(o.group(1)), int(o.group(2)), int(o.group(3)), int(o.group(4))
    out = []
    if not keyons or not restarts:
        out.append(f'no music: {keyons} key-on edges (wrapping per channel), {restarts} restarts')
    if on < MIN_ON:
        out.append(f'{on} key-on restarts at their time (at least {MIN_ON})')
    if late * 4 > on:
        out.append(f'{late} late for {on} at their time (at most 1 for 4)')
    if untimed:
        out.append(f'{untimed} key-on restarts with no tick kept')
    if lines > LINES_MAX:
        out.append(f'a timed start {lines} lines after its time (at most {LINES_MAX})')
    return out, on


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--plant', type=Path, help='the plant image\'s build directory (out/Wc2.elf, out/Wc2.exe)')
    ap.add_argument('--fields', type=int, default=int(os.environ.get('ONSET_FIELDS', '1500')))
    ap.add_argument('--keep', action='store_true')
    args = ap.parse_args()
    tmp = ROOT / 'tmp'
    tmp.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix='onsets-', dir=tmp))
    fixture = run / 'onsets.gdb'
    fixture.write_text(FIXTURE.replace('@FIELDS@', str(args.fields)))
    fast = ('--uae_cpu_speed=max --uae_cpu_cycle_exact=false --uae_cpu_memory_cycle_exact=false '
            '--uae_blitter_cycle_exact=false')
    env = dict(os.environ, FSUAE_RUN=os.path.relpath(run, ROOT / 'amiga'), FSUAE_CLAIM_STRICT='1',
               AMIGA_CPU=os.environ.get('AMIGA_CPU', '68030'), AMIGA_SETUP='a1200-030',
               JOY0='none', JOY1='none', EXTRA_ARGS=os.environ.get('EXTRA_ARGS', fast))
    cmd = ['bash', str(ROOT / 'amiga/debug.sh'), '', str(fixture)]
    if args.plant:
        build = args.plant.resolve()
        env['WC2_ELF'] = str(build / 'out/Wc2.elf')
        cmd.append(str(build / 'out/Wc2.exe'))
    print(f'Diagnostic logs: {run}', flush=True)
    with (run / 'gdb.log').open('w') as log:
        process = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            process.wait(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, 15)
            process.wait()
            print(f'FAIL: no report within {TIMEOUT} s')
            return 1
    found, on = verdict((run / 'gdb.log').read_text(errors='replace'))
    if args.plant:
        if on < 0:
            print('FAIL: plant run gave no report:', found[0])
            return 1
        if not found:
            print('FAIL: plant onsets not caught')
            return 1
        print(f'ok  plant onsets caught ({found[0]})')
        if not args.keep:
            shutil.rmtree(run)
        return 0
    for p in found:
        print('FAIL:', p)
    if found:
        return 1
    print('PASS: key-on restarts start at their tick plus the delay')
    if not args.keep:
        shutil.rmtree(run)
    return 0


if __name__ == '__main__':
    sys.exit(main())
