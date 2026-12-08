"""Fail-closed compute-row admission; no guest routine is replaced by this test.

Copied from Secret Weapons of the Luftwaffe by way of X-Wing (its f7219dc, refined in
845f18a and bda532a) and adapted to Wing Commander II: the differential's stand-in is
lowered as the graphics drivers' code is (the EMS guards, D9's video marks) and runs
with ES below, in and across the EMS frame and at the VGA frame, under both EMS
harness modes (tools/compute_oracle.py EMSHarness); its plants add an unguarded EMS
access and a lost video mark, and a store into the frame through 9F00h, which WC2's D9
does not mark (it marks segment A000h only), must be reported. The emission rows are
SUPERTM.DRV's (0000:1A4F, two returns and five loops, and two plain routines,
0000:0986 and 0000:0EB4), in memory only. The captured-memory case goes through the
DOSBox-X snapshot loader, and the loader's own cases (mode 13h's VGA memory, the EMS
frame's mapping from the INT 67h log) are X-Wing's on WC2's trace (events.csv).
X-Wing's run-through exits (validate's `through`, its 845f18a) are not in WC2's
translator: their cases and plant are left out.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from translator import compute
from translator.decode import decode
from translator.lower import LOADSEG, LowerError
from translator import emit  # noqa: E402

FRAME_MAPPED = [[1, 0], [1, 1], [1, 2], [1, 3]]   # ems.json: four distinct pages


def write_entry(root, ram, regs, ems=FRAME_MAPPED):
    (root / 'ram.bin').write_bytes(ram)
    (root / 'regs.json').write_text(json.dumps(regs))
    (root / 'ems.json').write_text(json.dumps(ems))


def lowered(insns, cs, tag, exit_lines, **ctx):
    """lower_case's text with its test exit replaced; its cold paths kept after."""
    import m68k_diff as D
    lines, _ = D.lower_case(insns, cs, tag, 0, **ctx)
    k = lines.index(f'{tag}_end:')
    return lines[:k], exit_lines, lines[k + 3:]


# (ES, DI, BX): below the frames; across EMS pages 0 and 1; in the frame's last
# page; past the frame's end (the guard copies in); at the VGA frame; a window
# from below A000h meeting it, the store below it
CASES = ((0x3000, 0x0010, 0x0000), (0xE000, 0x3FFF, 0x0001), (0xEFFF, 0x0008, 0x7FFF),
         (0xEFFF, 0x0010, 0xFFFE), (0xA000, 0x1234, 0xFFFF), (0x9F00, 0x0010, 0x0000))
# WC2's D9 marks stores through segment A000h only (lower.py vram_mark): one into
# the frame through 9F00h is unmarked, which compare must report
OTHER_SEGMENT = ((0x9F00, 0x1003, 0x0000),)


