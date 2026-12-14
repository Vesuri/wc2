#!/usr/bin/env python3
"""The steering preview (design.md D33, src/runtime/flight_view_math.c flight_steer_keys)
against the original's input on Unicorn (tools/guest_call.py, m5f's world snapshot).

  test_flight_steer.py [--sabotage]

Between world steps the flight view previews the ramps the next input will set: the
guest's keyboard steering (WC2.EXE+04467) for each key flight_steer_keys picks from the
key reader's state (DS:D184h held, DS:CFECh repeat count, DS:A318h + A319h), in its order,
on saved state. The oracle is the original's event routine (WC2.EXE+04846: the device
poll, the key read +10100 posting press and repeat events, the event loop calling the
steering for each). For each case (a held key or two, a repeat count of 0, 1 or 2, start
ramps, Shift or none, the code input saw last) both start from the snapshot with the
same key state and action (none, and the burner's 1, which the view also owns); the ramps DS:440Eh, 4410h, 4412h they leave must be equal, and with the
words and codes flight_view.c saves put back the preview must leave the machine as it
found it, but for the 512 bytes of stack below the caller's SP (isolation).

The mouse rests at the position the original re-centres it to (INT 33h function 4, read
from a run with no key; with no key the ramps stay 0 there: the positive control). A case
whose original run calls the overlay manager (INT 3Fh: a key's translation through an
overlay) cannot run here and is left out, counted; at least MIN_CASES must compare.
Not previewed (the original's own one-step delay kept): release, keypad 5, the mouse and
the joystick. Pass: FLIGHT_STEER_DONE.

--sabotage: the plants, each of which must fail: the repeat rule dropped (every held key
an event), keypad 5 previewed, the keys in descending order, the held bit ignored, and
the isolation check's: a restore that misses the yaw ramp DS:4410h.
"""
import ctypes
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import guest_call as GC  # noqa: E402
import uc as U  # noqa: E402

SOURCE = ROOT / "src/runtime/flight_view_math.c"
SNAP = ROOT / "tmp/pc-runs/i1-m5f-world/trace/snap-m5f-0"
RAMPS = (0x440E, 0x4410, 0x4412)
# what flight_view.c saves and restores around the preview and the rate map
STACK_USE = 0x200                    # bytes below SP the guest calls may use
KEPT_WORDS = (0x440E, 0x4410, 0x4412, 0x00DC, 0x6752, 0x60D6, 0x6162, 0x61EE)
MIN_CASES = 600
N_KEYS = 12

PLANTS = {
    "repeat-rule": ("        if (count[i] != 0 && rep > count[i])\n            continue;\n", ""),
    "keypad-5": ("0x33, 0x34, 0x47, 0x48, 0x49, 0x4B, 0x4D,", "0x33, 0x34, 0x47, 0x48, 0x49, 0x4C, 0x4D,"),
    "descending": ("    for (int i = 0; i < FLIGHT_STEER_KEYS; i++) {\n        if ((held[i]",
                   "    for (int i = FLIGHT_STEER_KEYS - 1; i >= 0; i--) {\n        if ((held[i]"),
    "held-bit": ("        if ((held[i] & 0xC0) != 0x40)\n            continue;\n", ""),
}


class Guest(GC.Guest):
    """The snapshot with the mouse driver's two calls input makes: 3 (read) answers
    `mouse`, no buttons; 4 (set) is recorded."""
    mouse = (0, 0)

    def _service(self, no):
        ax = self._reg("ax")
        if no == 0x33 and ax == 3:
            self.e.reg_write(U.X86["bx"], 0)
            self.e.reg_write(U.X86["cx"], self.mouse[0])
            self.e.reg_write(U.X86["dx"], self.mouse[1])
            return True
        if no == 0x33 and ax == 4:
            self.centre = (self._reg("cx"), self._reg("dx"))
            return True
        return super()._service(no)


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def build(text, tmp):
    src = Path(tmp) / "flight_view_math.c"
    src.write_text(text)
    lib = Path(tmp) / "flight_steer.so"
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-I", str(ROOT / "src/runtime"),
                    "-o", str(lib), str(src)], check=True)
    lib = ctypes.CDLL(str(lib))
    lib.flight_steer_keys.restype = ctypes.c_int
    keys = (ctypes.c_uint8 * N_KEYS).in_dll(lib, "flight_steer_key")
    return lib, list(keys)


_BASE = {}


def fresh():
    """The snapshot's machine again: one engine, its RAM, EMS frame and store put back
    (a load takes 0.25 s, this well under 1 ms)."""
    if not _BASE:
        g = Guest(SNAP)
        _BASE.update(g=g, ram=bytes(g.e.read(0, g.size)), frame=list(g.frame), store=dict(g.store))
    g = _BASE["g"]
    g.e.write(0, _BASE["ram"])
    g.frame, g.store, g.saved = list(_BASE["frame"]), dict(_BASE["store"]), {}
    g.ds = g.regs0["ds"]
    g.centre = None
    return g


def guest(case, mouse):
    held, count, ramps, mods, last, action = case
    g = fresh()
    g.mouse = mouse
    g.w16(0xA354, 0)                    # the device poll due (its next time passed)
    g.w16(0xA356, 0)
    for k in range(256):
        g.w8(0xD184 + k, 0)
        g.w8(0xCFEC + k, 0)
    for k in held:
        g.w8(0xD184 + k, 0x40)
        g.w8(0xCFEC + k, count)
    for a, v in zip(RAMPS, ramps):
        g.w16(a, v)
    g.w16(0xD148, mods)
    g.w8(0x43C0, last)
    g.w16(0x6752, action)
    return g


