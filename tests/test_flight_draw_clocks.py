#!/usr/bin/env python3
"""The draw-coupled clocks' owners (interpolation-plan I4.4, src/runtime/flight_tick.c,
annotations/hle.csv rows flight_count, flight_moved, flight_fresh, flight_frame) on the
original's code under Unicorn (tools/guest_call.py, m5f's world snapshot).

  test_flight_draw_clocks.py [--sabotage]

The scheduler draws more often than the world steps; the original draws once a step. The
rows act as rt_entry.s does, emulated here by code hooks at each row's first instruction
that send IP past its last (and for flight_frame set AX to DS:B376h), in two modes: a
picture with a world step (fresh) and one without (extra), both inside the scheduled draw.

- flight_count and flight_moved: the scheduled draw and pass tail, run whole from the
  snapshot in both modes, never increment the draw counter DS:43C5h and never enter the
  message expiry WC2.EXE+0806A, the subsystem faults +2C032, the nav refresh +08EF3 or the
  effect slots' work +47127 (W-01, interpolation-plan I5.3) (the world step runs them,
  flight_tick.c); the original draw and tail (no rows) do each (the positive control).
- flight_fresh and flight_frame: each row's range run alone from the snapshot's state
  (the registers its instructions read set): fresh, it changes the machine (the positive
  control); extra, it changes nothing but the stack below SP, and flight_frame leaves
  AX = DS:B376h.

Pass: FLIGHT_DRAW_CLOCKS_DONE.

--sabotage: one plant per row, the row left out (the original instruction runs in the
scheduled draw); each must fail.
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import call_tree  # noqa: E402
import guest_call as GC  # noqa: E402
import uc as U  # noqa: E402

SNAP = ROOT / "tmp/pc-runs/i1-m5f-world/trace/snap-m5f-0"
SERVICES = ("flight_count", "flight_moved", "flight_fresh", "flight_frame")
DRAW, TAIL = "WC2.EXE+05739", "WC2.EXE+0BB84"
MOVED = ("WC2.EXE+0806A", "WC2.EXE+2C032", "WC2.EXE+08EF3", "WC2.EXE+47127")
STACK_USE = 0x200                    # bytes below SP a range's calls may use
# registers a range's instructions read, where the snapshot's would not exercise it: the
# two toggles' stores get the stored byte's opposite
REGS = {0x07B5E: lambda g: {"bx": 2, "ax": g.r8(0xB172 + 2) ^ 1},
        0x0A8DE: lambda g: {"ax": g.r8(0x090D) ^ 1}}


def rows():
    out = []
    for r in csv.DictReader((ROOT / "annotations/hle.csv").open()):
        if r["module"] == "WC2.EXE" and r["service"] in SERVICES:
            out.append((int(r["first"], 16), int(r["last"], 16), r["service"]))
    return out


class Machine:
    def __init__(self, table):
        self.g = GC.Guest(SNAP, limit=200_000_000)
        self.ram = bytes(self.g.e.read(0, self.g.size))
        self.frame, self.store = list(self.g.frame), dict(self.g.store)
        lst = _listing()
        self.table = table
        self.drawing, self.tick, self.absent = False, False, set()
        self.hooks = []
        for first, last, service in table:
            cs, ip = self.g.segment_of(f"WC2.EXE+{first:05X}")
            rcs, rip = self.g.segment_of(f"WC2.EXE+{lst[last][3]:05X}")
            assert rcs == cs, f"+{first:05X}: the range crosses a segment"
            self.hooks.append(self.hook(first, service, cs * 16 + ip, rip))

    def hook(self, first, service, lin, resume):
        g = self.g

        @U.CODE_CB
        def hit(h, addr, size, user):
            if first in self.absent or not self.drawing:
                return
            if service in ("flight_fresh", "flight_frame") and self.tick:
                return
            if service == "flight_frame":
                g.e.reg_write(U.X86["ax"], g.r16(0xB376))
            g.e.reg_write(U.X86["ip"], resume)
        g.e.hook_range(U.HOOK_CODE, hit, lin, lin)
        return hit

    def reset(self):
        """The snapshot's machine again: its RAM, EMS frame and store put back."""
        self.g.e.write(0, self.ram)
        self.g.frame, self.g.store, self.g.saved = list(self.frame), dict(self.store), {}

    def ds(self):
        return self.g.e.read(self.g.ds * 16, 0x10000)

    def picture(self, drawing, tick):
        """The draw and the pass tail from the snapshot: (DS:43C5h's change, entries of
        the moved routines)."""
        self.reset()
        self.drawing, self.tick = drawing, tick
        before = self.g.r16(0x43C5)
        counts = [self.g.watch(p) for p in MOVED]
        self.g.call(DRAW)
        self.g.call(TAIL)
        self.drawing = False
        return (self.g.r16(0x43C5) - before) & 0xFFFF, [c[0] for c in counts]

    def range_run(self, first, last, tick):
        """The row's range alone from the snapshot's state: (DS before, DS after, AX)."""
        self.reset()
        g = self.g
        lst = call_tree.load_listing.cache
        cs, ip = g.segment_of(f"WC2.EXE+{first:05X}")
        rcs, rip = g.segment_of(f"WC2.EXE+{lst[last][3]:05X}")
        r = dict(g.regs0, **(REGS[first](g) if first in REGS else {}))
        for k in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp", "ss", "es", "flags"):
            g.e.reg_write(U.X86[k], r[k])
        g.e.reg_write(U.X86["ds"], g.ds)
        g.e.reg_write(U.X86["cs"], cs)
        g.e.reg_write(U.X86["ip"], ip)
        a = self.ds()
        # blocks translated in an earlier run there would skip the stop at the range's end
        g.e.drop_blocks(cs * 16 + ip, rcs * 16 + rip + 16)
        self.drawing, self.tick = True, tick
        g.stop, g.n = [], 0
        err = g.e.start(cs * 16 + ip, rcs * 16 + rip)
        self.drawing = False
        pc = g.e.reg_read(U.X86["cs"]) * 16 + g.e.reg_read(U.X86["ip"])
        if g.stop or err or pc != rcs * 16 + rip:
            raise GC.GuestStop(f"+{first:05X}: {g.stop or err} at {g.places.name(pc)}")
        return a, self.ds(), g._reg("ax"), r["sp"]


