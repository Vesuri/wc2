#!/usr/bin/env python3
"""The C2P straight from the guest's VGA window (src/platform/amiga/c2p_vga_030.s)
against a model of the planar conversion, on the Unicorn 68020 core.

  python3 tests/test_c2p_vga.py [--sabotage]

Guest memory is reversed (src/runtime/runtime.h): pixel o of the 320x200 window is at
host address TOP - o. c2p_vga_030(top, destination, width, rows) converts a run of rows
with the same columns, top one past the run's first pixel, into plane 0 of a
non-interleaved 8-plane 320x200 bitmap at the run's first byte. Each case fills the
window and the planes at random and converts one rectangle (columns on the 32-pixel
grid): every plane byte must equal the model's (the rectangle's bytes from the pixels,
the rest unchanged), d2-d7 and a2-a6 kept, the stack balanced. Cases: every width at a
few places, one row, two rows, the full height, rows reaching the window's last row,
random rectangles (full-width runs take the one-call path). Plants (the assembly):

  read      one of pass 1's reads upwards again
  bound     pass 1's end one long early
  row       the next row's source upwards
  exg1      pass 1's first byte-position bit 1 exchange dropped
  exg0      pass 2's byte-position bit 0 exchange dropped
  fullwidth a full-width run's one call given one row
"""
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
import uc as U  # noqa: E402

SOURCE = ROOT / 'src/platform/amiga/c2p_vga_030.s'
W, H, PLANES = 320, 200, 8
BPR, PLANE = W // 8, W // 8 * H
CODE, TOP, PLANE0, STACK, HALT = 0x10000, 0x8FFFF, 0xA0000, 0xF00000, 0xE00000
PLANTS = {
    'read': ('\tmove.l\t-(a0),d4\n\tmove.l\td4,d7\n\tlsl.l\t#4,d7\n\tmove.l\t-(a0),d2\n\tmove.l\t-(a0),d5\n'
             '\tmove.l\t-(a0),d3\n\tmove.l\ta4,(a1)+\n',
             '\tmove.l\t-(a0),d4\n\tmove.l\td4,d7\n\tlsl.l\t#4,d7\n\tmove.l\t-(a0),d2\n\tmove.l\t(a0)+,d5\n'
             '\tmove.l\t-(a0),d3\n\tmove.l\ta4,(a1)+\n'),
    'bound': ('\tsubq.l\t#4,a2\n', '\tsubq.l\t#8,a2\n'),
    'row': ('\tsuba.w\t#SRC_ROW,a2\n', '\tadda.w\t#SRC_ROW,a2\n'),
    'exg1': ('\texg\td0,d2\t\t\t; X-Wing: byte position bit 1 complemented\n\texg\td1,d3\n\n\tbra.s\t.start1\n',
             '\n\tbra.s\t.start1\n'),
    'fullwidth': ('\tmove.l\td2,d1\t\t\t; a full-width run: one conversion\n', '\tmoveq\t#1,d1\n'),
    'exg0': ('\teor.l\td7,d1\n\texg\td0,d1\n\n\tmove.l\td1,d7\n\tlsr.l\t#1,d7\n\teor.l\td0,d7\n\tand.l\td4,d7\n',
             '\teor.l\td7,d1\n\n\tmove.l\td1,d7\n\tlsr.l\t#1,d7\n\teor.l\td0,d7\n\tand.l\td4,d7\n'),
}


def assemble(text: str, d: Path) -> bytes:
    """A flat image at CODE: the section directives dropped, .bss as zeros after the code."""
    body = '\n'.join(s for s in text.split('\n') if not s.strip().startswith('section'))
    src, out = d / 'c2p_vga.s', d / 'c2p_vga.bin'
    src.write_text(f'\torg\t${CODE:x}\n' + body)
    subprocess.run(['vasmm68k_mot', '-m68020', '-Fbin', '-quiet', '-x', '-no-opt', '-nowarn=62',
                    '-o', str(out), str(src)], check=True)
    return out.read_bytes()


