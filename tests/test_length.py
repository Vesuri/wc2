#!/usr/bin/env python3
"""The 3D maths module's vector length native (annotations/hle.csv service length,
WC2.EXE+0EDBD to +0EE5A before its RETF +0EE5B, with the ratio lookup +0ECEE and the near
multiply +0ED8E it calls; src/runtime/compute_length.s, design.md D28) against the
original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry to its
RETF, every status flag compared; the native in the 68k harness under both EMS harness
modes; compute_oracle.compare over all RAM, every register and the code write-address
set. A declined case must leave every register, flag and byte untouched (d7 0).

Entries: the recorded ones (tools/native_entries.py length WC2.EXE+EDBD 1,20,100
--milestones m4; missing ones fail), and on them vectors poked at DS:[SS:[SP+4]]: every
order of the three components with ties, every sign, zeros, 80000000h, FFFFFFFFh, widths
from 4 to 31 bits and seeded random ones; the stack at SP 18 and FFFAh, the vector at
offset FFF4h and ending at SP-18; declined: TF, SS or DS at D001h or above, SP 17 and
FFFBh, the stack in the module's code or the tables, the vector meeting the stack or at
offset FFF5h, a tree that never ends; with the result table poked to 0 and to 1 (the
second ratio's zero path and its divisor's DI, which the game's tables never reach).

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

SOURCE = ROOT / 'src/runtime/compute_length.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_LENGTH_MILESTONES', 'm4').split(','))
HITS = 3
RANDOM = int(os.environ.get('WC2_LENGTH_RANDOM', '300'))
ROUTINES = {             # service: (entry, RETF), module offsets
    'length': (0x0EDBD, 0x0EE5B),
}
T_LEFT, T_OUT = 0x0E96, 0x0FFE
T_COUNT = (0x10B0 - T_OUT) // 2      # the results, DS:[0FFEh] to the zero's [10B0h]
SERVICE = 'length'

PLANTS = (
    ('no TF decline', '\ttst.b\tG_TF(a6)\n\tbne\t.no\n', ''),
    ('no SP low decline', '\tcmp.w\t#FRAME,d7\n\tbcs\t.bad\n', ''),
    ('no SP high decline', '\tcmp.w\t#$fffa,d7\n\tbhi\t.bad\n', ''),
    ('no SS decline', '\tcmp.w\t#$d001,d1\n\tbcc\t.bad\n', ''),
    ('no code check', '\tbhi\t.bad\t\t\t; meets the code\n', '\n'),
    ('no DS decline', '\tcmp.w\t#$d001,d2\n\tbcc\t.bad\n', ''),
    ('no table check', '\tbhi\t.bad\t\t\t; meets the tables\n', '\n'),
    ('no offset limit', '\tcmp.w\t#$fff4,d3\n\tbhi\t.bad\n', ''),
    ('no vector check', '\tbhi\t.bad\t\t\t; meets the stack\n', '\n'),
    ('X kept signed', '\tbpl.s\t.x\n', '\tbra.s\t.x\n'),
    ('Z kept signed', '\tbpl.s\t.z\n', '\tbra.s\t.z\n'),
    ('X over Y on a tie', '\tbls.s\t.ylarger\n', '\tbcs.s\t.ylarger\n'),
    ('Z over X on a tie', '\tcmp.l\td0,d2\n\tbhi.s\t.zmax\n', '\tcmp.l\td0,d2\n\tbcc.s\t.zmax\n'),
    ('A and B swapped', '\tmove.l\td0,d5\n\tmovea.l\td2,a5\n', '\tmove.l\td2,d5\n\tmovea.l\td0,a5\n'),
    ('return A', '\tmove.w\t#$0477,d3\n', '\tmove.w\t#$0478,d3\n'),
    ('return C', '\tmove.w\t#$0497,d3\n', '\tmove.w\t#$0485,d3\n'),
    ('ES from a zero', '\ttst.w\td2\n\tbmi.s\t.k2\n', ''),
    ('ES first kept', '\tbmi.s\t.k1\n\tmovea.w\td2,a0\n', '\tbmi.s\t.k1\n'),
    ('m1 truncated', '\tor.l\td1,d4\t\t\t; m1: bytes 1 to 4\n', '\n'),
    ('result truncated', '\tor.l\td1,d7\t\t\t; DX:AX\n', '\n'),
    ('first low word', "\tmovea.w\td6,a5\t\t\t; the first product's low word\n", '\tsuba.l\ta5,a5\n'),
    ('no offset push', "\tmove.w\td3,17(a2,d4.w)\t\t; SP-18 the vector's offset\n", ''),
    ('04A3h', '\tmove.w\t#$04a3,d2\n', '\tmove.w\t#$04a4,d2\n'),
    ('04A8h', '\tmove.w\t#$04a8,d7\n', '\tmove.w\t#$04a9,d7\n'),
    ('BP not converted', '\tmove.w\td5,d7\n\teori.w\t#$7fff,d7\n', '\tmove.w\td5,d7\n'),
    ('CX', '\tmove.w\td6,d1\t\t\t; CX\n', ''),
    ('ES not set', '\tmove.w\td7,G_ES(a6)\n', ''),
    ('ES base', "\tsuba.w\td7,a1\t\t\t; ES's base\n", ''),
    ('flags lost', '\tmove.w\t#$04,G_FL(a6)\t\t; ZF\n', ''),
    ('PF', '\tclr.b\tG_PF(a6)\t\t; PF: the result byte 0\n', ''),
    ('no step limit', '\tdbf\td1,.step\n', '\tbra\t.step\n'),
    ('no DI shift', '\tcmp.l\t#$ffff,d5\n\tbhi.s\t.down\t\t\t; DI not 0\n', ''),
    ('no 8-shift cap', '\tcmp.w\td7,d6\n\tbls.s\t.up1\n', '\tbra.s\t.up1\n'),
    ('one shift short', '\tadd.w\t#32,d6\t\t\t; the shifts\n', '\tadd.w\t#31,d6\t\t\t; the shifts\n'),
    ('no SHR AX', '\tlsr.w\td7,d4\t\t\t; SHR AX, CL\n', '\ttst.w\td4\n'),
    ('root side swapped', '\tbcs.s\t.rl\n', '\tbcc.s\t.rl\n'),
    ('JA not JAE', '\tbcc.s\t.next\t\t\t; JAE\n', '\tbhi.s\t.next\t\t\t; JAE\n'),
    ('zero ES', '\tmoveq\t#-1,d2\t\t\t; ES kept\n', '\tmoveq\t#0,d2\n'),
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


def build(ram0, regs0, *, regs=None, tf=False, pokes=()):
    ram = bytearray(ram0)
    r = dict(regs0)
    r.update(regs or {})
    for a, v, size in pokes:
        if size == 1:
            ram[a] = v
        else:
            put(ram, a, v)
    r['flags'] = r['flags'] & ~0x100 | (0x100 if tf else 0)
    return O.CapturedRAM(bytes(ram), ram0.captured_bytes, ram0.holes), r


def put(ram, a, v):
    ram[a] = v & 0xff
    ram[a + 1] = v >> 8 & 0xff


def build(ram0, regs0, *, regs=None, tf=False, pokes=()):
    ram = bytearray(ram0)
    r = dict(regs0)
    r.update(regs or {})
    for a, v, size in pokes:
        if size == 1:
            ram[a] = v
        elif size == 2:
            put(ram, a, v)
        else:
            put(ram, a, v & 0xffff)
            put(ram, a + 2, v >> 16)
    r['flags'] = r['flags'] & ~0x100 | (0x100 if tf else 0)
    return O.CapturedRAM(bytes(ram), ram0.captured_bytes, ram0.holes), r


def arg(ram, regs):
    a = regs['ss'] * 16 + regs['sp'] + 4
    return ram[a] | ram[a + 1] << 8


def vector(ds, off, v):
    return tuple((ds * 16 + off + 4 * k, x & 0xffffffff, 4) for k, x in enumerate(v))


def vectors():
    out = []
    mags = (0, 1, 0x7F, 0x100, 0x1234, 0xFFFF, 0x10000, 0x123456, 0x7FFFFFFF)
    for x, y, z in ((3, 2, 1), (3, 1, 2), (2, 3, 1), (1, 3, 2), (2, 1, 3), (1, 2, 3),
                    (2, 2, 1), (2, 1, 2), (1, 2, 2), (2, 2, 2), (1, 0, 0), (0, 1, 0), (0, 0, 1)):
        for m in (1, 0x80, 0x5000, 0x123456, 0x2000000):
            for sx, sy, sz in ((1, 1, 1), (-1, 1, 1), (1, -1, 1), (1, 1, -1), (-1, -1, -1)):
                out.append((sx * x * m, sy * y * m, sz * z * m))
    out += [(a, b, c) for a in mags for b in mags[::2] for c in mags[1::3]]
    out += [(0, 0, 0), (-0x80000000, 0, 0), (0, -0x80000000, 5), (-1, -1, -1), (-0x80000000,) * 3,
            (0x7FFFFFFF, 0x7FFFFFFF, 0x7FFFFFFF), (0xFFFF, 0x10000, 0xFFFF)]
    rnd = random.Random(51)
    for _ in range(RANDOM):
        out.append(tuple(rnd.getrandbits(rnd.choice((4, 8, 12, 16, 20, 24, 28, 31))) *
                         rnd.choice((1, -1)) for _ in range(3)))
    return out


def synthetic_cases(service, ram, regs):
    """(label, ram, regs, handled)."""
    ds, ss, cs, sp = regs['ds'], regs['ss'], regs['cs'], regs['sp']
    off = arg(ram, regs)
    out = []
    for v in vectors():
        out.append((f'{v[0] & 0xffffffff:08x} {v[1] & 0xffffffff:08x} {v[2] & 0xffffffff:08x}',
                    *build(ram, regs, pokes=vector(ds, off, v)), True))
    walk = (0x100, 0, 0x80)                         # one walk from the root

    def at(ss_, sp_, off_=off, v=walk, more=()):
        return ((ss_ * 16 + sp_ + 4, off_, 2),) + vector(ds, off_, v) + tuple(more)
    loop = ((ds * 16 + T_LEFT + 2 * 0x2a, 1, 1), (ds * 16 + T_LEFT + 2 * 0x2a + 1, 1, 1),
            (ds * 16 + T_LEFT + 2, 1, 1), (ds * 16 + T_LEFT + 3, 1, 1))
    out += [('TF', *build(ram, regs, tf=True, pokes=at(ss, sp)), False),
            ('SS D001h', *build(ram, regs, regs=dict(ss=0xD001), pokes=at(0xD001, sp)), False),
            ('DS D001h', *build(ram, regs, regs=dict(ds=0xD001), pokes=(
                (ss * 16 + sp + 4, 0x100, 2),)), False),
            ('SP 17', *build(ram, regs, regs=dict(sp=17), pokes=at(ss, 17)), False),
            ('SP 18', *build(ram, regs, regs=dict(sp=18), pokes=at(ss, 18)), True),
            ('SP FFFAh', *build(ram, regs, regs=dict(sp=0xFFFA), pokes=at(ss, 0xFFFA)), True),
            ('SP FFFBh', *build(ram, regs, regs=dict(sp=0xFFFB), pokes=at(ss, 0xFFFB)), False),
            ('stack in the code', *build(ram, regs, regs=dict(ss=cs, sp=0x200), pokes=at(cs, 0x200)), False),
            ('stack in the tables', *build(ram, regs, regs=dict(ss=ds, sp=0x1000), pokes=at(ds, 0x1000)), False),
            ('stack past the tables', *build(ram, regs, regs=dict(ss=ds, sp=0x1212),
                                             pokes=at(ds, 0x1212, 0x2000)), True),
            ('vector meets the stack', *build(ram, regs, regs=dict(ss=ds, sp=0x2040),
                                              pokes=at(ds, 0x2040, 0x2023)), False),
            ('vector below the stack', *build(ram, regs, regs=dict(ss=ds, sp=0x2040),
                                              pokes=at(ds, 0x2040, 0x2022)), True),
            ('offset FFF4h', *build(ram, regs, pokes=at(ss, sp, 0xFFF4)), True),
            ('offset FFF5h', *build(ram, regs, pokes=at(ss, sp, 0xFFF5)), False),
            ('a tree that never ends', *build(ram, regs, pokes=at(ss, sp, more=loop)), False)]
    for k in (0, 1):                # the results poked: the second ratio's zero path, its DI
        outs = tuple((ds * 16 + T_OUT + 2 * i, k, 2) for i in range(T_COUNT))
        for v in ((0x100000, 0x80000, 0x1000), (0x1234, 0x99, 0x777), (5, 3, 4)):
            out.append((f'results {k}, {v}', *build(ram, regs, pokes=vector(ds, off, v) + outs), True))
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
    entries = recorded(SERVICE)
    n = check(src, SERVICE, entries, code)      # the clean native first: a plant counts only after it
    print(f'{SERVICE}: {n} runs ({len(entries)} recorded entries, both EMS modes) ok', flush=True)
    if '--sabotage' not in sys.argv:
        return 0
    missed = []
    for name, old, new in PLANTS:
        assert src.count(old) == 1, (name, src.count(old))
        try:
            check(src.replace(old, new), SERVICE, entries, code)
        except AssertionError as e:
            print(f'plant {name}: caught ({str(e)[:120]})', flush=True)
            continue
        missed.append(name)
        print(f'plant {name}: MISSED')
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
