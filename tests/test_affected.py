#!/usr/bin/env python3
"""tools/affected.py's selection (x86affected under WC2's milestones and inputs; Ultima
Underworld's test, aab5ffe), on synthetic
generated text, records and executed sets in a scratch directory (make t-unit-test_affected).

  1. control: nothing changed since every record: every milestone is skipped;
  2. plant: one label's text changed, executed by one milestone's reference only: that
     milestone runs, the others are skipped, and the label gets the block differential;
  3. plant: a changed auxiliary label (same offset, R_xxxxx_suffix) counts as its label;
  4. control: a changed label no reference executed selects no milestone and no block;
  5. plant: a change in the rest runs the milestone whatever ran; with a changed label
     too, that label still gets the block differential;
  6. plant: a change outside the labels (the support file) runs every milestone;
  7. plant: a milestone without a record runs;
  8. the rest of a real host check: its runtime and run-time annotations, no translator
     source; the label split of the real build/gen when present: every module has labels.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import affected as A  # noqa: E402

TEXT = """; wc2-gen 3 (ir, 68020)
; module {mod}
; inputs 00
; body 00
{tag}_00010:\t; 0000:0010 push ax
\taddq.w #2,d4
{tag}_00011:\t; 0000:0011 pop ax
\tsubq.w #2,d4
{tag}_00011_pr0:
\tnop
{tag}_00012:\t; 0000:0012 ret
\trts
"""
SUPPORT = "; wc2-gen 3 (ir, 68020)\n; module support\n; inputs 00\n; body 00\nrt_x:\n\trts\n"
TAG = {"R": "WC2.EXE", "TM": "TM.DRV", "STM": "SUPERTM.DRV", "SX": "STRAX.DRV"}
FAILS = []


def check(what, ok, p=None):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        FAILS.append(what)
        if p:
            print(p["report"])


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        gen, store = d / "gen", d / "checks/affected"
        gen.mkdir()
        for tag, mod in TAG.items():
            (gen / f"{mod}.s").write_text(TEXT.format(mod=mod, tag=tag))
        (gen / "support.s").write_text(SUPPORT)
        rest = d / "a.c"
        rest.write_text("1\n")
        # m01 executed WC2.EXE+00010 only; m02 executed WC2.EXE+00011 and +00012
        traces = {}
        for m, bits in (("m01", [1, 0, 0]), ("m02", [0, 1, 1])):
            t = d / f"trace-{m}"
            t.mkdir()
            (t / "executed-WC2.EXE.bin").write_bytes(bytes([0] * 0x10 + bits))
            traces[m] = t
        os.environ["AMIGA_LEDGER_DIR"] = str(store.parent)
        A.GEN, A.STORE, A.MILESTONES = gen, store, ("m01", "m02")
        A.rest_files = lambda m: [str(rest)]
        A.host_trace = lambda m: traces[m]
        A.corpus_traces = lambda: list(traces.values())
        for m in A.MILESTONES:
            A.record(m)
        p = A.plan()
        check("control: unchanged, all skipped", p["skip"] == ["m01", "m02"] and not p["run"], p)

        exe = gen / "WC2.EXE.s"
        base = exe.read_text()
        exe.write_text(base.replace("\tsubq.w #2,d4", "\tsubq.w #4,d4"))
        p = A.plan()
        check("plant: changed label runs its milestone only",
              list(p["run"]) == ["m02"] and p["skip"] == ["m01"] and p["blocks"] == ["WC2.EXE+00011"], p)

        exe.write_text(base.replace("\tnop", "\tnop\n\tnop"))
        p = A.plan()
        check("plant: auxiliary label counts as its label",
              list(p["run"]) == ["m02"] and p["blocks"] == ["WC2.EXE+00011"], p)

        # (mid-file: x86affected gives a file's trailing newline to its last label, so a
        # label appended at the end changes the one before it too, a conservative run)
        exe.write_text(base.replace("R_00011:", "R_00020:\t; 0000:0020 nop\n\tnop\nR_00011:"))
        p = A.plan()
        check("control: unexecuted label selects nothing",
              not p["run"] and not p["blocks"] and "1 changed but executed by none" in p["report"], p)

        exe.write_text(base)
        rest.write_text("2\n")
        p = A.plan()
        check("plant: changed rest runs every milestone", list(p["run"]) == ["m01", "m02"], p)
        exe.write_text(base.replace("\tsubq.w #2,d4", "\tsubq.w #4,d4"))
        p = A.plan()
        check("plant: changed label and rest: every milestone, and the label's blocks",
              list(p["run"]) == ["m01", "m02"] and p["blocks"] == ["WC2.EXE+00011"], p)
        exe.write_text(base)
        rest.write_text("1\n")

        (gen / "support.s").write_text(SUPPORT.replace("\trts", "\tnop\n\trts"))
        p = A.plan()
        check("plant: a change outside the labels runs every milestone",
              list(p["run"]) == ["m01", "m02"] and "contract" in p["run"]["m01"], p)
        (gen / "support.s").write_text(SUPPORT)

        (store / "host-m01.json.gz").unlink()
        p = A.plan()
        check("plant: no record runs", list(p["run"]) == ["m01"] and "no record" in p["run"]["m01"]
              and p["skip"] == ["m02"], p)

    import importlib
    importlib.reload(A)
    files = A.rest_files("m1b")
    check("real rest: the runtime and the run-time annotations, no translator source",
          "tests/host_run.py" in files and "annotations/hle.csv" in files
          and not any(f.startswith("translator/") for f in files))
    real = A.REPO / "build/gen"
    if (real / "WC2.EXE.s").exists():
        snap = A.X.snapshot(real)
        check("real build/gen: labels in every module",
              all(len(snap["modules"].get(m, {})) > 1 for m in TAG.values()))
    print(f"{len(FAILS)} failures")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
