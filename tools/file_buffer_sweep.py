#!/usr/bin/env python3
"""The read-ahead's size (src/platform/amiga/port_config.h FILE_BUFFER_BYTES) swept
over a reference run's own file calls (docs/perf-method.md, "File read-ahead").

  python3 tools/file_buffer_sweep.py EVENTS.csv GAME_DIR [--sizes 1,2,4,8,16,32]

EVENTS is a DOS reference's trace/events.csv (tools/reference.py; .gz read too), GAME_DIR the
installed tree it ran (file sizes only; no contents are read). Each size builds
file_buffer.c with that FILE_BUFFER_BYTES on the host and replays the run's opens,
creations, reads, seeks, writes and closes in order through it, as
amiga_platform.c makes them: plat_read and plat_seek open an I/O window only when
the buffer cannot serve the call, a read at the end it found included; a creation or a write first drops every
handle's buffer. Every read must return the reference's count and every seek its
position, or the sweep stops (positive signal). Per size: the I/O windows of reads
(those of reads at the end, which return 0 bytes, also on their own) and seeks, the raw reads and seeks, the bytes read against the bytes the game
used, and the most buffer memory held at once. Opens, closes, creations and
writes are a window each at every size (counted once).
"""
import argparse
import ctypes as C
import gzip
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src/audio'                # the shared read-ahead (AmigaXDev's)
PLAT = ROOT / 'src/platform/amiga'       # port_config.h
MAX_FILES = 32

HOOKS = r'''
#include <stdlib.h>
#include "file_buffer.h"
#define MAXF %d
static uint8_t scratch[1 << 20];
uint32_t size[MAXF];
int32_t at[MAXF];
int64_t raw_reads, raw_seeks, raw_bytes, live, peak;
int32_t file_buffer_raw_read(int32_t f, void *dst, uint32_t n)
{
    uint32_t left = size[f] - (uint32_t)at[f];
    (void)dst;
    ++raw_reads;
    if (n > left) n = left;
    at[f] += (int32_t)n;
    raw_bytes += n;
    return (int32_t)n;
}
int32_t file_buffer_raw_seek(int32_t f, int32_t offset, int32_t whence)
{
    int64_t to = whence == 0 ? offset : whence == 1 ? (int64_t)at[f] + offset : (int64_t)size[f] + offset;
    ++raw_seeks;
    if (to < 0 || to > size[f]) return -1;
    at[f] = (int32_t)to;
    return at[f];
}
uint8_t *file_buffer_raw_alloc(void)
{
    if (++live > peak) peak = live;
    return malloc(FILE_BUFFER_BYTES);
}
void file_buffer_raw_free(uint8_t *p) { --live; free(p); }
uint8_t *sweep_scratch(void) { return scratch; }
''' % MAX_FILES


class FB(C.Structure):
    _fields_ = [('data', C.c_void_p), ('start', C.c_uint32), ('fill', C.c_uint32), ('pos', C.c_uint32),
                ('ended', C.c_uint32)]


