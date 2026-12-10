#!/usr/bin/env python3
"""The 3D maths module's 64-bit square root native (annotations/hle.csv service root,
WC2.EXE+0EBF8 to the LOOP before its RET +0EC54, src/runtime/compute_root.s, design.md D28)
against the original x86.

Each case: the original under tools/compute_oracle.py from the routine's entry to its
RET, every status flag compared; the native in the 68k harness under both EMS harness
modes; compute_oracle.compare over all RAM, every register and the code write-address
set. A declined case must leave every register, flag and byte untouched (d7 0).

Entries: the recorded ones (tools/native_entries.py root WC2.EXE+EBF8 1,20,100
--milestones m4; missing ones fail), and on them values at DS:0E8Ch: 0, 1, 2, 3, squares
and their neighbours, 2^62, 2^63, 2^64 - 1 and others where R's or T's bits past 32 are
lost, and seeded random ones of every width; the count at SS:[0E94h] at FFFFh; declined:
TF, SS or DS at D001h or above, the value or the count in the module's code.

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

SOURCE = ROOT / 'src/runtime/compute_root.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_ROOT_MILESTONES', 'm4').split(','))
HITS = 3
RANDOM = int(os.environ.get('WC2_ROOT_RANDOM', '300'))
ROUTINES = {             # service: (entry, RET), module offsets
    'root': (0x0EBF8, 0x0EC54),
}
V_N, V_CNT = 0x0E8C, 0x0E94

PLANTS = (
    ('root', 'no TF decline', 'rt_hle_root:\n\ttst.b\tG_TF(a6)\n\tbne\t.no\n', 'rt_hle_root:\n'),
    ('root', 'no DS decline', '\tmove.w\tG_DS(a6),d0\n\tcmp.w\t#$d001,d0\n\tbcc\t.decline\n', '\tmove.w\tG_DS(a6),d0\n'),
    ('root', 'no SS decline', '\tmove.w\tG_SS(a6),d0\n\tcmp.w\t#$d001,d0\n\tbcc\t.decline\n', '\tmove.w\tG_SS(a6),d0\n'),
    ('root', 'no value code check', '\tbsr\trt_meets\t\t; the value apart from CS:0000 to the RET\n\tbcs\t.decline\n', ''),
    ('root', 'no count code check', '\tbsr\trt_meets\t\t; the count apart from CS:0000 to the RET\n\tbcs\t.decline\n', ''),
    ('root', 'count not counted', '\taddq.w\t#1,$7ffe-V_CNT(a2)\t; INC SS:[0E94h]\n', ''),
    ('root', 'value not cleared', '\tclr.l\t$7ffe-V_N-6(a3)\n', ''),
    ('root', 'R not truncated', '\taddx.l\td3,d3\n\tadd.l\td6,d6\n', '\taddx.l\td3,d3\n\tbcs.s\t.next\n\tadd.l\td6,d6\n'),
    ('root', 'T without the carry', '\tadd.l\t#$10000,d4\t\t; ADC DI, 0 after INC SI: Q\'s bit 31\n', ''),
    ('root', 'T without its 1', '\taddq.l\t#1,d4\t\t\t; T\n', ''),
    ('root', 'no subtraction', '\tsub.l\td4,d3\n', ''),
    ('root', 'adc flags ZF lost', '\tand.w\t#$0c,d1\t\t\t; N Z\n', '\tand.w\t#$08,d1\t\t\t; N Z\n'),
    ('root', 'CMP SI, BX not taken', '\tmove.w\td4,d6\n\tmove.w\td5,d7\t\t\t; CMP SI, BX\n', ''),
    ('root', 'CMP AF', '\teor.w\td1,d7\t\t\t; a ^ b ^ the result: AF in bit 4\n', ''),
    ('root', 'BP not R', '\teori.w\t#$7fff,d5\t\t; BP: R\'s high word\n', ''),
    ('root', 'DI not T', '\tmovea.w\td7,a5\n', ''),
    ('root', 'CX left', '\tmoveq\t#0,d1\t\t\t; CX\n', ''),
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


def build(ram0, regs0, value, *, count=None, regs=None, tf=False):
    ram = bytearray(ram0)
    r = dict(regs0)
    r.update(regs or {})
    ds, ss = r['ds'] * 16, r['ss'] * 16
    for k in range(4):
        put(ram, ds + V_N + 2 * k, value >> 16 * k & 0xffff)
    if count is not None:
        put(ram, ss + V_CNT, count)
    r['flags'] = r['flags'] & ~0x100 | (0x100 if tf else 0)
    return O.CapturedRAM(bytes(ram), ram0.captured_bytes, ram0.holes), r


def values():
    out = [0, 1, 2, 3, 4, 5, 8, 9, 15, 16, 17, 0xFFFF, 0x10000, 0xFFFFFFFF, 0x100000000,
           1 << 62, (1 << 62) - 1, 1 << 63, (1 << 64) - 1, (1 << 64) - 2, 0xFFFFFFFE00000001,
           0xFFFFFFFE00000000, 0x3FFFFFFF00000001]
    for q in (3, 255, 65535, 0x7FFFFFFF, 0xFFFFFFFF, 0x80000000, 0xB504F333):
        out += [q * q - 1, q * q, q * q + 1, q * q + 2 * q]
    rnd = random.Random(48)
    for _ in range(RANDOM):
        out.append(rnd.getrandbits(rnd.choice((8, 16, 32, 48, 62, 63, 64))))
    return [v & (1 << 64) - 1 for v in out]


def synthetic_cases(service, ram, regs):
    """(label, ram, regs, handled)."""
    out = [(f'value {v:016x}', *build(ram, regs, v), True) for v in values()]
    cs = regs['cs']
    out.append(('count FFFFh', *build(ram, regs, 12345, count=0xFFFF), True))
    out.append(('TF', *build(ram, regs, 5, tf=True), False))
    out.append(('DS D001h', *build(ram, regs, 5, regs=dict(ds=0xD001)), False))
    out.append(('SS D001h', *build(ram, regs, 5, regs=dict(ss=0xD001)), False))
    out.append(('value in the module\'s code', *build(ram, regs, 5, regs=dict(ds=cs - 0xE8)), False))
    out.append(('count in the module\'s code', *build(ram, regs, 5, regs=dict(ss=cs - 0xE8)), False))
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
