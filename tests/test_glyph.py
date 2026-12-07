#!/usr/bin/env python3
"""TM.DRV's glyph draw native (annotations/hle.csv service glyph, TM.DRV+02C07 to the RETF
+02D20, src/runtime/compute_glyph.s, design.md D28) against the original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry to its
RETF, every status flag compared; the native in the 68k harness under both EMS harness
modes; compute_oracle.compare over all RAM, every register, the code and VRAM
write-address sets and the frame's marks (D9). A declined case must leave every
register, flag and byte untouched (d7 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py glyph TM.DRV+2c07 1,10,50
--milestones m3: the menus' text, the copy; missing ones fail), and synthetic glyphs on
them: the remap (the colours apart from the font's), the copy, one index for both
colours, entries mapping to FFh and glyph bytes of FFh (not stored), widths 0 to 320,
one row, rows apart, a row twice, the frame's last rows and across A0000h, to memory,
x kept to the limit (signed) or not, the carry either way, the glyph's offset and the
row words at the end of their 64 KiB, DI ending at 10000h, the header's offsets wrapping,
SI odd; declined: TF, DF, busy, no rows, a segment, DS or SS at D001h or above, SP
below 4, the text state or the descriptor past 64 KiB, the row words, the glyph's bytes
or a row past 64 KiB, a read in TM.DRV or in the stack words written, the stack words
in TM.DRV, the target over the glyph, the row words, the text state, the descriptor, the
stack words or TM.DRV.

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

SOURCE = ROOT / 'src/runtime/compute_glyph.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_GLYPH_MILESTONES', 'm3').split(','))
HITS = 3
FIRST, STOP = 0x02C07, 0x02D20         # module offsets: the entry, the RETF
STUBS = dict(D.STUB_AT, rt_vram_mark=D.STUB + 4 * len(D.STUB_AT))

PLANTS = (
    ('no TF decline', 'rt_hle_glyph:\n\ttst.b\tG_TF(a6)\n\tbne\tgl_no\n', 'rt_hle_glyph:\n'),
    ('no DF decline', '\ttst.b\tG_DF(a6)\n\tbne\tgl_no\n', ''),
    ('no rows decline', '\ttst.w\td1\n\tbeq\tgl_no\t\t\t; no rows: 10000h\n', ''),
    ('no busy decline', '\ttst.w\t$7ffe(a0)\t\t; CS:[0] set: the generated RETF\n\tbne\tgl_decline\n', ''),
    ('no SP decline', '\tcmp.w\t#4,d7\n\tbcs\tgl_decline\t\t; SP below 4\n', ''),
    ('no text state wrap decline', '\tcmp.w\t#$fff4,d3\n', '\tcmp.w\t#$ffff,d3\n'),
    ('no descriptor wrap decline', '\tcmp.w\t#$fff6,d7\n', '\tcmp.w\t#$ffff,d7\n'),
    ('no font segment decline', '\tmove.w\t-9(a3,d6.w),d0\t\t; [BX+8]: the font\'s segment\n\tcmp.w\t#$d001,d0\n'
     '\tbcc\tgl_decline\n', '\tmove.w\t-9(a3,d6.w),d0\t\t; [BX+8]: the font\'s segment\n'),
    ('no target segment decline', '\tmove.w\t-1(a3,d6.w),d0\t\t; the target\'s segment\n\tcmp.w\t#$d001,d0\n'
     '\tbcc\tgl_decline\n', '\tmove.w\t-1(a3,d6.w),d0\t\t; the target\'s segment\n'),
    ('copy as remap', '\tst\tL_COPY(sp)\t\t; the copy\n', ''),
    ('second colour not compared', '\tcmp.b\tL_C3(sp),d2\n\tbne.s\t.glyph\n', ''),
    ('no glyph wrap decline', '\tbhi\tgl_decline\t\t; past SI\'s 64 KiB\n', ''),
    ('no row words decline', '\tbhi\tgl_decline\t\t; the row words past DS\'s 64 KiB\n', ''),
    ('no reads hazard', '\tbsr\thazard\n\tbcs\tgl_decline\n\tdbf\td5,.reads\n', '\tdbf\td5,.reads\n'),
    ('no stack in CS check', '\tbsr\tmeets\t\t\t; the stack words apart from CS:0000 to the RETF\n'
     '\tbcs\tgl_decline\n', ''),
    ('no DI decline', '\tbhi\tgl_decline\t\t; past DI\'s 64 KiB\n', ''),
    ('no target hazard', '\tbsr\thazard\t\t\t; the target apart from CS:0000 to the RETF and the stack words\n'
     '\tbcs\tgl_decline\n', ''),
    ('no target and reads check', '\tbsr\tmeets\t\t\t; ... and from every read\n\tbcs\tgl_decline\n', ''),
    ('one region short', 'NREG\tequ\t8', 'NREG\tequ\t7'),
    ('busy flag not cleared', '\tclr.w\t$7ffe(a0)\t\t; CS:[0] = 0\n', ''),
    ('rows not counted down', '\tclr.w\t$7ffe-V_ROWS(a0)\t; the rows counted down\n', ''),
    ('SI variable short', '\tadd.w\td7,d7\n\tadd.w\tS_A4+2(sp),d7\n', '\tadd.w\tS_A4+2(sp),d7\n'),
    ('first index not pushed', '.rm:\tmove.w\tL_I2(sp),1(a2,d7.w)', '.rm:\tmove.w\tL_I3(sp),1(a2,d7.w)'),
    ('glyph not pushed', '\tmove.w\td6,1(a2,d7.w)\t\t; the copy', '\tmove.w\td6,3(a2,d7.w)\t\t; the copy'),
    ('colours swapped', '\tmove.b\tL_C2(sp),(a0,d7.w)\n', '\tmove.b\tL_C3(sp),(a0,d7.w)\n'),
    ('FFh stored', '\tcmp.b\t#$ff,d2\n\tbeq.s\t.skip\n', ''),
    ('no remap', '\tmove.b\t(a0,d6.w),d2\t\t; remapped\n', '\tmove.b\td6,d2\n\tnot.b\td2\n'),
    ('entries not restored', '\tmove.b\td6,(a1,d7.w)\n.kept0:\n', '.kept0:\n'),
    ('no marks', '\tbsr\tgl_mark\n', ''),
    ('x not kept to the limit', '\tmove.w\td0,-3(a3,d6.w)\t\t; kept to the limit\n', ''),
    ('limit unsigned', '\tble.s\t.kept\n', '\tbls.s\t.kept\n'),
    ('no carry', '\tmoveq\t#$15,d7\t\t\t; CF (and X)', '\tmoveq\t#$04,d7\t\t\t; CF (and X)'),
    ('BP kept the glyph', '\tmove.w\td6,L_BP(sp)\n.mk:', '.mk:'),
    ('DI at the row start', '\tadd.w\tL_WID(sp),d7\n.di:', '.di:'),
    ('ES not set', '\tmove.w\td7,G_ES(a6)\n', ''),
    ('DX not the table', '\tmove.w\tL_TAB(sp),d2\t\t; DX: the row table\n', ''),
)


def native_binary(work: Path, text: str, cs: int) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in STUBS.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${cs:x},d6', '\tjsr\trt_hle_glyph', '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'glyph.bin')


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


DS, BX, DESC, TAB = 0x7800, 0x0100, 0x0200, 0x1000   # the synthetic text state's DS
FSEG, FOFF, GOFF = 0x7000, 0x0009, 0x0400            # the font, the glyph's offset in it
OUT = 0x6000                                         # a target in memory


class Synthetic:
    """Glyphs on a recorded entry: its stack, CS and remap table kept; the text state,
    the descriptor, the font and the row table written where the arguments say."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs

    def build(self, *, rows=11, width=7, glyph=0x41, si=0, tseg=0xA000, rowwords=None, x=0x20, limit=0x11f,
              f2=15, f3=0, c2=12, c3=0, data=None, ds=DS, bx=BX, desc=DESC, tab=TAB, fseg=FSEG, foff=FOFF,
              goff=GOFF, table=(), regs=None, tf=False, df=False, busy=False, seed=1):
        """rowwords: the row table's words from table + SI (default a row every 320 bytes);
        data: the glyph's bytes (default random over the font's two indices, FFh and
        others); table: (index, value) remap entries written."""
        ram = bytearray(self.ram)
        r = dict(self.regs)
        cs = r['cs']
        L = lambda s, o: s * 16 + (o & 0xffff)
        rnd = random.Random(seed)
        r.update(ax=r['ax'] & 0xff00 | glyph, cx=rows, dx=width, bx=bx, si=si, ds=ds)
        r.update(regs or {})
        for k, v in enumerate((desc, x, 0, foff, fseg, c2 | c3 << 8)):
            put(ram, L(r['ds'], bx + 2 * k), v)
        for k, v in enumerate((tseg, tab, 0, 0, limit)):
            put(ram, L(r['ds'], desc + 2 * k), v)
        ram[L(fseg, foff + 2)] = f2
        ram[L(fseg, foff + 3)] = f3
        ram[L(fseg, foff + 0x104 + glyph)] = goff & 0xff
        ram[L(fseg, foff + 0x204 + glyph)] = goff >> 8
        if data is None:
            data = bytes(rnd.choice((f2, f3, 0xFF, 0x20, 0x37, 0x80)) for _ in range((rows or 0x10000) * width))
        for k, b in enumerate(data):
            ram[L(fseg, goff + foff + k)] = b
        if rowwords is None:
            rowwords = [(320 * (10 + k)) & 0xffff for k in range(rows)]
        for k, v in enumerate(rowwords):
            put(ram, L(r['ds'], tab + si + 2 * k), v)
        for i, v in table:
            ram[L(cs, 0x2AEF + i)] = v
        if busy:
            put(ram, L(cs, 0), 1)
        r['flags'] = r['flags'] & ~0x500 | (0x100 if tf else 0) | (0x400 if df else 0)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(b: Synthetic):
    """(label, ram, regs, handled)."""
    out = []
    L = lambda label, handled, **k: out.append((label, *b.build(**k), handled))
    cs, ss, sp = b.regs['cs'], b.regs['ss'], b.regs['sp']
    L('remap', True)
    L('copy', True, c2=15, c3=0)
    L('copy of FFh bytes', True, c2=15, c3=0, data=bytes([0xFF, 1, 2, 0xFF, 3, 4, 5] * 11))
    L('one index for both colours', True, f2=7, f3=7, c2=9, c3=10)
    L('first colour as the font\'s', True, c2=15, c3=3)
    L('second colour as the font\'s', True, c2=4, c3=0)
    L('a colour FFh', True, c2=0xFF, c3=5)
    L('entries mapping to FFh', True, table=((0x20, 0xFF), (0x37, 0x99)))
    for w in (0, 1, 2, 3, 8, 15, 16, 17, 33, 320):
        L(f'width {w}', True, width=w, x=0 if w == 320 else 0x20, limit=0x13f)
        L(f'copy width {w}', True, width=w, c2=15, c3=0, x=0 if w == 320 else 0x20, limit=0x13f)
    L('one row', True, rows=1)
    L('rows apart', True, rows=4, rowwords=[0, 3200, 640, 9600])
    L('a row twice', True, rows=3, rowwords=[640, 640, 960])
    L('the frame\'s last rows', True, rows=4, rowwords=[320 * k for k in (198, 199, 200, 201)])
    L('across A0000h', True, rows=3, tseg=0x9F00, rowwords=[0xF00, 0x1000 - 3, 0x1100])
    L('to memory', True, tseg=OUT, rowwords=[0x111 + 333 * k for k in range(11)])
    L('x kept to the limit', True, x=0x11c, limit=0x11f)
    L('x at the limit', True, x=0x118, limit=0x11f)
    L('x negative', True, x=0xFFF0, limit=0x11f, rowwords=[320 * (10 + k) + 20 for k in range(11)])
    L('limit negative', True, x=0x10, limit=0xFF00)
    L('carry: x above the limit unsigned', True, x=0x8000 - 7, limit=0x10, tseg=OUT,
      rowwords=[0x100 * k for k in range(11)])
    L('glyph at 64 KiB\'s end', True, goff=0x10000 - 77 - FOFF)
    L('row words at 64 KiB\'s end', True, tab=0x10000 - 22, si=0)
    L('DI ending at 10000h', True, tseg=OUT, x=0, rows=2, rowwords=[0x8000, 0x10000 - 7])
    L('header offsets wrapping', True, foff=0xFF00, glyph=0xF0, goff=0x0500)
    L('SI odd', True, si=0x2d)
    L('SI wrapping the table', True, si=0xF100, tab=0x0E00)
    L('TF', False, tf=True)
    L('DF', False, df=True)
    L('busy', False, busy=True)
    L('no rows', False, rows=0, width=0, data=b'', rowwords=[])   # width 0: only CX 0 declines
    L('target D001h', False, tseg=0xD001)
    L('font D001h', False, fseg=0xD001)
    L('DS D001h', False, ds=0xD001)
    L('SS D001h', False, regs=dict(ss=0xD001))
    L('SP 3', False, regs=dict(sp=3))
    L('text state wrapping', False, bx=0xFFF5)
    L('descriptor wrapping', False, desc=0xFFF7)
    L('row words past 64 KiB', False, tab=0x10000 - 20, si=0)
    L('glyph past 64 KiB', False, goff=0x10000 - 76 - FOFF)
    L('DI past 64 KiB', False, tseg=OUT, x=0, rows=2, rowwords=[0x8000, 0x10000 - 6])
    L('text state in TM.DRV', False, ds=cs, bx=0x2BE0, desc=0x0100, tab=0x0200)
    L('row words in TM.DRV', False, ds=cs - 0x100, bx=0x0100, desc=0x0200, tab=0x2AF0, si=0x1000)
    L('glyph in TM.DRV', False, fseg=cs, foff=0, goff=0x2A00)
    L('text state in the stack words', False, ds=ss, bx=(sp - 4) & 0xffff, desc=DESC, tab=TAB)
    L('font header in the stack words', False, fseg=ss, foff=(sp - 4 - 2) & 0xffff)
    L('stack words in TM.DRV', False, regs=dict(ss=cs, sp=0x2BF0))
    L('target over the glyph', False, tseg=FSEG, rowwords=[GOFF + FOFF + 7 * k for k in range(11)], x=0)
    L('target over the row words', False, tseg=DS, rowwords=[TAB - 4 + k for k in range(11)], x=0)
    L('target over the text state', False, tseg=DS, rowwords=[BX - 2] * 11, x=0)
    L('target over the descriptor', False, tseg=DS, rowwords=[DESC + 4] * 11, x=0)
    L('target over the stack words', False, tseg=ss, rowwords=[(sp - 8) & 0xffff] * 11, x=0)
    L('target in TM.DRV', False, tseg=cs, rowwords=[0x1000 + 320 * k for k in range(11)], x=0)
    return out


def recorded():
    out = []
    for m in MILESTONES:
        trace = RUNS / f'native-glyph-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py glyph TM.DRV+{FIRST:x} 1,10,50 '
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
    print(f'glyph: {n} runs ({len(entries)} recorded entries, both EMS modes) ok', flush=True)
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