def calls(events, game):
    """The run's file calls in order: (kind, handle, values), sizes from GAME_DIR."""
    sizes = {}
    for d, _, names in os.walk(game):
        for n in names:
            sizes.setdefault(n.upper(), os.path.getsize(os.path.join(d, n)))
    out, pending, direct, svc_n = [], {}, [], 0
    kv = re.compile(r'(\w+)=(\S+)')
    with (gzip.open(events, 'rt') if str(events).endswith('.gz') else open(events)) as f:
        next(f)
        for line in f:
            _, kind, _, _, detail = line.rstrip('\n').split(',', 4)
            if kind in ('svc', 'svc_ret'):
                if not detail.startswith('21 '):
                    continue
                r = dict(kv.findall(detail))
                ah = int(r['ax'], 16) >> 8
                if kind == 'svc' and ah in (0x3c, 0x40):
                    pending[ah] = r
                elif kind == 'svc_ret' and pending:
                    call = pending.pop(0x3c, None)
                    if call is not None and not int(r['flags'], 16) & 1:
                        out.append(('create', int(r['ax'], 16), {}))
                        svc_n += 1
                    call = pending.pop(0x40, None)
                    if call is not None:
                        out.append(('write', int(call['bx'], 16), {'n': int(r['ax'], 16)}))
                        svc_n += 1
                continue
            if kind in ('create', 'write'):
                # a tracer with its own creation and write records (WC2's): those, not
                # the services'
                r = dict(kv.findall(detail))
                if kind == 'create' and r.get('ok') == '1':
                    direct.append((len(out) - svc_n, ('create', int(r['handle']),
                                                      {'name': detail.split(' ', 1)[0]})))
                elif kind == 'write':
                    direct.append((len(out) - svc_n, ('write', int(r['handle']), {'n': int(r['actual'])})))
                continue
            if kind not in ('open', 'close', 'read', 'seek'):
                continue
            name = detail.split(' ', 1)[0]
            r = dict(kv.findall(detail))
            h = int(r['handle'])
            if kind == 'open':
                if r['ok'] != '1':
                    continue
                # a file the run created has no installed size: what its reads show
                out.append(('open', h, {'size': sizes.get(name.upper()), 'name': name}))
            elif kind == 'close':
                if h < MAX_FILES:       # WC2 closes handle FFFFh, which DOS refuses
                    out.append(('close', h, {}))
            elif kind == 'read':
                out.append(('read', h, {'pos': int(r['pos'], 16), 'req': int(r['req']), 'got': int(r['got'])}))
            else:
                out.append(('seek', h, {'mode': int(r['mode']), 'pos': int(r['pos'], 16)}))
    if direct:
        # the tracer's own records replace the services' (which would count twice)
        out = [c for c in out if c[0] not in ('create', 'write')]
        for at, c in reversed(direct):
            out.insert(at, c)
    # a file the run made: its size from the run's own writes (by name, across
    # reopenings), its reads and its seeks to the end
    opened, names, pos, made = {}, {}, {}, {}
    for kind, h, v in out:
        if kind in ('open', 'create', 'close'):
            opened.pop(h, None)
            names.pop(h, None)
            pos[h] = 0
            if kind == 'create' and 'name' in v:
                names[h] = v['name'].upper()
                made[names[h]] = 0
            if kind == 'open':
                names[h] = v['name'].upper()
                if v['size'] is None:
                    opened[h] = v
                    v['size'] = made.get(names[h], 0)
        elif kind == 'write' and h in names:
            pos[h] += v['n']
            if names[h] in made:
                made[names[h]] = max(made[names[h]], pos[h])
            if h in opened:
                opened[h]['size'] = max(opened[h]['size'], pos[h])
        elif kind == 'read' and h in names:
            pos[h] = v['pos'] + v['got']
            if h in opened:
                opened[h]['size'] = max(opened[h]['size'], pos[h])
        elif kind == 'seek' and h in names:
            pos[h] = v['pos']
            if h in opened and v['mode'] == 2:
                # an earlier run's file (WC2's LOGFILE.TXT): its end as the seek to it
                # found it (an offset 0 from the end)
                opened[h]['size'] = max(opened[h]['size'], v['pos'])
    return out


