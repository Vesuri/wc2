#!/usr/bin/env python3
"""The present's compare (src/runtime/video_blocks.s, rt_changed_blocks, D19) against
a model of the loop it replaced in video.c, on the Unicorn 68020 core.

  python3 tests/test_video_blocks.py [--sabotage]

rt_changed_blocks(s, h, k_hi, k_lo) compares the blocks k_hi down to k_lo, 8 longs
each, of the span s with the history h (both upward, in guest memory's order): a block
with any long differing is copied whole into h and sets bit k. Each case fills a span
and its history with a chosen pattern of differing longs: the mask and the history must
equal the model's, the span unchanged, d2-d7 and a2-a6 kept, the stack balanced.
Cases: every block count at every place in a row, no long differing, one long at each
of a block's 8 places, every long, and random patterns. Plants (the assembly):

  first     the differing long not copied
  rest      the block's rest not copied
  bit       the mask's bit one block off
  skip      the compare's 8th long dropped
  last      the last block not compared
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

SOURCE = ROOT / 'src/runtime/video_blocks.s'
CODE, SPAN, HIST, STACK, HALT = 0x10000, 0x40000, 0x60000, 0xF00000, 0xE00000
PLANTS = {
    'first': ('\tmove.l\t-4(a0),-4(a1)\t\t; the differing long, then the block\'s rest\n', ''),
    'rest': ('.c:\tmove.l\t(a0)+,(a1)+\n', '.c:\taddq.l\t#4,a0\n\taddq.l\t#4,a1\n'),
    'bit': ('\tbset\td1,d0\n', '\taddq.l\t#1,d1\n\tbset\td1,d0\n\tsubq.l\t#1,d1\n'),
    'skip': ('\trept\t8\n', '\taddq.l\t#4,a0\n\taddq.l\t#4,a1\n\trept\t7\n'),
    'last': ('\tbge\t.blk\n', '\tbgt\t.blk\n'),
}


def assemble(text: str, d: Path) -> bytes:
    body = '\n'.join(s for s in text.split('\n') if not s.strip().startswith(('section', 'xdef')))
    src, out = d / 'video_blocks.s', d / 'video_blocks.bin'
    src.write_text(f'\torg\t${CODE:x}\n' + body)
    subprocess.run(['vasmm68k_mot', '-m68020', '-Fbin', '-quiet', '-x', '-no-opt', '-nowarn=62',
                    '-o', str(out), str(src)], check=True)
    return out.read_bytes()


def model(s, h, k_hi, k_lo):
    h, mask = list(h), 0
    for j, k in enumerate(range(k_hi, k_lo - 1, -1)):
        if s[8 * j:8 * j + 8] != h[8 * j:8 * j + 8]:
            h[8 * j:8 * j + 8] = s[8 * j:8 * j + 8]
            mask |= 1 << k
    return mask, h


class Machine:
    def __init__(self, code: bytes):
        self.e = U.Engine(U.ARCH_M68K, U.MODE_BIG_ENDIAN, U.CPU_M68K_M68020)
        self.e.map(0, 0x1000000)
        self.e.write(CODE, code)

    def run(self, s, h, k_hi, k_lo):
        n = len(s)
        self.e.write(SPAN, struct.pack(f'>{n}I', *s))
        self.e.write(HIST, struct.pack(f'>{n}I', *h))
        keep = {r: 0x1000 * (k + 1) + 0x55
                for k, r in enumerate(('d2', 'd3', 'd4', 'd5', 'd6', 'd7', 'a2', 'a3', 'a4', 'a5', 'a6'))}
        for r, v in keep.items():
            self.e.reg_write(U.M68K[r], v)
        sp = STACK - 20
        self.e.write(sp, struct.pack('>5I', HALT, SPAN, HIST, k_hi, k_lo))
        self.e.reg_write(U.M68K['a7'], sp)
        U.check(self.e.start(CODE, HALT), 'rt_changed_blocks')
        for r, v in keep.items():
            assert self.e.reg_read(U.M68K[r]) == v, f'register {r} not kept'
        assert self.e.reg_read(U.M68K['a7']) == sp + 4, 'stack'
        got_s = list(struct.unpack(f'>{n}I', self.e.read(SPAN, 4 * n)))
        assert got_s == list(s), 'span changed'
        return self.e.reg_read(U.M68K['d0']) & 0xffff, list(struct.unpack(f'>{n}I', self.e.read(HIST, 4 * n)))


def cases(rng):
    for k_lo in range(10):
        for k_hi in range(k_lo, 10):
            yield k_hi, k_lo, 'none'
            yield k_hi, k_lo, 'all'
            yield k_hi, k_lo, 'random'
    for place in range(8):
        for k_hi, k_lo in ((9, 0), (4, 4), (6, 2)):
            yield k_hi, k_lo, place
    for _ in range(200):
        k_lo = rng.randrange(10)
        yield rng.randrange(k_lo, 10), k_lo, 'random'


def check(text: str) -> int:
    rng = random.Random(3)
    with tempfile.TemporaryDirectory(prefix='video-blocks-') as t:
        m = Machine(assemble(text, Path(t)))
        n = 0
        for k_hi, k_lo, kind in cases(rng):
            longs = 8 * (k_hi - k_lo + 1)
            s = [rng.getrandbits(32) for _ in range(longs)]
            if kind == 'none':
                h = list(s)
            elif kind == 'all':
                h = [v ^ 1 for v in s]
            elif kind == 'random':
                h = [v if rng.random() < 0.8 else rng.getrandbits(32) for v in s]
            else:
                h = [v ^ (0x80000000 if i % 8 == kind and (i // 8) % 2 == 0 else 0) for i, v in enumerate(s)]
            want = model(s, h, k_hi, k_lo)
            got = m.run(s, h, k_hi, k_lo)
            assert got[0] == want[0], ('mask', k_hi, k_lo, kind, hex(got[0]), hex(want[0]))
            assert got[1] == want[1], ('history', k_hi, k_lo, kind)
            n += 1
        return n


def main() -> int:
    text = SOURCE.read_text()
    print('video_blocks:', check(text), 'rows equal the model', flush=True)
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
