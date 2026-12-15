#!/usr/bin/env python3
"""The geometry for the world (interpolation-plan I5.1, src/runtime/flight_predict.c) on
the original's code under Unicorn (tools/guest_call.py, m5f's world snapshot).

  test_flight_geometry.py [--sabotage]

The draw's per-slot projection arrays that the world and input read (2 x slot plus
DS:4768h screen x or 8001h off screen, 47F4h y, 4880h, the long at 4A24h) must come from
the world's own state, whatever pose a picture was drawn from. From the snapshot, the world
step WC2.EXE+04168, then:

- reference: the original draw WC2.EXE+05739;
- staged: the player's basis turned by the guest's own axis rotation (0BD7:11E0, the yaw,
  as the flight view's copy turns it) and the camera slot refreshed by the world's camera
  call (1850:002A), the draw, the basis and the camera slot put back as the view's restore
  does (flight_view.c's eight vectors), then the runtime's rebuild: the geometry
  WC2.EXE+0DE57 called far.

The staged arm's arrays must equal the reference's on every slot occupied at the world's
exit outside 40-54 (the effect slots, whose world work the draw runs a picture: W-01,
interpolation-plan I5.5), and the staged draw before the rebuild must differ from the
reference on some slot there (the positive control: the turn reaches the world-read
arrays). Slots the draw itself allocates (the engine flames, class 7, from +2E032: the
geometry skips class 7) are reported, not compared: the restore of I5.3 takes them back.

Pass: FLIGHT_GEOMETRY_DONE.

--sabotage: the rebuild left out; the rebuild run before the restore. Each must fail.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import call_tree  # noqa: E402
import guest_call as GC  # noqa: E402

SNAP = ROOT / "tmp/pc-runs/i1-m5f-world/trace/snap-m5f-0"
WORLD, DRAW, GEOMETRY, YAW = "WC2.EXE+04168", "WC2.EXE+05739", "WC2.EXE+0DE57", "WC2.EXE+0CF50"
TURN = 60                            # the yaw step (about 54 degrees): ship slot 1 comes into view
# flight_view.c's kept vectors: slot 0's basis, the camera slot's basis, position, velocity
KEPT = (0x4D26, 0x506E, 0x53B6, 0x504A, 0x5392, 0x56DA, 0x5A22, 0x5D6A)
FIELDS = ((0x4768, 2, "x"), (0x47F4, 2, "y"), (0x4880, 2, "4880h"), (0x4A24, 4, "range"))
EFFECT = range(40, 55)


def camera_place():
    stubs = call_tree.stub_map(ROOT / "ref/WING2/WC2.EXE")
    return f"WC2.EXE+{stubs[(0x1850, 0x002A)]:05X}"


class Machine:
    def __init__(self):
        self.g = GC.Guest(SNAP, limit=400_000_000)
        self.ram = bytes(self.g.e.read(0, self.g.size))
        self.frame, self.store = list(self.g.frame), dict(self.g.store)
        self.camera = camera_place()

    def reset(self):
        self.g.e.write(0, self.ram)
        self.g.frame, self.g.store, self.g.saved = list(self.frame), dict(self.store), {}

    def ds(self):
        return bytes(self.g.e.read(self.g.ds * 16, 0x10000))

    def reference(self):
        """(the slots occupied at the world's exit, the arrays after the original draw)"""
        self.reset()
        self.g.call(WORLD)
        w = self.ds()
        self.occupied = [s for s in range(70) if w[0x64AA + 2 * s:0x64AC + 2 * s] != b"\0\0"]
        self.g.call(DRAW)
        return self.ds()

    def staged(self, rebuild="after"):
        """(arrays after the staged draw and restore, arrays at the end)"""
        g = self.g
        self.reset()
        g.call(WORLD)
        kept = [bytes(g.e.read(g.ds * 16 + v, 12)) for v in KEPT]
        g.call(YAW, [TURN, 0])
        g.call(self.camera)
        g.call(DRAW)
        if rebuild == "before":
            g.call(GEOMETRY)
        for v, b in zip(KEPT, kept):
            g.e.write(g.ds * 16 + v, b)
        drawn = self.ds()
        if rebuild == "after":
            g.call(GEOMETRY)
        return drawn, self.ds()


def differing(a, b, occupied):
    out = []
    for base, size, name in FIELDS:
        for s in occupied:
            if s in EFFECT:
                continue
            o = base + size * s
            if a[o:o + size] != b[o:o + size]:
                out.append(f"{name}[{s}]")
    return out


def check(m, ref, rebuild):
    """(world-read fields the staged draw changed, slots the staged draw allocated)"""
    drawn, end = m.staged(rebuild)
    assert differing(drawn, ref, m.occupied), "the staged draw left the world-read arrays as the reference's"
    bad = differing(end, ref, m.occupied)
    assert not bad, f"the world-read arrays differ from the reference's: {' '.join(bad[:12])}"
    allocated = [(s, int.from_bytes(end[0x64AA + 2 * s:0x64AC + 2 * s], "little")) for s in range(70)
                 if s not in m.occupied and end[0x64AA + 2 * s:0x64AC + 2 * s] != b"\0\0"]
    return len(differing(drawn, ref, m.occupied)), allocated


def main():
    m = Machine()
    ref = m.reference()
    if "--sabotage" in sys.argv:
        caught = 0
        for name, rebuild in (("no rebuild", "none"), ("rebuild before the restore", "before")):
            try:
                check(m, ref, rebuild)
            except AssertionError as e:
                caught += 1
                print(f"plant {name}: caught ({e})")
                continue
            print(f"plant {name}: MISSED")
        assert caught == 2, f"{caught} of 2 plants caught"
        print("FLIGHT_GEOMETRY_SABOTAGE_DONE 2 plants caught")
        return 0
    n, allocated = check(m, ref, "after")
    print(f"{len(m.occupied)} slots occupied at the world's exit; the staged draw changed {n} "
          f"world-read fields of them, all equal to the reference's after the rebuild; "
          f"slots it allocated (slot, class): {allocated}")
    print("FLIGHT_GEOMETRY_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