def differential(plant=None, modes=('live', 'store'), cases=CASES):
    """Generated stand-in for a future native body, versus independent x86.

    Both fallback and handled arms run, with direct/jump/call predecessors.
    The stand-in is translator output; no guest routine is hand-ported.
    """
    import random
    import tempfile
    import m68k_diff as D
    from tools import compute_oracle as O
    from translator.ir import FLAGS, FLAG_BIT, STATUS
    from translator.support import equates, HELPERS

    # arithmetic, a store through ES, a store through DS, SP/BP, ES
    raw = bytes.fromhex('89c8 01d8 268905 894000 89ec 89fd 8ec2')
    insns, at = [], 0
    while at < len(raw):
        i = decode(raw, 0x100 + at, at)
        insns.append(i)
        at += i.size
    ram = bytearray(D.X.RAM)
    ram[0x20100:0x20100 + len(raw) + 1] = raw + b'\xc3'
    for a in range(0xE0000, 0xF0000, 7):
        ram[a] = a >> 4 & 0xFF      # the frame's bytes differ from their inversion
    regs = dict(ax=0x12, bx=0x1234, cx=0x5678, dx=0x3000,
                sp=0x400, bp=0xfffe, si=0x2345, di=0x6789,
                es=0x3000, cs=0x2000, ss=0x4000, ds=0x5000,
                ip=0x100, flags=0x7203)
    code = frozenset(range(0x20100, 0x20100 + len(raw) + 1))
    count = 0
    guarded = 0
    with tempfile.TemporaryDirectory(prefix='compute-contract-') as scratch:
        work = Path(scratch)
        for mode in ('decline', 'handle', 'stub'):
            handled = mode == 'handle'
            for predecessor in ('direct', 'jump', 'call', 'taken', 'fall', 'indirect', 'return'):
                main, _, cold = lowered(insns, regs['cs'], 'fallback', [], ems=True, vram=True)
                fallback = main + ['\tbra resume'] + cold
                body_ctx = dict(ems=plant != 'unguarded-ems', vram=plant != 'lost-mark')
                body, done, body_cold = lowered(insns, regs['cs'], 'body',
                                                ['\tmove.l #$10000,d7', '\trts'], **body_ctx)
                if handled:
                    if plant == 'lost-register':
                        body.append('\tmove.w #0,d2')
                    elif plant == 'lost-flag':
                        body.append('\teori.b #1,G_FL+1(a6)')
                    elif plant == 'lost-store':
                        store = '\tmove.w d0,-1(a3,d7.w)'
                        assert store in body, 'plant must reach the store template'
                        body.remove(store)
                    elif plant in {'vram-store', 'code-store'}:
                        # RC5: a rewrite of a byte's own value leaves RAM unchanged;
                        # only the code/VRAM written-address sets see it.
                        linear = 0xa0000 if plant == 'vram-store' else 0x20100
                        body += ['\tmove.l a0,-(sp)', f'\tlea (-${linear:x},a6),a0',
                                 '\tmove.b (a0),(a0)', '\tmove.l (sp)+,a0']
                callback = body + done + body_cold if handled else ['\tmoveq #0,d7', '\trts']
                callback = ['\tcmp.l #$2000,d6', '\tbne T_HALT'] + callback
                intro = {'direct': [], 'jump': ['\tbra entry'],
                         'call': ['\tbsr entry', '\tjmp T_END'],
                         'taken': ['\tcmp.w d0,d0', '\tbeq entry', '\tillegal'],
                         'fall': ['\tcmp.w d0,d0', '\tbne T_END'],
                         'indirect': ['\tlea entry,a0', '\tjmp (a0)'],
                         'return': ['\tpea entry', '\trts']}[predecessor]
                service = 'rt_hle_contract_decline' if mode == 'stub' else 'candidate'
                hook = compute.hook(service, 'resume', '$2000')
                if plant == 'wrong-arm': hook[-1] = '\tbeq resume'
                if plant == 'word-result': hook[-2] = '\ttst.w d7'
                stubs = dict(D.STUB_AT, rt_vram_mark=D.STUB + 4 * len(D.STUB_AT),
                             rt_hle_contract_decline=D.STUB + 4 * len(D.STUB_AT) + 4)
                source = [equates()] + [f'{n} equ ${a:x}' for n, a in stubs.items()]
                source += [f'rt_irq_pending equ ${D.PENDING:x}']
                source += [f'rt_ems_cache_{s} equ ${a:x}' for s, a in D.CACHE.items()]
                source += [f'\torg ${D.CODE:x}'] + intro + ['entry:'] + hook
                source += fallback + ['resume:', '\tjmp T_END', 'candidate:'] + callback + [HELPERS]
                binary = D.assemble('\n'.join(source), work / 'case.bin')
                for k, (es, di, offset) in enumerate(cases):
                    for carry in (0, 1):
                        regs.update(es=es, di=di, bx=offset, si=0, cx=0xffff if carry else 1,
                                    flags=0x7202 | carry)
                        write_entry(work, ram, regs)
                        saved_ram, saved_regs = O.load_entry(work)
                        end = (regs['cs'], 0x100 + len(raw))
                        expected = O.run(saved_ram, saved_regs, end)
                        flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
                        services = set() if plant == 'legacy-fallback' else {'rt_hle_contract_decline'}
                        for ems in modes:
                            m = D.M68k(saved_ram, stubs, services)
                            try:
                                m.load(binary)
                                O.watch_native(m)
                                harness = O.EMSHarness(m, ems, O.entry_live(regs, False))
                                got, fl, fx, mem, outs, writes, info = m.run(D.CODE,
                                    (regs, flags, regs['flags'] & 0xf000, regs['ip'], []),
                                    random.Random(33), irq=False)
                                assert not outs and not info['err'] and info['stop'] == 'T_END', \
                                    (plant, ems, hex(es), info['stop'])
                                harness.fold()
                                got.update(cs=end[0], ip=end[1])
                                actual = dict(registers=got,
                                              flags=fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS),
                                              writes=writes, ram=m.gread(0, D.X.RAM),
                                              marks=O.marked(info['vram']))
                                errors = O.compare(expected, actual, STATUS, code)
                                assert not errors, (handled, predecessor, ems, hex(es), carry, errors)
                                assert not info['irq']
                                assert info['segbase'] == {a: D.TOP - got[s] * 16 - 0x7fff
                                    for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}
                                # Native stack balances across the hook; guest SP is independent.
                                depth = 4 if predecessor == 'call' else 0
                                assert info['a7'] == D.STACK - 0x100 - depth
                                guarded += harness.guards
                                count += 1
                            finally:
                                D.U.uc.uc_close(m.e.h)
    # control: the store mode displaced a guard's base (ES in the frame) in every arm
    assert 'store' not in modes or guarded, 'no EMS guard ran'
    return count


