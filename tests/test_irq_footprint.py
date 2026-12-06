"""IRQ footprint proof (docs/irq-plan.md I2, translator/irq.py) for WC2's handlers.

The proof holds on the program, matches build/gen/irq-footprint.csv and keeps the
facts the later steps rest on (every handler in irq.HANDLERS proved, the ports,
the INT 08h handler's tick counts as handler-written, the sound-state poll at
WC2.EXE+4565A a sync access; the keyboard intercept's runtime rows, its key table
handler-written and its Ctrl+Alt+Del call an irq-stops.csv stop), the sync instructions that meet handler-written
memory in more than one 68k access (LES of the sequencer's far pointers, ADC to
memory) are held (irq-hold.csv) and bracketed by `st`/`sf rt_irq_hold` in the
generated text, and the host monitor's buffer rule holds per byte
(tests/irq_monitor.py buffer_races). --sabotage: each plant edits one decoded
instruction of the INT 0Fh handler (the smallest) and must fail its analysis with
its message, and each keyboard plant the intercept's (KEY_PLANTS: its entry state
without the BIOS stub's, the proof without irq-stops.csv); each buffer-rule and
hold plant must fail its check. Paired POPFs (user 2026-12-04): strchr's (flags.csv,
nothing between its PUSHF and POPF can change IF) is no sync point, one whose interior
can is still a clear point (the control), and the key reader's row computes strchr in
place (hle.csv computes) with no sync point in it; its key-table read is admitted in the
row (hle.csv syncs, D25) and polls nowhere; PROOF_PLANTS: an STI inside the pair, the
rule off (the computed callee then holds a sync point), the admission off (the row then
holds a sync access) and an admission of no sync access."""
from collections import Counter
from pathlib import Path
import argparse
import dataclasses
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from translator import cfg, emit, irq
sys.path.insert(0, str(ROOT / 'tests'))
import irq_monitor

EXE = 'WC2.EXE'
SB = (EXE, 0x06F3F)        # the INT 0Fh handler
KEY = (EXE, 0x0FD93)       # the INT 15h keyboard intercept
KEY_TABLE = (0xD184, 0xD283)   # its key-down table (WC2.EXE+103BB, +103CA)
TICKS = (0xD130, 0xD137)   # WC2.EXE+0FD70..+0FD7C: two tick dwords
HELD = {(EXE, 0x12A0A), (EXE, 0x12A2A), (EXE, 0x12B6F)}   # LES, LES, ADC (make gen)
STRCHR_POPF = (EXE, 0x56F12)   # flags.csv pair from +56EF4: PUSHF, CLD, the scan, POPF
CLEAR_POPF = (EXE, 0x10465)    # the pair from +1041A: its interior can change IF
KEY_SCAN = (EXE, 0x10213)      # hle.csv key_scan, computes 0x56ef0
KEY_STATE = (EXE, 0x10230)     # its admitted sync access (hle.csv syncs, D25): the key table's read


def edit(prog, node, **change):
    u = prog.units[node[0]]
    u.insns[node[1]] = dataclasses.replace(u.insns[node[1]], **change)


def operand(prog, node, k, **change):
    i = prog.node_insn(node)
    ops = list(i.operands)
    ops[k] = dataclasses.replace(ops[k], **change)
    edit(prog, node, operands=tuple(ops))


def unsaved_register(prog):
    # push bx -> push cx: bx is popped from a slot that never held it
    operand(prog, (EXE, 0x06F40), 0, name='cx')
    return 'bx'


def undeclared_port(prog):
    # add ax,0Eh -> 0Fh: the DSP status read at 22Fh
    operand(prog, (EXE, 0x06F5A), 1, value=0xF)
    return 'not in PORTS'


def far_return(prog):
    # the handler's IRET -> RETF: the frame's flags word is left behind
    edit(prog, (EXE, 0x070FD), op='retf')
    return 'return'


def bare_entry(prog):
    # the intercept without the BIOS stub's AH=4Fh, AL and CF: AL is interrupted
    # state, and its other functions chain through an untraced pointer
    irq.ENTRY.pop(KEY)
    return 'interrupted'


