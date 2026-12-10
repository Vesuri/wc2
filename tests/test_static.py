#!/usr/bin/env python3
"""SUPERTM.DRV's static native (annotations/hle.csv service static, SUPERTM.DRV+074D2 to the
POP BP before its RETF +07570, src/runtime/compute_static.s, design.md D28) against the
original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry to its
RETF, every status flag compared; the native in the 68k harness under both EMS harness
modes; compute_oracle.compare over all RAM, every register, the code and VRAM
write-address sets and the frame's marks (D9). A declined case must leave every
register, flag and byte untouched (d7 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py static SUPERTM.DRV+74D2 1,20
--milestones m5f: the cockpit displays' noise; missing ones fail), and synthetic
rectangles on them: sizes 1x1 to 320x200, 0 to 3 passes, seeds 0, FFFFFFFFh and others,
the frame, memory, across A0000h, x0 and y0, the last row's ADD DX, 2 carrying; declined:
the row words wrapping at 64 KiB (their range then takes in the stack words), TF, DF, the segment, DS or SS at D001h or above,
SP below 24 or above FFF6h, SS meeting SUPERTM.DRV, the descriptor past 64 KiB or in
the stack words, with passes a width or a height of 0, a row word at FFFFh, in the
stack words or on the arguments, a row past DI's 64 KiB, the targets in the stack
words, over the row words or in SUPERTM.DRV.

--sabotage: plants in the native's source, each caught. The height-0 decline has none: its
65,536 rows' words always take in the stack words, which declines it too.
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

SOURCE = ROOT / 'src/runtime/compute_static.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_STATIC_MILESTONES', 'm5f').split(','))
HITS = 2                               # the 100th call comes after m5f's time limit
FIRST, STOP = 0x074D2, 0x07570         # module offsets: the entry, the RETF
SEED = 0x74C2                          # CS:[74C2h], [74C4h]
STUBS = dict(D.STUB_AT, rt_vram_mark=D.STUB + 4 * len(D.STUB_AT))

PLANTS = (
    ('no TF decline', 'rt_hle_static:\n\ttst.b\tG_TF(a6)\n\tbne\tst_no\n', 'rt_hle_static:\n'),
    ('no DF decline', '\ttst.b\tG_DF(a6)\n\tbne\tst_no\n', ''),
    ('no SS decline', '\tmove.w\tG_SS(a6),d7\n\tcmp.w\t#$d001,d7\n\tbcc\tst_decline\n', '\tmove.w\tG_SS(a6),d7\n'),
    ('no DS decline', '\tmove.w\tG_DS(a6),d7\n\tcmp.w\t#$d001,d7\n\tbcc\tst_decline\n', '\tmove.w\tG_DS(a6),d7\n'),
    ('no segment decline', '\tmove.w\t-1(a3,d6.w),d0\t\t; the segment\n\tcmp.w\t#$d001,d0\n\tbcc\tst_decline\n',
     '\tmove.w\t-1(a3,d6.w),d0\t\t; the segment\n'),
    ('no low SP decline', '\tbcs\tst_decline\t\t; SP below 24\n', ''),
    ('no high SP decline', '\tbhi\tst_decline\t\t; SP above FFF6h\n', ''),
    ('no SS and CS check', '\tbsr\tmeets\t\t\t; SS\'s 64 KiB apart from CS:0000 to the RETF\n\tbcs\tst_decline\n', ''),
    ('no descriptor wrap decline', '\tbhi\tst_decline\t\t; the descriptor past DS\'s 64 KiB\n', ''),
    ('no descriptor stack check', '\tbsr\tmeets\t\t\t; the descriptor apart from SS:SP-16 to SP\n\tbcs\tst_decline\n', ''),
    ('no width 0 decline', '\tbeq\tst_decline\t\t; 65536 pixels a row\n', ''),
    ('no row word FFFFh decline', '\tbeq\tst_decline\t\t; the row word at SS:FFFFh\n', ''),
    ('no DI decline', '\tbhi\tst_decline\t\t; the row past DI\'s 64 KiB\n', ''),
    ('no row word stack check', '\tbsr\tmeets\t\t\t; the row words apart from SS:SP-24 to SP+10\n\tbcs\tst_decline\n', ''),
    ('no target stack check', '\tbsr\tmeets\t\t\t; the targets apart from SS:SP-24 to SP+10\n\tbcs\tst_decline\n', ''),
    ('no target row word check', '\tbsr\tmeets\t\t\t; ... from the row words\n\tbcs\tst_decline\n', ''),
    ('no target CS check', '\tbsr\tmeets\t\t\t; ... from CS:0000 to the RETF\n\tbcs\tst_decline\n', ''),
    ('stack area short', '\tsub.l\t#24,d2\n', '\tsub.l\t#16,d2\n'),
    ('BP not pushed', '\tmove.w\td6,1(a2,d7.w)\t\t; SS:SP-2\n', ''),
    ('width not stored', '\tmove.w\tL_W(sp),3(a2,d7.w)\t; [bp-2]\n', ''),
    ('height not stored', '\tmove.w\tL_H(sp),5(a2,d7.w)\t; [bp-4]\n', ''),
    ('x0 not stored', '\tmove.w\tL_X0(sp),7(a2,d7.w)\t; [bp-6]\n', ''),
    ('2y0 not stored', '\tmove.w\tL_Y02(sp),9(a2,d7.w)\t; [bp-8]\n', ''),
    ('SI not pushed', '\tmove.w\tLOC+32+2(sp),11(a2,d7.w)\t; SI (a4)\n', ''),
    ('DI not pushed', '\tmove.w\tLOC+36+2(sp),13(a2,d7.w)\t; DI (a5)\n', ''),
    ('DS not pushed', '\tmove.w\tG_DS(a6),15(a2,d7.w)\n', ''),
    ('pass push not written', '\tmove.w\tL_H(sp),17(a2,d7.w)\t; SS:SP-18: PUSH [bp-4]\n', ''),
    ('AX push not written', '\tmove.w\tL_AX(sp),19(a2,d7.w)\t; PUSH AX\n', ''),
    ('DX push not written', '\tmove.w\tL_Y02(sp),23(a2,d7.w)\t; PUSH DX\n', ''),
    ('seed not written', '\tmove.l\td0,$7ffe-V_HI(a1)\n', ''),
    ('seed without its low word', '\tadd.l\td6,d0\t\t\t; times 3', '\tnop\t\t\t; times 3'),
    ('seed times 2', '\tadd.l\td0,d0\n\tadd.l\td6,d0\n', '\tadd.l\td0,d0\n'),
    ('SI not stepped by DI', '\tadd.w\td1,d0\t\t\t; SI + 1 + DI\n', '\tsubq.w\t#1,d0\t\t\t; SI + 1 + DI\n'),
    ('DI not counted', '\tsubq.w\t#1,d1\n\tdbf\td6,.px\n', '\tdbf\td6,.px\n'),
    ('bit 0 inverted', '\tsne\td7\n', '\tseq\td7\n'),
    ('x0 ignored', '\tadd.w\tL_X0(sp),d6\t\t; DI\n\tmoveq\t#0,d7\n', '\tmoveq\t#0,d7\n'),
    ('no marks', '\tbsr\tst_mark\n', ''),
    ('AL not kept', '\tmove.b\td7,L_AX+1(sp)\t\t; AL\n', ''),
    ('passes not cleared', '\tclr.w\t-7(a2,d4.w)\t\t; [bp+8]: 0\n', ''),
    ('one pass only', '\tsubq.w\t#1,L_N(sp)\n\tbne\t.pass\n', ''),
    ('CF lost', '\tmove.w\t#$05,G_FL(a6)', '\tmove.w\t#$04,G_FL(a6)'),
    ('CX left', '\tmoveq\t#0,d1\t\t\t; CX\n', ''),
    ('ES not set', '\tmove.w\td7,G_ES(a6)\n', ''),
    ('ZF not set', '\tmove.w\t#$04,G_FL(a6)\t\t; CMP', '\tmove.w\t#$00,G_FL(a6)\t\t; CMP'),
)


def native_binary(work: Path, text: str, cs: int) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in STUBS.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${cs:x},d6', '\tjsr\trt_hle_static', '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'static.bin')


def native(binary: bytes, ram, regs: dict, mode: str, seed: int):
    m = D.M68k(ram, STUBS)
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


def case(binary, ram, regs, handled, label, code, seed=7) -> int:
    stop = (regs['cs'], (regs['ip'] + STOP - FIRST) & 0xffff)
    expected = O.run(ram, regs, stop, limit=20_000_000) if handled else None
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
        errors = O.compare(expected, actual, STATUS, code)
        if 'RAM' in errors:
            k = next(i for i, (a, b) in enumerate(zip(expected['ram'], after)) if a != b)
            errors.append(f'first RAM difference at {k:05x}: {expected["ram"][k]:02x} / {after[k]:02x}')
        if any(isinstance(e, str) and e.startswith('register') for e in errors):
            errors.append({r: (hex(v), hex(got.get(r, -1))) for r, v in expected['registers'].items()
                           if got.get(r) != v})
        assert not errors, (label, mode, errors)
        assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                   for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}, \
            (label, mode, 'segment bases')
        assert not info['ems'], (label, mode, 'EMS called')
        count += 1
    return count


def put(ram, a, v):
    ram[a] = v & 0xff
    ram[a + 1] = v >> 8 & 0xff


def word(ram, a):
    return ram[a] | ram[a + 1] << 8


TAB, DESC = 0xF400, 0xF300          # free stack bytes below the entries' SP; DESC in DS
OUT = 0x7000


class Synthetic:
    """Rectangles on a recorded entry: its stack, segments and code kept; the descriptor
    written at desc (its argument changed), the row table where given."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs

    def build(self, rect=None, *, seg=0xA000, tab=TAB, rows=None, passes=1, colour=0x37, seed=None,
              desc=None, regs=None, tf=False, df=False, ss_words=(), lin=()):
        """rect: (x0, y0, x1, y1) or None for the entry's descriptor; rows: the row words
        from the table's start; seed: CS:[74C2h] as 32 bits; ss_words: (offset, word) in SS;
        lin: (linear, byte)."""
        ram = bytearray(self.ram)
        r = dict(self.regs)
        r.update(regs or {})
        ss, ds, sp, cs = r['ss'] * 16, r['ds'] * 16, r['sp'], r['cs'] * 16
        old = self.regs['ss'] * 16 + self.regs['sp']
        d = word(ram, old + 4) if desc is None and rect is None else (DESC if desc is None else desc)
        for k, v in enumerate((d, passes, colour)):
            put(ram, ss + ((sp + 4 + 2 * k) & 0xffff), v)
        if rect is not None:
            for k, v in enumerate((seg, tab) + tuple(rect)):
                put(ram, ds + ((d + 2 * k) & 0xffff), v)
        L = lambda o: ss + (o & 0xffff)
        for k, v in enumerate(rows or ()):
            put(ram, L(tab + 2 * k), v)
        for o, v in ss_words:
            put(ram, L(o), v)
        if seed is not None:
            put(ram, cs + SEED, seed & 0xffff)
            put(ram, cs + SEED + 2, seed >> 16)
        for a, v in lin:
            ram[a] = v
        r['flags'] = r['flags'] & ~0x500 | (0x100 if tf else 0) | (0x400 if df else 0)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(b: Synthetic):
    """(label, ram, regs, handled)."""
    out = []
    L = lambda label, handled, *a, **k: out.append((label, *b.build(*a, **k), handled))
    cs, ss, sp = b.regs['cs'], b.regs['ss'], b.regs['sp']
    rows = lambda n, base=0, stride=320: [(base + stride * k) & 0xffff for k in range(n)]
    mine = dict(rows=rows(200))
    for w, h in ((1, 1), (2, 1), (1, 2), (8, 8), (31, 5), (64, 40), (320, 3), (5, 200)):
        L(f'{w}x{h}', True, (10 if w < 300 else 0, 0, (10 if w < 300 else 0) + w - 1, h - 1), **mine)
    for n in (0, 2, 3):
        L(f'{n} passes', True, (20, 10, 59, 29), passes=n, **mine)
    for s in (0, 0xFFFFFFFF, 0x12345678, 0x0000FFFF, 0xFFFF0000):
        L(f'seed {s:08x}', True, (0, 0, 99, 9), seed=s, **mine)
    L('colour 0', True, (0, 0, 31, 3), colour=0, **mine)
    L('colour high byte ignored', True, (0, 0, 31, 3), colour=0x55AA, **mine)
    L('x0 and y0', True, (100, 50, 140, 70), **mine)
    L('SI and DI', True, (0, 0, 7, 1), regs=dict(si=0x1357, di=0x2468), **mine)
    L('to memory', True, (5, 0, 104, 7), seg=OUT, **mine)
    L('across A0000h', True, (0, 0, 319, 1), seg=0x9F00, rows=[0x1000 - 100, 0x1000 + 500])
    L('the row words wrapping (their range takes in the stack words)', False, (0, 0, 15, 2), tab=0xFFFC, ss_words=((0xFFFC, 0), (0, 320), (2, 640)))
    L('the last ADD DX, 2 carrying', True, (0, 0x7FFE, 7, 0x7FFF), tab=0x10,
      ss_words=((0x000C, 0), (0x000E, 320)))
    L('the recorded descriptor', True, None)
    L('the recorded descriptor, 2 passes', True, None, passes=2)
    L('TF', False, (0, 0, 9, 0), tf=True, **mine)
    L('DF', False, (0, 0, 9, 0), df=True, **mine)
    L('segment D001h', False, (0, 0, 9, 0), seg=0xD001, **mine)
    L('DS D001h', False, None, regs=dict(ds=0xD001))
    L('SS D001h', False, None, regs=dict(ss=0xD001))
    L('SP 23', False, None, regs=dict(sp=23))
    L('SP FFF7h', False, None, regs=dict(sp=0xFFF7))
    L('SS meeting SUPERTM.DRV', False, (0, 0, 9, 0), regs=dict(ss=cs + 0x700), **mine)
    L('descriptor past 64 KiB', False, (0, 0, 9, 0), desc=0xFFF5, passes=0)
    L('descriptor in the stack words', False, (0, 0, 9, 0), desc=(sp - 14) & 0xffff, regs=dict(ds=ss), passes=0)
    L('width 0', False, (10, 0, 9, 3), **mine)
    L('height 0', False, (0, 10, 9, 9), **mine)
    L('row word at FFFFh', False, (0, 0, 9, 0), tab=0xFFFF, lin=((ss * 16 + 0xFFFF, 0), (ss * 16 + 0x10000, 1)))
    L('row word in the stack words', False, (0, 0, 9, 0), tab=(sp - 20) & 0xffff,
      ss_words=(((sp - 20) & 0xffff, 0x100),))
    L('row word on the passes', False, (0, 0, 9, 0), tab=(sp + 6) & 0xffff)
    L('row past DI\'s 64 KiB', False, (0, 0, 31, 0), seg=OUT, rows=[0xFFF0])
    L('target in the stack words', False, (0, 0, 15, 0), seg=ss, rows=[(sp - 8) & 0xffff])
    L('target on the arguments', False, (0, 0, 15, 0), seg=ss, rows=[(sp + 2) & 0xffff])
    L('target over the row words', False, (0, 0, 15, 1), seg=ss, rows=[TAB, TAB + 320])
    L('target in SUPERTM.DRV', False, (0, 0, 15, 0), seg=cs, rows=[0x1000])
    return out


def recorded():
    out = []
    for m in MILESTONES:
        trace = RUNS / f'native-static-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py static SUPERTM.DRV+{FIRST:x} 1,20 '
                                 f'--milestones {",".join(MILESTONES)})')
            ram, regs = O.load_entry(s)
            out.append((f'{m} entry{k}', ram, regs))
    return out


def code_set():
    from translator import emit
    import m68k_blocks as B
    return O.code_addresses(emit.Program(), B.SEG0)


def check(text_: str, entries, code) -> int:
    n = 0
    with tempfile.TemporaryDirectory() as t:
        binary = native_binary(Path(t), text_, entries[0][2]['cs'])
        for label, ram, regs in entries:
            assert regs['cs'] == entries[0][2]['cs'], (label, 'CS')
            n += case(binary, ram, regs, True, label, code)
        for label, ram, regs, handled in synthetic_cases(Synthetic(*entries[1][1:])):
            n += case(binary, ram, regs, handled, label, code)
    return n


def main() -> int:
    entries = recorded()
    code = code_set()
    src = SOURCE.read_text()
    n = check(src, entries, code)       # the clean native first: a plant counts only after it
    print(f'static: {n} runs ({len(entries)} recorded entries, both EMS modes) ok', flush=True)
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