def graph():
    nodes = {n: ('WC2.EXE', off) for n, off in enumerate((0, 10, 20, 3, 30, 40, 6, 15, 25))}
    insns = {nodes[n]: decode(bytes.fromhex(code), 0) for n, code in
             ((0, '90'), (1, '90'), (2, 'c3'), (3, 'e80000'),
              (4, '90'), (5, 'c3'), (6, 'eb00'), (7, 'cb'), (8, '90'))}
    p = NS(succ={nodes[0]: [nodes[1]], nodes[1]: [nodes[2]],
                 nodes[2]: ['ret'], nodes[3]: [nodes[4]],
                 nodes[4]: [nodes[5]], nodes[5]: ['ret'],
                 nodes[6]: [nodes[0]], nodes[7]: ['ret'], nodes[8]: [nodes[2]]},
           call_site={nodes[3]: nodes[1]}, loop_heads=set(),
           hle={}, diagnostic_hooks={},
           units={'WC2.EXE': NS(manager_calls={})},
           node_insn=lambda n: insns.get(n))
    return p, nodes, insns


def check(validate):
    p, n, insns = graph()
    assert validate(p, n[0], n[2])[:2] == ({n[0], n[1]}, (n[2],))
    assert validate(p, n[3], n[2])[:2] == ({n[3], n[4], n[5], n[1]}, (n[2],))
    count = 2
    # RC5: loops are admitted; a root loop head is a resume, a callee's is not
    p, n, insns = graph()
    p.succ[n[1]] = [n[2], n[3]]
    p.loops = {n[3], n[4]}
    p.succ[n[4]] = [n[5], n[4]]
    row = validate(p, n[3], n[2])
    assert row.body == {n[3], n[4], n[5], n[1]} and row.loops == (n[3],)
    count += 1
    # U8: an early return in the range is another resume; a REP off the poll
    # set is compute; the divide-fault edge is a decline edge; `end` widens
    # the range past the return (compiled C's out-of-line loop bodies)
    p, n, insns = graph()
    p.succ[n[1]] = [n[7]]
    assert validate(p, n[3], n[2]).returns == (n[7], n[2])
    p, n, insns = graph()
    insns[n[4]] = decode(bytes.fromhex('f3aa'), 0)
    assert n[4] in validate(p, n[3], n[2]).body
    p, n, insns = graph()
    insns[n[1]] = decode(bytes.fromhex('f7f1'), 0)   # div cx; n[8] is past the range
    p.succ[n[1]], p.int0 = [n[2], n[8]], n[8]
    assert n[8] not in validate(p, n[3], n[2]).body
    p, n, insns = graph()
    p.succ[n[1]] = [n[8]]
    assert n[8] in validate(p, n[3], n[2], 26).body
    count += 4
    # user 2026-10-27: a root near call of the cell walk (its indirect rest
    # unresolved) is admitted and recorded; the walk is no callee
    p, n, insns = graph()
    p.succ[n[3]] = ['unknown', 'smc']
    row = validate(p, n[3], n[2])
    assert row.body == {n[3], n[1]} and row.walks == (n[3],), row
    count += 1
    # a stopping exit: the walk stops there, so the callee only it reaches stays out
    m = {k: ('WC2.EXE', off) for k, off in
         (('a', 0), ('b', 1), ('c', 2), ('d', 5), ('e', 6), ('x', 20), ('y', 21))}
    code = {m['a']: '90', m['b']: '90', m['c']: 'e80000', m['d']: '90', m['e']: '90',
            m['x']: '90', m['y']: 'c3'}
    ins = {k: decode(bytes.fromhex(v), 0) for k, v in code.items()}
    q = NS(succ={m['a']: [m['b'], m['e']], m['b']: [m['c']], m['c']: [m['x']],
                 m['d']: [m['e']], m['x']: [m['y']], m['y']: ['ret']},
           call_site={m['c']: m['d']}, loop_heads=set(), hle={}, diagnostic_hooks={},
           units={'WC2.EXE': NS(manager_calls={})}, node_insn=lambda k: ins.get(k))
    row = validate(q, m['a'], m['e'], None, True, (m['b'],))
    assert row.body == {m['a']} and row.returns == (m['b'], m['e']), row
    count += 1
    for defect in ('sync-access', 'callee-sync', 'unknown', 'recursion', 'early-return-outside',
                   'wrong-resume', 'io', 'interrupt', 'flags-control',
                   'nested-hook', 'manager', 'empty-successors', 'outside-range',
                   'empty-body', 'rep-diagnostic', 'diagnostic', 'ss-write',
                   'fault-edge-not-divide', 'fault-edge-not-int0', 'end-before-resume',
                   'walk-in-callee', 'walk-other-target', 'walk-far'):
        p, n, insns = graph()
        first, resume, end = n[3], n[2], None
        # I2: a row meeting the handler footprint (a non-loop sync point) rejects
        if defect == 'sync-access': p.sync = {n[1]: 'access'}
        elif defect == 'callee-sync': p.sync = {n[4]: 'access'}
        elif defect == 'unknown': p.succ[n[4]] = ['unknown']
        elif defect == 'recursion': p.succ[n[4]] = [n[3]]
        elif defect == 'early-return-outside': resume = n[7]   # n[2] lies past it
        elif defect == 'wrong-resume': resume = n[1]
        elif defect == 'io': insns[n[4]] = decode(b'\xee', 0)
        elif defect == 'interrupt': insns[n[4]] = decode(b'\xcd\x21', 0)
        elif defect == 'flags-control': insns[n[4]] = decode(b'\xfb', 0)
        elif defect == 'nested-hook': p.hle[n[4]] = (n[5], 'nested')
        elif defect == 'manager': p.units['WC2.EXE'].manager_calls[n[4][1]] = 'OTHER'
        elif defect == 'empty-successors': p.succ[n[4]] = []
        elif defect == 'outside-range': p.succ[n[1]] = [n[8]]
        elif defect == 'empty-body': first = resume
        elif defect == 'rep-diagnostic':   # a REP slice hook (replays) inside the body
            insns[n[4]] = decode(bytes.fromhex('f3aa'), 0)
            p.diagnostic_reps = {n[4]: 1}
        elif defect == 'fault-edge-not-divide': p.succ[n[1]], p.int0 = [n[2], n[8]], n[8]
        elif defect == 'fault-edge-not-int0':
            insns[n[1]] = decode(bytes.fromhex('f7f1'), 0)
            p.succ[n[1]] = [n[2], n[8]]
        elif defect == 'end-before-resume': end = 19
        elif defect == 'diagnostic': p.diagnostic_hooks[n[4]] = 1
        elif defect == 'ss-write': insns[n[4]] = decode(bytes.fromhex('8ed0'), 0)
        elif defect == 'walk-in-callee':     # a callee's cell walk call
            insns[n[4]] = decode(bytes.fromhex('ffd2'), 0)
            p.succ[n[4]], p.call_site[n[4]] = ['unknown', 'smc'], n[5]
        elif defect == 'walk-other-target': p.succ[n[3]] = ['smc', n[4]]
        elif defect == 'walk-far':
            insns[n[3]] = decode(bytes.fromhex('ff1f'), 0)
            p.succ[n[3]] = ['unknown', 'smc']
        try:
            validate(p, first, resume, end)
        except LowerError:
            count += 1
        else:
            raise AssertionError(f'{defect} admitted')
    return count