def no_stop(prog):
    # irq-stops.csv dropped: Ctrl+Alt+Del's overlay calls at interrupt level
    irq.stops = lambda: {}
    return 'overlay code'


PLANTS = {'unsaved-register': unsaved_register, 'undeclared-port': undeclared_port,
          'far-return': far_return}
KEY_PLANTS = {'bare-entry': bare_entry, 'no-stop': no_stop}


def sti_in_pair(prog):
    # strchr's CLD -> STI: its POPF may then clear IF again
    edit(prog, (EXE, 0x56EF5), op='sti')
    return lambda proof: proof.sync_points().get(STRCHR_POPF) == 'clear'


def rule_off(prog):
    # the paired-POPF rule off: the callee the key reader's row computes holds a sync point
    irq.Proof.if_kept = lambda self, save, restore: False
    return lambda proof: any('computes callee code at' in e for e in proof.errors)


def admission_off(prog):
    # the key reader's row without its admission (D25): its key-table read rejects it
    prog.compute_syncs.pop(KEY_SCAN)
    return lambda proof: any(f'contains sync access {irq.site(KEY_STATE)}' in e for e in proof.errors)


def admission_stale(prog):
    # an admission of an instruction that is no sync access in the row
    prog.compute_syncs[KEY_SCAN] = {KEY_STATE, (EXE, 0x10237)}
    return lambda proof: any('no sync access in its body' in e for e in proof.errors)


PROOF_PLANTS = {'sti-in-pair': sti_in_pair, 'rule-off': rule_off, 'admission-off': admission_off,
                'admission-stale': admission_stale}


def proof_plant(units, name):
    kept, cld = irq.Proof.if_kept, units[EXE].insns[0x56EF5]   # the plants edit the shared units
    try:
        prog = emit.Program(units, sync={})
        caught = PROOF_PLANTS[name](prog)
        proof = irq.Proof(prog)
        hit = caught(proof)     # before the restore: sync_points reads the units
    finally:
        irq.Proof.if_kept = kept
        units[EXE].insns[0x56EF5] = cld
    if not hit:
        raise AssertionError(f'{name} escaped ({proof.errors[:3]})')
    return 'ok'


def check(proof):
    proof.raise_errors()
    assert set(proof.fps) == set(irq.HANDLERS), sorted(proof.fps)
    for e, fp in proof.fps.items():
        assert not fp.errors and fp.nodes, (irq.site(e), fp.errors[:3])
    ports = {p for p, _ in proof.fp.ports}
    assert {0x20, 0x388, 0x389, 0x22C, 0x22E} <= ports <= set(irq.PORTS), sorted(ports)
    written = [(lo, hi) for (cls, lo, hi, kind) in proof.fp.mem if cls == '1976' and kind == 'w']
    missing = [a for a in range(TICKS[0], TICKS[1] + 1) if not any(lo <= a <= hi for lo, hi in written)]
    assert not missing, f'tick bytes not handler-written: {[hex(a) for a in missing]}'
    runtime = set(proof.fp.runtime)
    for row in ('rt_bios_int15 AH=4Fh', 'rt_int16 AH=00h', 'rt_int16 AH=01h'):
        assert any(r.startswith(row) for r in runtime), (row, sorted(runtime))
    assert irq.site((EXE, 0x103FD)) in proof.fp.exits['stop (irq-stops.csv)'], dict(proof.fp.exits)
    assert any(lo <= KEY_TABLE[0] and KEY_TABLE[1] <= hi for lo, hi in written), 'key table not handler-written'
    sync = {(n, cls, lo) for n, cls, lo, *_ in proof.sync}
    assert ((EXE, 0x4565A), '1976', 0xA530) in sync     # irq-sync.csv
    assert HELD <= proof.held <= {n for n, *_ in proof.sync}, sorted(proof.held)
    points = proof.sync_points()
    assert STRCHR_POPF not in points, points.get(STRCHR_POPF)
    assert points.get(CLEAR_POPF) == 'clear', points.get(CLEAR_POPF)    # the rule's control
    callee = proof.prog.compute_callee_nodes.get(KEY_SCAN, set())
    assert STRCHR_POPF in callee and not callee & set(points), sorted(callee & set(points))
    assert proof.prog.compute_syncs.get(KEY_SCAN) == {KEY_STATE}, proof.prog.compute_syncs.get(KEY_SCAN)
    assert points.get(KEY_STATE) == 'access', points.get(KEY_STATE)     # admitted, still a sync access
    # compute.validate's side of the admission: only the listed access, only as an access, only in its row
    from types import SimpleNamespace
    from translator import compute
    other = (EXE, 0x10247)
    view = SimpleNamespace(compute_syncs=proof.prog.compute_syncs, units=proof.prog.units,
                           node_insn=proof.prog.node_insn, diagnostic_hooks=set(),
                           sync={KEY_STATE: 'access', other: 'access'})
    assert compute.admitted(view, KEY_SCAN, KEY_STATE)
    assert not compute.admitted(view, KEY_SCAN, other)                   # not listed
    assert not compute.admitted(view, (EXE, 0x56EF0), KEY_STATE)         # another row
    view.sync[KEY_STATE] = 'clear'
    assert not compute.admitted(view, KEY_SCAN, KEY_STATE)               # no sync access
    csv = ROOT / 'build/gen/irq-footprint.csv'
    if csv.exists():
        want = csv.read_text().splitlines()[1:]
        assert proof.rows() == want, 'build/gen/irq-footprint.csv is stale: run make gen'
        assert emit.held_points() == proof.held, 'build/gen/irq-hold.csv is stale: run make gen'
        assert KEY_STATE not in emit.sync_points(), 'the admitted access still polls (D25)'
        texts = {m: (ROOT / f'build/gen/{m}.s').read_text() for m in {n[0] for n in proof.held}}
        held_text(texts, proof.held)
    return len(proof.sync)


