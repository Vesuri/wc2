"""R6 guarded copies: the audit's copy rule (translator/emit.py copy_audit_excess)."""
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from translator import emit


def check():
    exact = {('M', 1): Counter({'AF store': 1}), ('M', 2): Counter()}
    cases = (
        ({('M', 1, 0): Counter({'AF store': 1})}, 0),              # the same event
        ({('M', 1, 0): Counter(), ('M', 2, 0): Counter()}, 0),     # fewer
        ({('M', 1, 0): Counter({'AF store': 1}),
          ('M', 1, 3): Counter({'AF store': 1})}, 0),              # two copies of one site
        ({('M', 2, 0): Counter({'AF store': 1})}, 1),              # an event exact lacks
        ({('M', 1, 0): Counter({'AF store': 2, 'PF store': 1})}, 2),
        ({('M', 9, 0): Counter({'dispatcher exit': 1})}, 1),       # no exact instruction
    )
    for copies, want in cases:
        got = emit.copy_audit_excess(exact, copies)
        assert got == want, (copies, got, want)
    return len(cases)


if __name__ == '__main__':
    print(f'copy audit: {check()} cases ok')