def emission(plant=False, missing_resume=False, kept_loop=False):
    """Temporary rows in memory check real Program integration, never hle.csv."""
    from unittest.mock import patch
    from translator import emit, image
    p = emit.Program()
    mod = 'SUPERTM.DRV'
    u = p.units[mod]

    def single(off):
        rets, escapes = p.reach((mod, off), {})
        assert len(rets) == 1 and not escapes, (hex(off), rets, escapes)
        resume = next(iter(rets))
        return resume, next(o for o, i in u.insns.items() if o + i.size == resume[1])

    first = (mod, 0x00992)
    resume, last = single(first[1])
    original = image.rows
    row = dict(module=mod, first=hex(first[1]), last=hex(last),
               service='contract_test_only', kind='compute', args='',
               reason='test admission/emission only; no replacement',
               oracle='tests/test_compute_contract.py', end='', resume='', exits='', entries='')
    # A second independent temporary row makes coexistence a positive control,
    # even when no other production compute row is enabled.
    other = (mod, 0x00ec0)
    other_resume, other_last = single(other[1])
    other_row = dict(row, first=hex(other[1]), last=hex(other_last), service='contract_test_other')
    # RC5: a row with loops is poll-free; its loop heads leave the sync set and are
    # resumes after its returns. SUPERTM.DRV 0000:1A4F: two returns (U8) and five
    # loops, seven resumes (the dispatch's table form).
    loop_root = (mod, 0x01a5b)
    loop_rets = ((mod, 0x01a95), (mod, 0x01ac8))
    loop_heads = tuple((mod, o) for o in (0x01a87, 0x01a8b, 0x01a98, 0x01aa1, 0x01ab6))
    loop_last = next(o for o, i in u.insns.items() if o + i.size == loop_rets[-1][1])
    loop_row = dict(row, first=hex(loop_root[1]), last=hex(loop_last), service='contract_test_loops')

    def rows(name):
        # a production row at one of the routines would be replaced by the test's own
        mine = {first[1], other[1], loop_root[1]}
        kept = [r for r in original(name)
                if not (name == 'hle.csv' and r['module'] == mod and int(r['first'], 16) in mine)]
        return kept + ([row, other_row, loop_row] if name == 'hle.csv' else [])

    real = compute.validate
    def validate(prog, n, *args, **kwargs):
        got = real(prog, n, *args, **kwargs)
        return got._replace(body=got.body - set(got.loops)) if kept_loop and n == loop_root else got
    with patch.object(image, 'rows', rows), patch.object(compute, 'validate', validate):
        candidate = emit.Program(units=p.units)
        if missing_resume:
            candidate.compute_resumes[loop_root].pop()
        lines, _ = candidate.module_text(mod)
    if plant:
        candidate.compute_rows.remove(other)
    assert candidate.compute_rows == p.compute_rows | {first, other, loop_root}
    for existing in p.compute_rows - {first, other, loop_root}:
        assert candidate.hle[existing] == p.hle[existing]
        assert existing in candidate.leaders
        assert candidate.compute_resumes.get(existing) == p.compute_resumes.get(existing)
    rows_loops = candidate.compute_bodies[loop_root]
    assert rows_loops.loops == loop_heads and rows_loops.returns == loop_rets
    # control: no production row holds the routine, so its loop heads are loops in the
    # production sync set, which the candidate's row takes them out of
    assert not {first, other, loop_root} & p.compute_rows, 'control: no production row'
    assert set(loop_heads) <= p.loops and set(loop_heads) <= p.loop_heads, 'control: loop heads'
    assert not set(loop_heads) & candidate.loop_heads, 'body loop head kept in the sync set'
    bodies = set().union(*(candidate.compute_bodies[n].body for n in (first, other, loop_root)))
    assert candidate.loop_heads == p.loop_heads - bodies, 'sync set changed elsewhere'
    targets = [*loop_rets, *loop_heads]
    assert candidate.compute_resumes[loop_root] == targets
    assert set(targets) <= candidate.leaders

    def in_copy(n):     # R6: a resume in a guarded component goes through its guard
        return any(n in nodes for _, _, nodes, _ in candidate.comps)
    lab = emit.label(*loop_root)
    dispatch = compute.resume_dispatch(f'{lab}_cx',
        [f'{lab}_cr{k}' if in_copy(t) else emit.label(*t) for k, t in enumerate(targets)],
        emit.hx(u.ip_of(loop_root[1])))
    start = lines.index(dispatch[0])
    assert lines[start:start + len(dispatch)] == dispatch, 'resume dispatch'
    loop_hook = compute.hook('rt_hle_contract_test_loops', dispatch[0][:-1],
                             emit.cs_expr(u.cs[loop_root[1]], mod))
    loop_start = lines.index('\tjsr rt_hle_contract_test_loops') - 1
    assert lines[loop_start:loop_start + len(loop_hook)] == loop_hook

    def plain_hook(n, resume, service):
        assert n in candidate.leaders and resume in candidate.leaders
        assert candidate.compute_bodies[n] == compute.validate(p, n, resume)
        assert n not in candidate.compute_resumes, 'one return keeps the plain hook'
        target = f'{emit.label(*n)}_cr' if in_copy(resume) else emit.label(*resume)
        hook = compute.hook(service, target, emit.cs_expr(u.cs[n[1]], mod))
        start = lines.index(f'\tjsr {service}') - 1
        assert lines[start:start + len(hook)] == hook, service
        assert any(line.startswith(emit.label(*resume) + ':') for line in lines)
    plain_hook(other, other_resume, 'rt_hle_contract_test_other')
    plain_hook(first, resume, 'rt_hle_contract_test_only')
    return 11


