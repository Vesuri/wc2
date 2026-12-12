#!/usr/bin/env python3
"""Writers and readers of flight state over one pass, on the original x86 (interpolation-plan I1).

  flight_writers.py SNAPSHOT [--until WC2.EXE+x] [--watch NAME=DS:OFF+SIZE ...] [--limit N]

SNAPSHOT is a tools/pc_run.py snapshot directory (ram.bin, regs.txt, residency.csv), taken
at a flight pass label (`--snapshots NAME@WC2.EXE+05943#N`). The original's bytes run on
Unicorn x86-16 from the snapshot's registers to the first arrival at --until (default the
limiter wait `WC2.EXE+10636`), so one pass: input, the world wrapper, the draw and the tail.
Every write into a watched range and every read of a watched clock is logged by its
instruction's place (`MODULE+offset`, from the snapshot's residency map) and the watched
offset; the summary gives, per watched name, each writer with its count and the slots it
touched (offset / stride), in first-touch order.

INT 67h is modelled on the snapshot's frame mapping (tools/compute_oracle.py ems_mapping)
and its EMS pages (ems.bin with ems.csv, every open handle's pages, written by the
instrumented DOSBox-X's snapshot): a map (44h) writes the frame page's bytes back to the
page it held and copies the new page in; saving and restoring the map (47h, 48h) and the
frame address (41h) are kept. One page in two frame pages at once (DOSBox-X's one memory,
copies here) stops the run, as does a page ems.bin does not hold. The run stops loud at any other interrupt (DOS, BIOS, an
overlay load: the pass is not self-contained there), at the instruction limit, and on an access outside the snapshot's
RAM. A completed run prints `PASS_DONE` with the instruction count, its positive signal.
Unicorn's x86 is the trace's engine only: the values it computes are not compared here,
the places and the order are the result (DERIVED from the original's code on its state).
"""
import argparse
import bisect
import csv
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import uc as U  # noqa: E402
sys.path.insert(0, str(ROOT / "tools"))
import compute_oracle  # noqa: E402  (the EMS frame mapping from the trace's INT 67h log)

# name -> (DS offset, size, stride) ; DERIVED, interpolation-plan "Object slots"
DEFAULT_WATCH = {
    "position": (0x56FE, 67 * 12, 12),
    "velocity": (0x5A46, 67 * 12, 12),
    "class": (0x64AA, 67 * 2, 2),
}
DEFAULT_CLOCKS = {"tick_D130": (0xD130, 4), "tick_D134": (0xD134, 4)}


class Places:
    def __init__(self, snap: Path):
        rows = list(csv.DictReader((snap / "residency.csv").open()))
        self.spans = sorted((int(r["first_para"], 16), int(r["last_para"], 16), r["module"],
                             int(r["module_offset"], 16)) for r in rows)
        self.starts = [s[0] for s in self.spans]

    def name(self, linear: int) -> str:
        i = bisect.bisect_right(self.starts, linear >> 4) - 1
        if i >= 0:
            first, last, module, off = self.spans[i]
            if linear >> 4 <= last:
                return f"{module}+{linear - first * 16 + off:05X}"
        return f"lin:{linear:05X}"

    def linear(self, place: str) -> int:
        module, _, off = place.partition("+")
        off = int(off, 16)
        for first, last, m, moff in self.spans:
            if m == module and moff <= off < moff + (last - first + 1) * 16:
                return first * 16 + off - moff
        raise SystemExit(f"{place}: not resident in the snapshot")


