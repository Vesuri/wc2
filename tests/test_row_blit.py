#!/usr/bin/env python3
"""TM.DRV's row blit native (annotations/hle.csv service row_blit, TM.DRV+019AF to the
RETF +01A43, src/runtime/compute_row_blit.s, design.md D24) against the original x86.

Each case: the original under tools/compute_oracle.py from the row's entry (after the
busy test) to its RETF, every status flag compared; the native in the 68k harness
under both EMS harness modes; compute_oracle.compare over all RAM, every register,
the code and VRAM write-address sets and the frame's marks (D9). A declined case
must leave every register, flag and byte untouched (d7 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py row-blit TM.DRV+19af 1,20,100
--milestones m2: the intro's band saved from and copied to video memory; missing
ones fail), and synthetic blits on them: odd and short widths, one row, rows apart,
repeated and past the frame, a destination across A0000h, the width and the height
from either descriptor, no bytes, the carry out of BX, a source in the CS variables
(CS:[0] is 1 during the copy) and in the stack words, the popped words changed, DF
set; declined: TF, no rows (10000h), a row past SI's or DI's 64 KiB, a row table
wrapping, the destination meeting the source, SS's 64 KiB or TM.DRV's code, a segment,
DS or SS at D001h or above, a descriptor wrapping, the CS variables meeting the
source's descriptor or SS.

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

SOURCE = ROOT / 'src/runtime/compute_row_blit.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_ROW_BLIT_MILESTONES', 'm2').split(','))
HITS = 3
FIRST, STOP = 0x019AF, 0x01A43         # module offsets: the row's entry, its RETF
STUBS = dict(D.STUB_AT, rt_vram_mark=D.STUB + 4 * len(D.STUB_AT))

PLANTS = (
    ('no TF decline', 'rt_hle_row_blit:\n\ttst.b\tG_TF(a6)\n\tbne\trb_no\n', 'rt_hle_row_blit:\n'),
    ('no SS segment decline', '\tmove.w\tG_SS(a6),d7\n\tcmp.w\t#$d001,d7\n\tbcc\trb_decline\n',
     '\tmove.w\tG_SS(a6),d7\n'),
    ('no DS decline', '\tcmpi.w\t#$d001,G_DS(a6)\n\tbcc\trb_decline\n', ''),
    ('no CS variables and SS check', '\tbsr\tmeets\t\t\t; ... apart from SS\'s 64 KiB\n\tbcs\trb_decline\n', ''),
    ('no source descriptor wrap decline', '\tcmp.w\t#$fff4,d4\n\tbhi\trb_decline\n', ''),
    ('no destination descriptor wrap decline', '\tcmp.w\t#$fff4,d5\n\tbhi\trb_decline\n', ''),
    ('no CS variables and descriptor check',
     '\tbsr\tmeets\t\t\t; the CS variables apart from the source\'s descriptor\n\tbcs\trb_decline\n', ''),
    ('no source segment decline', '\tbcc\trb_decline\n\tmove.w\td0,L_SSEG(sp)', '\tmove.w\td0,L_SSEG(sp)'),
    ('no destination segment decline', '\tbcc\trb_decline\n\tmove.w\td0,L_DSEG(sp)', '\tmove.w\td0,L_DSEG(sp)'),
    ('width from the source alone', '\tcmp.w\td2,d1\n\tbls.s\t.w\n', '\tbra.s\t.w\n'),
    ('height from the source alone', '\tcmp.w\td1,d0\n\tbls.s\t.h\n', '\tbra.s\t.h\n'),
    ('no source table decline', '\tcmp.l\t#$10000,d7\t\t; the source\'s row table within SS\'s 64 KiB\n\tbhi\trb_decline\n',
     ''),
    ('no destination table decline', '\tcmp.l\t#$10000,d7\t\t; the destination\'s\n\tbhi\trb_decline\n', ''),
    ('no SI decline', '\tcmp.l\t#$10000,d7\t\t; within SI\'s 64 KiB\n\tbhi\trb_decline\n', ''),
    ('no DI decline', '\tcmp.l\t#$10000,d7\t\t; within DI\'s 64 KiB\n\tbhi\trb_decline\n', ''),
    ('no overlap decline', '\tbsr\tmeets\t\t\t; the destination apart from the source\n\tbcs\trb_decline\n', ''),
    ('no SS destination decline', '\tbsr\tmeets\t\t\t; ... from SS\'s 64 KiB\n\tbcs\trb_decline\n', ''),
    ('no CS destination decline', '\tbsr\tmeets\t\t\t; ... from CS:0000 to the RETF\n\tbcs\trb_decline\n', ''),
    ('busy flag not set', '\tmove.w\t#1,$7ffe(a0)\t\t; CS:[0] = 1\n', ''),
    ('busy flag not cleared', '\tclr.w\t$7ffe(a0)\t\t; CS:[0] = 0\n', ''),
    ('xmin variable not written', '\tmove.w\tL_SX(sp),$7ffe-$18a(a0)\n', ''),
    ('last bytes lost', '\tand.w\t#3,d6\n\tbra.s\t.c1\n', '\tand.w\t#1,d6\n\tbra.s\t.c1\n'),
    ('last longs lost', '\tand.w\t#31,d6\n', '\tand.w\t#15,d6\n'),
    ('no last mark', '\tmove.l\tL_RUN(sp),d6\n\tbsr\trb_flush\n', ''),
    ('no run marks', '\tbsr\trb_flush\t\t; the run before\n', ''),
    ('pops swapped', '\tmovea.w\t-1(a2,d4.w),a5\t\t; POP DI\n', '\tmovea.w\t-3(a2,d4.w),a5\t\t; POP DI\n'),
    ('DS not popped', '\tmove.w\td7,G_DS(a6)\n', ''),
    ('ES not set', '\tmove.w\td7,G_ES(a6)\n', ''),
    ('BX one row short', '\tadd.w\tL_ROWS(sp),d3\t\t; BX past the rows\n', ''),
    ('no carry', '\tmoveq\t#$15,d7\t\t\t; CF', '\tmoveq\t#$04,d7\t\t\t; CF'),
    ('DF kept', '\tclr.b\tG_DF(a6)\t\t; CLD\n', ''),
)


def native_binary(work: Path, text: str, cs: int) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in STUBS.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${cs:x},d6', '\tjsr\trt_hle_row_blit', '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'row_blit.bin')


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
    expected = O.run(ram, regs, stop, limit=5_000_000) if handled else None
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
        if any(e.startswith('register') for e in errors):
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


SRC_TAB, DST_TAB = 0xF000, 0xF400       # free stack bytes below the entries' SP (SS:FD08)


class Synthetic:
    """Blits on a recorded entry: its stack, segments and code kept, the descriptors
    rewritten where its arguments point."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs

    def build(self, src, dst, stab=None, dtab=None, *, fill=(), args=None, regs=None, tf=False, df=False,
              stack=(), seed=1):
        """src, dst: (segment, table, xmin, ymin, xmax, ymax); stab, dtab: the row words from
        each table's ymin (table offsets in SS); fill: (linear, length) random bytes; args:
        the words at SS:SP+12 on (None kept); stack: words at SS:SP+k for (k, word). A
        changed SS gets the frame's arguments."""
        ram = bytearray(self.ram)
        r = dict(self.regs)
        sp = r['sp']
        old = r['ss'] * 16
        sdesc, ddesc = word(ram, old + sp + 12), word(ram, old + sp + 14)
        r.update(regs or {})
        ss = r['ss'] * 16
        frame = [sdesc, ddesc]
        for k, v in enumerate(args or ()):
            if v is not None:
                frame[k] = v
        if args or ss != old:
            for k, v in enumerate(frame):
                put(ram, ss + ((sp + 12 + 2 * k) & 0xffff), v)
        for k, v in stack:
            put(ram, ss + ((sp + k) & 0xffff), v)
        if src is not None:
            for k, v in enumerate(src):
                put(ram, r['ds'] * 16 + sdesc + 2 * k, v)
        if dst is not None:
            for k, v in enumerate(dst):
                put(ram, ss + ddesc + 2 * k, v)
        for desc, rows in ((src, stab), (dst, dtab)):
            for k, v in enumerate(rows or ()):
                put(ram, ss + ((desc[1] + 2 * (desc[3] + k)) & 0xffff), v)
        rnd = random.Random(seed)
        for lin, n in fill:
            ram[lin:lin + n] = bytes(rnd.randrange(256) for _ in range(n))
        r['flags'] = r['flags'] & ~0x500 | (0x100 if tf else 0) | (0x400 if df else 0)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(b: Synthetic):
    """(label, ram, regs, handled)."""
    out = []
    L = lambda label, handled, *a, **k: out.append((label, *b.build(*a, **k), handled))
    cs, ss, sp = b.regs['cs'], b.regs['ss'], b.regs['sp']
    SEG, OUT = 0x6000, 0x7000
    rows = lambda n, base=0, stride=320: [base + stride * k for k in range(n)]
    src = lambda n, x1=0, x2=319, seg=SEG, tab=SRC_TAB: (seg, tab, x1, 0, x2, n - 1)
    dst = lambda n, x1=0, x2=319, seg=0xA000, tab=DST_TAB: (seg, tab, x1, 0, x2, n - 1)
    fill = [(SEG * 16, 0x8000)]
    L('odd width', True, src(10, 1), dst(10), rows(10), rows(10, 24 * 320), fill=fill)
    for w in (1, 2, 3, 4, 5, 15, 16, 17, 31, 32, 33, 35, 63, 64, 65, 97):
        L(f'width {w}', True, src(3, 2), dst(3, 3, 2 + w), rows(3, 5), rows(3, 7 * 320 + 1, 330), fill=fill)
    L('one row', True, src(1), dst(1), rows(1), rows(1, 100 * 320), fill=fill)
    L('rows apart', True, src(6, 0, 99), dst(6, 0, 99), rows(6), rows(6, 10 * 320, 640), fill=fill)
    L('a destination row twice', True, src(4, 0, 63), dst(4, 0, 63), rows(4), [640, 640, 960, 640], fill=fill)
    L('rows past the frame', True, src(4), dst(4), rows(4), rows(4, 198 * 320), fill=fill)
    L('across A0000h', True, src(3, 0, 127), dst(3, 0, 127, 0x9F00), rows(3), [0xFC0, 0x1100, 0x1000 - 128],
      fill=fill)
    L('below the frame', True, src(3, 0, 127), dst(3, 0, 127, 0x9000), rows(3), rows(3), fill=fill)
    L('width from the destination', True, src(5, 0, 300), dst(5, 4, 40), rows(5), rows(5, 640), fill=fill)
    L('height from the destination', True, (SEG, SRC_TAB, 0, 0, 63, 40), dst(3, 0, 63), rows(41), rows(3),
      fill=fill)
    L('height from the source', True, src(3, 0, 63), (0xA000, DST_TAB, 0, 0, 63, 40), rows(3), rows(41),
      fill=fill)
    L('no bytes', True, src(4, 10, 9), dst(4), rows(4), rows(4), fill=fill)
    L('BX carried', True, (SEG, 0xFFF0, 0, 0, 63, 7), dst(8, 0, 63), rows(8), rows(8, 320), fill=fill)
    L('source in the CS variables', True, src(2, 0, 0x1ff, cs), dst(2, 0, 0x1ff), [0, 0x180], rows(2, 640))
    L('source in the stack words', True, (ss, SRC_TAB, 0, 0, 15, 1), dst(2, 0, 15), [sp - 8, sp], rows(2))
    L('DF set', True, src(3), dst(3, 5, 200), rows(3), rows(3), fill=fill, df=True)
    L('to memory', True, src(4, 3, 290), dst(4, 1, 300, OUT), rows(4), rows(4, 0x111, 333), fill=fill)
    L('popped words changed', True, src(2), dst(2), rows(2), rows(2), fill=fill,
      stack=((0, 0x3000), (2, 0x1111), (4, 0x2222), (6, 0x3333)))
    L('TF', False, src(3), dst(3), rows(3), rows(3), fill=fill, tf=True)
    L('no rows', False, (SEG, SRC_TAB, 0, 5, 63, 4), dst(3), rows(3), rows(3), fill=fill)
    L('SI past 64 KiB', False, src(2, 0, 31), dst(2), [0, 0xFFF0], rows(2), fill=fill)
    L('DI past 64 KiB', False, src(2, 0, 31), dst(2, 0, 319, OUT), rows(2), [0xFFF0, 0], fill=fill)
    L('source table wrapping', False, (SEG, 0xFFF0, 0, 0, 31, 8), dst(9, 0, 31), rows(9), rows(9), fill=fill)
    L('destination table wrapping', False, src(9, 0, 31), (0xA000, 0xFFF0, 0, 0, 31, 8), rows(9), rows(9),
      fill=fill)
    L('destination over the source', False, src(3), dst(3, 0, 319, SEG), rows(3), rows(3, 400), fill=fill)
    L('destination in SS', False, src(3), dst(3, 0, 319, ss), rows(3), rows(3, 0x8000), fill=fill)
    L('destination in TM.DRV', False, src(3), dst(3, 0, 319, cs), rows(3), rows(3, 0x1000), fill=fill)
    L('source D001h', False, src(3, seg=0xD001), dst(3), rows(3), rows(3))
    L('destination D001h', False, src(3), dst(3, seg=0xD001), rows(3), rows(3), fill=fill)
    L('DS D001h', False, None, None, regs=dict(ds=0xD001))
    L('SS D001h', False, (SEG, SRC_TAB, 0, 0, 319, 2), (0xA000, DST_TAB, 0, 0, 319, 2), rows(3), rows(3),
      fill=fill, regs=dict(ss=0xD001, ds=ss))
    L('source descriptor wrapping', False, None, None, args=(0xFFF5,))
    L('destination descriptor wrapping', False, None, None, args=(None, 0xFFF5))
    L('CS variables in the source descriptor', False, None, None, args=(0x10,), regs=dict(ds=cs))
    L('CS variables in SS', False, None, None, regs=dict(ss=cs - 0x100))
    return out


def recorded():
    out = []
    for m in MILESTONES:
        trace = RUNS / f'native-row-blit-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py row-blit TM.DRV+{FIRST:x} 1,20,100 '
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
    print(f'row blit: {n} runs ({len(entries)} recorded entries, both EMS modes) ok', flush=True)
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