def snapshot(root, ram, regs, events, vga_mode=0x13, load_seg=LOADSEG, vram=True, name='entry'):
    """A DOSBox-X snapshot as tools/pc_run.py leaves it: trace/snap-NAME (ram.bin
    without VGA memory, vram.bin's chained planes, regs.txt) and trace/events.csv."""
    trace = root / 'trace'
    snap = trace / f'snap-{name}'
    snap.mkdir(parents=True, exist_ok=True)
    (snap / 'ram.bin').write_bytes(bytes(ram))
    if vram:
        planes = bytearray(0x40000)
        for a in range(0x10000):
            planes[((a & ~3) << 2) | (a & 3)] = (a * 7 + 3) & 0xFF
        (snap / 'vram.bin').write_bytes(planes)
    elif (snap / 'vram.bin').exists():
        (snap / 'vram.bin').unlink()
    (snap / 'regs.txt').write_text('icount=100\nhits=1\n' + ' '.join(f'{k}={v:04x}' for k, v in regs.items())
                                   + f'\nload_seg={load_seg:04x} vga_mode={vga_mode:02x}\n')
    lines = ['icount,kind,module,offset,detail']
    for k, (ax, bx, dx, status) in enumerate(events):
        call = f'67 ax={ax:04x} bx={bx:04x} cx=0000 dx={dx:04x}'
        lines += [f'{k}0,int,WC2.EXE,0x00d52,{call} ds=4229 es=4229']
        if status is not None:
            lines += [f'{k}0,svc,WC2.EXE,0x00d52,{call} si=0 di=0 bp=0 sp=0 ds=4229 es=4229 ss=4229 flags=7286',
                      f'{k}1,svc_ret,WC2.EXE,0x00d54,67 ax={status << 8:04x} bx={bx:04x} cx=0000 dx={dx:04x}'
                      ' si=0 di=0 bp=0 sp=0 ds=4229 es=4229 ss=4229 flags=7286']
    lines += [f'99,snapshot,WC2.EXE,0x56010,{name}', '100,snapshot,WC2.EXE,0x56010,later']
    (trace / 'events.csv').write_text('\n'.join(lines) + '\n')
    return snap


