#!/usr/bin/env python3
"""The C library string natives (annotations/hle.csv services strchr, strcpy, strlen,
WC2.EXE+56EF0, +56F60, +56F90, src/runtime/compute_string.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry (PUSH BP)
to its row's stop: strchr's and strcpy's POPF (the continuation endpoint; no status
flag is live there, POPF loads them all) or strlen's RETF (every status flag compared);
and the native in the 68k harness under both EMS harness modes;
compute_oracle.compare over all RAM, every register, the code and VRAM write-address
sets. A declined case must leave every register, flag and byte untouched (d7 0) and
call no runtime.

Entries: the recorded ones (tools/native_entries.py strchr WC2.EXE+56ef0 1,20,100
--milestones m1b; strlen +56f90 and strcpy +56f60 with --milestones m2, where they first
run; missing ones fail), and
synthetic strings on the first of each: found, not found, the 0 searched, AH set in
the argument, empty and long strings, DI wrapping at 64 KiB, the string in the stack
words the pushes write, DF set at the entry; strcpy's copy over its own stack words
and its arguments, and its declines (the copy meeting its source either way, the
source in the stack words, a string past its segment's end, SP below 10); for all,
TF and a segment at D001h or above declined.

--sabotage: plants in the native's source, each caught.
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tools'))
import m68k_diff as D  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS, STATUS  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = ROOT / 'src/runtime/compute_string.s'
RUNS = ROOT / 'tmp/pc-runs'
# where each runs first: strchr from the intro's start (m1b), the others from the intro (m2)
MILESTONES = {s: tuple(os.environ.get('WC2_STRING_MILESTONES', m).split(','))
              for s, m in (('strchr', 'm1b'), ('strcpy', 'm2'), ('strlen', 'm2'))}
HITS = 3
# service: (the entry's module offset, the stop's offset from the entry, the stop's live status flags)
ROWS = {'strchr': (0x56EF0, 0x22, ()), 'strcpy': (0x56F60, 0x1C, ()), 'strlen': (0x56F90, 0x16, STATUS)}

PLANTS = (
    ('strchr match one byte off', '.found:\tmove.w\t#$7ffe,d0\n', '.found:\tmove.w\t#$7fff,d0\n'),
    ('strchr DI not left', '\taddi.w\t#$7fff,d0\t\t; DEC DI; MOV AX, DI\n\tmovea.w\td0,a5\n',
     '\taddi.w\t#$7fff,d0\t\t; DEC DI; MOV AX, DI\n'),
    ('strchr fast match one byte off', '\taddi.w\t#$7fff,d0\t\t; DEC DI', '\taddi.w\t#$7ffe,d0\t\t; DEC DI'),
    ('strchr fast DI past the 0 off', '\taddi.w\t#$8000,d7\n\tmovea.w\td7,a5\t\t\t; DI past the 0\n',
     '\taddi.w\t#$7fff,d7\n\tmovea.w\td7,a5\t\t\t; DI past the 0\n'),
    ('strchr the 0 searched not found', '\ttst.b\td0\n\tbeq.s\t.hit\t\t\t; the 0 searched\n', '\n'),
    ('strchr past the segment end', '\tmove.w\td6,d7\n\tnot.w\td7', '\tmoveq\t#-1,d7'),
    ('strlen past the segment end', '\tmove.w\td1,d6\n\tmove.w\td1,d7\n\tnot.w\td7', '\tmove.w\td1,d6\n\tmoveq\t#-1,d7'),
    ('strlen fast length off', '\taddi.w\t#$8000,d0\t\t; DI past the 0\n', '\taddi.w\t#$7fff,d0\t\t; DI past the 0\n'),
    ('strcpy past the segment end', '\tmove.w\td1,d7\n\tnot.w\td7\t\t\t; the bytes to the segment\'s end, less one\n.len:',
     '\tmoveq\t#-1,d7\n.len:'),
    ('strcpy one byte more', '\tsubq.l\t#1,d6\t\t\t; n - 1, at most FFFFh\n', '\n'),
    ('strchr DF kept', '.done:\tmove.l\t(sp)+,d1\n\tclr.b\tG_DF(a6)\t\t; CLD\n', '.done:\tmove.l\t(sp)+,d1\n'),
    ('PUSHF word without IF', '.5:\ttst.b\tG_IF(a6)\n', '.5:\ttst.b\tG_TF(a6)\n'),
    ('PUSHF word without PF', '\tmove.b\t0(a0,d6.w),d7\t\t; PF and bit 1\n', '\tmoveq\t#2,d7\n'),
    ('PUSHF word CCR index off', '\tadd.w\td6,d6\n\tlea\tstr_ccr(pc),a0\n', '\tlea\tstr_ccr(pc),a0\n'),
    ('strlen CF lost', '\tsub.w\td1,d0\t\t\t; SUB DI, CX\n\tmove.w\tccr,G_FL(a6)\n',
     '\tsub.w\td1,d0\t\t\t; SUB DI, CX\n\tclr.w\tG_FL(a6)\n'),
    ('strlen DF kept', '\tclr.b\tG_DF(a6)\t\t; CLD\n\tmove.w\td4,d7\n\tsubq.w\t#4,d7\n\tmove.w\t-1(a2,d7.w),d1',
     '\tmove.w\td4,d7\n\tsubq.w\t#4,d7\n\tmove.w\t-1(a2,d7.w),d1'),
    ('strcpy no source check', '\tmove.l\td6,d7\n\tbsr\tstr_meet\n\tbcs\t.no\n', '\tmove.l\td6,d7\n'),
    ('strcpy no stack check', '\tmoveq\t#10,d7\n\tbsr\tstr_meet\t\t; src\n\tbcs\t.no\n', '\n'),
    ('strcpy arguments read after the copy', '\tmove.w\tC_ARGS+6(sp),d0\t\t; AX = BX = src\'s offset\n',
     '\tmove.w\td4,d7\n\tsubq.w\t#4,d7\n\tmove.w\t-1(a2,d7.w),d0\n'),
    ('strcpy SI not advanced', '\tmovea.w\td6,a4\n', '\tmovea.w\td0,a4\n'),
    ('no TF decline', 'rt_hle_strlen:\n\ttst.b\tG_TF(a6)\n\tbne\tstr_decline\n', 'rt_hle_strlen:\n'),
    ('no EMS segment decline', '\tsubq.w\t#8,d7\n\tmove.w\t-1(a2,d7.w),d6\t\t; [bp+0Ah]: s\'s segment\n\tcmp.w\t#$d001,d6\n',
     '\tsubq.w\t#8,d7\n\tmove.w\t-1(a2,d7.w),d6\t\t; [bp+0Ah]: s\'s segment\n\tcmp.w\t#$ffff,d6\n'),
)


def native_binary(work: Path, text: str, service: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', '\tmoveq\t#0,d6', f'\tjsr\trt_hle_{service}', '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / f'{service}.bin')


def native(binary: bytes, ram, regs: dict, mode: str, seed: int):
    m = D.M68k(ram, D.STUB_AT)
    try:
        m.load(binary)
        O.watch_native(m)
        harness = O.EMSHarness(m, mode, O.entry_live(regs, True))
        flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
        got, fl, fx, mem, outs, writes, info = m.run(
            D.CODE, (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), random.Random(seed), irq=False)
        harness.fold()
        word = fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS)
        return got, word, writes, m.gread(0, D.X.RAM), info
    finally:
        D.U.uc.uc_close(m.e.h)


def case(binary, service, ram, regs, handled, label, code, seed=7) -> int:
    _, stop_off, live = ROWS[service]
    stop = (regs['cs'], (regs['ip'] + stop_off) & 0xffff)
    expected = O.run(ram, regs, stop, limit=2_000_000) if handled else None
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info = native(binary, ram, regs, mode, seed)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info['stop'], info['err'])
        assert info['a7'] == D.STACK - 0x100, (label, mode, 'native stack')
        d7 = info['d7.l']
        if not handled:
            assert d7 == 0, (label, mode, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, 'registers changed')
            entry = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry, (label, 'flags changed')
            assert after == bytes(ram), (label, mode, 'memory changed')
            assert not info['ems'] and not info['vram'], (label, mode, 'runtime called')
            count += 1
            continue
        assert d7 == 1, (label, mode, 'not handled', d7)
        got.update(cs=stop[0], ip=stop[1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after, marks=O.marked(info['vram']))
        errors = O.compare(expected, actual, live, code)
        if 'RAM' in errors:
            k = next(i for i, (a, b) in enumerate(zip(expected['ram'], after)) if a != b)
            errors.append(f'first RAM difference at {k:05x}: {expected["ram"][k]:02x} / {after[k]:02x}')
        if any(e.startswith('register') for e in errors):
            errors.append({r: (hex(v), hex(got.get(r, -1))) for r, v in expected['registers'].items()
                           if got.get(r) != v})
        assert not errors, (label, mode, errors)
        assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                   for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}, \
            (label, mode, 'segment bases')
        assert not info['ems'] and not info['vram'], (label, mode, 'runtime called')
        count += 1
    return count


def put(ram, a, v):
    ram[a] = v & 0xff
    ram[a + 1] = v >> 8 & 0xff


class Synthetic:
    """Strings on a recorded entry: its stack, segments and code kept."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs

    def build(self, args, strings=(), *, regs=None, tf=False, df=False):
        """args: the words at SS:SP+4 on; strings: (linear, bytes)."""
        ram = bytearray(self.ram)
        r = dict(self.regs)
        r.update(regs or {})
        for k, v in enumerate(args):
            put(ram, r['ss'] * 16 + ((r['sp'] + 4 + 2 * k) & 0xffff), v)
        for lin, data in strings:
            ram[lin:lin + len(data)] = data
        r['flags'] = r['flags'] & ~0x500 | (0x100 if tf else 0) | (0x400 if df else 0)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def text(n, seed, avoid=0):
    rnd = random.Random(seed)
    return bytes(rnd.choice([b for b in range(1, 256) if b != avoid]) for _ in range(n))


