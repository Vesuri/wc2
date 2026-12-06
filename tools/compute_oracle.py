#!/usr/bin/env python3
"""Original-x86 oracle for recorded compute-entry states (local files only).

Copied from Secret Weapons of the Luftwaffe's tools/compute_oracle.py by way of X-Wing
(its f7219dc, refined in e279c52 and 845f18a; docs/native-compute.md is the contract) and
adapted to Wing Commander II's machine: the EMS page frame, the mode 13h frame in VGA
memory and D9's video store marks (docs/translator-design.md, HLE).

Entry directory: a DOSBox-X snapshot (tools/pc_run.py: ram.bin, regs.txt, vram.bin,
and its trace's events.csv recorded with --services), or a synthetic test record
(ram.bin, regs.json, ems.json). All 16-bit registers, IP and FLAGS are required. The
caller supplies the original resume CS:IP and its translator-derived live flags. No
native implementation or expected result is stored in this module.

The adaptations (X-Wing's, then WC2's), each failing closed:
- The EMS page frame E0000h-EFFFFh holds what the snapshot's mapping put there (the
  tracer reads it through DOSBox-X's page handlers). The mapping comes from the trace's
  INT 67h service log up to the snapshot (synthetic: ems.json). A frame page that is
  unmapped, mapped after its handle's release, or one of two frame pages holding the
  same logical page (DOSBox-X maps them as one memory, Unicorn as two) is uncaptured:
  any access to it, original or native, fails. Plain bytes given to run() have no
  mapping: the whole frame is uncaptured.
- A DOSBox-X snapshot's ram.bin does not hold VGA memory: A0000h-AFFFFh is rebuilt from
  vram.bin (chained mode 13h, the only mode accepted), and B0000h-BFFFFh, unmapped in
  that mode, is uncaptured. Its load segment must be the translator's (LOADSEG).
- The native side runs the EMS guards' two outcomes (`ems_harness`): 'live', the frame
  pages hold the mapped pages' bytes and a guard returns the plain base, and 'store',
  no frame page holds them (but those the entry's DS or SS loads made live) and a
  guard within the frame returns a base displaced onto a separate store, as
  src/runtime/ems.c guard() does, the frame's own bytes inverted; any other guarded
  access copies in the pages it meets (ems.c rt_ems_touch: the whole window for a
  string with DF set, both ends of a word wrapping at FFFFh). rt_ems_seg,
  rt_ems_ds_leave and rt_ems_restore (outside an interrupt's hold, which a compute row
  never is) copy in DS's and SS's pages (ems.c rt_ems_segments). An access to the
  frame of a page not live, or to the store of a page made live, stops the run.
  tests/m68k_diff.py's own guard model (a shadow of the accessed bytes) is undone at
  each guard's return: the harness alone decides the base.
- compare() also requires every frame byte the native wrote (A0000h + 64000 bytes,
  rt_vram_mark's clip) to be covered by its rt_vram_mark calls (WC2's D9: d7.w the
  offset in segment A000h, d6.l the bytes; there is no rt_vram_mark_short, rt_vram_ds
  or entry marking). A run without its marks recorded (M68k.vram_calls left None) is a
  failure.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tools'))
import uc as U
import x86_diff as X
from translator.decode import decode
from translator.interp import State, step
from translator.ir import FLAG_BIT, FLAGS
from translator.lower import LOADSEG

FRAME_SEG = 0xE000                  # ems.c EMS_FRAME
FRAME = range(0xE0000, 0xF0000)     # the EMS page frame, four pages
EMS_PAGE = 0x4000
EMS_GUARDED = 0xD001                # lower.py ems_guard: windows from here may meet the frame
VRAM = range(0xa0000, 0xc0000)
VGA = range(0xa0000, 0xa0000 + 64000)   # mode 13h frame, rt_vram_mark's clip
MODE13_HOLE = (0xb0000, 0xc0000, 'VGA B0000h-BFFFFh, unmapped in mode 13h')


class CapturedRAM(bytes):
    """Mapped test RAM with the recorded extent retained, not inferred from padding,