MAPS = [(0x4400 | k, k, 1, 0) for k in range(4)]     # pages 0-3 of handle 1 at 0-3


def loader():
    """The DOSBox-X snapshot loader's cases: VGA memory from vram.bin, the EMS
    frame's pages from the INT 67h log, and what it refuses."""
    import tempfile
    from tools import compute_oracle as O
    regs = dict(ax=0, bx=0, cx=0, dx=0, sp=0x100, bp=0, si=0, di=0,
                cs=0x2000, ip=0x100, ss=0x7000, ds=0x7000, es=0x7000, flags=0x202)
    ram = bytearray(0x100000)
    ram[0xa0000:0xb0000] = b'\xff' * 0x10000    # DOSBox-X: no VGA memory in RAM
    ram[0x20100:0x20103] = bytes.fromhex('268b05')    # mov ax, es:[di]
    count = 0
    with tempfile.TemporaryDirectory(prefix='compute-loader-') as d:
        root = Path(d)
        snap = snapshot(root, ram, regs, MAPS)
        got, _ = O.load_entry(snap)
        assert got[0xa0000:0xa0004] == bytes([3, 10, 17, 24]) and got[0xaffff] == (0xffff * 7 + 3) & 0xFF
        assert [h for h in got.holes] == [O.MODE13_HOLE]
        count += 1
        for es, di, ok, why in ((0xE000, 0x0000, True, None), (0xEFFF, 0x000E, True, None),
                                (0xB000, 0x0000, False, 'mode 13h'), (0xA000, 0xFFFE, True, None),
                                (0xA000, 0xFFFF, False, 'mode 13h')):
            r = dict(regs, es=es, di=di)
            snap = snapshot(root, ram, r, MAPS)
            saved, r = O.load_entry(snap)
            try:
                O.run(saved, r, (0x2000, 0x103))
            except ValueError as e:
                assert not ok and why in str(e), str(e)
            else:
                assert ok, f'{es:x}:{di:x} admitted'
            count += 1
        # the frame's pages: unmapped, mapped twice, released, a failed map, unmapped again
        for events, page, reason in (
                (MAPS[:3], 3, 'unmapped'),
                (MAPS[:3] + [(0x4403, 1, 1, 0)], 3, 'mapped twice'),
                (MAPS + [(0x4500, 0, 1, 0)], 0, 'released'),
                (MAPS[:3] + [(0x4403, 7, 1, 0x8a)], 3, 'unmapped'),
                (MAPS + [(0x4402, 0xffff, 1, 0)], 2, 'unmapped')):
            snap = snapshot(root, ram, dict(regs, es=0xE000 + page * 0x400), events)
            saved, r = O.load_entry(snap)
            assert any(reason in why for lo, hi, why in saved.holes
                       if lo == 0xE0000 + page * 0x4000), (reason, saved.holes)
            try:
                O.run(saved, r, (0x2000, 0x103))
            except ValueError as e:
                assert 'outside captured memory' in str(e) and reason in str(e), str(e)
            else:
                raise AssertionError(f'EMS frame page {reason} admitted')
            count += 1
        # refused outright: another video mode, no planes, another load segment, an
        # INT 67h call without its service log, an unmodelled mapping function, no log
        for kw, events, why in ((dict(vga_mode=3), MAPS, 'VGA mode'),
                                (dict(vram=False), MAPS, 'vram.bin'),
                                (dict(load_seg=LOADSEG + 1), MAPS, 'load segment'),
                                ({}, MAPS + [(0x4400, 0, 1, None)], 'service log'),
                                ({}, MAPS + [(0x5000, 0, 1, 0)], 'not modelled')):
            snap = snapshot(root, ram, regs, events, **kw)
            try:
                O.load_entry(snap)
            except (ValueError, FileNotFoundError) as e:
                assert why in str(e) or kw.get('vram') is False, (why, str(e))
            else:
                raise AssertionError(f'{why}: snapshot admitted')
            count += 1
        snap = snapshot(root, ram, regs, MAPS)
        (snap.parent / 'events.csv').unlink()
        try:
            O.load_entry(snap)
        except ValueError as e:
            assert 'events.csv' in str(e)
        else:
            raise AssertionError('snapshot without its log admitted')
        snap = snapshot(root, ram, regs, MAPS, name='other')
        try:
            O.load_entry(snap.parent / 'snap-missing')
        except (ValueError, FileNotFoundError):
            pass
        else:
            raise AssertionError('missing snapshot admitted')
        # a synthetic record names its mapping
        (root / 'syn').mkdir()
        write_entry(root / 'syn', bytes(O.X.RAM), regs)
        (root / 'syn' / 'ems.json').unlink()
        try:
            O.load_entry(root / 'syn')
        except ValueError as e:
            assert 'ems.json' in str(e)
        else:
            raise AssertionError('synthetic record without its mapping admitted')
        count += 3
    return count