def _listing():
    if not hasattr(call_tree.load_listing, "cache"):
        call_tree.load_listing.cache = call_tree.load_listing(ROOT / "build/gen/WC2.EXE.ir")
    return call_tree.load_listing.cache


def changed(a, b, sp):
    """DS offsets that differ, but for the stack below SP."""
    return [o for o in range(0x10000) if a[o] != b[o] and not (sp - STACK_USE <= o < sp)]


def check(m):
    fails = []
    # flight_count, flight_moved: the whole draw and tail
    inc, counts = m.picture(drawing=False, tick=False)
    if inc != 1 or not all(counts):
        fails.append(f"positive control: the original draw counts {inc} and enters {counts}")
    for tick in (True, False):
        inc, counts = m.picture(drawing=True, tick=tick)
        if inc != 0:
            fails.append(f"{'fresh' if tick else 'extra'} picture: the draw counter moved {inc}")
        for place, n in zip(MOVED, counts):
            if n:
                fails.append(f"{'fresh' if tick else 'extra'} picture: {place} entered {n} times")
    # flight_fresh, flight_frame: each range alone
    for first, last, service in m.table:
        if service not in ("flight_fresh", "flight_frame"):
            continue
        a, b, _, sp = m.range_run(first, last, tick=True)
        if not changed(a, b, sp):
            fails.append(f"+{first:05X}: the fresh picture's run changed nothing (positive control)")
        a, b, ax, sp = m.range_run(first, last, tick=False)
        d = changed(a, b, sp)
        if d:
            fails.append(f"+{first:05X}: an extra picture changed DS:" + " ".join(f"{o:04X}" for o in d[:8]))
        if service == "flight_frame" and ax != a[0xB376] | a[0xB377] << 8:
            fails.append(f"+{first:05X}: AX {ax:04X}, not the step's frame")
    return fails


def main():
    _listing()
    table = rows()
    assert len(table) == 18, f"{len(table)} rows of the draw-coupled clocks"
    m = Machine(table)
    if "--sabotage" in sys.argv:
        missed = []
        for first, last, service in table:
            m.absent = {first}
            fails = check(m)
            print(f"plant +{first:05X} {service}: {'caught' if fails else 'MISSED'}"
                  + (f" ({fails[0]})" if fails else ""))
            if not fails:
                missed.append(first)
        m.absent = set()
        if missed:
            sys.exit(f"plants missed: {' '.join(f'+{x:05X}' for x in missed)}")
        print(f"FLIGHT_DRAW_CLOCKS_SABOTAGE_DONE {len(table)} plants caught")
        return
    fails = check(m)
    for f in fails:
        print("FAIL", f)
    if fails:
        sys.exit(1)
    print(f"FLIGHT_DRAW_CLOCKS_DONE {len(table)} rows")


if __name__ == "__main__":
    main()