def held_text(texts, held):
    """Each held instruction's code starts with `st rt_irq_hold` and has its one
    `sf rt_irq_hold` where irq.hold_span puts it: after its last line before the
    next label, or after a far call's pointer loads (then only stack pushes)."""
    for mod, off in sorted(held):
        lines = texts[mod].split('\n')
        at = next((k for k, x in enumerate(lines) if x.startswith(emit.label(mod, off) + ':')), None)
        assert at is not None, f'{irq.site((mod, off))}: no label in the generated text'
        np = emit.label(mod, off) + '_np:'     # a sync point: its poll test comes first
        if any(x.startswith(np) for x in lines[at + 1:at + 8]):
            at = next(k for k in range(at + 1, at + 8) if lines[k].startswith(np))
        body = []
        for x in lines[at + 1:]:
            if x and not x[0].isspace():
                break
            body.append(x.strip())
        inner = [x for x in body if x not in ('st rt_irq_hold', 'sf rt_irq_hold')]
        k = irq.hold_span(['\t' + x for x in inner])
        assert k is not None and body == ['st rt_irq_hold', *inner[:k], 'sf rt_irq_hold', *inner[k:]], \
            f'{irq.site((mod, off))} is not held: {body[:3]}'


def buffer_rule(races=irq_monitor.buffer_races):
    """Buffer bytes 100-103 read in ticks 10-20, byte 200 in ticks 10-500: a
    generated write of a byte inside its own read window races; after its last
    read (a reload of played bytes), before its first, or from a service, not."""
    reads = {a: [10, 20, 'b'] for a in range(100, 104)}
    reads[200] = [10, 500, 'b']
    w = lambda lin, tick, generated=True: (lin, 2, 'site', generated, tick)
    assert len(races(reads, [w(102, 15)])) == 1, 'write inside a byte\'s read window passed'
    assert len(races(reads, [w(199, 300)])) == 1, 'write reaching a byte still read passed'
    for quiet in (w(100, 300), w(100, 5), w(102, 15, False)):
        assert not races(reads, [quiet]), f'no race flagged: {quiet}'
    # the bytes a write changes: a write inside the window that keeps byte 102's
    # value and changes 103's races on 103 only; one that changes neither, not
    assert len(races(reads, [(102, 2, 'site', True, 15, {103})])) == 1, 'changed byte in the window passed'
    assert not races(reads, [(102, 2, 'site', True, 15, set())]), 'unchanged bytes flagged'
    # a listed writer (irq-buffers.csv: site and class) passes, counted; another
    # site or another class still races
    counted = Counter()
    assert not races(reads, [w(102, 15)], {('site', 'b')}, counted), 'listed writer flagged'
    assert counted == {'site b': 2}, f'listed writer not counted per byte: {counted}'
    assert len(races(reads, [w(102, 15)], {('other', 'b')})) == 1, 'unlisted site passed'
    assert len(races(reads, [w(102, 15)], {('site', 'c')})) == 1, 'listed site in another class passed'
    assert irq_monitor.buffer_writers(), 'annotations/irq-buffers.csv lists no writer'
    return 11