def ramps_of(g):
    return tuple(s16(g.r16(a)) for a in RAMPS)


def original(case, mouse):
    g = guest(case, mouse)
    g.call("WC2.EXE+04846", ())
    return ramps_of(g)


def preview(lib, keys, case, mouse):
    g = guest(case, mouse)
    held = (ctypes.c_uint8 * N_KEYS)(*(g.r8(0xD184 + k) for k in keys))
    count = (ctypes.c_uint8 * N_KEYS)(*(g.r8(0xCFEC + k) for k in keys))
    pick = (ctypes.c_uint8 * N_KEYS)()
    rep = g.r8(0xA318, signed=True) + g.r8(0xA319, signed=True)
    n = lib.flight_steer_keys(held, count, rep, pick)
    last = g.r8(0x43C0)
    before = bytes(g.e.read(0, g.size))
    for k in pick[:n]:
        g.w8(0x43C1, last)
        g.w8(0x43C0, k)
        g.call("WC2.EXE+04467", ())
    got = ramps_of(g)
    # isolation: with the words and codes flight_view.c saves put back, nothing else moved
    # but the stack below the caller's SP
    for a in KEPT_WORDS:
        g.e.write(g.lin(a), before[g.lin(a):g.lin(a) + 2])
    for a in (0x43C0, 0x43C1):
        g.e.write(g.lin(a), before[g.lin(a):g.lin(a) + 1])
    after = bytes(g.e.read(0, g.size))
    ss, sp = g.regs0["ss"], g.regs0["sp"]
    low = ss * 16 + sp - STACK_USE      # the calls' frames: just below SP (SS is DGROUP)
    moved = [i for i in range(len(before)) if before[i] != after[i] and not low <= i < ss * 16 + sp]
    return got if not moved else ("moved", f"{moved[0]:05X}", len(moved))


def cases():
    keys = (0x33, 0x34, 0x47, 0x48, 0x49, 0x4B, 0x4D, 0x4F, 0x50, 0x51, 0x52, 0x53)
    helds = [[k] for k in keys] + [[0x48, 0x4B], [0x50, 0x4D], [0x47, 0x52], [0x33, 0x51],
             [0x48, 0x50], [0x4B, 0x4D], [0x52, 0x53], [0x47, 0x48]]
    for held in helds:
        for count in (0, 1, 2):
            for ramps in ((0, 0, 0), (5, -3, 2), (9, 9, 9), (-9, -9, -9)):
                for mods in (0, 0x60):
                    for action in (0xFFFF, 1):      # none, the burner (the view owns both)
                        yield (held, count, ramps, mods, 0x48 if count else 0x9E, action)


class Oracle:
    def __init__(self):
        g = guest(([], 0, (0, 0, 0), 0, 0x9E, 0xFFFF), (0, 0))
        g.call("WC2.EXE+04846", ())
        self.mouse = g.centre
        rest = original(([], 0, (0, 0, 0), 0, 0x9E, 0xFFFF), self.mouse)
        assert rest == (0, 0, 0), f"the mouse at the original's centre {self.mouse} still steers: {rest}"
        self.want, self.skipped = [], 0
        for case in cases():
            try:
                self.want.append((case, original(case, self.mouse)))
            except GC.GuestStop as e:
                if "interrupt 3Fh" not in str(e):
                    raise
                self.skipped += 1
        assert len(self.want) >= MIN_CASES, f"only {len(self.want)} cases ran ({self.skipped} called an overlay)"


def check(lib, keys, oracle):
    failures = []
    for case, want in oracle.want:
        got = preview(lib, keys, case, oracle.mouse)
        if got != want:
            held, count, ramps, mods, last, action = case
            failures.append(f"keys {[hex(k) for k in held]} count {count} ramps {ramps} mods {mods:#x} action {action:#x}: "
                            f"the original {want}, the preview {got}")
    return failures


def main() -> int:
    text = SOURCE.read_text()
    oracle = Oracle()
    print(f"{len(oracle.want)} cases, {oracle.skipped} left out (an overlay call), the mouse centre {oracle.mouse}")
    with tempfile.TemporaryDirectory() as tmp:
        if "--sabotage" in sys.argv:
            missed = 0
            for name, (old, new) in PLANTS.items():
                assert text.count(old) == 1, f"plant {name}: its line moved"
                with tempfile.TemporaryDirectory() as t2:
                    caught = check(*build(text.replace(old, new), t2), oracle)
                print(f"plant {name}: {'caught: ' + caught[0] if caught else 'MISSED'}")
                missed += not caught
            # the isolation check's plant: a restore that misses the yaw ramp
            global KEPT_WORDS
            KEPT_WORDS, kept = tuple(a for a in KEPT_WORDS if a != 0x4410), KEPT_WORDS
            caught = check(*build(text, tmp), oracle)
            KEPT_WORDS = kept
            print(f"plant restore-missed: {'caught: ' + caught[0] if caught else 'MISSED'}")
            missed += not caught
            print(f"FLIGHT_STEER_SABOTAGE {len(PLANTS) + 1 - missed} of {len(PLANTS) + 1} caught")
            return 1 if missed else 0
        failures = check(*build(text, tmp), oracle)
    for f in failures[:20]:
        print("FAIL", f)
    if failures:
        print(f"{len(failures)} failures of {len(oracle.want)}")
        return 1
    print("FLIGHT_STEER_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