def parse_watch(specs):
    out = {}
    for s in specs:
        name, _, rest = s.partition("=")
        off, _, size = rest.removeprefix("DS:").partition("+")
        size, _, stride = size.partition("/")
        out[name] = (int(off, 16), int(size, 0), int(stride or "1", 0))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("snapshot", type=Path)
    ap.add_argument("--until", default="WC2.EXE+10636")
    ap.add_argument("--watch", action="append", default=[], help="NAME=DS:OFF+SIZE[/STRIDE] (hex OFF)")
    ap.add_argument("--limit", type=int, default=50_000_000)
    ap.add_argument("--order", action="store_true", help="print every watched write in order")
    ap.add_argument("--all-ds", action="store_true",
                    help="also map every DS write outside the stack: per writer, the DS ranges it wrote")
    ap.add_argument("--root-frames", type=int, default=0,
                    help="with --all-ds: group writers by their N outermost call sites from the start")
    ap.add_argument("--frames", type=int, default=2,
                    help="name a writer by its instruction and its N innermost call sites (shadow call stack)")
    a = ap.parse_args()

    snap = a.snapshot
    ram = (snap / "ram.bin").read_bytes()
    regs = dict(kv.split("=") for kv in (snap / "regs.txt").read_text().split())
    places = Places(snap)
    watch = dict(DEFAULT_WATCH, **parse_watch(a.watch))
    ds = int(regs["ds"], 16)
    until = places.linear(a.until)

    e = U.Engine(U.ARCH_X86, U.MODE_16)
    e.map(0, 0x110000)
    e.write(0, ram)
    for r in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp", "cs", "ds", "es", "ss", "ip", "flags"):
        e.reg_write(U.X86[r], int(regs[r], 16))

    ranges = [(name, ds * 16 + off, ds * 16 + off + size, stride) for name, (off, size, stride) in watch.items()]
    clocks = [(name, ds * 16 + off, ds * 16 + off + size) for name, (off, size) in DEFAULT_CLOCKS.items()]
    writers = {name: OrderedDict() for name in watch}
    readers = {name: OrderedDict() for name in DEFAULT_CLOCKS}
    order, stop = [], []
    ds_writes = {}
    state = {"pc": 0, "n": 0}

    ring = []
    # Unicorn's real mode vectors INT n through the IVT: every vector the snapshot holds
    # points at a one-byte IRET in place of its handler, serviced in the code hook there
    handlers = {}
    for no in range(256):
        off, seg = int.from_bytes(ram[4 * no:4 * no + 2], "little"), int.from_bytes(ram[4 * no + 2:4 * no + 4], "little")
        handlers.setdefault(seg * 16 + off, no)
    for lin in handlers:
        e.write(lin, b"\xcf")

    calls = []                      # shadow call stack: (call site, return linear address)

    @U.CODE_CB
    def code(h, addr, size, user):
        while calls and calls[-1][1] == addr:   # returned to the instruction after a call
            calls.pop()
        raw = e.read(addr, 6)
        k = 0
        while raw[k] in (0x26, 0x2E, 0x36, 0x3E):
            k += 1
        op = raw[k]
        cs16 = e.reg_read(U.X86["cs"]) * 16
        if op == 0xE8:
            calls.append((addr, addr + k + 3))
        elif op == 0x9A:
            calls.append((addr, addr + k + 5))
        elif op == 0xFF and (raw[k + 1] >> 3) & 7 in (2, 3):
            mod, rm = raw[k + 1] >> 6, raw[k + 1] & 7
            n = 2 + (2 if mod == 2 or (mod == 0 and rm == 6) else 1 if mod == 1 else 0)
            calls.append((addr, addr + k + n))
        state["pc"] = addr
        ring.append(addr)
        if len(ring) > 4096:
            del ring[:2048]
        if addr in handlers:        # an IVT entry's handler: serviced here, then its IRET
            if not service(handlers[addr]):
                U.uc.uc_emu_stop(h)
        state["n"] += 1
        if state["n"] > a.limit:
            stop.append(f"instruction limit {a.limit}")
            U.uc.uc_emu_stop(h)

    @U.MEM_CB
    def mem(h, kind, addr, size, value, user):   # kind: Unicorn's UC_MEM_READ 16, UC_MEM_WRITE 17
        if addr + size > len(ram):
            stop.append(f"access outside the snapshot at {addr:X}")
            U.uc.uc_emu_stop(h)
            return True
        at = places.name(state["pc"])
        if a.frames:
            at += " < " + " < ".join(places.name(c) for c, _ in reversed(calls[-a.frames:]))
        if kind == 17 and a.all_ds and ds * 16 <= addr < ds * 16 + 0xF000:   # DS below the stack
            key = (" > ".join(places.name(c) for c, _ in calls[:a.root_frames]) or "(top)") \
                if a.root_frames else at
            ds_writes.setdefault(key, set()).update(range(addr - ds * 16, addr - ds * 16 + size))
        if kind == 17:
            for name, lo, hi, stride in ranges:
                if lo <= addr < hi:
                    slot = (addr - lo) // stride
                    w = writers[name].setdefault(at, [0, set()])
                    w[0] += 1
                    w[1].add(slot)
                    if a.order:
                        order.append((state["n"], at, name, slot, addr - lo - slot * stride))
        else:
            for name, lo, hi in clocks:
                if lo <= addr < hi:
                    readers[name][at] = readers[name].get(at, 0) + 1
        return True

    frame = compute_oracle.ems_mapping(snap.parent, snap.name.removeprefix("snap-"))
    saved = {}
    ems = {"calls": 0}
    store = {}
    if (snap / "ems.csv").exists():
        blob = (snap / "ems.bin").read_bytes()
        for r in csv.DictReader((snap / "ems.csv").open()):
            o = int(r["offset"])
            store[(int(r["handle"]), int(r["page"]))] = blob[o:o + 0x4000]

    def remap(pages):
        """Frame pages to `pages`: each changed one written back, the new one copied in."""
        if any(p is not None and pages.count(p) > 1 for p in pages):
            stop.append(f"EMS page in two frame pages {pages}")
            return False
        for phys, (old, new) in enumerate(zip(list(frame), pages)):
            if old == new:
                continue
            at = 0xE0000 + phys * 0x4000
            if isinstance(old, tuple):
                store[old] = e.read(at, 0x4000)
            if new is None:
                frame[phys] = None
                continue
            if new not in store:
                stop.append(f"EMS page {new} not in the snapshot's ems.bin")
                return False
            e.write(at, store[new])
            frame[phys] = new
        return True

    def r16(name):
        return e.reg_read(U.X86[name]) & 0xFFFF

    def service(no):
        here = places.name(state["pc"])
        ah, al = r16("ax") >> 8, r16("ax") & 0xFF
        ok = False
        if no == 0x67:
            ems["calls"] += 1
            if ah == 0x44 and al < 4:
                want = None if r16("bx") == 0xFFFF else (r16("dx"), r16("bx"))
                pages = list(frame)
                pages[al] = want
                ok = remap(pages)
            elif ah == 0x41:
                e.reg_write(U.X86["bx"], 0xE000)
                ok = True
            elif ah == 0x47:
                saved[r16("dx")] = list(frame)
                ok = True
            elif ah == 0x48 and r16("dx") in saved:
                ok = remap(saved.pop(r16("dx")))
        if ok:
            e.reg_write(U.X86["ax"], r16("ax") & 0x00FF)
            return True
        stop.append(f"interrupt {no:02X}h AX={r16('ax'):04X} BX={r16('bx'):04X} DX={r16('dx'):04X} "
                    f"at {here} (frame {frame})")
        return False

    @U.INTR_CB
    def intr(h, no, user):          # INT n (Unicorn continues after it) and exceptions
        if not service(no):
            U.uc.uc_emu_stop(h)

    e.hook(U.HOOK_CODE, code)
    e.hook(U.HOOK_MEM_WRITE, mem)   # a read hook breaks RETF (docs/x86-notes.md); clocks: --probes
    e.hook(U.HOOK_INTR, intr)
    begin = int(regs["cs"], 16) * 16 + int(regs["ip"], 16)
    err = e.start(begin, until)
    pc = e.reg_read(U.X86["cs"]) * 16 + e.reg_read(U.X86["ip"])
    if stop or err or pc != until:
        print(f"STOPPED: {stop or err} at {places.name(pc)} after {state['n']:,} instructions")
        print("  last: " + " ".join(places.name(x) for x in [r for r in ring if r >= 0x1000][-24:]))
        done = False
    else:
        done = True
    for name in watch:
        print(f"\n{name}: {len(writers[name])} writers")
        for at, (n, slots) in writers[name].items():
            s = sorted(slots)
            span = f"slots {s[0]}-{s[-1]} ({len(s)})" if len(s) > 1 else f"slot {s[0]}"
            print(f"  {at}  {n:6d} writes  {span}")
    if a.all_ds:
        def spans(offs):
            offs, out = sorted(offs), []
            for o in offs:
                if out and o <= out[-1][1] + 1:
                    out[-1][1] = o
                else:
                    out.append([o, o])
            return out
        print("\nDS writes by writer (DS offset ranges):")
        for at in sorted(ds_writes, key=lambda w: min(ds_writes[w])):
            sp = spans(ds_writes[at])
            text = " ".join(f"{x:04X}" if x == y else f"{x:04X}-{y:04X}" for x, y in sp[:12])
            print(f"  {at}: {text}{' …' if len(sp) > 12 else ''}")
    for name in DEFAULT_CLOCKS:
        print(f"\n{name} readers: " + (", ".join(f"{at} ({n})" for at, n in readers[name].items()) or "none"))
    if a.order:
        print("\norder (instruction, writer, array, slot, byte):")
        for row in order:
            print("  ", *row)
    if done:
        print(f"\nPASS_DONE {state['n']:,} instructions to {a.until}, {ems['calls']} INT 67h")
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
