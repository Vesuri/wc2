#!/usr/bin/env python3
"""The flight pass under the reference, probed (interpolation-plan I1).

  flight_probes.py RUN [--milestone m5f] [--ticks] [--sites WC2.EXE+x,...] [--report-only]

Runs the milestone's reference route (tools/reference.py's command, reference/milestones.csv)
under the instrumented DOSBox-X with call probes (tools/pc_run.py --probes) on the flight
pass's parts: the loop `+05943`, the limiter start `+10642`, input `+04C58`, the world
wrapper `+04168` and its return `+05992`, its calls (`+0421D`, `+4744B`, `+47A2A`,
`+4600E`, `+06988`), the draw `+05739` and its return `+0599D`, the tail `+0BB84`, the
limiter wait `+10636`; --ticks adds every instruction of the decoded listing that names the
60 Hz counters `DS:D130`–`D137`, --sites any others.

Report: the passes (loop entries) grouped by their call sequence, and each extra site's
hits by the pass part it fell in (the part is the last part entry probed before it). The
run's own result (tools/pc_run.py: its snapshot reached) is the positive signal; a run
that ends otherwise fails.
"""
import argparse
import collections
import csv
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import reference  # noqa: E402

PARTS = {"05943": "loop", "10642": "lim_start", "04C58": "input", "04168": "world",
         "05992": "world_ret", "05739": "draw", "0599D": "draw_ret", "0BB84": "tail",
         "10636": "lim_wait"}
CALLS = {"0421D": "w_0421D", "4744B": "w_4744B", "47A2A": "w_47A2A", "4600E": "w_4600E",
         "06988": "w_06988"}


def tick_sites(listing: Path) -> list[str]:
    out = []
    for line in listing.read_text().splitlines():
        if re.search(r"ds:\[0xd13[0-7]\]", line) and not re.search(r"\[(bx|si|di|bp)\+", line):
            out.append(line.split()[0].split("+")[1])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--milestone", default="m5f")
    ap.add_argument("--ticks", action="store_true")
    ap.add_argument("--sites", default="")
    ap.add_argument("--listing", type=Path, default=ROOT / "build/gen/WC2.EXE.ir")
    ap.add_argument("--report-only", action="store_true", help="report an existing run")
    a = ap.parse_args()
    trace = ROOT / "tmp/pc-runs" / a.run / "trace"
    if not a.report_only:
        m = next(r for r in csv.DictReader((ROOT / "reference/milestones.csv").open()) if r["name"] == a.milestone)
        probes = dict(PARTS, **CALLS)
        extra = (tick_sites(a.listing) if a.ticks else []) + [s.split("+")[-1].upper() for s in a.sites.split(",") if s]
        for s in extra:
            probes.setdefault(s.zfill(5), "x_" + s.zfill(5))
        cmd = reference.command(m, a.run) + ["--probes", ",".join(f"WC2.EXE+{k}:0={v}" for k, v in probes.items())]
        status = subprocess.run(cmd, stdout=subprocess.DEVNULL).returncode
        if status:
            print(f"FAILED: the reference run ended with status {status}")
            return 1
    rows = list(csv.DictReader((trace / "probe.csv").open()))
    seqs, part, cur, hits = collections.Counter(), "before", [], collections.Counter()
    for r in rows:
        n = r["name"]
        if n == "loop":
            if cur:
                seqs[" ".join(cur)] += 1
            cur, part = [], "loop"
            continue
        if n in PARTS.values():
            part = {"world_ret": "after_world", "draw_ret": "after_draw"}.get(n, n)
        if not n.startswith("x_"):
            cur.append(n)
        else:
            hits[(n[2:], part)] += 1
    if cur:
        seqs[" ".join(cur)] += 1
    print(f"{sum(seqs.values())} passes")
    for s, n in seqs.most_common():
        print(f"  {n:5d}  {s if len(s) < 300 else s[:300] + ' ...'}")
    if hits:
        print("\nextra sites by pass part:")
        for (site, p), n in sorted(hits.items()):
            print(f"  WC2.EXE+{site}  {p:12s} {n}")
    print(f"\nPROBES_DONE {a.run}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