def synthetic_cases(service, b: Synthetic):
    """(label, ram, regs, handled)."""
    out = []
    L = lambda label, handled, *a, **k: out.append((label, *b.build(*a, **k), handled))
    seg, ss, sp = 0x5000, b.regs['ss'], b.regs['sp']
    lin = lambda s, o: s * 16 + o
    below = (sp - 6) & 0xffff               # the stack words the pushes write
    if service == 'strchr':
        s = text(40, 1, avoid=0x41)
        L('found', True, [0x41, 0x100, seg], [(lin(seg, 0x100), s[:17] + b'A' + s[18:] + b'\0')])
        L('not found', True, [0x41, 0x100, seg], [(lin(seg, 0x100), s + b'\0')])
        L('the 0 searched', True, [0, 0x100, seg], [(lin(seg, 0x100), s + b'\0')])
        L('AH set', True, [0x7741, 0x100, seg], [(lin(seg, 0x100), s[:3] + b'A\0')])
        L('first byte', True, [0x41, 0x100, seg], [(lin(seg, 0x100), b'A\0')])
        L('empty', True, [0x41, 0x100, seg], [(lin(seg, 0x100), b'\0')])
        L('long', True, [0x41, 0x10, seg], [(lin(seg, 0x10), text(5000, 2, avoid=0x41) + b'A\0')])
        L('DI wrapping', True, [0x41, 0xFFF0, seg], [(lin(seg, 0xFFF0), s[:16]), (lin(seg, 0), s[:5] + b'A\0')])
        L('not found, wrapping', True, [0x41, 0xFFFC, seg], [(lin(seg, 0xFFFC), s[:4]), (lin(seg, 0), b'xy\0')])
        L('in the stack words', True, [0x00, below, ss])
        L('DF set', True, [0x41, 0x100, seg], [(lin(seg, 0x100), b'xA\0')], df=True)
        L('segment D000h', True, [0x41, 0x100, 0xD000], [(lin(0xD000, 0x100), b'xyA\0')])
        L('TF', False, [0x41, 0x100, seg], [(lin(seg, 0x100), b'A\0')], tf=True)
        L('segment D001h', False, [0x41, 0x100, 0xD001])
    elif service == 'strlen':
        L('short', True, [0x100, seg], [(lin(seg, 0x100), text(11, 3) + b'\0')])
        L('empty', True, [0x100, seg], [(lin(seg, 0x100), b'\0')])
        L('long', True, [0x20, seg], [(lin(seg, 0x20), text(7000, 4) + b'\0')])
        L('length 7FFFh', True, [0x0, seg], [(lin(seg, 0), text(0x7FFF, 5) + b'\0')])
        L('length 8000h', True, [0x0, seg], [(lin(seg, 0), text(0x8000, 6) + b'\0')])
        L('DI wrapping', True, [0xFFF8, seg], [(lin(seg, 0xFFF8), text(8, 7)), (lin(seg, 0), b'ab\0')])
        L('in the stack words', True, [(sp - 4) & 0xffff, ss])
        L('DF set', True, [0x100, seg], [(lin(seg, 0x100), b'abc\0')], df=True)
        L('TF', False, [0x100, seg], [(lin(seg, 0x100), b'abc\0')], tf=True)
        L('segment E000h', False, [0x100, 0xE000])
    else:
        src, dst = 0x5000, 0x6000
        s = text(30, 8)
        L('copy', True, [0x100, src, 0x200, dst], [(lin(src, 0x100), s + b'\0')])
        L('empty', True, [0x100, src, 0x200, dst], [(lin(src, 0x100), b'\0')])
        L('long', True, [0x10, src, 0x20, dst], [(lin(src, 0x10), text(9000, 9) + b'\0')])
        L('to the segment end', True, [0x100, src, 0xFFFC, dst], [(lin(src, 0x100), b'abc\0')])
        L('same segment, apart', True, [0x100, src, 0x400, src], [(lin(src, 0x100), s + b'\0')])
        L('DF set', True, [0x100, src, 0x200, dst], [(lin(src, 0x100), b'abc\0')], df=True)
        L('over its stack words', True, [0x100, src, (sp - 12) & 0xffff, ss], [(lin(src, 0x100), s[:9] + b'\0')])
        L('over its arguments', True, [0x100, src, (sp + 2) & 0xffff, ss], [(lin(src, 0x100), s[:20] + b'\0')])
        L('segments D000h', True, [0x100, 0xD000, 0x200, 0xD000], [(lin(0xD000, 0x100), b'abc\0')])
        L('overlap forward', False, [0x100, src, 0x104, src], [(lin(src, 0x100), s + b'\0')])
        L('overlap backward', False, [0x104, src, 0x100, src], [(lin(src, 0x104), s + b'\0')])
        L('source wrapping', False, [0xFFFE, src, 0x200, dst], [(lin(src, 0xFFFE), b'ab'), (lin(src, 0), b'c\0')])
        L('copy past the segment end', False, [0x100, src, 0xFFFD, dst], [(lin(src, 0x100), b'abc\0')])
        L('source in the stack words', False, [(sp - 10) & 0xffff, ss, 0x200, dst])
        L('SP below 10', False, [0x100, src, 0x200, dst], [(lin(src, 0x100), b'abc\0')], regs=dict(sp=8))
        L('TF', False, [0x100, src, 0x200, dst], [(lin(src, 0x100), b'abc\0')], tf=True)
        L('source D001h', False, [0x100, 0xD001, 0x200, dst])
        L('destination D001h', False, [0x100, src, 0x200, 0xD001], [(lin(src, 0x100), b'abc\0')])
    return out