and the uncaptured ranges inside it: (lo, hi, reason)."""
    def __new__(cls, data, captured_bytes, holes=()):
        if not 0 < captured_bytes <= len(data):
            raise ValueError('invalid captured-memory extent')
        ram = super().__new__(cls, data)
        ram.captured_bytes = captured_bytes
        ram.holes = tuple(holes)
        return ram


def holes_of(ram):
    """Plain bytes carry no EMS mapping: the frame is uncaptured."""
    if isinstance(ram, CapturedRAM):
        return ram.holes
    return ((FRAME.start, FRAME.stop, 'EMS frame without its mapping'),)


def memory_known(addr, size, captured_bytes, holes=()):
    return 0 <= addr and 0 < size and addr + size <= captured_bytes and \
        not any(addr < hi and lo < addr + size for lo, hi, _ in holes)


def hole_reason(addr, size, holes):
    return next((why for lo, hi, why in holes if addr < hi and lo < addr + size), None)


def frame_holes(pages):
    """pages: four (handle, logical page) or None (unmapped) or a reason string."""
    keys = [p for p in pages if isinstance(p, tuple)]
    out = []
    for k, p in enumerate(pages):
        lo = FRAME.start + k * EMS_PAGE
        if p is None:
            out.append((lo, lo + EMS_PAGE, f'EMS frame page {k} unmapped'))
        elif isinstance(p, str):
            out.append((lo, lo + EMS_PAGE, f'EMS frame page {k} {p}'))
        elif keys.count(p) > 1:
            out.append((lo, lo + EMS_PAGE,
                        f'EMS frame page {k}: handle {p[0]:x} page {p[1]:x} mapped twice'))
    return out


def ems_mapping(trace, name):
    """The frame's pages at snapshot `name` from the trace's INT 67h log (events.csv,
recorded with --services: every call's status is its svc_ret's AH). The tracer logs
every INT 67h as `int` and, with --services, from module code as `svc`/`svc_ret`."""
    events = trace / 'events.csv'
    if not events.exists():
        raise ValueError(f'{trace}: no events.csv for the EMS frame mapping')
    pages = [None] * 4
    saved = {}
    ints = svcs = 0
    pending = None
    reached = False
    import subprocess
    # only INT 67h's lines and the snapshots: the log holds every software INT
    proc = subprocess.Popen(['grep', '-E', r'^[0-9]+,((int|svc|svc_ret),[^,]*,[^,]*,67 |snapshot,)',
                             str(events)],
                            stdout=subprocess.PIPE, text=True, errors='replace')
    rows = (line.rstrip('\n').split(',', 4) for line in proc.stdout)
    for _icount, kind, _mod, _off, detail in rows:
        if kind == 'snapshot':
            if detail == name:
                reached = True
                break
            continue
        if not detail.startswith('67 '):
            continue
        regs = dict(kv.split('=') for kv in detail.split()[1:])
        ax = int(regs['ax'], 16)
        if kind == 'int':
            ints += 1
        elif kind == 'svc':
            svcs += 1
            if pending is not None:
                raise ValueError('EMS service log: a call before the previous returned')
            pending = (ax, int(regs['bx'], 16), int(regs['dx'], 16))
        elif kind == 'svc_ret':
            if pending is None:
                raise ValueError('EMS service log: a return without its call')
            (cax, bx, dx), pending = pending, None
            if ax >> 8:
                continue        # failed: the mapping stays
            fn = cax >> 8
            if fn == 0x44:
                phys = cax & 0xff
                if phys > 3:
                    raise ValueError(f'EMS map of physical page {phys}')
                pages[phys] = None if bx == 0xffff else (dx, bx)
            elif fn == 0x45:
                pages = [f'mapped after handle {dx:x} was released'
                         if isinstance(p, tuple) and p[0] == dx else p for p in pages]
            elif fn == 0x47:    # save the page map under handle DX (one per handle)
                if dx in saved:
                    raise ValueError(f'EMS map saved twice under handle {dx:x}')
                saved[dx] = list(pages)
            elif fn == 0x48:    # restore handle DX's saved map, releasing it
                if dx not in saved:
                    raise ValueError(f'EMS map restored under handle {dx:x} without a save')
                pages = saved.pop(dx)
            elif fn not in (0x40, 0x41, 0x42, 0x43, 0x46, 0x4b, 0x4c):
                raise ValueError(f'EMS function {fn:02x}h is not modelled')
    proc.stdout.close()
    proc.wait()
    if not reached:
        raise ValueError(f'{trace}: snapshot {name} is not in events.csv')
    if ints != svcs:
        raise ValueError(f'EMS calls without their service log ({ints} INT 67h, {svcs} logged): '
                         'record with --services')
    if pending is not None:
        raise ValueError('EMS service log: the snapshot is inside an INT 67h call')
    return pages


def load_entry(path):
    ram = (path / 'ram.bin').read_bytes()
    captured_bytes = len(ram)
    if (path / 'regs.json').exists():
        regs = json.loads((path / 'regs.json').read_text())
        if not (path / 'ems.json').exists():
            raise ValueError('synthetic entry requires its EMS frame mapping (ems.json)')
        pages = [tuple(p) if isinstance(p, list) else p
                 for p in json.loads((path / 'ems.json').read_text())]
        if len(pages) != 4 or any(not (p is None or isinstance(p, tuple) and len(p) == 2)
                                  for p in pages):
            raise ValueError('ems.json: four [handle, page] or null')
        holes = frame_holes(pages)
    else:
        recorded = dict(kv.split('=') for kv in (path / 'regs.txt').read_text().split())
        regs = {r: int(recorded[r], 16) for r in X.REGS + X.SEGS + ('ip', 'flags')}
        if len(ram) != 0x100000:
            raise ValueError('DOSBox snapshot requires 1 MiB RAM')
        if int(recorded.get('load_seg', '0'), 16) != LOADSEG:
            raise ValueError(f"snapshot load segment {recorded.get('load_seg')} is not LOADSEG")
        if int(recorded.get('vga_mode', '0'), 16) != 0x13:
            raise ValueError(f"snapshot VGA mode {recorded.get('vga_mode')}: only chained 13h is modelled")
        if not (path / 'vram.bin').exists():
            raise ValueError('snapshot without vram.bin: VGA memory is not in ram.bin')
        planes = (path / 'vram.bin').read_bytes()
        if len(planes) < 0x40000:
            raise ValueError('snapshot vram.bin requires the four 64 KiB planes')
        ram = bytearray(ram)
        ram[0xa0000:0xb0000] = bytes(planes[((a & ~3) << 2) | (a & 3)] for a in range(0x10000))
        ram = bytes(ram) + bytes(X.RAM - len(ram))
        holes = [MODE13_HOLE] + frame_holes(ems_mapping(path.parent, path.name.removeprefix('snap-')))
    if len(ram) != X.RAM or set(regs) != set(X.REGS + X.SEGS + ('ip', 'flags')):
        raise ValueError('entry requires complete RAM and register state')
    if any(type(v) is not int or not 0 <= v <= 0xffff for v in regs.values()):
        raise ValueError('entry registers must be 16-bit integers')
    return CapturedRAM(ram, captured_bytes, holes), regs


def check_code_writes(written, fetched):
    """A static compute entry may not rewrite instructions it executes."""
    if written & fetched:
        raise ValueError('oracle self-modifying code entry')


class DivideFault(ValueError):
    """The original raised INT 00h (U8): the native must decline before any
