#!/usr/bin/env python3
"""The key reader's scan (annotations/hle.csv service key_scan, WC2.EXE+10213 to +10359,
src/runtime/compute_keys.s, design.md D25) against the original x86.

Each case: the original under tools/compute_oracle.py from the hook (+10213, or the
re-entry +1034F) to the first endpoint the native takes (+10240: a scan code whose
state is not 0; +10359: the scan's end), strchr WC2.EXE+56EF0 reached through its
stub's far jump as the game reaches it; the native in the 68k harness under both EMS
harness modes; compute_oracle.compare over all RAM, every register, every status flag
and the code and VRAM write-address sets. A declined case must leave every register,
flag and byte untouched (d7 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py keys WC2.EXE+10213 1,20,100,1000
--milestones m2; missing ones fail) and synthetic ones on the first: strings of codes
passed over (none, one, many, SI's own codes in a row, the last code FFh found or not,
with SS apart from DS), keys down (passed over or not, the first and the last code, a
state with its sign and either parity, with [D174h] 0), the re-entry at SI 0, a
passed-over code, FEh and FFh, a gate word with its sign and either parity, [D174h] 0,
DF and IF and bits 12-15 in the pushed FLAGS word; declined: TF, the stub trapped or
jumping elsewhere, SP off the frame, below 10h or above FFF0h, SS or DS at D001h, SI at
100h at the re-entry, a string without its 0, the call's words or [bp-6] meeting
[D174h], the string, the stub or the key table.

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

SOURCE = ROOT / 'src/runtime/compute_keys.s'
RUNS = ROOT / 'tmp/pc-runs'
MILESTONES = tuple(os.environ.get('WC2_KEYS_MILESTONES', 'm2').split(','))
HITS = 4
ENTRY, REENTRY = 0x10213, 0x1034F
STATE, END = 0x10240, 0x10359       # the endpoints the native takes (d7 2, 3)
LIVE = STATUS
STUB = (0x1967 + LOADSEG) * 16
GATE, KEYS, SKIP = 0xD174, 0xD184, 0xA346
SEG = 0x1010 + LOADSEG              # the reader's CS

PLANTS = (
    ('no TF decline', '\ttst.b\tG_TF(a6)\n\tbne\tkey_decline\n', '\n'),
    ('no frame check', '\tcmpi.w\t#$a,d7\n\tbne\tkey_decline\n', '\n'),
    ('no SP top check', '\tcmpi.w\t#$fff0,d6\n\tbhi\tkey_decline\n', '\n'),
    ('no re-entry INC', '\taddq.w\t#1,d1\t\t\t; INC SI\n.si:', '.si:'),
    ('no key table check', '\tbsr\tkey_meets\t\t; the key table\n\tbcs\tkey_decline\n', '\n'),
    ('no gate check', '\tbsr\tkey_meets\t\t; [D174h]\n\tbcs\tkey_decline\n', '\n'),
    ('no stub check', '\tcmpi.b\t#$ea,-$20(a0)\n\tbne\tkey_decline\n', '\n'),
    ('no stub segment check', '\tcmp.w\t-$11(a0),d7\n\tbne\tkey_decline\n', '\n'),
    ('no string check', '\tbsr\tkey_meets\t\t; the string\n\tbcs\tkey_decline\n', '\n'),
    ('no [bp-6] meets', '\tlea\t4(a1),a0\n\tlea\t5(a1),a4\n\tbsr.s\tkey_meet\n', '\n'),
    ('0 not passed over', '\tbset\t#0,SET(sp)\t\t; 0: the string\'s end\n', '\n'),
    ('string codes not set', '\tbset\td7,SET(sp,d6.w)\t\t; a code strchr finds\n', '\n'),
    ('passed-over code not skipped in the table', '\tsubq.l\t#1,a0\t\t\t; strchr finds it: passed over\n', '\n'),
    ('gate ignored', '\ttst.w\td3\n\tbeq.s\t.key\n', '\n'),
    ('no [bp-6] at a key down', '\tmove.b\td0,-4(a2,d4.w)\t\t; [bp-6] = AL\n', '\n'),
    ('no [bp-6] at the end', '\tclr.b\t-4(a2,d4.w)\t\t; [bp-6]: the last state read, 0\n', '\n'),
    ('no SF at a key down', '\tmoveq\t#8,d6\t\t\t; SF\n', '\n'),
    ('no PF at a key down', '\tmove.b\td0,G_PF(a6)\n', '\n'),
    ('AH kept after a call', '\tand.w\t#$ff,d0\t\t\t; AH 0: strchr found nothing\n', '\n'),
    ('DX kept after a call', '\tclr.w\td2\t\t\t; DX 0\n', '\n'),
    ('FFh found ignored', '\tbtst\t#7,SET+31(sp)\n\tbeq.s\t.nf\n', '\tbra.s\t.nf\n'),
    ('FFh offset off', '\tmove.w\t#SKIP-1,d0\n', '\tmove.w\t#SKIP,d0\n'),
    ('end flags off', '\tmove.w\t#4,G_FL(a6)\t\t; CMP SI, 100h at 100h: ZF\n', '\tmove.w\t#0,G_FL(a6)\n'),
    ('return IP off', 'RET_IP\tequ\t$0129', 'RET_IP\tequ\t$012a'),
    ('last SI off at the end', '.ff:\tmove.w\t#$ff,d6\t\t\t; the last call\'s SI\n', '.ff:\tmove.w\t#$fe,d6\n'),
    ('no DI word', '\tmove.w\ta5,14(a0)\t\t; DI\n', '\n'),
    ('PF not in FLAGS', '\tor.w\t#$04,d6\t\t\t; PF\n', '\n'),
    ('SF not in FLAGS', '\tor.w\t#$80,d6\t\t\t; SF\n', '\n'),
    ('DF not in FLAGS', '\tor.w\t#$400,d6\n', '\n'),
    ('ES not set', '\tmove.w\tG_DS(a6),G_ES(a6)\t; LES DI', '\tnop\t\t\t\t; LES DI'),
    ('ES base kept', '\tmovea.l\ta3,a1\n\tbra.s\t.fin\n', '\tbra.s\t.out\n'),
    ('no-scan path writes', '\tbcc\t.out\t\t\t; no code scanned\n', '\n'),
)


def native_binary(work: Path, text: str, entry: int) -> bytes:
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${SEG:x},d6', f'\tmoveq\t#{entry},d7', '\tjsr\trt_hle_key_scan',
            '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / f'keys{entry}.bin')


def native(binary: bytes, ram, regs: dict, mode: str, seed: int):
    m = D.M68k(ram, D.STUB_AT)
    try:
        m.load(binary)
        # the native frame below the entry's SP not zero: a set used unbuilt shows
        m.e.write(D.STACK - 0x1100, bytes([0xA5]) * 0x1000)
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


def ip_of(off: int) -> int:
    return (off - (SEG - LOADSEG) * 16) & 0xffff


def case(binaries, ram, regs, handled, label, code, seed=7) -> int:
    entry = {ip_of(ENTRY): 0, ip_of(REENTRY): 1}[regs['ip']]
    assert regs['cs'] == SEG, (label, 'CS', hex(regs['cs']))
    stops = [(SEG, ip_of(STATE)), (SEG, ip_of(END))]
    expected = O.run(ram, regs, stops[1], limit=5_000_000, returns=stops[:1]) if handled else None
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info = native(binaries[entry], ram, regs, mode, seed)
        assert not info['err'] and info['stop'] == 'T_END', (label, mode, info['stop'], info['err'])
        assert info['a7'] == D.STACK - 0x100, (label, mode, 'native stack')
        d7 = info['d7.l']
        if not handled:
            assert d7 == 0, (label, mode, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (label, 'registers changed')
            entry_word = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry_word, (label, 'flags changed')
            assert after == bytes(ram), (label, mode, 'memory changed')
            assert not info['ems'] and not info['vram'], (label, mode, 'runtime called')
            count += 1
            continue
        at = expected.get('at', stops[1])
        assert d7 == {stops[0]: 2, stops[1]: 3}[tuple(at)], (label, mode, 'endpoint', d7, at)
        got.update(cs=at[0], ip=at[1])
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


def get16(ram, a):
    return ram[a] | ram[a + 1] << 8


class Synthetic:
    """Key states and strings on a recorded entry: its stack, segments, code and stub kept."""

    def __init__(self, ram, regs):
        self.ram, self.regs = ram, regs

    def build(self, *, skip=None, gate=None, keys=None, si=None, regs=None, flags=0, tf=False, stub=None,
              sp=None, nul=True):
        ram = bytearray(self.ram)
        r = dict(self.regs)
        r.update(regs or {})
        ds = r['ds'] * 16
        if gate is not None:
            put16(ram, ds + GATE, gate)
        if skip is not None:
            body = bytes(skip) + (b'\0' if nul else b'')
            ram[ds + SKIP:ds + SKIP + len(body)] = body
            if not nul:
                ram[ds + SKIP:ds + 0x10000] = b'\x01' * (0x10000 - SKIP)
        for k, v in (keys or {}).items():
            ram[ds + KEYS + k] = v
        if si is not None:
            r['si'], r['ip'] = si, ip_of(REENTRY)
        if sp is not None:
            r['sp'] = sp
        if stub is not None:
            ram[STUB + 0x20:STUB + 0x25] = stub
        r['flags'] = r['flags'] & ~0xf700 | flags | (0x100 if tf else 0)
        return O.CapturedRAM(bytes(ram), self.ram.captured_bytes, self.ram.holes), r


def synthetic_cases(b: Synthetic):
    """(label, ram, regs, handled)."""
    out = []
    L = lambda label, handled, **k: out.append((label, *b.build(**k), handled))
    quiet = {k: 0 for k in range(0x100)}
    L('nothing passed over', True, skip=b'', gate=1, keys=quiet)
    L('one code passed over', True, skip=b'\x01', gate=1, keys=quiet)
    L('codes 1-8 passed over', True, skip=bytes(range(1, 9)), gate=1, keys=quiet)
    L('every code passed over', True, skip=bytes(range(1, 0x100)), gate=1, keys=quiet)
    L('all but FFh passed over', True, skip=bytes(range(1, 0xff)), gate=1, keys=quiet)
    L('FFh found twice', True, skip=b'\x01\xff\x02\xff', gate=1, keys=quiet)
    L('every code passed over, SS apart from DS', True, skip=bytes(range(1, 0x100)), gate=1, keys=quiet,
      regs=dict(ss=b.regs['ss'] - 0x100))
    L('repeated codes', True, skip=b'\x05\x05\x01\x05', gate=1, keys=quiet)
    for gate in (1, 0):
        L(f'a key down, gate {gate}', True, skip=b'\x01\x02', gate=gate, keys={**quiet, 3: 0x40},
          regs=dict(ax=0x5a11, dx=0x7777))
        L(f'a key down with its sign, gate {gate}', True, skip=b'\x01\x02', gate=gate, keys={**quiet, 0x30: 0x83})
        L(f'a key down at 0, gate {gate}', True, skip=b'\x01', gate=gate, keys={**quiet, 0: 0x01})
        L(f'a key down at FFh, gate {gate}', True, skip=b'\x01', gate=gate, keys={**quiet, 0xff: 0x07})
        L(f'a passed-over key down, gate {gate}', True, skip=b'\x01\x04', gate=gate, keys={**quiet, 4: 0x40, 9: 0x3})
    L('gate 0, no key down', True, skip=b'\x01', gate=0, keys=quiet)
    L('gate 0, no key down, AX DX ES kept', True, skip=b'\x01', gate=0, keys=quiet,
      regs=dict(ax=0x1234, dx=0x5678, es=0x4321))
    for si in (0, 1, 2, 0x7f, 0xfe, 0xff):
        L(f're-entry at SI {si:02x}h', True, skip=bytes(range(1, 0x80)), gate=1, keys=quiet, si=si)
    L('re-entry, the rest passed over', True, skip=bytes(range(0x40, 0x100)), gate=1, keys=quiet, si=0x3f)
    L('re-entry at FEh, FFh passed over', True, skip=b'\xff', gate=1, keys=quiet, si=0xfe)
    for gate in (0x8000, 0x0003, 0x0001, 0x00ff, 0xff00):
        L(f'gate {gate:04x}h', True, skip=b'\x01', gate=gate, keys=quiet)
    L('DF IF and bits 12-15 set', True, skip=b'\x01', gate=1, keys=quiet, flags=0x7600)
    L('DF IF clear', True, skip=b'\x01', gate=1, keys=quiet, flags=0)
    L('TF', False, skip=b'\x01', gate=1, tf=True)
    L('stub trapped', False, skip=b'\x01', gate=1, stub=bytes([0xCD, 0x3F, 0, 0, 0]))
    seg = get16(b.ram, STUB + 0x10)
    L('stub not a far jump', False, skip=b'\x01', gate=1, stub=bytes([0x9A, 0, 0, seg & 0xff, seg >> 8]))
    L('stub to another offset', False, skip=b'\x01', gate=1, stub=bytes([0xEA, 0, 1, seg & 0xff, seg >> 8]))
    L('stub to another segment', False, skip=b'\x01', gate=1, stub=bytes([0xEA, 0, 0, (seg + 1) & 0xff, seg >> 8]))
    L('SP off the frame', False, skip=b'\x01', gate=1, sp=(b.regs['sp'] - 2) & 0xffff)
    L('SP above FFF0h', False, skip=b'\x01', gate=1, sp=0xfff4, regs=dict(bp=0xfffe))
    L('SS D001h', False, skip=b'\x01', gate=1, regs=dict(ss=0xD001))
    L('DS D001h', False, skip=b'\x01', gate=1, regs=dict(ds=0xD001))
    L('re-entry at SI 100h', False, skip=b'\x01', gate=1, si=0x100)
    L('no 0 in the string', False, skip=b'\x01', gate=1, nul=False)
    ds = b.regs['ds'] * 16
    for name, base in (('[D174h]', ds + GATE), ('the string', ds + SKIP), ('the stub', STUB + 0x20),
                       ('the key table', ds + KEYS + 0x10)):
        # SS, SP and BP moved so the call's words SP - 10h to SP cover the bytes read
        seg = min(b.regs['ss'], (base >> 4) - 0x100)
        at = base - seg * 16 + 8
        L(f'the call\'s words meeting {name}', False, skip=b'\x01', gate=1,
          regs=dict(ss=seg, bp=at + 10), sp=at)
        # [bp-6] (SS:SP + 4) on the byte read
        at = base - seg * 16 - 4
        L(f'[bp-6] meeting {name}', False, skip=b'\x01', gate=1, regs=dict(ss=seg, bp=at + 10), sp=at)
    seg = (ds + KEYS) // 16 - 0x100
    at = ds + KEYS + 0x20 - seg * 16 - 4
    L('[bp-6] meeting the key table, gate 0', False, skip=b'\x01', gate=0, regs=dict(ss=seg, bp=at + 10), sp=at)
    return out


def recorded():
    out = []
    for m in MILESTONES:
        trace = RUNS / f'native-keys-{m}' / 'trace'
        for k in range(HITS):
            s = trace / f'snap-entry{k}'
            if not (s / 'ram.bin').exists():
                raise SystemExit(f'{s}: missing (tools/native_entries.py keys WC2.EXE+{ENTRY:x} 1,20,100,1000 '
                                 f'--milestones {",".join(MILESTONES)})')
            ram, regs = O.load_entry(s)
            out.append((f'keys {m} entry{k}', ram, regs))
    return out


def code_set():
    from translator import emit
    import m68k_blocks as B
    return O.code_addresses(emit.Program(), B.SEG0)


def check(text_: str, entries, code) -> int:
    n = 0
    with tempfile.TemporaryDirectory() as t:
        binaries = [native_binary(Path(t), text_, k) for k in (0, 1)]
        for label, ram, regs in entries:
            n += case(binaries, ram, regs, True, label, code)
        base = Synthetic(*entries[0][1:])
        for label, ram, regs, handled in synthetic_cases(base):
            n += case(binaries, ram, regs, handled, label, code)
    return n


def main() -> int:
    entries = recorded()
    code = code_set()
    src = SOURCE.read_text()
    n = check(src, entries, code)       # the clean native first: a plant counts only after it
    print(f'keys: {n} runs ({len(entries)} recorded entries, both EMS modes) ok', flush=True)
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
