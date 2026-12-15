#!/usr/bin/env python3
"""Call the original's routines on Unicorn x86-16 from a reference snapshot (interpolation-plan I2).

A library for the frame-rate checks (tools/frame_rate_check.py): `Guest(snapshot)` maps the
snapshot's 1 MiB and its EMS pages (ems.bin, ems.csv: tools/flight_writers.py's model),
`g.call(place, args, far=True)` pushes the word arguments right to left (the C calling
convention), a return address at a sentinel, and runs the routine's original bytes to
that return. The caller sets DS, the state the routine reads (`g.w16`, `g.w32` at DS
offsets) and reads the outcome back; `g.watch(place)` counts the runs of an instruction.
One EMS page may be mapped at two frame pages (DOSBox-X's one memory, two copies here that
must agree at every map and at the call's end). Ports: the PIT's channel 0 read back
through latches (the FM driver's OPL write delay),
OPL writes and status reads, VGA DAC writes and status reads. An interrupt other than an
INT 67h map, any other port, a fault, an access outside RAM or the instruction limit is a
loud stop (GuestStop).

Memory read hooks are not installed: under one, Unicorn's RETF leaves IP at the RETF and
pops twice (docs/x86-notes.md).
"""
import csv
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import uc as U  # noqa: E402
import compute_oracle  # noqa: E402
from flight_writers import Places  # noqa: E402

SENTINEL_SEG, SENTINEL_OFF = 0x0040, 0x00F0     # BIOS data area's intra-application gap: HLT
_LISTING = None


class GuestStop(RuntimeError):
    pass


