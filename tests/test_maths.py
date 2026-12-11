#!/usr/bin/env python3
"""The 3D maths module's divide and multiply natives (annotations/hle.csv services divide,
multiply: WC2.EXE+0E9B4 and +0EA42 to the POP BP before each RETF, src/runtime/
compute_maths.s, design.md D28) against the original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry to its
RETF, every status flag compared; the native in the 68k harness under both EMS harness
modes; compute_oracle.compare over all RAM, every register and the code write-address
set. A declined case must leave every register, flag and byte untouched (d7 0).

Entries: the recorded ones (tools/native_entries.py divide WC2.EXE+E9B4 1,20,100 and
multiply WC2.EXE+EA42 1,20,100 --milestones m4; missing ones fail), and on them
argument pairs: 0, 1, -1, 7FFFFFFFh, 80000000h, FFh, 100h, 1000000h and neighbours in
every sign, quotients past 32 bits, and seeded random ones (small, large, mixed);
declined: TF, SS at D001h or above, SP below 8 or above FFF4h, the pushes in the
module's code, the divide's b = 0.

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

SOURCE = ROOT / 'src/runtime/compute_maths.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_MATHS_MILESTONES', 'm4').split(','))
HITS = 3
RANDOM = int(os.environ.get('WC2_MATHS_RANDOM', '300'))
END = {'divide': 0x92, 'multiply': 0x101}     # CS:0000 to the RETF's end (compute_maths.s)
ROUTINES = {             # service: (entry, RETF), module offsets
    'divide': (0x0E9B4, 0x0EA41),
    'multiply': (0x0EA42, 0x0EAB0),
}

PLANTS = (
    ('divide', 'no TF decline', 'mx_entry:\n\ttst.b\tG_TF(a6)\n\tbne.s\t.bad\n', 'mx_entry:\n'),
    ('divide', 'no SS decline', '\tcmp.w\t#$d001,G_SS(a6)\n\tbcc.s\t.bad\n', ''),
    ('divide', 'no low SP decline', '\tcmp.w\t#$7ff7,d4\t\t; SP 8 or above (d4 = 7FFFh - SP)\n\tbgt.s\t.bad\n', ''),
    ('divide', 'no high SP decline', '\tcmp.w\t#-$7ff5,d4\t\t; SP FFF4h or below\n\tblt.s\t.bad\n', ''),
    ('divide', 'no code check', '\tbcs.s\t.bad\t\t\t; SS:SP-8 to SP meets CS:0000 to the RETF\n', ''),
    ('divide', 'code check off by one', '\tbcs.s\t.bad\t\t\t; SS:SP-8 to SP meets CS:0000 to the RETF\n', '\tbls.s\t.bad\n'),
    ('divide', 'stack past the code always', '\tbcc.s\t.ok\t\t\t; the stack segment past the code\n', '\tbra.s\t.ok\n'),
    ('divide', 'stack past the code never', '\tbcc.s\t.ok\t\t\t; the stack segment past the code\n', '\tbra.s\t.bad\n'),
    ('divide', 'stack below the code always', '\tbls.s\t.ok\t\t\t; the stack segment below it\n', '\tbra.s\t.ok\n'),
    ('divide', 'stack below the code declined', '\tbls.s\t.ok\t\t\t; the stack segment below it\n', '\tbls.s\t.bad\n'),
    ('multiply', 'SP below CS:0000 declined', '\tbls.s\t.ok\t\t\t; SS:SP at or below CS:0000\n', '\tbra.s\t.bad\n'),
    ('multiply', 'SP below CS:0000 off by one', '\tbls.s\t.ok\t\t\t; SS:SP at or below CS:0000\n', '\tbcs.s\t.ok\n'),
    ('multiply', 'b read at a', '\tmove.l\t-11(a2,d4.w),d7\t\t; b\n', '\tmove.l\t-9(a2,d4.w),d7\n'),
    ('divide', 'BP not pushed', '\tmove.w\td6,1(a2,d4.w)\t\t; SS:SP-2: BP\n', ''),
    ('divide', 'SI not pushed', '\tmove.w\ta4,3(a2,d4.w)\t\t; SI\n', ''),
    ('divide', 'DI not pushed', '\tmove.w\ta5,5(a2,d4.w)\t\t; DI (MOVE clears the carry)\n', '\tandi.b\t#$fe,ccr\n'),
    ('divide', 'b = 0 handled', '\tbeq.s\t.no\t\t\t; b = 0\n', ''),
    ('divide', 'ES not set', '\tmove.w\td0,G_ES(a6)\t\t; ES n\n', ''),
    ('divide', 'CX n lost', '\tmove.w\td0,d1\t\t\t; a = 0: CX n (CH 0)\n', ''),
    ('divide', 'top byte not reduced', '\tcmp.l\td7,d4\n\tbcs.s\t.q\n', '\tbra.s\t.q\n'),
    ('divide', 'no fraction', '\tlsl.l\t#8,d6\t\t\t; |a| << 8: the low long\n', ''),
    ('divide', 'remainder lost', '\tmove.w\td4,d3\t\t\t; BX\n', ''),
    ('divide', 'one sign only', '\taddq.w\t#1,d0\n.b:\trts\n', '.b:\trts\n'),
    ('divide', 'NEG DX without the carry', '\taddx.w\td7,d6\t\t\t; ADC DX, 0\n', ''),
    ('divide', 'CMP 0, 1 flags', '\tmove.w\t#$09,G_FL(a6)\t\t; CMP 0, 1: CF SF\n', '\tmove.w\t#$01,G_FL(a6)\n'),
    ('divide', 'CMP AF', '\tmove.b\t#$fe,G_AF(a6)\t\t; 0 ^ 1 ^ FFh: AF\n', '\tmove.b\t#$ee,G_AF(a6)\n'),
    ('divide', 'CMP 2, 1 PF', '\tmove.b\t#1,G_PF(a6)\n', '\tmove.b\t#3,G_PF(a6)\n'),
    ('divide', 'NEG AF', '\teor.b\td6,d7\t\t\t; 0 ^ DX ^ the result: AF in bit 4\n', ''),
    ('divide', 'NEG PF', '\tmove.b\td6,G_PF(a6)\n', '\tmove.b\td7,G_PF(a6)\n'),
    ('multiply', 'AX pushed lost', '\tmove.w\td6,7(a2,d4.w)\t\t; SS:SP-8: PUSH AX\n', ''),
    ('multiply', 'CX lost', '\tswap\td1\t\t\t; CX: the second word\n', ''),
    ('multiply', 'BX lost', '\tmove.w\td6,d3\t\t\t; BX: the low word\n', ''),
    ('multiply', 'top byte lost', '\tor.l\td2,d6\t\t\t; bytes 1 to 4\n', ''),
)


def native_binary(work: Path, text: str, cs: int, service: str) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${cs:x},d6', f'\tjsr\trt_hle_{service}', '\tjmp\tT_END'] + body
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
    first, stop_at = ROUTINES[service]
    stop = (regs['cs'], (regs['ip'] + stop_at - first) & 0xffff)
    expected = O.run(ram, regs, stop, limit=100_000) if handled else None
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
        if any(isinstance(e, str) and e.startswith('flag') for e in errors):
            errors.append(('flags', hex(expected['flags']), hex(word)))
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


def build(ram0, regs0, a, b, *, regs=None, tf=False):
    ram = bytearray(ram0)
    r = dict(regs0)
    r.update(regs or {})
    ss, sp = r['ss'] * 16, r['sp']
    for k, v in enumerate((a & 0xffff, a >> 16 & 0xffff, b & 0xffff, b >> 16 & 0xffff)):
        put(ram, ss + ((sp + 4 + 2 * k) & 0xffff), v)
    r['flags'] = r['flags'] & ~0x100 | (0x100 if tf else 0)
    return O.CapturedRAM(bytes(ram), ram0.captured_bytes, ram0.holes), r


EDGES = (0, 1, 2, 0xFF, 0x100, 0x101, 0xFFFF, 0x10000, 0xFFFFFF, 0x1000000, 0x7FFFFFFF, 0x80000000,
         0x12345678, 0x00ABCDEF)


def pairs(service):
    out = []
    signed = lambda v: [v & 0xffffffff, -v & 0xffffffff]
    vals = sorted({w for v in EDGES for w in signed(v)})
    for a in vals:
        for b in vals:
            if service == 'divide' and b == 0:
                continue
            out.append((a, b))
    rnd = random.Random(48)
    for _ in range(RANDOM):
        kind = rnd.randrange(3)
        bits = (16, 32, 24)[kind]
        a = rnd.getrandbits(bits) * rnd.choice((1, -1))
        b = rnd.getrandbits(rnd.choice((8, 16, 31, 32))) * rnd.choice((1, -1)) or 1
        out.append((a & 0xffffffff, b & 0xffffffff))
    return out


def synthetic_cases(service, ram, regs):
    """(label, ram, regs, handled)."""
    out = [(f'a {a:08x} b {b:08x}', *build(ram, regs, a, b), True) for a, b in pairs(service)]
    cs, sp = regs['cs'], regs['sp']
    first = ROUTINES[service][0]
    seg_code = cs                                       # CS:0000 is the module's segment
    out.append(('TF', *build(ram, regs, 5, 3, tf=True), False))
    out.append(('SS D001h', *build(ram, regs, 5, 3, regs=dict(ss=0xD001)), False))
    out.append(('SP 7', *build(ram, regs, 5, 3, regs=dict(sp=7)), False))
    out.append(('SP FFF5h', *build(ram, regs, 5, 3, regs=dict(sp=0xFFF5)), False))
    out.append(('pushes in the module\'s code', *build(ram, regs, 5, 3, regs=dict(ss=seg_code, sp=0x40)), False))
    out.append(('pushes ending at CS:0000', *build(ram, regs, 5, 3, regs=dict(ss=seg_code - 1, sp=0x14)), False))
    end = END[service]                                  # CS:0000 to the RETF's end
    out.append(('SS at the code\'s end', *build(ram, regs, 5, 3, regs=dict(ss=seg_code + (end + 15) // 16, sp=8)), True))
    out.append(('SS 64 KB below the code', *build(ram, regs, 5, 3, regs=dict(ss=seg_code - 0x1000, sp=0xFFF4)), True))
    if service == 'multiply':                           # the arguments at CS:0004: the divide's code
        out.append(('SS:SP at CS:0000', *build(ram, regs, 5, 3, regs=dict(ss=seg_code - 0x100, sp=0x1000)), True))
    out.append(('pushes from the RETF\'s end', *build(ram, regs, 5, 3, regs=dict(ss=seg_code, sp=end + 8)), True))
    out.append(('pushes one byte into the code', *build(ram, regs, 5, 3, regs=dict(ss=seg_code, sp=end + 7)), False))
    if service == 'divide':
        out.append(('b = 0', *build(ram, regs, 5, 0), False))
        out.append(('b = 0, a = 0', *build(ram, regs, 0, 0), False))
    del first, sp
    return out


def recorded(service):
    out = []
    for m in MILESTONES:
        trace = RUNS / f'native-{service}-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py {service} '
                                 f'WC2.EXE+{ROUTINES[service][0]:x} 1,20,100 --milestones {",".join(MILESTONES)})')
            ram, regs = O.load_entry(s)
            out.append((f'{m} entry{k}', ram, regs))
    return out


def code_set():
    from translator import emit
    import m68k_blocks as B
    return O.code_addresses(emit.Program(), B.SEG0)


def check(text_: str, service, entries, code) -> int:
    n = 0
    with tempfile.TemporaryDirectory() as t:
        binary = native_binary(Path(t), text_, entries[0][2]['cs'], service)
        for label, ram, regs in entries:
            assert regs['cs'] == entries[0][2]['cs'], (label, 'CS')
            n += case(binary, service, ram, regs, True, label, code)
        for label, ram, regs, handled in synthetic_cases(service, *entries[1][1:]):
            n += case(binary, service, ram, regs, handled, label, code)
    return n


def main() -> int:
    code = code_set()
    src = SOURCE.read_text()
    entries = {s: recorded(s) for s in ROUTINES}
    for s in ROUTINES:              # the clean native first: a plant counts only after it
        n = check(src, s, entries[s], code)
        print(f'{s}: {n} runs ({len(entries[s])} recorded entries, both EMS modes) ok', flush=True)
    if '--sabotage' not in sys.argv:
        return 0
    missed = []
    for service, name, old, new in PLANTS:
        assert src.count(old) == 1, (name, src.count(old))
        try:
            check(src.replace(old, new), service, entries[service], code)
        except AssertionError as e:
            print(f'plant {name}: caught ({str(e)[:120]})', flush=True)
            continue
        missed.append(name)
        print(f'plant {name}: MISSED')
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