mutation in its segment. `state` is the original's at the faulting instruction
(registers with its IP, FLAGS, undefined flags, RAM, written addresses), where
the declined generated code enters rt_fault."""

    def __init__(self, message, state):
        super().__init__(message)
        self.state = state


def run(ram, registers, resume, limit=100000, returns=(), cells=frozenset(), skip=None):
    """Execute original bytes, stopping *before* the guest return.

`returns` (U8): the row's other root returns or endpoints, CS:IP, stopped
before like `resume`; `at` names the one reached. A divide error raises
DivideFault. `cells` (SWOTL user 2026-10-27, native-compute "Code writes and the
cell walk"): linear addresses of D16 cell caches (`cell_addresses`) whose writes
may meet fetches (the RET plant the walk executes, its restore); every other
code write still fails, and compare checks the cells' write addresses.
`skip`: CS:IP -> passes; an endpoint inside a loop is run through that many times
before the run stops there (a native that exits at a later pass of it).

IR supplies only the undefined-flag mask. Unicorn supplies all expected values,
flow and writes. Faults, external effects (INT 67h among them) and accesses to
uncaptured memory (an EMS frame page without its mapping, VGA memory outside mode
13h's frame) fail closed; their guard/fallback cases belong in the block
differential before a compute row can be enabled.
    """
    x = X.Oracle(ram)
    captured_bytes = getattr(ram, 'captured_bytes', len(ram))
    holes = holes_of(ram)
    outside = []

    @U.MEM_CB
    def access(h, kind, addr, size, value, user):
        if not memory_known(addr, size, captured_bytes, holes):
            outside.append((addr, size, hole_reason(addr, size, holes)))
            x.e.stop()
        return True

    hooked = [x.e, x.e.hook(U.HOOK_MEM_READ | U.HOOK_MEM_WRITE, access)]
    regs = dict(registers)
    word = regs.pop('flags')
    flags = {f: (word >> FLAG_BIT[f]) & 1 for f in FLAGS}
    state = State(dict(regs, flagsx=word & 0xf000), dict(flags), bytearray(ram), regs['ip'])
    written, fetched, count = set(), set(), 0
    # The original return remains generated: modifying it is outside the
    # contract even though this oracle stops immediately before executing it.
    ends = {tuple(resume), *(tuple(r) for r in returns)}
    for cs, ip in ends:
        return_at = cs * 16 + ip
        if memory_known(return_at, 1, captured_bytes, holes) and \
                ram[return_at] in (0xc2, 0xc3, 0xca, 0xcb):
            return_size = 3 if ram[return_at] in (0xc2, 0xca) else 1
            fetched.update(range(return_at, min(return_at + return_size, captured_bytes)))
    passes = dict(skip or {})
    try:
        while True:
            here = (regs['cs'], regs['ip'])
            if here in ends:
                if not passes.get(here):
                    break
                passes[here] -= 1
            if count >= limit:
                raise ValueError('oracle instruction limit before resume')
            at = regs['cs'] * 16 + regs['ip']
            check_code_writes(written - cells, {at})
            insn = decode(x.e.read(at, 16), regs['ip'])
            if not memory_known(at, insn.size, captured_bytes, holes):
                raise ValueError('oracle instruction fetch outside captured memory')
            fetched.update(range(at, at + insn.size))
            check_code_writes(written - cells, fetched)
            step(state)  # only state.undef is used as expected-result metadata
            case = (regs, flags, word & 0xf000, regs['ip'], [])
            if insn.op == 'retf' and hooked[0] is x.e:
                # Unicorn: a far return stepped under this memory hook leaves IP at the
                # RETF (docs/x86-notes.md); its stack words are checked here and the
                # step runs without the hook
                ss16, sp = regs['ss'] * 16, regs['sp']
                if not all(memory_known(ss16 + ((sp + k) & 0xffff), 1, captured_bytes, holes)
                           for k in range(4)):
                    raise ValueError('oracle access outside captured memory: a far return\'s stack')
                x.e.unhook(hooked[1])
                try:
                    err, regs, word, mem, ints, outs, writes = x.run(case, 1)
                finally:
                    hooked[:] = [x.e, x.e.hook(U.HOOK_MEM_READ | U.HOOK_MEM_WRITE, access)]
            else:
                err, regs, word, mem, ints, outs, writes = x.run(case, 1)
            if outside:
                raise ValueError(f'oracle access outside captured memory: {outside}')
            if ints[:1] == [0] and insn.op in ('div', 'idiv', 'aam') and not outs:
                raise DivideFault(f'oracle divide error at {at:05x}', dict(
                    registers=dict(case[0]), flags=word, undefined=sorted(state.undef),
                    ram=bytes(state.mem[:X.RAM]), writes=set(written)))
            if err or ints or outs or 'trap' in regs or insn.op == 'in':
                raise ValueError(f'oracle external effect/fault at {at:05x}: {err, ints, outs}')
            written.update(writes)
            check_code_writes(written - cells, fetched)
            flags = {f: (word >> FLAG_BIT[f]) & 1 for f in FLAGS}
            state.regs.update(regs, flagsx=word & 0xf000)
            state.ip, state.flags = regs['ip'], dict(flags)
            for addr, value in mem.items():
                state.mem[addr] = value
            count += 1
        if not count:
            raise ValueError('zero-instruction oracle is not coverage')
        return dict(registers=regs, flags=word, undefined=sorted(state.undef),
                    writes=written, ram=x.e.read(0, X.RAM), instructions=count,
                    at=(regs['cs'], regs['ip']))
    finally:
        U.uc.uc_close(x.e.h)


def code_addresses(p, seg0):
    """Linear addresses of every decoded guest instruction byte (compare's `code`).
`seg0`: module -> the segment its CS values are relative to (m68k_blocks.SEG0)."""
    return frozenset((seg0[m] + u.cs[o]) * 16 + u.ip_of(o) + k
                     for m, u in p.units.items() for o, i in u.insns.items() for k in range(i.size))


def cell_addresses(p, loadseg=LOADSEG):
    """Linear addresses of the D16 cell caches' bytes (run's `cells`; compare's
`code` for a row that calls the walk). Cells lie in the load segment's modules
(emit.cell_regions: none in the driver)."""
    return frozenset(a for _, seg, first, n in p.cells
                     for a in range((loadseg + seg) * 16 + first, (loadseg + seg) * 16 + first + n))


def marked(calls):
    """The frame bytes (linear) the native's D9 calls mark: rt_vram_mark's (d6, d7)
(M68k.vram_calls: d7.w the offset in segment A000h, d6.l the bytes, the offset
wrapping at 64 KiB, clipped to the frame). None (calls not recorded) stays None."""
    if calls is None:
        return None
    out = set()
    for d6, d7 in calls:
        off = d7 & 0xffff
        for k in range(min(d6 & 0xffffffff, 0x10000)):
            frame = (off + k) & 0xffff
            if frame < len(VGA):
                out.add(VGA.start + frame)
    return out


UNMARKED = 'unmarked'   # compare's `marks` for code outside D9 (emit.VRAM_MODULES)


def compare(expected, actual, live, code=frozenset()):
    """No register/memory ignore list. Dead/undefined *status* flags only omitted.

RC5: all RAM at the resume (the EMS frame as mapped, the mode 13h frame included);
written-address sets only for code (`code`, linear addresses: SMC) and VRAM. Nothing
observes the order or count of other writes. D9: actual['marks'] (marked()) must
cover every frame byte the native wrote; UNMARKED only for a module outside D9."""
    errors = []
    for r, v in expected['registers'].items():
        if actual['registers'].get(r) != v:
            errors.append(f'register {r}')
    checked = (set(live) | {'DF', 'IF', 'TF'}) - set(expected['undefined'])
    mask = 0x7000 | sum(1 << FLAG_BIT[f] for f in checked)
    if (expected['flags'] ^ actual['flags']) & mask:
        errors.append('live flags')

    def watched(writes):
        return {a for a in writes if a in VRAM or a in code}
    if watched(expected['writes']) != watched(actual['writes']):
        errors.append('code/VRAM write addresses')
    marks = actual.get('marks')
    if marks is None:
        errors.append('video marks not recorded')
    elif marks != UNMARKED:
        unmarked = {a for a in actual['writes'] if a in VGA} - set(marks)
        if unmarked:
            errors.append(f'video stores unmarked: {len(unmarked)} bytes from {min(unmarked):05x}')
    if expected['ram'] != actual['ram']:
        errors.append('RAM')
    return errors


def watch_native(m):
    """Stop the native run at any access outside the captured memory (guest RAM and
m68k_diff's shadow of it, M68k.shadow_base) and record rt_vram_mark's calls."""
    import m68k_diff as D
    captured_bytes = getattr(m.bg, 'captured_bytes', len(m.bg))
    holes = holes_of(m.bg)
    m.vram_calls = []

    @U.MEM_CB
    def access(h, kind, addr, size, value, user):
        if D.GUEST_LO + D.SHADOW <= addr:
            addr -= D.SHADOW
        if D.GUEST_LO <= addr and addr + size - 1 <= D.TOP:
            guest = D.TOP - addr - size + 1
            if not memory_known(guest, size, captured_bytes, holes):
                m.stop = 'compute_uncaptured_memory'
                m.e.stop()
        return True

    m.e.hook(U.HOOK_MEM_READ | U.HOOK_MEM_WRITE, access)


# ---- the EMS guards' outcomes on the native side ---------------------------------

STORE_DELTA = 0x2000000     # the store's displacement from guest memory (host bytes),
                            # clear of m68k_diff's SHADOW copy
STORE_GAP = 0x10000         # each page's store further from the previous one's, so 32 KiB
                            # unmapped lie past each page's end: a read past a guard's
                            # page stops the run
GUARDS = {'rt_ems_es': 'es', 'rt_ems_es_miss': 'es', 'rt_ems_ds': 'ds', 'rt_ems_ds_miss': 'ds'}
SEGMENTS = ('rt_ems_seg', 'rt_ems_ds_leave', 'rt_ems_restore')   # ems.c rt_ems_segments


def window_pages(seg):
    """Frame pages a segment's 64 KiB window meets (only from D001h: lower.py)."""
    if seg < EMS_GUARDED:
        return set()
    lo, hi = seg * 16, seg * 16 + 0x10000
    return {k for k in range(4) if lo < FRAME.start + (k + 1) * EMS_PAGE and FRAME.start + k * EMS_PAGE < hi}


def entry_live(regs, ds_guarded):
    """Frame pages live at an entry: SS's window, and DS's unless the code guards DS
(annotations/ems-ds.csv kind guard): rt_ems_seg copied them in at the load."""
    pages = window_pages(regs['ss'])
    if not ds_guarded:
        pages |= window_pages(regs['ds'])
    return pages


class EMSHarness:
    """mode 'live': every frame page holds its bytes, a guard returns the plain base.
mode 'store': pages not in `live` are held in a separate store, STORE_DELTA above
guest memory, their frame bytes inverted, each page's store apart from the others (STORE_GAP:
the bytes past a page's end are unmapped); a guard whose access lies within one such page
returns the base displaced onto its store, any other copies the pages its access meets
in (live) and returns the plain base (ems.c guard, rt_ems_touch); rt_ems_seg,
rt_ems_ds_leave and rt_ems_restore copy DS's and SS's pages in. The frame of a page not
live, or the store of a live page, is out of bounds: the run stops
('compute_unguarded_ems', 'compute_stale_ems'). In both modes m68k_diff's shadow of a
guarded access is undone at the guard's return. fold() puts the store back for the
comparison."""

    def __init__(self, m, mode, live=frozenset()):
        import m68k_diff as D
        if mode not in ('live', 'store'):
            raise ValueError(f'EMS harness mode {mode}')
        self.m, self.D, self.mode = m, D, mode
        self.live = set(range(4)) if mode == 'live' else set(live)
        self.guards = 0

        @U.CODE_CB
        def code(h, addr, size, user):
            # each stub is "illegal; rts": m68k_diff's hook at the illegal records the
            # call and goes on at the rts, where the guard's base is decided
            name = self.at.get(addr)
            if name:
                self.guard(name)

        self.at = {m.stub_at[n] + 2: n for n in (*GUARDS, *SEGMENTS) if n in m.stub_at}
        m.e.hook_range(U.HOOK_CODE, code, min(self.at), max(self.at))
        if mode == 'live':
            return
        top = D.TOP + STORE_DELTA
        for k in range(4):
            lo = FRAME.start + k * EMS_PAGE
            m.e.map(top + k * STORE_GAP - (lo + EMS_PAGE - 1), EMS_PAGE)
            if k not in self.live:
                data = m.gread(lo, EMS_PAGE)
                m.e.write(top + k * STORE_GAP - (lo + EMS_PAGE - 1), data[::-1])
                m.gwrite(lo, bytes(b ^ 0xff for b in data))
        self.top = top

        @U.MEM_CB
        def frame(h, kind, addr, size, value, user):
            linear = D.TOP - addr - size + 1
            pages = {(a - FRAME.start) // EMS_PAGE for a in (linear, linear + size - 1)}
            if pages & set(range(4)) - self.live:
                m.stop = 'compute_unguarded_ems'
                m.e.stop()
            return True

        def store_hook(gap):
            @U.MEM_CB
            def store(h, kind, addr, size, value, user):
                linear = top + gap - addr - size + 1
                if not memory_known(linear, size, getattr(m.bg, 'captured_bytes', len(m.bg)),
                                    holes_of(m.bg)):
                    m.stop = 'compute_uncaptured_memory'
                    m.e.stop()
                elif {(a - FRAME.start) // EMS_PAGE for a in range(linear, linear + size)} & self.live:
                    m.stop = 'compute_stale_ems'
                    m.e.stop()
                elif kind == 17:    # UC_MEM_WRITE: the store's bytes are guest writes
                    m.writes.update(range(linear, linear + size))
                return True
            return store

        m.e.hook_range(U.HOOK_MEM_READ | U.HOOK_MEM_WRITE, frame,
                       D.TOP - (FRAME.stop - 1), D.TOP - FRAME.start)
        for k in range(4):
            lo = top + k * STORE_GAP - (FRAME.start + (k + 1) * EMS_PAGE - 1)
            m.e.hook_range(U.HOOK_MEM_READ | U.HOOK_MEM_WRITE, store_hook(k * STORE_GAP), lo,
                           lo + EMS_PAGE - 1)

    def state(self):
        st = self.m.e.read(self.D.STATE, 16)
        return {'ds': int.from_bytes(st[0:2], 'big'), 'ss': int.from_bytes(st[2:4], 'big'),
                'es': int.from_bytes(st[4:6], 'big')}

    def unshadow(self, reg):
        """Undo m68k_diff's shadow of the access its hook just guarded (M68k.shadow_base)."""
        m = self.m
        for h, k in reversed(m.redirects.pop(reg, [])):
            m.e.write(h, m.e.read(h + self.D.SHADOW, k))
        m.redirect[reg] = 0

    def copy_in(self, pages):
        if self.mode == 'live':
            return
        for k in sorted(set(pages) - self.live):
            lo = FRAME.start + k * EMS_PAGE
            data = self.m.e.read(self.top + k * STORE_GAP - (lo + EMS_PAGE - 1), EMS_PAGE)
            self.m.gwrite(lo, data[::-1])
            self.live.add(k)

    def guard(self, name):
        m, segs = self.m, self.state()
        if name in SEGMENTS:
            if name == 'rt_ems_ds_leave':
                self.unshadow('a3')
            self.copy_in(window_pages(segs['ds']) | window_pages(segs['ss']))
            return
        seg = GUARDS[name]
        reg = 'a1' if seg == 'es' else 'a3'
        self.unshadow(reg)
        self.guards += 1
        base = self.D.TOP - segs[seg] * 16 - 0x7FFF
        off, n = m.r('d7') & 0xffff, m.r('d6') & 0xffffffff
        lo, hi = segs[seg] * 16 + off, segs[seg] * 16 + off + n
        pages = set(range((lo - FRAME.start) // EMS_PAGE, (hi - 1 - FRAME.start) // EMS_PAGE + 1))
        if n and off + n <= 0x10000 and FRAME.start <= lo and hi <= FRAME.stop \
                and len(pages) == 1 and not pages & self.live:
            base += STORE_DELTA + min(pages) * STORE_GAP
        elif not n:                         # the whole window (a string with DF set)
            self.copy_in(window_pages(segs[seg]))
        else:                               # the pages the access meets, a wrap's both ends
            spans = [(lo, min(hi, segs[seg] * 16 + 0x10000))]
            if off + n > 0x10000:
                spans.append((segs[seg] * 16, segs[seg] * 16 + off + n - 0x10000))
            self.copy_in({k for a, b in spans for k in range(4)
                          if a < FRAME.start + (k + 1) * EMS_PAGE and FRAME.start + k * EMS_PAGE < b})
        m.e.reg_write(U.M68K[reg], base)

    def fold(self):
        """The store's pages back into the frame: guest RAM as the runtime holds it."""
        if self.mode == 'store':
            self.copy_in(range(4))


def generated(path, module, first, cache, end=None, ems='live'):
    """Exercise the recorder/oracle against generated code (native hooks decline).

    This establishes the harness on original game entries. Future authorized
    native rows must additionally exercise their handled and fallback arms.
    `ems`: the EMS harness's mode (EMSHarness); run both.
    """
    import random
    import m68k_blocks as B
    from translator import compute, emit
    p = emit.Program()
    node = (module, first)
    if node in p.compute_bodies:
        if end is not None:
            raise ValueError('declared compute row cannot extend its range')
        region = p.compute_bodies[node]  # Program proved the row
    else:
        rets, escapes = p.reach(node, {})
        if escapes or not rets:
            raise ValueError('routine needs proved returns')
        region = compute.validate(p, node, max(rets), end)
    u = p.units[module]
    ram, regs = load_entry(path)
    seg0 = B.SEG0
    cs = (u.cs[first] + seg0[module]) & 0xffff
    if (regs['cs'], regs['ip']) != (cs, u.ip_of(first)):
        raise ValueError('snapshot is not at the requested entry')
    ends = {((u.cs[r[1]] + seg0[module]) & 0xffff, u.ip_of(r[1])): r for r in region.returns}
    expected = run(ram, regs, next(iter(ends)), returns=ends)
    resume = ends[expected['at']]
    end = expected['at']
    if region.body & p.ems_restores:
        raise ValueError('EMS restore code (ems-ds.csv restore): the interrupted DS is not modelled')
    cache.mkdir(parents=True, exist_ok=True)
    binary, addresses = B.program_image(p, cache)
    m = B.D.M68k(ram, B.STUB_AT, {p.hle[n][1] for n in p.compute_rows})
    try:
        m.load(binary)
        watch_native(m)
        harness = EMSHarness(m, ems, entry_live(regs, p.ems_guarded(module, first)))
        m.extra_stops = {addresses[emit.label(*r)]: 'compute_resume' if r == resume
                         else 'compute_other_return' for r in region.returns}
        flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
        got, fl, fx, mem, outs, writes, info = m.run(addresses[emit.label(*node)],
            (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), random.Random(33), irq=False)
        if info['err'] or info['stop'] != 'compute_resume' or outs or info['irq']:
            raise AssertionError(info)
        harness.fold()
        got.update(cs=end[0], ip=end[1])
        actual = dict(registers=got, flags=fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS),
                      writes=writes, ram=m.gread(0, X.RAM),
                      marks=marked(info['vram']) if module in emit.VRAM_MODULES else UNMARKED)
        errors = compare(expected, actual, p.live_in[resume], code_addresses(p, seg0))
        if errors:
            raise AssertionError(errors)
        return expected
    finally:
        U.uc.uc_close(m.e.h)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('entry', type=Path)
    ap.add_argument('--resume', help='hex CS:IP, before original return')
    ap.add_argument('--generated', help='compare generated MODULE+hex-offset (native hooks decline)')
    ap.add_argument('--end', help='hex range end past the return (hle.csv end, U8)')
    args = ap.parse_args()
    if args.generated:
        module, first = args.generated.split('+')
        for mode in ('live', 'store'):
            result = generated(args.entry, module, int(first, 16), ROOT / 'tmp/compute-oracle',
                               int(args.end, 16) if args.end else None, mode)
    else:
        if not args.resume:
            ap.error('--resume or --generated is required')
        ram, regs = load_entry(args.entry)
        result = run(ram, regs, tuple(int(n, 16) for n in args.resume.split(':')))
    print(json.dumps(dict(instructions=result['instructions'], writes=len(result['writes']),
                          registers=result['registers'], flags=result['flags'],
                          undefined=result['undefined'],
                          ram_sha256=hashlib.sha256(result['ram']).hexdigest()), sort_keys=True))


if __name__ == '__main__':
    main()