def recorded(service):
    out = []
    first = ROWS[service][0]
    for m in MILESTONES[service]:
        trace = RUNS / f'native-{service}-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py {service} WC2.EXE+{first:x} 1,20,100 '
                                 f'--milestones {",".join(MILESTONES[service])})')
            ram, regs = O.load_entry(s)
            out.append((f'{service} {m} entry{k}', ram, regs))
    return out


def code_set():
    from translator import emit
    import m68k_blocks as B
    return O.code_addresses(emit.Program(), B.SEG0)


def check(text_: str, entries, code) -> int:
    n = 0
    with tempfile.TemporaryDirectory() as t:
        for service in ROWS:
            binary = native_binary(Path(t), text_, service)
            for label, ram, regs in entries[service]:
                n += case(binary, service, ram, regs, True, label, code)
            base = Synthetic(*entries[service][0][1:])
            for label, ram, regs, handled in synthetic_cases(service, base):
                n += case(binary, service, ram, regs, handled, f'{service} {label}', code)
    return n


def main() -> int:
    entries = {s: recorded(s) for s in ROWS}
    code = code_set()
    src = SOURCE.read_text()
    n = check(src, entries, code)       # the clean native first: a plant counts only after it
    print(f'string: {n} runs ({sum(map(len, entries.values()))} recorded entries, both EMS modes) ok', flush=True)
    if '--sabotage' not in sys.argv:
        return 0
    missed = []
    for name, old, new in PLANTS:
        assert src.count(old) == 1, (name, src.count(old))
        try:
            check(src.replace(old, new), entries, code)
        except AssertionError as e:
            print(f'plant {name}: caught ({str(e)[:120]})', flush=True)
            continue
        missed.append(name)
        print(f'plant {name}: MISSED')
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