def replay(lib, run):
    size = (C.c_uint32 * MAX_FILES).in_dll(lib, 'size')
    at = (C.c_int32 * MAX_FILES).in_dll(lib, 'at')
    lib.file_buffer_take.restype = C.c_uint32
    lib.file_buffer_take.argtypes = [C.c_void_p, C.c_void_p, C.c_uint32]
    lib.file_buffer_ended.argtypes = [C.c_void_p]
    lib.file_buffer_fill.argtypes = [C.c_void_p, C.c_int32, C.c_void_p, C.c_uint32, C.c_uint32]
    lib.file_buffer_seek_held.argtypes = [C.c_void_p, C.c_int32, C.c_int32]
    lib.file_buffer_seek.argtypes = [C.c_void_p, C.c_int32, C.c_int32, C.c_int32]
    lib.file_buffer_sync.argtypes = [C.c_void_p, C.c_int32]
    lib.file_buffer_moved.argtypes = [C.c_void_p, C.c_int32]
    lib.sweep_scratch.restype = C.c_void_p
    scratch = lib.sweep_scratch()
    bufs = [FB() for _ in range(MAX_FILES)]
    live = [False] * MAX_FILES
    windows = {'read': 0, 'seek': 0, 'end': 0}
    used = 0
    for n, (kind, h, v) in enumerate(run):
        b = C.byref(bufs[h])
        if kind in ('open', 'create'):
            size[h] = v.get('size', 0)
            at[h] = 0
            lib.file_buffer_open(b)
            live[h] = True
        elif kind == 'close':
            lib.file_buffer_close(b)
            live[h] = False
        elif kind == 'write':
            for k in range(MAX_FILES):
                if live[k] and lib.file_buffer_sync(C.byref(bufs[k]), k) < 0:
                    sys.exit(f'call {n}: drop failed on handle {k}')
            if not live[h]:
                continue            # a device (stdout, stderr)
            at[h] += v['n']
            size[h] = max(size[h], at[h])
            lib.file_buffer_moved(b, h)
        elif kind == 'read':
            if bufs[h].pos != v['pos']:
                sys.exit(f'call {n}: read at {bufs[h].pos}, the reference at {v["pos"]}')
            if v['req'] > 1 << 20:
                sys.exit(f'call {n}: a read of {v["req"]} bytes')
            dst = scratch
            got = lib.file_buffer_take(b, dst, v['req'])
            r = got
            if got != v['req'] and not lib.file_buffer_ended(b):
                windows['read'] += 1
                windows['end'] += v['got'] == 0
                r = lib.file_buffer_fill(b, h, dst, got, v['req'])
            if r != v['got']:
                sys.exit(f'call {n}: read {r}, the reference {v["got"]}')
            used += r
        else:
            mode, to = v['mode'], v['pos']
            offset = to if mode == 0 else to - bufs[h].pos if mode == 1 else to - size[h]
            r = lib.file_buffer_seek_held(b, offset, mode)
            if r < 0:
                windows['seek'] += 1
                r = lib.file_buffer_seek(b, h, offset, mode)
            if r != to:
                sys.exit(f'call {n}: seek to {r}, the reference {to}')
    get = lambda name: C.c_int64.in_dll(lib, name).value
    return {'read_windows': windows['read'], 'seek_windows': windows['seek'], 'end_windows': windows['end'],
            'raw_reads': get('raw_reads'), 'raw_seeks': get('raw_seeks'),
            'raw_bytes': get('raw_bytes'), 'used': used, 'peak_buffers': get('peak')}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('events')
    ap.add_argument('game')
    ap.add_argument('--sizes', default='1,2,4,8,16,32', help='KiB')
    a = ap.parse_args()
    run = calls(a.events, a.game)
    fixed = sum(1 for k, _, _ in run if k in ('open', 'close', 'create', 'write'))
    reads = sum(1 for k, _, _ in run if k == 'read')
    seeks = sum(1 for k, _, _ in run if k == 'seek')
    print(f'{reads} reads, {seeks} seeks; {fixed} opens, closes, creations and writes '
          '(a window each at every size)')
    print(f'{"KiB":>4} {"windows":>8} {"reads":>6} {"at end":>6} {"seeks":>6} {"raw rd":>7} {"raw sk":>7} '
          f'{"MiB read":>9} {"over":>7} {"peak":>9}')
    with tempfile.TemporaryDirectory() as tmp:
        for kib in (int(s) for s in a.sizes.split(',')):
            hooks = Path(tmp) / 'hooks.c'
            hooks.write_text(HOOKS)
            dll = Path(tmp) / f'sweep{kib}.so'
            subprocess.run(['cc', '-shared', '-fPIC', '-O2', '-std=c99', '-Wall', '-Wextra', '-Werror',
                            f'-DFILE_BUFFER_BYTES={kib * 1024}u', '-I', str(SRC), '-I', str(PLAT),
                            str(SRC / 'file_buffer.c'), str(hooks), '-o', str(dll)], check=True)
            r = replay(C.CDLL(str(dll)), run)
            w = r['read_windows'] + r['seek_windows']
            print(f'{kib:>4} {w:>8} {r["read_windows"]:>6} {r["end_windows"]:>6} {r["seek_windows"]:>6} {r["raw_reads"]:>7} '
                  f'{r["raw_seeks"]:>7} {r["raw_bytes"] / 2**20:>9.2f} '
                  f'{100 * (r["raw_bytes"] - r["used"]) / r["used"]:>6.1f}% '
                  f'{r["peak_buffers"]:>3} x {kib:>2}K')
    print(f'unbuffered: {reads + seeks} windows, {reads} raw reads, {seeks} raw seeks')


if __name__ == '__main__':
    main()
