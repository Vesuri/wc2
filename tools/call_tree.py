#!/usr/bin/env python3
"""Static call tree of WC2.EXE routines, from the decoded listing (interpolation-plan I1, I2).

  call_tree.py [--listing L] [--depth N] [--reads] NAME...

NAME is `WC2.EXE+x` (or x, hex), an image offset as the profile names it (root load
image, then the overlay area; tools/wc1_counterparts.py). L is the decoded listing, one
instruction a line: `WC2.EXE+OFF SEG:OFF BYTES MNEMONIC OPERANDS` (default
build/gen/WC2.EXE.ir, its `WC2.EXE+` lines; `make gen`).

A routine's body is what its entry reaches by fall-through, direct jumps and the switch
targets of its indirect jumps (annotations/indirect.csv `switch_targets`); calls are not
followed into the body but listed, and walked to --depth. Near calls resolve in the
caller's segment, far calls to a VROOMM stub entry resolve to the overlay entry
(tools/bc_exe.py), other far calls to their root address. An indirect call is walked to
its traced targets (indirect.csv `traced_targets`) and listed as such; an indirect jump or
call with no row is listed as unclassified. With --reads, each
routine's DS: word and byte operands are listed (the state map's writers and readers).
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bc_exe  # noqa: E402

LINE = re.compile(r"^WC2\.EXE\+([0-9A-F]+) ([0-9A-F]{4}):([0-9A-F]{4}) +[0-9a-f]+ +(\S+) ?(.*)$")
JUMPS = {"jmp", "je", "jne", "jb", "jae", "jbe", "ja", "jl", "jge", "jle", "jg", "js", "jns",
         "jo", "jno", "jp", "jnp", "jcxz", "loop", "loope", "loopne"}
ENDS = {"ret", "retf", "iret"}


def load_listing(path: Path) -> dict[int, tuple[int, str, str, int]]:
    """offset -> (segment, mnemonic, operands, next offset)."""
    rows = []
    for line in path.read_text().splitlines():
        m = LINE.match(line)
        if m:
            rows.append((int(m[1], 16), int(m[2], 16), m[4], m[5].strip()))
    out = {}
    for i, (off, seg, mn, ops) in enumerate(rows):
        nxt = rows[i + 1][0] if i + 1 < len(rows) else off + 1
        out[off] = (seg, mn, ops, nxt)
    return out


def stub_map(exe: Path) -> dict[tuple[int, int], int]:
    x = bc_exe.load(exe)
    out = {}
    for o in x.overlays:
        base = x.fbov + 16 + o.file_off - x.header
        for i, e in enumerate(o.entries):
            out[(o.stub_off // 16, 32 + 5 * i)] = base + e
    return out


def load_indirect(path: Path) -> dict[int, tuple[list[int], list[str]]]:
    """WC2.EXE site -> (switch targets, traced targets). A far call through a DS pointer
    (`lcall [X]`) not executed takes the targets traced at the other sites of the same
    pointer (one variable, one set of targets: the drivers' entry vectors)."""
    import csv
    out, by_ptr = {}, {}
    if not path.exists():
        return out
    rows = [r for r in csv.DictReader(path.open()) if r["module"] == "WC2.EXE"]
    for r in rows:
        if r["instruction"].startswith("lcall [0x") and r["traced_targets"]:
            by_ptr.setdefault(r["instruction"], set()).update(r["traced_targets"].split())
    for r in rows:
        sw = [int(x.split("+")[1], 16) for x in (r["switch_targets"] or "").split() if x.startswith("WC2.EXE+")]
        tr = (r["traced_targets"] or "").split() or sorted(by_ptr.get(r["instruction"], ()))
        out[int(r["offset"], 16)] = (sw, tr)
    return out


INDIRECT = load_indirect(ROOT / "annotations/indirect.csv")


def body(lst, entry: int):
    """(instruction offsets, calls [(site, target or text)], unclassified indirect jumps)."""
    seen, todo, calls, indirect = set(), [entry], [], []
    while todo:
        off = todo.pop()
        while off in lst and off not in seen:
            seen.add(off)
            seg, mn, ops, nxt = lst[off]
            if mn in ENDS:
                break
            if mn in JUMPS:
                if re.fullmatch(r"0x[0-9a-f]+", ops):
                    todo.append(seg * 16 + int(ops, 16))
                elif off in INDIRECT and INDIRECT[off][0]:
                    todo.extend(INDIRECT[off][0])
                else:
                    indirect.append((off, f"{mn} {ops}"))
                if mn == "jmp":
                    break
            elif mn in ("call", "callf"):
                calls.append((off, mn, ops, seg))
            off = nxt
    return seen, calls, indirect


def target(stubs, mn: str, ops: str, seg: int):
    if mn == "call" and re.fullmatch(r"0x[0-9a-f]+", ops):
        return seg * 16 + int(ops, 16)
    m = re.fullmatch(r"0x([0-9a-f]+):0x([0-9a-f]+)", ops)
    if mn == "callf" and m:
        s, o = int(m[1], 16), int(m[2], 16)
        return stubs.get((s, o), s * 16 + o)
    return None


def walk(lst, stubs, entry, depth, reads, indent=0, done=None):
    done = set() if done is None else done
    pad = "  " * indent
    if entry in done:
        print(f"{pad}WC2.EXE+{entry:05X} (above)")
        return
    done.add(entry)
    seen, calls, indirect = body(lst, entry)
    print(f"{pad}WC2.EXE+{entry:05X}  {len(seen)} insns, {len(calls)} calls"
          + (f", {len(indirect)} unclassified indirect jumps" if indirect else ""))
    if reads:
        ds = sorted({m for o in seen for m in re.findall(r"(?:byte|word|dword) (?:ds:)?\[0x[0-9a-f]+\]",
                                                          lst[o][2])})
        if ds:
            print(f"{pad}  ds: {' '.join(ds)}")
    for site, mn, ops, seg in sorted(calls):
        t = target(stubs, mn, ops, seg)
        if t is None and site in INDIRECT and INDIRECT[site][1]:
            for tt in INDIRECT[site][1]:
                print(f"{pad}  +{site:05X} indirect {mn} {ops} ->", end=" ")
                if depth > 0 and tt.startswith("WC2.EXE+"):
                    walk(lst, stubs, int(tt.split("+")[1], 16), depth - 1, reads, indent + 1, done)
                else:
                    print(tt)
        elif t is None:
            print(f"{pad}  +{site:05X} unclassified indirect {mn} {ops}")
        elif depth > 0:
            print(f"{pad}  +{site:05X} ->", end=" ")
            walk(lst, stubs, t, depth - 1, reads, indent + 1, done)
        else:
            print(f"{pad}  +{site:05X} -> WC2.EXE+{t:05X}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--listing", type=Path, default=ROOT / "build/gen/WC2.EXE.ir")
    ap.add_argument("--exe", type=Path, default=ROOT / "ref/WING2/WC2.EXE")
    ap.add_argument("--depth", type=int, default=1)
    ap.add_argument("--reads", action="store_true")
    a = ap.parse_args()
    lst = load_listing(a.listing)
    if not lst:
        raise SystemExit(f"{a.listing}: no listing lines")
    stubs = stub_map(a.exe)
    for n in a.names:
        off = int(n.split("+")[-1], 16)
        if off not in lst:
            raise SystemExit(f"{n}: not an instruction start in the listing")
        walk(lst, stubs, off, a.depth, a.reads)
    return 0


if __name__ == "__main__":
    sys.exit(main())