def hold_plants():
    """Each held instruction's generated text with its st or its sf dropped."""
    held = emit.held_points()
    texts = {m: (ROOT / f'build/gen/{m}.s').read_text() for m in {n[0] for n in held}}
    n = sorted(held)[0]
    lines = texts[n[0]].split('\n')
    at = next(k for k, x in enumerate(lines) if x.startswith(emit.label(*n) + ':'))
    for name, drop in (('hold: no st', '\tst rt_irq_hold'), ('hold: no sf', '\tsf rt_irq_hold')):
        k = lines.index(drop, at)
        yield name, {**texts, n[0]: '\n'.join(lines[:k] + lines[k + 1:])}, held


BUFFER_PLANTS = {
    'buffer rule: first read only': lambda reads, writes, *listed: [
        w for w in writes if w[3] and any(a in reads and reads[a][0] <= w[4] for a in range(w[0], w[0] + w[1]))],
    'buffer rule: no races': lambda reads, writes, *listed: [],
    'buffer rule: unchanged bytes race': lambda reads, writes, *listed: irq_monitor.buffer_races(
        reads, [w[:5] for w in writes], *listed),
    'buffer rule: list ignored': lambda reads, writes, *listed: irq_monitor.buffer_races(reads, writes),
    'buffer rule: listed by site only': lambda reads, writes, listed=frozenset(), counted=None:
        irq_monitor.buffer_races(reads, writes, {(s, c) for s, _ in listed for c in ('b', 'c')}, counted),
}


def plant(units, name):
    prog = emit.Program(units, sync={})
    entry, stops = dict(irq.ENTRY), irq.stops
    try:
        expect = {**PLANTS, **KEY_PLANTS}[name](prog)
        fp = irq.Handler(prog, KEY if name in KEY_PLANTS else SB).run()
    finally:
        irq.ENTRY.clear()
        irq.ENTRY.update(entry)
        irq.stops = stops
    hit = [e for e in fp.errors if expect in e]
    if not hit:
        raise AssertionError(f'{name} escaped ({len(fp.errors)} errors: {fp.errors[:3]})')
    return hit[0][:160]


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sabotage', action='store_true')
    args = ap.parse_args()
    if args.sabotage:
        units = cfg.build()
        for name in [*PLANTS, *KEY_PLANTS]:
            print('caught', name, plant(units, name), flush=True)
        units = cfg.build()     # the handler plants above leave their edits in the units
        for name in PROOF_PLANTS:
            print('caught', name, proof_plant(units, name), flush=True)
        for name, races in BUFFER_PLANTS.items():
            try:
                buffer_rule(races)
            except AssertionError as error:
                print('caught', name, error, flush=True)
            else:
                raise AssertionError(f'{name} escaped')
        for name, texts, held in hold_plants():
            try:
                held_text(texts, held)
            except AssertionError as error:
                print('caught', name, error, flush=True)
            else:
                raise AssertionError(f'{name} escaped')
        print('all plants caught')
    else:
        units = cfg.build()
        for entry in (SB, KEY):
            clean = irq.Handler(emit.Program(units, sync={}), entry).run()
            assert not clean.errors, clean.errors[:3]     # the plants' control
        n = check(irq.Proof(emit.Program(units, sync={})))
        print(f'irq footprint: {n} sync accesses, buffer rule {buffer_rule()} cases: ok')
