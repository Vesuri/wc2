#!/usr/bin/env python3
"""Clock inventory of the flight world (interpolation-plan I2.1, WC1 phase 7b).

  timing_inventory.py [--root WC2.EXE+x ...] [--trace DIR] [--snapshot DIR] [--csv OUT]

From each root (default the pass's world wrapper `WC2.EXE+04168`, its draw `+05739`, whose
render changes the world, and its tail `+0BB84`; docs/flight-timing.md) the static call closure
(tools/call_tree.py: direct calls, VROOMM stubs, switch tables and traced indirect calls
from annotations/indirect.csv), and in every routine the instructions that can make a
clock of the pass:

- counter: inc or dec of a DS variable or array element, add or sub of a constant to one,
  or the same through a register (`mov r,[X]` … inc/dec/add/sub r … `mov [X],r` within
  four instructions);
- modulo: a test or and of the update counter `DS:43C3` or the draw counter `DS:43C5`;
- worldcount: any other read of the update counter `DS:43C3` (a division or a stamp);
- drawcount: any read of the draw counter `DS:43C5` (WC1 FR-15);
- rng: a call of one of the game's three generators: the C library's rand `+00EE4`
  (state `DS:ABBA`), the shift register `+0E74C` (`DS:0B12`), the congruential `+150C7`
  (`DS:A904`);
- tick: a read of the 60 Hz counters `DS:D130`–`D137`.

Each entry is marked reached when its instruction executed in the trace's bitmap
(tools/pc_run.py's executed-WC2.EXE.bin, default the m5f reference run's). An indirect
transfer is followed through its annotation row's targets, through a far-pointer table
read from a reference snapshot (DATA_TABLES), or set aside with its reason when it is
infrastructure outside the pass's clocks (INFRASTRUCTURE); any other is an `unclassified`
entry, and the inventory fails while one remains. The entries are the audit's candidates, not its findings: docs/framerate-audit.md
classifies them (once-a-pass counter, countdown in passes, increment without a carried
fraction, sampled threshold, RNG draw a pass, byte counter, input edge).
"""
import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import call_tree as C  # noqa: E402

RNGS = {0x00EE4: "rand", 0x0E74C: "lfsr", 0x150C7: "lcg"}
ROOTS = ["WC2.EXE+04168", "WC2.EXE+05739", "WC2.EXE+0BB84"]

# site -> (table's DS offset, entries, what): far pointers read from the snapshot
DATA_TABLES = {0x41393: (0x8EB2, 50, "ship-action handlers by 7012[slot] (VROOMM stubs)")}

# site -> why the transfer holds no clock of the pass (DERIVED from the listing)
INFRASTRUCTURE = {
    0x004FA: "the C runtime's exit-handler table walk (DF60, count A938)",
    0x03C55: "VROOMM thunk: the overlay return trampoline (AD6A, pushed at +03B46)",
    0x03B34: "VROOMM thunk: the overlay return (AD74)",
    0x14421: "the graphics span driver hook (A83C, the +143BC span loop)",
    0x11CAF: "the resource loader's decompressor hook by format bits C0h (DD38)",
    0x11CD0: "the resource loader's decompressor hook by format bits C0h (DD3C)",
    0x09F14: "the graphics driver entry table (DF06, filled from the driver header at +56685)",
    0x31D96: "the graphics driver entry table (DF06)",
    0x35EB1: "the graphics driver entry table (DF06)",
    0x31D19: "the graphics driver entry table (DF0A)",
    0x31D39: "the graphics driver entry table (DF0E)",
}
VAR = r"(?:byte|word|dword) (?:ds:)?\[((?:bx|si|di|bp)(?:\+(?:si|di))?\+)?0x([0-9a-f]+)\]"