def model(window: bytes, planes: bytes, x, y, w, h) -> bytes:
    """window[o] is pixel o; plane p's byte at (row, column byte c) holds bit p of
    pixels 8c..8c+7, the first in bit 7."""
    out = bytearray(planes)
    for row in range(y, y + h):
        for c in range(x // 8, (x + w) // 8):
            px = window[row * W + 8 * c:row * W + 8 * c + 8]
            for p in range(PLANES):
                out[p * PLANE + row * BPR + c] = sum(((v >> p) & 1) << (7 - k) for k, v in enumerate(px))
    return bytes(out)


class Machine:
    def __init__(self, code: bytes):
        self.e = U.Engine(U.ARCH_M68K, U.MODE_BIG_ENDIAN, U.CPU_M68K_M68020)
        self.e.map(0, 0x1000000)
        self.e.write(CODE, code)

    def run(self, window: bytes, planes: bytes, x, y, w, h) -> bytes:
        self.e.write(TOP - 0xFFFF, bytes(reversed(window + bytes(0x10000 - len(window)))))
        self.e.write(PLANE0, planes)
        keep = {r: 0x1000 * (k + 1) + 0x55
                for k, r in enumerate(('d2', 'd3', 'd4', 'd5', 'd6', 'd7', 'a2', 'a3', 'a4', 'a5', 'a6'))}
        for r, v in keep.items():
            self.e.reg_write(U.M68K[r], v)
        sp = STACK - 20
        args = (HALT, TOP - (y * W + x) + 1, PLANE0 + y * BPR + x // 8, w, h)
        self.e.write(sp, struct.pack('>5I', *args))
        self.e.reg_write(U.M68K['a7'], sp)
        U.check(self.e.start(CODE + entry_offset(self.e), HALT), 'c2p_vga_030')
        for r, v in keep.items():
            assert self.e.reg_read(U.M68K[r]) == v, f'register {r} not kept'
        assert self.e.reg_read(U.M68K['a7']) == sp + 4, 'stack'
        return self.e.read(PLANE0, PLANES * PLANE)


def entry_offset(_e) -> int:
    return 0                         # c2p_vga_030 is the image's first instruction


def cases():
    out = []
    for w in range(32, W + 1, 32):
        for x in sorted({0, W - w, (W - w) // 64 * 32}):
            for y, h in ((0, 1), (7, 2), (0, H), (150, 50), (63, 17)):
                out.append((x, y, w, h))
    rng = random.Random(1)
    for _ in range(60):
        w = 32 * rng.randrange(1, W // 32 + 1)
        x = 32 * rng.randrange(0, (W - w) // 32 + 1)
        y = rng.randrange(H)
        out.append((x, y, w, rng.randrange(1, H - y + 1)))
    return out


def check(text: str) -> int:
    rng = random.Random(2)
    with tempfile.TemporaryDirectory(prefix='c2p-vga-') as t:
        m = Machine(assemble(text, Path(t)))
        n = 0
        for x, y, w, h in cases():
            window = bytes(rng.randrange(256) for _ in range(0x10000))
            planes = bytes(rng.randrange(256) for _ in range(PLANES * PLANE))
            got = m.run(window, planes, x, y, w, h)
            want = model(window, planes, x, y, w, h)
            assert got == want, ('rectangle', x, y, w, h, 'first plane byte differing',
                                 next(k for k in range(len(got)) if got[k] != want[k]))
            n += 1
        return n


def main() -> int:
    text = SOURCE.read_text()
    print('c2p_vga:', check(text), 'rectangles equal the model', flush=True)
    if '--sabotage' in sys.argv:
        for name, (old, new) in PLANTS.items():
            assert text.count(old) == 1, f'plant {name}: its text is not in the source once'
            try:
                check(text.replace(old, new))
            except (AssertionError, U.UcError) as e:
                print(f'plant {name} caught: {str(e)[:120]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
