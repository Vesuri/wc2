"""tools/poll_change.py: a reference holds after a poll change only if none of the
changed poll points ran in it (open-work 46). Synthetic traces: each verdict with
its control."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import poll_change as P  # noqa: E402

OLD = b"module,offset,kind\nWC2.EXE,0x00010,loop\nTM.DRV,0x00004,clear\n"


def trace(root: Path, polls: bytes, ran: dict[str, list[int]], keep: bool = True) -> Path:
    t = root / "trace"
    t.mkdir()
    (t / "summary.txt").write_text(f"instructions=1\npolls={P.fnv(polls):016x}\n")
    if keep:
        (t / "polls.csv").write_bytes(polls)
    for mod, offs in ran.items():
        b = bytearray(0x40)
        for o in offs:
            b[o] = 1
        (t / f"executed-{mod}.bin").write_bytes(bytes(b))
    return t


def verdict(polls: bytes, new: bytes, ran: dict, keep: bool = True) -> bool:
    with tempfile.TemporaryDirectory() as d:
        return P.stale(trace(Path(d), polls, ran, keep), new)[0]


def main() -> None:
    ran = {"WC2.EXE": [0x10], "TM.DRV": [0x04]}
    assert not verdict(OLD, OLD, ran), "same poll file"
    added = OLD + b"WC2.EXE,0x00020,loop\n"
    assert not verdict(OLD, added, ran), "an added point that never ran"
    assert verdict(OLD, added, {**ran, "WC2.EXE": [0x10, 0x20]}), "an added point that ran (control)"
    removed = b"module,offset,kind\nWC2.EXE,0x00010,loop\n"
    assert verdict(OLD, removed, ran), "a removed point that ran"
    assert not verdict(OLD, removed, {"WC2.EXE": [0x10]}), "a removed point that never ran (control)"
    kind = b"module,offset,kind\nWC2.EXE,0x00010,clear\nTM.DRV,0x00004,clear\n"
    assert verdict(OLD, kind, ran), "a point of another kind that ran"
    assert verdict(OLD, added, ran, keep=False), "no trace/polls.csv"
    assert verdict(OLD, added, {"WC2.EXE": []}, keep=False), "no trace/polls.csv, nothing ran"
    assert not verdict(OLD, OLD, {}, keep=False), "same poll file without trace/polls.csv"
    print("poll change: added, removed and changed points, run or not, and the missing file pass")


if __name__ == "__main__":
    main()