def captured_memory():
    """Original and native reads/writes must not invent bytes past a snapshot."""
    import random
    import m68k_diff as D
    from tools import compute_oracle as O
    from translator.ir import FLAG_BIT, FLAGS
    from translator.support import HELPERS, equates
    import tempfile
    count = 0
    with tempfile.TemporaryDirectory(prefix='compute-bounds-') as d:
        root = Path(d)
        for op in ('8b07', '8907'):  # MOV AX,[BX], MOV [BX],AX
            code = bytes.fromhex(op)
            insn = decode(code, 0x100)
            body, _ = D.lower_case([insn], 0x2000, 'bounds', 0x102)
            source = [equates()] + [f'{n} equ ${a:x}' for n, a in D.STUB_AT.items()]
            source += [f'rt_irq_pending equ ${D.PENDING:x}', f'\torg ${D.CODE:x}'] + body + [HELPERS]
            binary = D.assemble('\n'.join(source), root / 'bounds.bin')
            for offset, valid in ((0x0e, True), (0x0f, False), (0x10, False)):
                ram = bytearray(0x100000)
                ram[0x20100:0x20102] = code
                ram[-2:] = b'\x34\x12'
                regs = dict(ax=0xabcd, bx=offset, cx=0, dx=0, sp=0x100, bp=0, si=0, di=0,
                            cs=0x2000, ip=0x100, ss=0x7000, ds=0xffff, es=0x7000, flags=0x202)
                snap = snapshot(root, ram, regs, MAPS)
                saved, regs = O.load_entry(snap)
                assert saved.captured_bytes == 0x100000 and len(saved) == D.X.RAM
                try:
                    expected = O.run(saved, regs, (0x2000, 0x102))
                except ValueError as e:
                    assert not valid and 'outside captured memory' in str(e), str(e)
                else:
                    assert valid, 'original accepted uncaptured memory'
                m = D.M68k(saved)
                try:
                    m.load(binary)
                    O.watch_native(m)
                    flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
                    got, fl, fx, mem, outs, writes, info = m.run(D.CODE,
                        (regs, flags, 0, regs['ip'], []), random.Random(33), irq=False)
                    want = 'T_END' if valid else 'compute_uncaptured_memory'
                    assert info['stop'] == want, info
                    if valid:
                        assert not info['err'] and not outs
                        assert info['d7'] == 0x102
                        got.update(cs=regs['cs'], ip=info['d7'])
                        actual = dict(registers=got,
                            flags=fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS),
                            writes=writes, ram=m.gread(0, D.X.RAM), marks=O.marked(info['vram']))
                        assert not O.compare(expected, actual, FLAGS)
                        if op == '8b07':
                            assert got['ax'] == 0x1234
                        else:
                            assert actual['ram'][0xffffe:0x100000] == b'\xcd\xab'
                finally:
                    D.U.uc.uc_close(m.e.h)
                count += 2
    return count


