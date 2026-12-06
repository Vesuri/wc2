#!/usr/bin/env python3
"""The run-length image drawer natives against the original x86: TM.DRV's
(annotations/hle.csv service image_draw, TM.DRV+00EB8, src/runtime/compute_image.s)
and SUPERTM.DRV's (stm_image_draw, SUPERTM.DRV+071D0, compute_stm_image.s), one body
(src/runtime/image_draw.i) on each driver's equates; --driver tm or stm runs one.

Each case: the original under tools/compute_oracle.py from the entry (TM.DRV: the
return of the drawer's memory callback, 0000:0EAC; SUPERTM.DRV: its CLD, 0000:71C4) to
the stop the case names: the RETF (0000:0FCD, 0000:72CD; d7 1), or a loop head at a
given pass (the native's continuations, d7 2-8; SUPERTM.DRV's 6300h after TM.DRV's); and the native in the 68k harness under both EMS harness modes;
compute_oracle.compare over all RAM, every register, the code and VRAM write-address
sets and the video marks' coverage, and at the RETF every status flag (all live
there). A declined case must leave every register, flag and byte untouched (d7 0);
its only runtime calls may be the EMS guard's, which change no guest state.

Entries: the recorded ones (tools/native_entries.py image TM.DRV+eb8 1,20,100
--milestones m1b,m5f: the menu's and the fight's; tools/native_entries.py stm-image
SUPERTM.DRV+71d0 1,20,100 --milestones m2: the intro's; missing ones fail), and
synthetic images built on the first of them (its RAM holds the driver and the EMS
mapping; SUPERTM.DRV's far pointer at [bp+0Ch]): literal
and coded records, unclipped and clipped (skipped by y or x, cut at either side, the
left cut's SUB overflowing, coded records drawn whole, cut and skipped), runs and
copies short and long, the image across an EMS page boundary, destinations A000h,
other, and across either end of the frame, a destination 2 bytes past its own pixels,
the index past the table (TM.DRV's early exit; SUPERTM.DRV has no bound), each
continuation and each decline.

--sabotage: plants in the native's source, each caught.
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tools'))
import m68k_diff as D  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS, STATUS  # noqa: E402
from translator.lower import LOADSEG  # noqa: E402
from translator.support import equates  # noqa: E402

RUNS = ROOT / 'tmp/pc-runs'
HITS = 3
BODY = ROOT / 'src/runtime/image_draw.i'
VERBOSE = '-v' in sys.argv
TM_HEADS = {2: 0xF66, 3: 0xF99, 4: 0xFC2, 5: 0xFD1, 6: 0x10A7, 7: 0x10D2, 8: 0x10F3}


class Driver:
    def __init__(self, name, source, service, tag, target, milestones, seg, ip, ret, delta,
                 resolver, sp_row):
        self.name, self.source, self.service, self.tag, self.target = name, source, service, tag, target
        self.milestones = milestones
        self.cs = LOADSEG + seg             # the driver's load segment (emit.DRIVER_SEG)
        self.ip, self.resume = ip, (self.cs, ret)
        self.heads = {k: v + delta for k, v in TM_HEADS.items()}
        self.resolver, self.sp_row = resolver, sp_row

    def text(self) -> str:
        """The wrapper with image_draw.i in place of its include."""
        return (ROOT / 'src/runtime' / self.source).read_text().replace(
            '\tinclude\t"image_draw.i"', BODY.read_text())


DRIVERS = {
    'tm': Driver('TM.DRV', 'compute_image.s', 'rt_hle_image_draw', 'image', 'TM.DRV+eb8',
                 tuple(os.environ.get('WC2_IMAGE_MILESTONES', 'm1b,m5f').split(',')),
                 0x3CE9, 0xEAC, 0xFCD, 0, True, 10),
    'stm': Driver('SUPERTM.DRV', 'compute_stm_image.s', 'rt_hle_stm_image_draw', 'stm-image',
                  'SUPERTM.DRV+71d0', tuple(os.environ.get('WC2_STM_IMAGE_MILESTONES', 'm2').split(',')),
                  0x3FCB, 0x71C4, 0x72CD, 0x6300, False, 6),
}
DRV = DRIVERS['tm']                     # the driver under test (main)

PLANTS = (
    ('copy one byte short', '\tmove.w\td1,d0\t\t\t; AX: the copy\'s length\n',
     '\tmove.w\td1,d0\t\t\t; AX: the copy\'s length\n\tsubq.w\t#1,d1\n'),
    ('no mark', '\tjmp\trt_vram_mark\n.x:\trts\n', '.x:\trts\n'),
    ('mark not clipped at the frame start', '\tble\t.x\n\tmoveq\t#0,d7\n.p:', '\tble\t.x\n.p:'),
    ('overlap by longs', '\tcmp.l\t#3,d7\n\tbcs\t.byte\n', '\tcmp.l\t#3,d7\n'),
    ('fill colour AH lost', '\tlsl.w\t#8,d0\n\tmove.b\t(a4),d0\n', '\tlsl.w\t#8,d0\n\tmove.b\t(a4),d0\n\tclr.w\td0\n'),
    ('fill tail lost', '\tmove.w\td1,d5\n\tlsr.w\t#2,d5\n\tand.w\t#3,d1\n', '\tmove.w\td1,d5\n\tlsr.w\t#2,d5\n\tmoveq\t#0,d1\n'),
    ('CS:[0] kept', '\tclr.w\t$7ffe(a0)\t\t; CS:[0]\n', '\n'),
    ('PUSH CS lost', '\tSTW\t-8,d7,+S\n', '\n'),
    ('left cut by tst', '\tsub.w\td2,d5\t\t\t; AX = xmin - x: SUB AX, DX; JLE\n\tble\t.nl\n',
     '\tsub.w\td2,d5\t\t\t; AX = xmin - x: SUB AX, DX; JLE\n\ttst.w\td5\n\tble\t.nl\n'),
    ('scratch not written', '\tmovea.l\tF_CSB(sp),a5\n\tadda.l\t#$8000-BUF,a5\n',
     '\tmovea.l\tF_ESC(sp),a5\n\tsuba.l\t#$1000,a5\n'),
    ('no overrun check', '\tbcs\t.u\\@\t\t\t; past the pixels left\n', ''),
    ('no run overrun check', '\tsub.w\td1,d3\n\tbcs\t.u\\@\n\tmove.b', '\tsub.w\td1,d3\n\tmove.b'),
    ('a control of no pixels drawn', '\tbcs\t.r\\@\n\tbeq\t.x\\@\n', '\tbcs\t.r\\@\n'),
    ('overrun BX not restored', '.u\\@:\tadd.w\td1,d3\n', '.u\\@:\n'),
    ('exit flags', '\tmove.w\t#4,F_FL(sp)\n', '\tmove.w\t#0,F_FL(sp)\n'),
    ('SP at a continuation', '\tsubq.w\t#6,d4\t\t\t; SP = BP - 6\n', '\tsubq.w\t#4,d4\n'),
    ('source unguarded', '.g:\tand.l\t#$ffff,d7\n\tjmp\trt_ems_ds\n', '.g:\tmoveq\t#0,d7\n\tbra\t.g0\n.g0:\n'
     '\tmove.w\tG_DS(a6),d7\n\tlsl.l\t#4,d7\n\tlea\t-$7fff(a6),a3\n\tsuba.l\td7,a3\n\trts\n'),
    ('skipped copy one byte short', '\tsuba.w\td6,a4\t\t\t; a copy: past its pixels\n',
     '\tsuba.w\td6,a4\t\t\t; a copy: past its pixels\n\taddq.l\t#1,a4\n'),
    ('skipped walk past the pixels left', '\tbcs\t.ex\t\t\t; past the pixels left\n', ''),
    ('skipped walk without its last AX', '\tmove.w\td6,d0\t\t\t; AX: the last control\'s pixels\n', ''),
    ('exact walk without AX', '\tmove.w\td7,d0\t\t\t; AX\n\tbtst', '\tbtst'),
    ('exact walk run as a copy', '\tbne\t.swr\n', ''),
    ('short copy one byte short', '\tjmp\t.x\\@(pc,d1.w*2)\n\tmove.b\t-(a4),-(a5)\n',
     '\tjmp\t.x\\@+2(pc,d1.w*2)\n\tmove.b\t-(a4),-(a5)\n'),
    ('short fill one byte short', '\tjmp\t.x\\@(pc,d1.w*2)\n\tmove.b\td0,-(a5)\n',
     '\tjmp\t.x\\@+2(pc,d1.w*2)\n\tmove.b\td0,-(a5)\n'),
    ('mark skipped', '\tbeq.s\t.n\\@\n\tbsr\tmark\n', '\tbra.s\t.n\\@\n\tbsr\tmark\n'),
    ('DI past 64 KiB kept', '\tbcc.s\t.in\\@\n\tbne\tu_cont', '\tbcc.s\t.in\\@\n\tbra.s\t.in\\@'),
    ('DI at 64 KiB refused', '\tbcc.s\t.in\\@\n\tbne\tu_cont', '\tbcc.s\t.in\\@\n\tbra\tu_cont'),
    ('unguarded count', '\tbcs\t.g1\t\t\t; the count\'s 2 bytes\n', '\n'),
    ('unguarded clipped count', '\tcmpa.l\td4,a0\n\tbcs\t.g1\n\tmoveq', '\tcmpa.l\td4,a0\n\tmoveq'),
    ('unguarded record', '\tbcs\t.g\t\t\t; 2 + 4 + n bytes\n', '\n'),
    ('unguarded clipped record', '\tbcs\t.g2\t\t\t; 2 + 4 + n bytes\n', '\n'),
    ('unguarded coded record', '\tbcs\t.g\t\t\t; 2 + 4 + 2n bytes at most\n', '\n'),
    ('decline after a write', 'img_decline:\n\tlea\tLOC(sp),sp\n',
     'img_decline:\n\tmovea.l\tF_CSB(sp),a0\n\tmove.w\t#1,$7ffe-$1b4(a0)\n\tlea\tLOC(sp),sp\n'),
)

# the driver's variables: each wrong by a word
DRIVER_PLANTS = {
    'tm': (('x one word off', 'CS_X\tequ\t$1a4', 'CS_X\tequ\t$1a6'),),
    'stm': (('x one word off', 'CS_X\tequ\t$6c6', 'CS_X\tequ\t$6c8'),
            ('descriptor copy one word off', 'CS_DESC\tequ\t$6ca', 'CS_DESC\tequ\t$6cc'),
            ('cut one word off', 'CS_CUT\tequ\t$6d6', 'CS_CUT\tequ\t$6d4'),
            ('scratch one word off', 'BUF\tequ\t$582', 'BUF\tequ\t$584'),
            ('SP below BP as TM.DRV', 'SP_ROW\tequ\t6', 'SP_ROW\tequ\t10')),
}

STUBS = dict(D.STUB_AT, rt_vram_mark=D.STUB + 4 * len(D.STUB_AT))


def native_binary(work: Path, text: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in STUBS.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${DRV.cs:x},d6', f'\tjsr\t{DRV.service}',
            '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'native.bin')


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
        return got, word, writes, m.gread(0, D.X.RAM), info, harness
    finally:
        D.U.uc.uc_close(m.e.h)


def case(binary, ram, regs, want, label, code, seed=7) -> int:
    """want: None (declined), 1 (the RETF) or (d7, pass) for a loop head's pass."""
    expected = None
    if want is not None:
        d7, passes = (1, 0) if want == 1 else want
        if d7 == 1:
            expected = O.run(ram, regs, DRV.resume, limit=20_000_000)
        else:
            head = (DRV.cs, DRV.heads[d7])
            expected = O.run(ram, regs, DRV.resume, limit=20_000_000, returns=(head,), skip={head: passes})
            assert expected['at'] == head, (label, 'the original never reached', want)
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info, harness = native(binary, ram, regs, mode, seed)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info['stop'], info['err'])
        assert info['a7'] == D.STACK - 0x100, (label, mode, 'native stack')
        d7 = info['d7.l']
        if want is None:
            assert d7 == 0, (label, mode, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, 'registers changed')
            entry = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry, (label, 'flags changed')
            assert after == bytes(ram), (label, mode, 'memory changed')
            assert all(c[0] == 'rt_ems_ds' for c in info['ems']), (label, info['ems'])
            assert not info['vram'], (label, 'marked')
            count += 1
            continue
        want_d7 = 1 if want == 1 else want[0]
        assert d7 == want_d7, (label, mode, 'resume', d7, want)
        stop = DRV.resume if want_d7 == 1 else (DRV.cs, DRV.heads[want_d7])
        got.update(cs=stop[0], ip=stop[1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after, marks=O.marked(info['vram']))
        errors = O.compare(expected, actual, STATUS if want_d7 == 1 else (), code)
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
        assert all(c[0] == 'rt_ems_ds' for c in info['ems']), (label, info['ems'])
        count += 1
    return count


def word(ram, a):
    return ram[a] | ram[a + 1] << 8


def put(ram, a, v):
    ram[a] = v & 0xff
    ram[a + 1] = v >> 8 & 0xff


def lit(x, y, pixels):
    return [len(pixels) << 1, x & 0xffff, y & 0xffff], bytes(pixels)


def coded(x, y, tokens, n=None):
    """tokens: ('c', bytes) copies or ('r', length, colour) runs."""
    data, total = bytearray(), 0
    split = []
    for t in tokens:                # a control holds 127 pixels at most
        if t[0] == 'c' and len(t[1]) > 127:
            split += [('c', t[1][k:k + 127]) for k in range(0, len(t[1]), 127)]
        elif t[0] == 'r' and t[1] > 127:
            split += [('r', min(127, t[1] - k), t[2]) for k in range(0, t[1], 127)]
        else:
            split.append(t)
    for t in split:
        if t[0] == 'c':
            data += bytes([len(t[1]) << 1]) + t[1]
            total += len(t[1])
        else:
            data += bytes([t[1] << 1 | 1, t[2]])
            total += t[1]
    return [(n if n is not None else total) << 1 | 1, x & 0xffff, y & 0xffff], bytes(data)


def pix(n, seed):
    r = random.Random(seed)
    return bytes(r.randrange(256) for _ in range(n))


class Synthetic:
    """Images on a recorded entry: its stack frame, descriptor, row table and the driver kept."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs
        ss, bp = regs['ss'], regs['bp']
        self.frame = ss * 16 + bp
        self.desc = regs['ds'] * 16 + word(ram, self.frame + 6)
        self.es = word(ram, self.desc)
        self.tab = word(ram, self.desc + 2)

    def build(self, records, *, x=40, y=30, clip=(0, 0, 319, 199), es=None, index=0, at=(0xE000, 0x0100),
              extents=None, count=None, regs=None, table=None, tf=False, bp=None):
        ram = bytearray(self.ram)
        r = dict(self.regs)
        es = self.es if es is None else es
        for k, v in enumerate((es, self.tab, *clip)):
            put(ram, self.desc + 2 * k, v)
        put(ram, self.frame + 8, x)
        put(ram, self.frame + 10, y)
        put(ram, self.frame + 16, index)
        for row in range(200):              # the row table: 320 bytes a row
            put(ram, r['ss'] * 16 + ((self.tab + 2 * row) & 0xffff), 320 * row if table is None else table(row))
        body = bytearray()
        for header, data in records:
            for w in header:
                body += bytes([w & 0xff, w >> 8])
            body += data
        body += b'\0\0'
        if extents is None:
            extents = (0, 0, 0, 0)          # all inside: unclipped
        img = bytearray()
        for w in extents:
            img += bytes([w & 0xff, w >> 8 & 0xff])
        img += body
        lo = at[0] * 16 + at[1]
        head = 4 + 4 * (index + 1)          # a size dword, then the offsets
        offs = bytearray(4) + b''.join(((head if k == index else 0).to_bytes(4, 'little'))
                                       for k in range(index + 1))
        put(offs, 4, count if count is not None else head)   # [si+4] bounds the index
        data = offs + img
        ram[lo:lo + len(data)] = data
        if DRV.resolver:                    # the memory callback's DX:AX
            r.update(ax=at[1], dx=at[0])
        else:                               # LDS SI, [bp+0Ch]
            put(ram, self.frame + 12, at[1])
            put(ram, self.frame + 14, at[0])
        r.update(flags=r['flags'] | (0x100 if tf else 0))
        if bp is not None:
            r['bp'] = bp
        r.update(regs or {})
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(b: Synthetic):
    """(label, ram, regs, want)."""
    out = []
    L = lambda label, want, records, **k: out.append((label, *b.build(records, **k), want))
    run16 = ('r', 40, 0x5A)
    # unclipped
    L('literal rows', 1, [lit(0, k, pix(13 + 7 * k, k)) for k in range(6)])
    L('literal long and short', 1, [lit(3, 0, pix(1, 1)), lit(0, 1, pix(320, 2)), lit(5, 2, pix(17, 3)),
                                     lit(6, 3, pix(2, 4)), lit(7, 4, pix(16, 5)), lit(8, 5, pix(15, 6))])
    L('coded rows', 1, [coded(k, k, [('c', pix(3 + k, k)), run16, ('r', 1, 7), ('c', pix(1, 9)),
                                      ('r', 2 + k, 0x11), ('c', pix(20 + k, k + 40))]) for k in range(8)])
    L('coded only runs', 1, [coded(0, k, [('r', 1 + k * 9, k + 1)] * 3) for k in range(10)])
    L('mixed', 1, [lit(0, 0, pix(10, 1)), coded(2, 1, [('c', pix(5, 2)), ('r', 30, 3)]), lit(4, 2, pix(1, 3))])
    L('no records', 1, [])
    L('full screen', 1, [coded(0, k, [('c', pix(37, k)), ('r', 120, k), ('c', pix(83, k + 1)), ('r', 80, k + 2)])
                         for k in range(200)], x=0, y=0)
    L('destination not A000h', 1, [lit(0, k, pix(30, k)) for k in range(4)] +
      [coded(1, 5, [('r', 20, 4), ('c', pix(9, 3))])], es=0x9458)
    L('destination A000h', 1, [lit(0, k, pix(30, k)) for k in range(4)] +
      [coded(1, 5, [('r', 20, 4), ('c', pix(9, 3))])], es=0xA000)
    L('destination across the frame start', 1, [lit(0, k, pix(300, k)) for k in range(0, 200, 6)] +
      [coded(1, 103, [('r', 200, 4), ('c', pix(90, 3))])], es=0x9F00, x=0, y=0)
    L('destination across the frame end', 1, [lit(0, k, pix(300, k)) for k in range(0, 200, 9)],
      es=0xA061, x=0, y=0)        # its last rows past AF9FFh, below B0000h
    # the image under its destination: its pixels at 6000:0116h copied to 0118h, the
    # first two (0) repeated over the rest and the terminator
    L('destination 2 bytes past the source', 1, [lit(0x118, 0, b'\0\0' + pix(38, 1))],
      es=0x6000, at=(0x6000, 0x0100), x=0, y=0)
    L('across an EMS page', 1, [lit(0, k, pix(300, k)) for k in range(60)] +
      [coded(0, 60 + k, [('c', pix(150, k)), ('r', 150, k)]) for k in range(10)], at=(0xE000, 0x3F00))
    # small records across an EMS page's end: a count, a header and pixels at each
    # place across it, unclipped and clipped
    small = [lit(0, k, pix(1 + k % 5, k)) if k % 3 else coded(0, k, [('r', 1 + k % 4, k), ('c', pix(2, k))])
             for k in range(90)]
    for d in range(6):
        L(f'small records across an EMS page +{d}', 1, small, at=(0xE000, 0x3F40 + d), x=0, y=0)
        L(f'clipped small records across an EMS page +{d}', 1, small, at=(0xE000, 0x3F40 + d), x=0, y=0,
          extents=(400, 0, 0, 0), clip=(0, 0, 319, 199))
    L('index past the table', 1, [lit(0, 0, pix(4, 1))], index=1, count=8)
    L('index equal', 1, [lit(0, 0, pix(4, 1))], index=0, count=4)
    # unclipped continuations
    L('DI to 64 KiB exactly', 1, [lit(0, 0, pix(4, 1)), lit(0, 199, pix(16, 2))],
      table=lambda r: 0xFFF0 if r == 199 else 320 * r, x=0, y=0)
    L('DI past 64 KiB', (2, 1), [lit(0, 0, pix(4, 1)), lit(0, 199, pix(300, 2)), lit(0, 1, pix(3, 3))],
      table=lambda r: 0xFF00 if r == 199 else 320 * r, x=0, y=0)
    L('a control of no pixels', (3, 1), [coded(0, 0, [('c', pix(3, 1)), ('c', b''), ('r', 5, 2)], n=8)])
    L('a control past its record', (3, 1), [coded(0, 0, [('r', 3, 1), ('r', 9, 2)], n=6)])
    L('a copy past its record', (3, 1), [coded(0, 0, [('c', pix(3, 1)), ('c', pix(9, 2))], n=6)])
    # clipped: extents outside the window
    clip = dict(extents=(400, 0, 0, 0), clip=(20, 10, 100, 60))
    L('clipped literal', 1, [lit(k * 5, k * 7, pix(40 + k, k)) for k in range(12)], x=0, y=0, **clip)
    L('clipped skips', 1, [lit(0, 5, pix(10, 1)), lit(0, 61, pix(10, 2)), lit(101, 20, pix(10, 3)),
                           lit(0, 20, pix(20, 4)), lit(0, 21, pix(21, 5)), lit(100, 22, pix(9, 6))],
      x=0, y=0, **clip)
    L('clipped coded whole', 1, [coded(30, 20 + k, [('c', pix(5, k)), ('r', 17, k), ('c', pix(18, k))])
                                 for k in range(5)], x=0, y=0, **clip)
    L('clipped coded cut', 1, [coded(10, 20, [('c', pix(15, 1)), ('r', 20, 2), ('c', pix(6, 3))]),
                               coded(80, 21, [('r', 25, 4), ('c', pix(20, 5))]),
                               coded(5, 22, [('c', pix(120, 6)), ('r', 10, 7)]),
                               coded(50, 23, [('r', 3, 8)])], x=0, y=0, **clip)
    L('clipped coded skipped', 1, [coded(0, 5, [('c', pix(4, 1)), ('r', 6, 2)]),
                                   coded(101, 30, [('r', 6, 2), ('c', pix(4, 1))]),
                                   coded(0, 30, [('c', pix(10, 1)), ('r', 9, 2)]),
                                   coded(40, 30, [('r', 2, 3)])], x=0, y=0, **clip)
    L('clipped negative x', 1, [lit(-30, 25, pix(80, 1)), coded(-50, 26, [('c', pix(60, 2)), ('r', 40, 3)])],
      x=0, y=0, **clip)
    L('clipped no records', 1, [], **clip)
    # x + n - 1 past 32767: SUB AX, DX's JLE on xmin - x overflowing (no left cut)
    L('left cut overflowing', 1, [lit(30000, 20, pix(5000, 1))], x=0, y=0,
      clip=(-32000 & 0xffff, 10, 30100, 60), extents=(0, 0, 100, 0))
    # clipped continuations
    L('cut past the scratch', (5, 1), [lit(30, 20, pix(5, 1)), coded(0, 21, [('r', 300, 1), ('c', pix(100, 2))])],
      x=0, y=0, **clip)
    L('a skipped control past its record', (7, 1),
      [coded(0, 5, [('r', 3, 1), ('r', 9, 2)], n=6)], x=0, y=0, **clip)
    L('a skipped copy past its record', (7, 1),
      [coded(0, 5, [('c', pix(3, 1)), ('c', pix(9, 2))], n=6)], x=0, y=0, **clip)
    L('a skipped control of no pixels', (7, 1),
      [coded(0, 5, [('r', 3, 1), ('c', b''), ('r', 5, 2)], n=8)], x=0, y=0, **clip)
    L('a drawn copy past its record', (6, 1),
      [coded(30, 20, [('c', pix(3, 1)), ('c', pix(9, 2))], n=6)], x=0, y=0, **clip)
    L('a drawn run past its record', (6, 1),
      [coded(30, 20, [('c', pix(3, 1)), ('r', 9, 2)], n=6)], x=0, y=0, **clip)
    # AX at the continuation: the skipped record's last control's pixels
    L('a skipped record, then a row past 64 KiB', (5, 1),
      [coded(0, 5, [('c', pix(3, 1)), ('r', 4, 2)]), lit(0, 20, pix(300, 3))],
      table=lambda r: 0xFFE0 if r == 20 else 320 * r, x=0, y=0, **clip)
    L('a drawn control of no pixels', (6, 1),
      [coded(30, 20, [('c', pix(3, 1)), ('c', b''), ('r', 5, 2)], n=8)], x=0, y=0, **clip)
    L('a cut control past its record', (8, 1),
      [coded(10, 20, [('r', 3, 1), ('r', 30, 2)], n=20)], x=0, y=0, **clip)
    # declines
    L('TF', None, [lit(0, 0, pix(4, 1))], tf=True)
    if DRV.resolver:
        L('resolver failed', None, [lit(0, 0, pix(4, 1))], regs=dict(dx=0))
    else:                   # DX is no argument here: the image is drawn
        L('DX 0', 1, [lit(0, 0, pix(4, 1))], regs=dict(dx=0))
    L('destination in the EMS frame', None, [lit(0, 0, pix(4, 1))], es=0xE000)
    L(f'SP not BP - {DRV.sp_row}', None, [lit(0, 0, pix(4, 1))],
      regs=dict(sp=(b.regs['bp'] - DRV.sp_row - 2) & 0xffff))
    return [c for c in out if c is not None]


def recorded():
    out = []
    for m in DRV.milestones:
        trace = RUNS / f'native-{DRV.tag}-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py {DRV.tag} {DRV.target} 1,20,100 '
                                 f'--milestones {",".join(DRV.milestones)})')
            ram, regs = O.load_entry(s)
            assert (regs['cs'], regs['ip']) == (DRV.cs, DRV.ip), (s, hex(regs['cs']), hex(regs['ip']))
            out.append((f'{m} entry{k}', ram, regs))
    return out


def code_set():
    from translator import emit
    import m68k_blocks as B
    return O.code_addresses(emit.Program(), B.SEG0)


def check(text: str, entries, code) -> int:
    with tempfile.TemporaryDirectory() as t:
        binary = native_binary(Path(t), text)
        n = 0
        for label, ram, regs in entries:
            n += case(binary, ram, regs, 1, label, code)
        base = Synthetic(*entries[0][1:])
        for label, ram, regs, want in synthetic_cases(base):
            t0 = time.monotonic()
            n += case(binary, ram, regs, want, label, code)
            if VERBOSE:
                print(f'  {label}: {time.monotonic() - t0:.1f} s', flush=True)
        return n


def main() -> int:
    global DRV
    only = sys.argv[sys.argv.index('--driver') + 1] if '--driver' in sys.argv else None
    code = code_set()
    missed = []
    for key, drv in DRIVERS.items():
        if only and key != only:
            continue
        DRV = drv
        entries = recorded()
        text = drv.text()
        n = check(text, entries, code)      # the clean native first: a plant counts only after it
        print(f'image-draw {drv.name}: {n} runs ({len(entries)} recorded entries, both EMS modes) ok',
              flush=True)
        if '--sabotage' not in sys.argv:
            continue
        for name, old, new in PLANTS + DRIVER_PLANTS[key]:
            assert text.count(old) == 1, (drv.name, name, text.count(old))
            try:
                check(text.replace(old, new), entries, code)
            except AssertionError as e:
                print(f'plant {drv.name} {name}: caught ({str(e)[:120]})', flush=True)
                continue
            missed.append(f'{drv.name} {name}')
            print(f'plant {drv.name} {name}: MISSED')
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