def table_targets(snapshot, stubs, site):
    """The WC2.EXE routines a far-pointer table in the snapshot's DS names."""
    import struct
    sys.path.insert(0, str(ROOT / "tools"))
    from flight_writers import Places
    base, n, _ = DATA_TABLES[site]
    ram = (snapshot / "ram.bin").read_bytes()
    regs = dict(kv.split("=") for kv in (snapshot / "regs.txt").read_text().split())
    ds = int(regs["ds"], 16)
    places = Places(snapshot)
    out = []
    for i in range(n):
        off, seg = struct.unpack_from("<HH", ram, ds * 16 + base + 4 * i)
        name = places.name(seg * 16 + off)
        if not name.startswith("WC2.EXE+"):
            raise SystemExit(f"table at +{site:05X} entry {i}: {seg:04X}:{off:04X} is {name}")
        o = int(name.split("+")[1], 16)
        out.append(stubs.get(((o - off) // 16, off), o))
    return sorted(set(out))


def closure(lst, stubs, roots, snapshot):
    seen, unclassified, todo = {}, [], list(roots)
    while todo:
        f = todo.pop()
        if f in seen or f not in lst:
            continue
        body, calls, ind = C.body(lst, f)
        seen[f] = body
        unclassified += [(f, o, t) for o, t in ind if o not in INFRASTRUCTURE]
        for site, mn, ops, seg in calls:
            t = C.target(stubs, mn, ops, seg)
            if t is not None:
                todo.append(t)
            elif site in C.INDIRECT and C.INDIRECT[site][1]:
                todo += [int(x.split("+")[1], 16) for x in C.INDIRECT[site][1] if x.startswith("WC2.EXE+")]
            elif site in DATA_TABLES:
                todo += table_targets(snapshot, stubs, site)
            elif site in INFRASTRUCTURE:
                pass
            else:
                unclassified.append((f, site, f"{mn} {ops}"))
    return seen, unclassified


def entries(lst, stubs, seen):
    out = []
    for f, body in sorted(seen.items()):
        for o in sorted(body):
            seg, mn, ops, _ = lst[o]
            m = re.search(VAR, ops)
            var = int(m[2], 16) if m else None
            indexed = bool(m and m[1])
            dst = ops.split(",")[0]
            if mn in ("inc", "dec") and m and re.search(VAR, dst) and var >= 0x100:
                out.append((f, o, "counter", f"{mn} {ops}"))
            elif mn in ("add", "sub") and m and re.search(VAR, dst) and var >= 0x100 \
                    and re.search(r",\s*0x[0-9a-f]+$", ops):
                out.append((f, o, "counter", f"{mn} {ops}"))
            if var in (0x43C3, 0x43C5) and not indexed and mn in ("test", "and"):
                out.append((f, o, "modulo", f"{mn} {ops}"))
            elif var == 0x43C3 and not indexed and not re.search(VAR, dst):
                out.append((f, o, "worldcount", f"{mn} {ops}"))
            if mn == "mov" and m and not re.search(VAR, dst) and var >= 0x100:
                reg = dst.strip()
                k, nxt, changed = 0, lst[o][3], False
                while k < 4 and nxt in lst:
                    _, mn2, ops2, nxt2 = lst[nxt]
                    if mn2 in ("inc", "dec", "add", "sub") and ops2.split(",")[0].strip() == reg:
                        changed = True
                    elif mn2 == "mov" and changed and ops2.split(",")[0].strip() == ops.split(",", 1)[1].strip() \
                            and ops2.split(",")[1].strip() == reg:
                        out.append((f, nxt, "counter", f"via {reg}: {ops2}"))
                        break
                    k, nxt = k + 1, nxt2
            if var == 0x43C5 and not indexed:
                out.append((f, o, "drawcount", f"{mn} {ops}"))
            if var is not None and 0xD130 <= var <= 0xD137 and not indexed:
                out.append((f, o, "tick", f"{mn} {ops}"))
            if mn in ("call", "callf") and C.target(stubs, mn, ops, seg) in RNGS:
                out.append((f, o, "rng", RNGS[C.target(stubs, mn, ops, seg)]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", action="append", default=[])
    ap.add_argument("--listing", type=Path, default=ROOT / "build/gen/WC2.EXE.ir")
    ap.add_argument("--exe", type=Path, default=ROOT / "ref/WING2/WC2.EXE")
    ap.add_argument("--trace", type=Path, default=ROOT / "tmp/pc-runs/i1-m5f-calls/trace")
    ap.add_argument("--snapshot", type=Path, default=ROOT / "tmp/pc-runs/i1-m5f-world/trace/snap-m5f-0")
    ap.add_argument("--csv", type=Path)
    a = ap.parse_args()
    roots = [int(r.split("+")[-1], 16) for r in (a.root or ROOTS)]
    lst = C.load_listing(a.listing)
    stubs = C.stub_map(a.exe)
    executed = (a.trace / "executed-WC2.EXE.bin").read_bytes()
    reached = lambda o: o < len(executed) and executed[o] != 0
    seen, unclassified = closure(lst, stubs, roots, a.snapshot)
    rows = entries(lst, stubs, seen)
    kinds = {}
    for f, o, k, text in rows:
        kinds.setdefault(k, [0, 0])
        kinds[k][0] += 1
        kinds[k][1] += reached(o)
    print(f"{len(seen)} routines from {', '.join(f'WC2.EXE+{r:05X}' for r in roots)}; "
          f"{sum(reached(f) for f in seen)} of them reached in {a.trace.parent.name}")
    for k, (n, r) in sorted(kinds.items()):
        print(f"  {k:10s} {n:5d} entries, {r} reached")
    print(f"  indirect transfers set aside as infrastructure: {len(INFRASTRUCTURE)}; "
          f"tables followed: {len(DATA_TABLES)}")
    print(f"  unclassified indirect transfers: {len(unclassified)}")
    for f, o, t in unclassified:
        print(f"    WC2.EXE+{o:05X} in +{f:05X}: {t}" + ("  (reached)" if reached(o) else ""))
    if a.csv:
        with a.csv.open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["routine", "site", "kind", "instruction", "reached"])
            for f, o, k, text in rows:
                w.writerow([f"WC2.EXE+{f:05X}", f"WC2.EXE+{o:05X}", k, text, int(reached(o))])
            for f, o, t in unclassified:
                w.writerow([f"WC2.EXE+{f:05X}", f"WC2.EXE+{o:05X}", "unclassified", t, int(reached(o))])
    print(f"INVENTORY_DONE {len(rows)} entries, {len(unclassified)} unclassified")
    return 1 if unclassified else 0


if __name__ == "__main__":
    sys.exit(main())