class Guest:
    def __init__(self, snap: Path, limit: int = 20_000_000):
        self.snap = Path(snap)
        ram = (self.snap / "ram.bin").read_bytes()
        self.regs0 = {k: int(v, 16) for k, v in (kv.split("=") for kv in (self.snap / "regs.txt").read_text().split())
                      if k in ("ax", "bx", "cx", "dx", "si", "di", "bp", "sp", "cs", "ds", "es", "ss", "ip", "flags")}
        self.places = Places(self.snap)
        self.e = U.Engine(U.ARCH_X86, U.MODE_16)
        self.e.map(0, 0x110000)
        self.e.write(0, ram)
        self.size = len(ram)
        self.limit = limit
        self.frame = compute_oracle.ems_mapping(self.snap.parent, self.snap.name.removeprefix("snap-"))
        self.store, self.saved = {}, {}
        if (self.snap / "ems.csv").exists():
            blob = (self.snap / "ems.bin").read_bytes()
            for r in csv.DictReader((self.snap / "ems.csv").open()):
                o = int(r["offset"])
                self.store[(int(r["handle"]), int(r["page"]))] = blob[o:o + 0x4000]
        self.stop, self.n = [], 0
        self.e.write(SENTINEL_SEG * 16 + SENTINEL_OFF, b"\xf4")
        self.ds = self.regs0["ds"]

        @U.CODE_CB
        def code(h, addr, size, user):
            self.n += 1
            if self.n > self.limit:
                self.stop.append("instruction limit")
                U.uc.uc_emu_stop(h)

        @U.INTR_CB
        def intr(h, no, user):
            if not self._service(no):
                U.uc.uc_emu_stop(h)

        @U.MEM_CB
        def bad(h, kind, addr, size, value, user):
            self.stop.append(f"unmapped access {addr:X}")
            return False

        # ports: the PIT's channel 0 read back through latches (the FM driver's OPL write delay,
        # STRAX.DRV+0714, reads it) as a free-running count falling 100 a latch; OPL writes and
        # status reads; the VGA DAC writes and status reads (retrace toggling); any other port
        # stops the run
        pit = {"count": 0xFFFF, "bytes": []}

        @U.OUT_CB
        def out(h, port, size, value, user):
            if port == 0x43 and value & 0xFF in (0x06, 0x00):
                pit["count"] = (pit["count"] - 100) % 0x4DAE
                pit["bytes"] = [pit["count"] & 0xFF, pit["count"] >> 8]
            elif port not in (0x388, 0x389, 0x43, 0x3C7, 0x3C8, 0x3C9):
                self.stop.append(f"out {port:X},{value:X}")
                U.uc.uc_emu_stop(h)

        @U.IN_CB
        def inp(h, port, size, user):
            if port == 0x40 and pit["bytes"]:
                return pit["bytes"].pop(0)
            if port in (0x388, 0x389):
                return 0
            if port == 0x3DA:                    # the VGA status: retrace bits toggling a read
                pit["vga"] = pit.get("vga", 0) ^ 0x09
                return pit["vga"]
            self.stop.append(f"in {port:X}")
            U.uc.uc_emu_stop(h)
            return 0

        self.e.hook(U.HOOK_CODE, code)
        self.e.hook(U.HOOK_INTR, intr)
        self.e.hook(U.HOOK_INSN, out, U.X86_INS_OUT)
        self.e.hook(U.HOOK_INSN, inp, U.X86_INS_IN)

    # --- memory at DS offsets -------------------------------------------------------
    def lin(self, off, seg=None):
        return ((self.ds if seg is None else seg) << 4) + off

    def r16(self, off, seg=None, signed=False):
        return struct.unpack("<h" if signed else "<H", self.e.read(self.lin(off, seg), 2))[0]

    def r32(self, off, seg=None, signed=True):
        return struct.unpack("<i" if signed else "<I", self.e.read(self.lin(off, seg), 4))[0]

    def r8(self, off, seg=None, signed=False):
        return struct.unpack("<b" if signed else "<B", self.e.read(self.lin(off, seg), 1))[0]

    def w16(self, off, v, seg=None):
        self.e.write(self.lin(off, seg), struct.pack("<H", v & 0xFFFF))

    def w32(self, off, v, seg=None):
        self.e.write(self.lin(off, seg), struct.pack("<I", v & 0xFFFFFFFF))

    def w8(self, off, v, seg=None):
        self.e.write(self.lin(off, seg), struct.pack("<B", v & 0xFF))

    # --- EMS --------------------------------------------------------------------------
    def _remap(self, pages):
        """INT 67h's map: one logical page may sit in two frame pages (DOSBox-X maps them
        as one memory, Unicorn as two copies): the copies must agree at every map and at
        the call's end (a write through one copy that the other missed stops the run)."""
        if not self._aliases_agree():
            return False
        for phys, (old, new) in enumerate(zip(list(self.frame), pages)):
            if old == new:
                continue
            at = 0xE0000 + phys * 0x4000
            if isinstance(old, tuple):
                self.store[old] = self.e.read(at, 0x4000)
            self.frame[phys] = None
            if new is None:
                continue
            twin = [k for k, x in enumerate(self.frame) if x == new]
            if twin:
                self.e.write(at, self.e.read(0xE0000 + twin[0] * 0x4000, 0x4000))
            elif new in self.store:
                self.e.write(at, self.store[new])
            else:
                self.stop.append(f"EMS page {new} not in ems.bin")
                return False
            self.frame[phys] = new
        return True

    def _aliases_agree(self):
        for page in {x for x in self.frame if isinstance(x, tuple)}:
            copies = {bytes(self.e.read(0xE0000 + k * 0x4000, 0x4000))
                      for k, x in enumerate(self.frame) if x == page}
            if len(copies) > 1:
                self.stop.append(f"EMS page {page} in two frame pages written through one")
                return False
        return True

    def _reg(self, r):
        return self.e.reg_read(U.X86[r]) & 0xFFFF

    def _service(self, no):
        ah, al = self._reg("ax") >> 8, self._reg("ax") & 0xFF
        ok = False
        if no == 0x67:
            if ah == 0x44 and al < 4:
                pages = list(self.frame)
                pages[al] = None if self._reg("bx") == 0xFFFF else (self._reg("dx"), self._reg("bx"))
                ok = self._remap(pages)
            elif ah == 0x41:
                self.e.reg_write(U.X86["bx"], 0xE000)
                ok = True
            elif ah == 0x47:
                self.saved[self._reg("dx")] = list(self.frame)
                ok = True
            elif ah == 0x48 and self._reg("dx") in self.saved:
                ok = self._remap(self.saved.pop(self._reg("dx")))
        if ok:
            self.e.reg_write(U.X86["ax"], self._reg("ax") & 0x00FF)
            return True
        self.stop.append(f"interrupt {no:02X}h AX={self._reg('ax'):04X}")
        return False

    # --- calls ------------------------------------------------------------------------
    def segment_of(self, place: str):
        """(CS, IP) the snapshot runs `place` at: the listing's SEG:OFF (build/gen/WC2.EXE.ir)
        moved to the paragraph its module span is resident at."""
        global _LISTING
        if _LISTING is None:
            import call_tree
            _LISTING = call_tree.load_listing(ROOT / "build/gen/WC2.EXE.ir")
        off = int(place.split("+")[1], 16)
        if off not in _LISTING:
            raise GuestStop(f"{place}: not an instruction start in the listing")
        lseg = _LISTING[off][0]
        ip = off - lseg * 16
        for first, last, module, moff in self.places.spans:
            if module == "WC2.EXE" and moff <= off < moff + (last - first + 1) * 16:
                cs = first + (lseg * 16 - moff) // 16
                if (lseg * 16 - moff) % 16:
                    raise GuestStop(f"{place}: its segment is not paragraph-aligned to the span")
                return cs, ip
        raise GuestStop(f"{place}: not resident in the snapshot")

    def watch(self, place: str, when=None):
        """A counter of the times `place` runs (optionally only when `when(guest)` holds)."""
        seg, ip = self.segment_of(place)
        lin = seg * 16 + ip
        count = [0]

        @U.CODE_CB
        def hit(h, addr, size, user):
            if when is None or when(self):
                count[0] += 1
        self.e.hook_range(U.HOOK_CODE, hit, lin, lin)
        return count

    def call(self, place: str, args=(), far=True, regs=None):
        """Call `place` (`WC2.EXE+x`, resident in the snapshot) with word args; DX:AX back."""
        seg, ip = self.segment_of(place)
        r = dict(self.regs0, **(regs or {}))
        r["ds"] = self.ds
        sp = r["sp"]
        ss = r["ss"]
        stack = list(args)
        for v in reversed(stack):
            sp = (sp - 2) & 0xFFFF
            self.e.write(ss * 16 + sp, struct.pack("<H", v & 0xFFFF))
        if far:
            sp = (sp - 2) & 0xFFFF
            self.e.write(ss * 16 + sp, struct.pack("<H", SENTINEL_SEG))
            sp = (sp - 2) & 0xFFFF
            self.e.write(ss * 16 + sp, struct.pack("<H", SENTINEL_OFF))
            ret_lin = SENTINEL_SEG * 16 + SENTINEL_OFF
        else:
            # a near routine returns into its own segment: a HLT at the window's last byte,
            # its old byte restored after the call
            sp = (sp - 2) & 0xFFFF
            self.e.write(ss * 16 + sp, struct.pack("<H", 0xFFFF))
            ret_lin = seg * 16 + 0xFFFF
            kept = self.e.read(ret_lin, 1)
            self.e.write(ret_lin, b"\xf4")
        for k in ("ax", "bx", "cx", "dx", "si", "di", "bp", "es", "ss", "ds", "flags"):
            self.e.reg_write(U.X86[k], r[k])
        self.e.reg_write(U.X86["sp"], sp)
        self.e.reg_write(U.X86["cs"], seg)
        self.e.reg_write(U.X86["ip"], ip)
        self.stop, self.n = [], 0
        err = self.e.start(seg * 16 + ip, ret_lin)
        pc = self.e.reg_read(U.X86["cs"]) * 16 + self.e.reg_read(U.X86["ip"])
        if not far:
            self.e.write(ret_lin, kept)
        if not self.stop and not err:
            self._aliases_agree()
        if self.stop or err or pc != ret_lin:
            raise GuestStop(f"{place}: {self.stop or err} at {self.places.name(pc)} after {self.n} instructions")
        return self._reg("ax") | self._reg("dx") << 16