def caught(what, run):
    try:
        run()
    except AssertionError:
        print(f'{what} caught', flush=True)
    else:
        raise AssertionError(f'{what} escaped')


def main():
    print('compute contract:', check(compute.validate), 'controls pass', flush=True)
    print('snapshot loader:', loader(), 'controls pass', flush=True)
    print('captured memory:', captured_memory(), 'controls pass', flush=True)
    print('compute differential:', differential(), 'recorded-state controls pass', flush=True)
    caught('compute differential: a store into the frame through 9F00h (unmarked by D9)',
           lambda: differential(cases=OTHER_SEGMENT))
    print('compute emission:', emission(), 'controls pass', flush=True)
    if '--sabotage' in sys.argv:
        from unittest.mock import patch
        from tools import compute_oracle as O
        caught('compute emission: lost independent row', lambda: emission(plant=True))
        caught('compute emission: lost loop-head resume', lambda: emission(missing_resume=True))
        caught('compute emission: body loop head kept in the sync set', lambda: emission(kept_loop=True))
        with patch.object(compute, 'forbidden', lambda p, n, ports=False, device=False: False):
            caught('compute contract: removed sync/effect admission guard', lambda: check(compute.validate))
        for plant in ('wrong-arm', 'word-result', 'lost-register', 'lost-store', 'vram-store',
                      'code-store', 'lost-flag', 'legacy-fallback', 'unguarded-ems', 'lost-mark'):
            caught(f'compute differential: {plant} plant', lambda: differential(plant))
        # control: the unguarded EMS access shows only where a guard displaces the base
        differential('unguarded-ems', modes=('live',))
        print('compute differential: unguarded-ems passes the live mode alone (control)', flush=True)
        with patch.object(O, 'marked', lambda calls: set(O.VGA)):
            differential('lost-mark')
        print('compute differential: lost-mark passes with every byte marked (control)', flush=True)
        with patch.object(O, 'memory_known', lambda *args: True):
            caught('captured memory: uncaptured-byte admission plant', captured_memory)
        with patch.object(O, 'frame_holes', lambda pages: []):
            caught('snapshot loader: EMS frame pages admitted unmapped plant', loader)
        with patch.object(O, 'MODE13_HOLE', (0, 0, 'none')):
            caught('snapshot loader: B0000h-BFFFFh admitted plant', loader)


if __name__ == '__main__':
    main()
