#!/usr/bin/env python3
"""The tiered check runner (open-work 46; make status, make check-run, make check-audit)
over AmigaXDev's result ledger (amigaxdev.ledger), from Ultima Underworld's (aab5ffe,
562a856; docs/upstream.md).

Every check is a row of tests/checks.csv: its name (the Makefile target t-NAME, or the
row's `command`), its tier, its declared inputs and `serial` (run alone, after the
others). Each runs as `ledger run NAME --input FILE... --watch W... -- bash -c COMMAND`
with its own ledger directory (tmp/checks/ledger/NAME: its record and digest cache, so
parallel runs share no file) and its log in tmp/checks/NAME.log. A check is then

  green   recorded as passing for the current inputs (the ledger's key),
  stale   recorded for other inputs (a declared input changed since), or its key cannot
          be computed (build/gen not current),
  never   no passing record (a failure records nothing).

  checks.py status [--tier N]             every check with its state and key
  checks.py run [--tier N] [--fresh] [NAME ...]
                                          run what is not green (--fresh: everything named),
                                          WC2_JOBS at a time
  checks.py audit [--sample K] [--seed S] re-run K green checks from scratch; any that
                                          does not pass again fails the audit (a missing
                                          input declaration: the control of rule 6)

Inputs are space-separated globs relative to the repository (`**` recurses), directories
(every file under one, and its listing, for a check that lists it), `~/...` paths
outside it (tool binaries), and @group names from tests/check-groups.csv. A glob that
matches nothing is an error, so a declaration cannot silently go empty. Tier 0 is the
per-edit set, tier 1 the per-commit set; tier 2 is `run --fresh` of everything plus an
audit.

Every run keeps the ledger's read log over WATCH (the annotations and build/gen): a run whose Python processes read a file there, or name one to a subprocess,
that its inputs do not cover fails. So a check names the annotations and generated files
it reads, and an annotation edit stales only the checks that read it. A check declaring a
build/gen file also has the tool GEN_TOOL (translator.gen --fresh), which fails while
build/gen is not generated from the current inputs: a stale build/gen never shows a check
green.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _amigaxdev  # noqa: E402,F401
from amigaxdev import ledger  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
WATCH = ("annotations", "build/gen")
GEN_TOOL = "python3 -m translator.gen --fresh"


class Registry:
    def __init__(self, root: Path = REPO, checks: Path | None = None, groups: Path | None = None,
                 store: Path | None = None):
        self.root = root
        self.store = store or root / "tmp/checks"
        self.gen_tool = GEN_TOOL
        self.out: dict[str, str] = {}
        with (groups or root / "tests/check-groups.csv").open() as f:
            self.groups = {r["group"]: r["inputs"].split() for r in csv.DictReader(f)}
        with (checks or root / "tests/checks.csv").open() as f:
            self.rows = {r["name"]: r for r in csv.DictReader(f)}

    def command(self, name: str) -> str:
        return self.rows[name].get("command") or f"make -s t-{name}"

    def patterns(self, name: str) -> list[str]:
        out, todo, seen = [], list(self.rows[name]["inputs"].split()), set()
        while todo:
            p = todo.pop(0)
            if p.startswith("@"):
                if p in seen:
                    continue
                seen.add(p)
                if p[1:] not in self.groups:
                    raise SystemExit(f"CHECKS FAIL: {name}: unknown group {p}")
                todo[:0] = self.groups[p[1:]]
            else:
                out.append(p)
        return out

    def files(self, name: str) -> list[Path]:
        found: set[Path] = set()
        for p in self.patterns(name):
            if p.startswith("~/"):
                hits = [Path(p).expanduser()] if Path(p).expanduser().exists() else []
            elif (self.root / p).is_dir():
                hits = [self.root / p]      # a directory: every file under it, and its listing
            else:
                hits = [h for h in self.root.glob(p) if h.is_file() and "__pycache__" not in h.parts]
            if not hits:
                raise SystemExit(f"CHECKS FAIL: {name}: input {p} matches no file")
            found.update(hits)
        return sorted(found)

    def inputs(self, name: str) -> list[str]:
        """The declared files as the ledger's inputs (relative to the root, or absolute)."""
        return [str(f.relative_to(self.root)) if f.is_relative_to(self.root) else str(f)
                for f in self.files(name)]

    def tools(self, name: str) -> list[str]:
        gen = self.root / "build/gen"
        return [self.gen_tool] if any(f.is_relative_to(gen) for f in self.files(name)) else []

    def watch(self) -> list[str]:
        return [w for w in WATCH if (self.root / w).exists()]

    def argv(self, name: str) -> list[str]:
        return ["/bin/bash", "-c", self.command(name)]

    def ledger_dir(self, name: str) -> Path:
        return self.store / "ledger" / name

    def key(self, name: str) -> str | None:
        """The ledger's key of the check now, or None when a tool fails (build/gen stale)."""
        ledger.RESULTS = self.ledger_dir(name)
        try:
            return ledger.digest(self.inputs(name), self.tools(name),
                                 ledger.keyed(self.argv(name), self.watch()), self.root)
        except SystemExit as e:
            if "TOOL FAILED" in str(e):
                return None
            raise
        finally:
            ledger._cache = None

    def record(self, name: str) -> dict | None:
        p = self.ledger_dir(name) / f"{name}.ok"
        return json.loads(p.read_text()) if p.exists() else None

    def state(self, name: str) -> tuple[str, str]:
        k, r = self.key(name), self.record(name)
        if r is None:
            return "never", k or "-"
        if k is None or r.get("key") != k:
            return "stale", k or "-"
        return "green", k

    def forget(self, name: str) -> None:
        (self.ledger_dir(name) / f"{name}.ok").unlink(missing_ok=True)

    def run(self, name: str) -> bool:
        argv = [sys.executable, "-m", "amigaxdev.ledger", "--root", str(self.root), "run", name]
        for i in self.inputs(name):
            argv += ["--input", i]
        for t in self.tools(name):
            argv += ["--tool", t]
        for w in self.watch():
            argv += ["--watch", w]
        env = dict(os.environ, AMIGA_LEDGER_DIR=str(self.ledger_dir(name)),
                   AMIGA_LEDGER_LOGS=str(self.store), AMIGA_JOBS=str(jobs()),
                   PYTHONPATH=os.pathsep.join([str(Path(ledger.__file__).resolve().parent.parent)]
                                              + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])))
        self.store.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(argv + ["--"] + self.argv(name), cwd=self.root, text=True,
                           capture_output=True, env=env)
        self.out[name] = r.stdout + r.stderr
        return r.returncode == 0

    def select(self, names: list[str], tier: int | None) -> list[str]:
        for n in names:
            if n not in self.rows:
                raise SystemExit(f"CHECKS FAIL: no check {n} in the registry")
        out = names or list(self.rows)
        return [n for n in out if tier is None or int(self.rows[n]["tier"]) <= tier]


