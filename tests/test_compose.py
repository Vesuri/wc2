#!/usr/bin/env python3
"""SUPERTM.DRV's span copy native (annotations/hle.csv service compose, SUPERTM.DRV+07460 to
the POP BP before its RETF +074CD, src/runtime/compute_compose.s, design.md D28) against
the original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry to its
RETF, every status flag compared; the native in the 68k harness under both EMS harness
modes; compute_oracle.compare over all RAM, every register, the code and VRAM
write-address sets and the frame's marks (D9). A declined case must leave every
register, flag and byte untouched (d7 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py compose SUPERTM.DRV+7460 1,20,100
--milestones m4: the cockpit onto the frame, 403 spans; missing ones fail), and
synthetic span lists on them: lengths 0 to 320, x0 and y0, no spans, the target in
memory, across A0000h and at the frame's end, a source row word below the table
(y below y0, the offset wrapping), the list's end at 64 KiB's; declined: TF, DF, either
segment, DS or SS at D001h or above, SP below 12 or above FFF6h, a descriptor past
64 KiB or in the stack words, the list or a row word in the stack words, a row word at
FFFFh, a span past SI's or DI's 64 KiB, the source in the stack words or SUPERTM.DRV,
the target over the source, in SS or in SUPERTM.DRV.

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

SOURCE = ROOT / 'src/runtime/compute_compose.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_COMPOSE_MILESTONES', 'm4').split(','))
HITS = 3
FIRST, STOP = 0x07460, 0x074CD         # module offsets: the entry, the RETF
STUBS = dict(D.STUB_AT, rt_vram_mark=D.STUB + 4 * len(D.STUB_AT))

PLANTS = (
    ('no TF decline', 'rt_hle_compose:\n\ttst.b\tG_TF(a6)\n\tbne\tcp_no\n', 'rt_hle_compose:\n'),
    ('no DF decline', '\ttst.b\tG_DF(a6)\n\tbne\tcp_no\n', ''),
    ('no SS decline', '\tmove.w\tG_SS(a6),d7\n\tcmp.w\t#$d001,d7\n\tbcc\tcp_decline\n', '\tmove.w\tG_SS(a6),d7\n'),
    ('no DS decline', '\tmove.w\tG_DS(a6),d7\n\tcmp.w\t#$d001,d7\n\tbcc\tcp_decline\n', '\tmove.w\tG_DS(a6),d7\n'),
    ('no low SP decline', '\tbcs\tcp_decline\t\t; SP below 12\n', ''),
    ('no high SP decline', '\tbhi\tcp_decline\t\t; SP above FFF6h\n', ''),
    ('no SS and CS check', '\tbsr\tmeets\t\t\t; SS\'s 64 KiB apart from CS:0000 to the RETF\n\tbcs\tcp_decline\n', ''),
    ('no descriptor wrap decline', '\tcmp.w\t#$fffc,d6\n\tbhi.s\t.bad\n', ''),
    ('no descriptor segment decline', '\tcmp.w\t#$d001,d0\n\tbcc.s\t.bad\n', ''),
    ('no list wrap decline', '\tbhi\tcp_decline\t\t; x0, y0 and the first x past 64 KiB\n', ''),
    ('no span wrap decline', '\tbhi\tcp_decline\t\t; the span\'s y, length and the next x past 64 KiB\n', ''),
    ('stack words a byte short', '\tadd.w\t#13,d6', '\tadd.w\t#12,d6'),
    ('no source row word stack check',
     '\tbsr\tinstack\t\t\t; the row words apart from the stack words\n\tbcs\tcp_decline\n', ''),
    ('no target row word stack check', '\tmove.w\td2,d7\n\tbsr\tinstack\n\tbcs\tcp_decline\n', ''),
    ('no source row word FFFFh decline', '\tcmp.w\t#$ffff,d1\n\tbeq.s\t.bad\n', ''),
    ('no target row word FFFFh decline', '\tcmp.w\t#$ffff,d2\n\tbeq.s\t.bad\n', ''),
    ('no SI decline', '\tbhi\tcp_decline\t\t; past SI\'s 64 KiB\n', ''),
    ('no DI decline', '\tbhi\tcp_decline\t\t; past DI\'s 64 KiB\n', ''),
    ('no source hazard', '\tbsr\thazard\t\t\t; the sources apart from the stack words and CS:0000 to the RETF\n'
     '\tbcs\tcp_decline\n', ''),
    ('no overlap decline', '\tbsr\tmeets\t\t\t; the targets apart from the sources\n\tbcs\tcp_decline\n', ''),
    ('no SS target decline', '\tbsr\tmeets\t\t\t; ... from SS\'s 64 KiB\n\tbcs\tcp_decline\n', ''),
    ('no CS target decline', '\tbsr\tmeets\t\t\t; ... from CS:0000 to the RETF\n\tbcs\tcp_decline\n', ''),
    ('BP not pushed', '\tmove.w\td6,1(a2,d7.w)\t\t; SS:SP-2\n', ''),
    ('DS not pushed', '\tmove.w\tG_DS(a6),3(a2,d7.w)\n', ''),
    ('frame BP not pushed', '\tmove.w\td6,9(a2,d7.w)\t\t; SS:SP-10: BP after MOV BP, SP\n', ''),
    ('row table variable not written', '\tmove.w\tL_STAB(sp),$7ffe-V_STAB(a0)\t; CS:[7452h]\n', ''),
    ('y0 ignored', '\tsub.w\tL_Y02+4(sp),d1\n', ''),
    ('x0 ignored', '\tsub.w\tL_X0+4(sp),d6\t\t; SI\n', ''),
    ('last bytes lost', '\tand.w\t#3,d6\n\tbra.s\t.c1\n', '\tand.w\t#1,d6\n\tbra.s\t.c1\n'),
    ('last longs lost', '\tand.w\t#31,d6\n', '\tand.w\t#15,d6\n'),
    ('no marks', '\tbsr\tcp_mark\n', ''),
    ('BX kept the descriptor', '\tmove.w\td2,L_BX(sp)\t\t; BX: the target\'s row word\'s offset\n', ''),
    ('CX not 2y0', '\tmove.w\tL_Y02(sp),d1\t\t; CX: 2y0\n', ''),
    ('ES not set', '\tmove.w\td7,G_ES(a6)\n', ''),
    ('loop push not written', '\tmove.w\td5,11(a2,d7.w)\t\t; SS:SP-12: the loop\'s PUSH SI, the end\'s offset\n', ''),
    ('ZF not set', '\tmove.w\t#$04,G_FL(a6)', '\tmove.w\t#$00,G_FL(a6)'),
)


def native_binary(work: Path, text: str, cs: int) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in STUBS.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${cs:x},d6', '\tjsr\trt_hle_compose', '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'compose.bin')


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


LIST, STAB, TTAB = 0xF000, 0xF400, 0xF800     # free stack bytes below the entries' SP (SS:FF90)
SEG, OUT = 0x6000, 0x7000


class Synthetic:
    """Span lists on a recorded entry: its stack, segments and code kept; the list
    written at LIST (its argument changed), the descriptors and row tables where given."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs

    def build(self, spans, *, x0=0, y0=0, src=None, dst=None, stab=None, ttab=None, list_=LIST, args=None,
              regs=None, tf=False, df=False, fill=(), ss_words=(), lin=(), seed=1):
        """spans: (x, y, length); src, dst: (segment, table) written into the descriptors;
        stab, ttab: the row words from each table's start; args: the words at SS:SP+4 on;
        ss_words: (offset, word) in SS; lin: (linear, byte)."""
        ram = bytearray(self.ram)
        r = dict(self.regs)
        r.update(regs or {})
        ss, ds, sp = r['ss'] * 16, r['ds'] * 16, r['sp']
        old = self.regs['ss'] * 16 + self.regs['sp']
        sdesc, ddesc = word(ram, old + 4), word(ram, old + 6)
        frame = [sdesc, ddesc, list_]
        for k, v in enumerate(args or ()):
            if v is not None:
                frame[k] = v
        for k, v in enumerate(frame):
            put(ram, ss + ((sp + 4 + 2 * k) & 0xffff), v)
        for desc, v in ((frame[0], src), (frame[1], dst)):
            if v is not None:
                put(ram, ds + desc, v[0])
                put(ram, ds + desc + 2, v[1])
        L = lambda o: ss + (o & 0xffff)
        words = [x0, y0] + [w for s in spans for w in s] + [0xFFFF]
        for k, v in enumerate(words):
            put(ram, L(list_ + 4 + 2 * k), v)
        s_tab = (src or (word(ram, ds + frame[0]), word(ram, ds + frame[0] + 2)))[1]
        t_tab = (dst or (word(ram, ds + frame[1]), word(ram, ds + frame[1] + 2)))[1]
        for tab, rows in ((s_tab, stab), (t_tab, ttab)):
            for k, v in enumerate(rows or ()):
                put(ram, L(tab + 2 * k), v)
        for o, v in ss_words:
            put(ram, L(o), v)
        for a, v in lin:
            ram[a] = v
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
    rows = lambda n, base=0, stride=320: [(base + stride * k) & 0xffff for k in range(n)]
    mine = dict(src=(SEG, STAB), dst=(0xA000, TTAB), stab=rows(200), ttab=rows(200), fill=[(SEG * 16, 0x10000)])
    for n in (0, 1, 2, 3, 4, 5, 31, 32, 33, 35, 63, 64, 65, 97, 320):
        L(f'length {n}', True, [(3, 5, n), (0, 6, n), (1, 7, n)], **mine)
    L('x0 and y0', True, [(40, 30, 50), (41, 31, 7)], x0=20, y0=10, **mine)
    L('no spans', True, [], **mine)
    L('the frame\'s end', True, [(0, 199, 320), (300, 199, 20)], **mine)
    L('to memory', True, [(5, k, 100 + k) for k in range(8)], **dict(mine, dst=(OUT, TTAB)))
    L('across A0000h', True, [(0, 0, 320), (0, 1, 320)], **dict(mine, dst=(0x9F00, TTAB),
      ttab=[0x1000 - 100, 0x1000 + 500]))
    L('y below y0: the row word wrapping', True, [(0, 0, 16), (0, 2, 16)], y0=4,
      **dict(mine, src=(SEG, 0x0004), stab=None, ss_words=((0xFFFC, 0x1234), (0xFFFE, 0x2345))))
    L('the list at 64 KiB\'s end', True, [(0, 3, 8)], list_=0xFFF0, **mine)
    L('spans on the recorded tables', True, [(k * 10, k, 13 + k) for k in range(30)])
    L('TF', False, [(0, 1, 10)], tf=True, **mine)
    L('DF', False, [(0, 1, 10)], df=True, **mine)
    L('source D001h', False, [(0, 1, 10)], **dict(mine, src=(0xD001, STAB)))
    L('target D001h', False, [(0, 1, 10)], **dict(mine, dst=(0xD001, TTAB)))
    L('DS D001h', False, [], regs=dict(ds=0xD001))
    L('SS D001h', False, [], regs=dict(ss=0xD001))
    L('SP 11', False, [], regs=dict(sp=11))
    L('SP FFF7h', False, [], regs=dict(sp=0xFFF7))
    L('descriptor past 64 KiB', False, [], args=(0xFFFD,))
    L('descriptor in the stack words', False, [], args=(None, (sp - 6) & 0xffff), regs=dict(ds=ss))
    L('list in the stack words', False, [], list_=(sp - 12) & 0xffff)
    L('row word in the stack words', False, [(0, 0, 4)], **dict(mine, dst=(0xA000, (sp - 6) & 0xffff), ttab=None,
      ss_words=(((sp - 6) & 0xffff, 0x100),)))
    L('row word at SP-13', False, [(0, 0, 4)], **dict(mine, dst=(0xA000, (sp - 13) & 0xffff), ttab=None,
      ss_words=(((sp - 13) & 0xffff, 0x100),)))
    L('source row word in the stack words', False, [(0, 0, 4)], **dict(mine, src=(SEG, (sp - 6) & 0xffff), stab=None,
      ss_words=(((sp - 6) & 0xffff, 0x100),)))
    L('source row word at FFFFh', False, [(0, 0, 4)], **dict(mine, src=(SEG, 0xFFFF), stab=None,
      lin=((ss * 16 + 0xFFFF, 0), (ss * 16 + 0x10000, 1))))
    L('row word at FFFFh', False, [(0, 0, 4)], **dict(mine, dst=(0xA000, 0xFFFF), ttab=None,
      lin=((ss * 16 + 0xFFFF, 0), (ss * 16 + 0x10000, 1))))
    L('SS meeting SUPERTM.DRV', False, [(0, 0, 4)], regs=dict(ss=cs + 0x700), **mine)
    L('list header wrapping', False, [], list_=0xFFF8)
    L('span wrapping', False, [(0, 0, 4)], list_=0xFFF2, **mine)
    L('SI past 64 KiB', False, [(0, 0, 32)], **dict(mine, stab=[0xFFF0]))
    L('DI past 64 KiB', False, [(0, 0, 32)], **dict(mine, dst=(OUT, TTAB), ttab=[0xFFF0]))
    L('source in the stack words', False, [(0, 0, 4)], **dict(mine, src=(ss, STAB), stab=[(sp - 8) & 0xffff]))
    L('source in SUPERTM.DRV', False, [(0, 0, 4)], **dict(mine, src=(cs, STAB), stab=[0x7400]))
    L('target over the source', False, [(0, 0, 64)], **dict(mine, dst=(SEG, TTAB), ttab=[32]))
    L('target in SS', False, [(0, 0, 16)], **dict(mine, dst=(ss, TTAB), ttab=[0x100]))
    L('target in SUPERTM.DRV', False, [(0, 0, 16)], **dict(mine, dst=(cs, TTAB), ttab=[0x1000]))
    return out


def recorded():
    out = []
    for m in MILESTONES:
        trace = RUNS / f'native-compose-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py compose SUPERTM.DRV+{FIRST:x} 1,20,100 '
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
    print(f'compose: {n} runs ({len(entries)} recorded entries, both EMS modes) ok', flush=True)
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
