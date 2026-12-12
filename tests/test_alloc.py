#!/usr/bin/env python3
"""The block allocator's walk (annotations/hle.csv service alloc_scan, WC2.EXE+162F4 to
the RETF +165AC, src/runtime/compute_alloc.s) against the original x86.

Each case: the original under tools/compute_oracle.py from the loop head (+162F4) to
the RETF, the helper WC2.EXE+56E50 reached through its stub's far jump as the game
reaches it; the native in the 68k harness under both EMS harness modes;
compute_oracle.compare over all RAM, every register, the live status flags (AF is
undefined after the helper's AND) and the code and VRAM write-address sets. A declined
case must leave every register, flag and byte untouched (d7 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py alloc WC2.EXE+162f4 1,20,100,1000
--milestones m2; missing ones fail) and synthetic heaps on the first: a block taken
whole, none fitting (R 0 and not), splits (the last free descriptor shrinking or not
for each of its conditions, the table growing with its descriptors moved), the
rounding modes, a spare count whose shift is negative, L at E; declined: L past E, TF, the stub trapped
or jumping elsewhere, SP off the frame, SS at D001h, the heap reaching A0000h, below
0, or meeting the frame, DGROUP's heap words, the spares or the stub.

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
from translator.lower import LOADSEG  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = ROOT / 'src/runtime/compute_alloc.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_ALLOC_MILESTONES', 'm2').split(','))
HITS = 4
ENTRY, STOP = 0x162F4, 0x165AC
LIVE = tuple(f for f in STATUS if f != 'AF')     # the helper's AND AX, 0Fh leaves AF undefined
STUB = (0x195E + LOADSEG) * 16
BASE, LEN, START, SPARE = 0xDF50, 0xDF54, 0xDF58, 0xA92E

PLANTS = (
    ('used bit ignored', '\tbmi.s\t.pass\t\t\t; used\n', '\n'),
    ('size not masked', '\tmove.l\td6,d7\n\tand.l\t#$fffff,d7\n\tcmp.l\td7,d2\n',
     '\tmove.l\td6,d7\n\tcmp.l\td7,d2\n'),
    ('last size not masked', '\tmove.l\t-7(a1),d7\n\tand.l\t#$fffff,d7\n\tmove.l\td7,F_SIZE(a0)\n',
     '\tmove.l\t-7(a1),d7\n\tmove.l\td7,F_SIZE(a0)\n'),
    ('last P not written', '\tsubq.l\t#8,d7\n\tbsr\talloc_far\n\tmove.l\td6,F_P(a0)\n',
     '\tsubq.l\t#8,d7\n\tbsr\talloc_far\n'),
    ('found P not written', '.found:\tmove.l\td3,F_L(a0)\n\tmove.l\td7,F_SIZE(a0)\n\tmove.l\td3,d7\n\tbsr\talloc_far\n\tmove.l\td6,F_P(a0)\n',
     '.found:\tmove.l\td3,F_L(a0)\n\tmove.l\td7,F_SIZE(a0)\n\tmove.l\td3,d7\n\tbsr\talloc_far\n'),
    ('L past E not declined', '\tcmp.l\tF_L(a0),d2\n\tblt\talloc_decline', '\tcmp.l\tF_L(a0),d2'),
    ('K not written', '.kdone:\tmove.l\td2,F_K(a0)\n', '.kdone:\n'),
    ('last Q not written', '\tbsr\talloc_far\n\tmove.l\td6,F_Q(a0)\n\tbsr\talloc_les\n.kdone:',
     '\tbsr\talloc_far\n\tbsr\talloc_les\n.kdone:'),
    ('flags not set on a whole block', '\tor.l\td7,-7(a1)\n', '\n'),
    ('L not advanced', '.pass:\tsubq.l\t#8,a1\t\t\t; +1652F\n\taddq.l\t#8,d3', '.pass:\tsubq.l\t#8,a1\t\t\t; +1652F\n\taddq.l\t#4,d3'),
    ('spares not counted', '\taddq.w\t#1,D_SPARE(a3)\n', '\n'),
    ('spare shift unsigned', '\tlsl.w\t#3,d7\n\text.l\td7\n', '\tlsl.w\t#3,d7\n\tand.l\t#$ffff,d7\n'),
    ('table start kept', '\tsubq.l\t#8,D_START(a3)', '\tsubq.l\t#4,D_START(a3)'),
    ('descriptors not moved', '\tmove.l\t-15(a1),-7(a1)\n', '\n'),
    ('next size not shrunk', '\tsub.l\td2,-15(a1)\n', '\n'),
    ('no paragraph rounding', '\tandi.w\t#$fff0,d7\n', '\n'),
    ('BL not set', '\tmove.b\td7,d3\t\t\t; BL = DL of the argument\n', '\n'),
    ('CX not tracked', '.top:\tmove.w\tD_SPARE(a3),d7\n\tlsl.w\t#3,d7\n\text.l\td7\n\tmove.l\td0,d6\n\tsub.l\td7,d6\n\tmove.w\td6,d1\n',
     '.top:\tmove.w\tD_SPARE(a3),d7\n\tlsl.w\t#3,d7\n\text.l\td7\n\tmove.l\td0,d6\n\tsub.l\td7,d6\n'),
    ('return IP off', 'RET_IP\tequ\t$0ada', 'RET_IP\tequ\t$0adb'),
    ('SI not popped', '\tmovea.w\tF_SI(a0),a4\t\t; POP SI\n', '\n'),
    ('no stub check', '\tcmpi.b\t#$ea,-$20(a0)\n\tbne\talloc_decline\n\ttst.b\t-$21(a0)\n\tbne\talloc_decline\n'
     '\ttst.b\t-$22(a0)\n\tbne\talloc_decline\n', '\n'),
    ('no stub segment check', '\tcmp.w\t-$11(a0),d6\n\tbne\talloc_decline\n', '\n'),
    ('no frame check', '\tbsr\talloc_meet\t\t; the frame and the helper\'s stack words\n\tbcs\talloc_decline\n', '\n'),
    ('no TF decline', '\ttst.b\tG_TF(a6)\n\tbne\talloc_decline\n', '\n'),
)


def native_binary(work: Path, text: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${0x15AD + LOADSEG:x},d6', '\tjsr\trt_hle_alloc_scan', '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / 'alloc.bin')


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


def case(binary, ram, regs, handled, label, code, seed=7) -> int:
    assert regs['ip'] == ENTRY - (regs['cs'] - LOADSEG) * 16, (label, 'entry', hex(regs['ip']))
    stop = (regs['cs'], (regs['ip'] + STOP - ENTRY) & 0xffff)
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
        errors = O.compare(expected, actual, LIVE, code)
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


def put16(ram, a, v):
    ram[a] = v & 0xff
    ram[a + 1] = v >> 8 & 0xff


def put32(ram, a, v):
    put16(ram, a, v & 0xffff)
    put16(ram, a + 2, v >> 16 & 0xffff)


def get16(ram, a):
    return ram[a] | ram[a + 1] << 8


class Synthetic:
    """Heaps on a recorded entry: its stack, segments, code and helper kept."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs

    def build(self, descs, *, req, L=None, spares=0, si=0, R=0, F=0x80000000, base=0x60000, extra=0,
              start=None, regs=None, tf=False, stub=None, sp=None):
        """descs: (address, size and flags) from the table's start, which ends at E = base + len."""
        ram = bytearray(self.ram)
        r = dict(self.regs)
        r.update(regs or {})
        ds, ss, bp = r['ds'] * 16, r['ss'] * 16, r['bp']
        e = base + 0x1000 + extra
        first = e - 8 * len(descs) if start is None else start
        put32(ram, ds + BASE, base)
        put32(ram, ds + LEN, e - base)
        put32(ram, ds + START, first)
        put16(ram, ds + SPARE, spares)
        for k, (addr, word) in enumerate(descs):
            put32(ram, first + 8 * k, addr)
            put32(ram, first + 8 * k + 4, word)
        frame = lambda k: ss + ((bp + k) & 0xffff)
        put32(ram, frame(6), req)
        put32(ram, frame(-4), first if L is None else L)
        put32(ram, frame(-8), R)
        put32(ram, frame(-0x14), F)
        r['si'] = si
        r['sp'] = (bp - 0x1e) & 0xffff if sp is None else sp
        seg = get16(ram, STUB + 0x10) or 0x3000
        put16(ram, STUB + 0x10, seg)
        ram[STUB + 0x20:STUB + 0x25] = bytes([0xEA, 0, 0, seg & 0xff, seg >> 8]) if stub is None else stub
        r['flags'] = r['flags'] & ~0x100 | (0x100 if tf else 0)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(b: Synthetic):
    """(label, ram, regs, handled)."""
    out = []
    L = lambda label, handled, *a, **k: out.append((label, *b.build(*a, **k), handled))
    U = 0x80000000
    blocks = [(0x61000, U | 0x200), (0x61200, 0x40), (0x61240, 0x100), (0x61340, 0x800)]
    L('taken whole', True, blocks, req=0x100)
    L('none fits', True, blocks, req=0x900)
    L('none fits, R set', True, blocks, req=0x900, R=0x61235, si=2)
    L('size bits above 19', True, [(0x61000, 0x7ff00100), (0x61100, 0x100)], req=0x100)
    # split (n descriptors): the last one (E - 8) is tried when the spares are at most n,
    # given 8 bytes when free, ending at the table's start and larger than 8 (one more
    # spare); the table grows when the spares then exceed n
    for label, more, last in (
            ('split, the last descriptor shrinks', 0, None),
            ('split, the last descriptor used', 0, 'used'),
            ('split, the last descriptor 8 bytes', 0, 'eight'),
            ('split, the last descriptor apart', 0, 'apart'),
            ('split, the table full', -1, None),
            ('split, the table grows', 1, None),
            ('split, the table grows by many', 1, 'many')):
        descs = [(0x60000, U | 0x100), (0x60100, 0x400)]
        if last == 'many':
            descs = [(0x60000 + 0x10 * k, U | 0x10) for k in range(20)] + [(0x60140, 0x400)]
        n = len(descs) + 1
        start = 0x61000 - 8 * n
        size = 8 if last == 'eight' else 0x40
        addr = start - size - (0x10 if last == 'apart' else 0)
        descs.append((addr, (U if last == 'used' else 0) | size))
        L(label, True, descs, req=0x80, L=start + 8 * (n - 2), spares=n + more)
    for si in (1, 2, 3):
        L(f'rounding SI & 3 = {si}', True, [(0x61237, 0x100)], req=0x100, si=si)
        L(f'rounding SI & 3 = {si}, carry', True, [(0x6fffff, 0x100)], req=0x100, si=si | 0x10)
    L('R 0 taken', True, [(0, 0x100)], req=0x100, si=2)
    L('spare shift negative', True, [(0x60000, 0x400), (0x60400, 0x10)], req=0x10, spares=0x1001)
    L('L past E', False, blocks, req=0x100, L=0x60000 + 0x1000 + 8)
    L('L at E', True, blocks, req=0x100, L=0x60000 + 0x1000)
    L('TF', False, blocks, req=0x100, tf=True)
    L('stub trapped', False, blocks, req=0x100, stub=bytes([0xCD, 0x3F, 0, 0, 0]))
    seg = (lambda r: r[STUB + 0x10] | r[STUB + 0x11] << 8)(b.ram) or 0x3000
    L('stub not a far jump', False, blocks, req=0x100, stub=bytes([0x9A, 0, 0, seg & 0xff, seg >> 8]))
    L('stub to another offset', False, blocks, req=0x100, stub=bytes([0xEA, 0, 1, seg & 0xff, seg >> 8]))
    L('stub to another segment', False, blocks, req=0x100, stub=bytes([0xEA, 0, 0, 0x01, 0x30]))
    L('SP off the frame', False, blocks, req=0x100, sp=(b.regs['bp'] - 0x20) & 0xffff)
    L('SS D001h', False, blocks, req=0x100, regs=dict(ss=0xD001))
    L('heap reaching A0000h', False, blocks, req=0x100, base=0x9EFF8)
    L('heap below 0', False, [(0, 0x100)], req=0x100, base=-0x1000 & 0xffffffff, start=4)
    ss, ds, bp = b.regs['ss'] * 16, b.regs['ds'] * 16, b.regs['bp']
    for name, at in (('the frame', ss + bp - 0x28), ('the helper\'s stack words', ss + bp - 0x20),
                     ('the heap words', ds + START), ('the spares', ds + SPARE), ('the stub', STUB + 0x20)):
        L(f'meeting {name}', False, [(0x61000, U | 0x10)], req=0x100, base=(at - 0x1000 + 4) & ~3)
    return out


def recorded():
    out = []
    for m in MILESTONES:
        trace = RUNS / f'native-alloc-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py alloc WC2.EXE+{ENTRY:x} 1,20,100,1000 '
                                 f'--milestones {",".join(MILESTONES)})')
            ram, regs = O.load_entry(s)
            out.append((f'alloc {m} entry{k}', ram, regs))
    return out


def code_set():
    from translator import emit
    import m68k_blocks as B
    return O.code_addresses(emit.Program(), B.SEG0)


def check(text_: str, entries, code) -> int:
    n = 0
    with tempfile.TemporaryDirectory() as t:
        binary = native_binary(Path(t), text_)
        for label, ram, regs in entries:
            n += case(binary, ram, regs, True, label, code)
        base = Synthetic(*entries[0][1:])
        for label, ram, regs, handled in synthetic_cases(base):
            n += case(binary, ram, regs, handled, label, code)
    return n


def main() -> int:
    entries = recorded()
    code = code_set()
    src = SOURCE.read_text()
    n = check(src, entries, code)       # the clean native first: a plant counts only after it
    print(f'alloc: {n} runs ({len(entries)} recorded entries, both EMS modes) ok', flush=True)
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