def jobs() -> int:
    """The Makefile's JOBS (WC2_JOBS): a quarter of the cores, at least 2 (AGENTS.md)."""
    return max(1, int(os.environ.get("WC2_JOBS") or max(2, (os.cpu_count() or 8) // 4)))


def main(argv: list[str] | None = None, reg: Registry | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status")
    s.add_argument("--tier", type=int)
    r = sub.add_parser("run")
    r.add_argument("names", nargs="*")
    r.add_argument("--tier", type=int)
    r.add_argument("--fresh", action="store_true")
    a = sub.add_parser("audit")
    a.add_argument("--sample", type=int, default=3)
    a.add_argument("--seed", type=int)
    args = ap.parse_args(argv)
    reg = reg or Registry()

    if args.cmd == "status":
        names = reg.select([], args.tier)
        counts: dict[str, int] = {}
        for n in names:
            st, d = reg.state(n)
            counts[st] = counts.get(st, 0) + 1
            print(f"{st:6} {n:32} tier {reg.rows[n]['tier']}  {d[:12]}")
        print("STATUS " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + f" of {len(names)}")
        return 0

    if args.cmd == "run":
        names = reg.select(args.names, args.tier)
        todo = [n for n in names if args.fresh or reg.state(n)[0] != "green"]
        for n in names:
            if n not in todo:
                print(f"green  {n} (stored)")
        # serial checks (the column `serial`: plants that edit shared state, such as the
        # DOSBox-X tree) run alone after the others
        alone = [n for n in todo if reg.rows[n].get("serial")]
        together = [n for n in todo if n not in alone]
        with ThreadPoolExecutor(jobs()) as pool:
            results = dict(zip(together, pool.map(reg.run, together)))
        results.update({n: reg.run(n) for n in alone})
        for n in todo:
            print(f"{'ok   ' if results[n] else 'FAIL '} {n}" + ("" if results[n] else f" ({reg.store / (n + '.log')})"))
            if not results[n]:
                sys.stdout.write(reg.out.get(n, ""))
        bad = [n for n in todo if not results[n]]
        print(f"CHECKS {'PASS' if not bad else 'FAIL'}: {len(todo)} run, {len(names) - len(todo)} stored green"
              + (f", {len(bad)} failed" if bad else ""))
        return 1 if bad else 0

    green = [n for n in reg.rows if reg.state(n)[0] == "green"]
    if not green:
        print("AUDIT FAIL: no green check to audit")
        return 1
    rng = random.Random(args.seed)
    sample = rng.sample(green, min(args.sample, len(green)))
    for n in sample:
        reg.forget(n)
    alone = [n for n in sample if reg.rows[n].get("serial")]
    with ThreadPoolExecutor(jobs()) as pool:
        again = dict(zip([n for n in sample if n not in alone],
                         pool.map(reg.run, [n for n in sample if n not in alone])))
    again.update({n: reg.run(n) for n in alone})
    bad = [n for n in sample if not again[n]]
    for n in sample:
        print(f"{'agrees  ' if again[n] else 'DISAGREES'} {n}")
    print(f"AUDIT {'PASS' if not bad else 'FAIL'}: {len(sample)} re-run"
          + (f"; recorded green but now failing: {', '.join(bad)} (an undeclared input)" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
