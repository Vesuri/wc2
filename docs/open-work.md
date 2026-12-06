# Open work

The single list of open work. Remove items when done; history is in git.
Plan, phases and gates: [port-plan.md](port-plan.md); each item names its phase.
Items are in work order; numbers are identifiers and are not reused.

## P7: performance (port-plan P7, the CD32 WC1 as the inspiration)

46. Validation turnaround (owner 2026-12-04, before the next native step): N4's job took
    gen 11 min, checks 12, host 11, re-record of 10 milestones 15, lockstep over 2 h
    (MEASURED from its files; lockstep in the background class held m3, m5 and m6 at 35-70%
    of a core). Facts (MEASURED 2026-12-04):
    - Host lockstep is Python-bound: under cProfile m1b's run spent 0.5 s of 90 in Unicorn
      itself; the IRQ monitor's access hooks took about 38%, the runtime stubs and platform
      hooks 25%, the poll replay (6 M poll visits, two hooks each) 8%.
    - Routes nest event for event: m1b < m2 < m3, m5 < m6, m1b < mx1; m3 and m4 part 396
      service events before m3's end, m4 and mx2 at 267074; m5, m6 and m5f (`-k`) part
      from m4 at event 48. Checking m1b, m2 and m5 inside the longer runs saves 6.0 of
      23.6 G instructions; the wall time stays bounded by m6 (5.5 G). Resuming from a
      saved host state cannot run in parallel: a code change voids it.
    Steps, each measured before and after on the same change, non-overlapping:
    - Lockstep at nice 10, never in the background class (done in practice).
    - Gen: `Program.outline_cold` cached its module's offsets and run ends with
      `dict.setdefault`, which builds the default on every call (AmigaXDev's find in
      Ultima Underworld): `make gen` 296 → 129 s, all 15 generated files identical but
      header line 3 (done, MEASURED, two runs back to back at nice 10).
    - The IRQ monitor's covered sync accesses counted in `tests/memwatch.c` (3.17 M of m1b's
      3.19 M main accesses that reached Python): m1b 35.1 → 26.6 s, m2 326 → 222 s (done,
      MEASURED: interleaved arms in copies of `tests/`, 3 m1b and 2 m2 runs an arm; the
      monitor's records identical, its plants and `sabotage-irq` caught).
    - Measured dead ends (2026-12-05, interleaved arms, records identical): `place()`'s
      cache by value and the poll visit counts and gate in C gained nothing (m1b 27.5-32.5
      s and m2 177-192 s in every arm), though cProfile gave them 16% and 15% of m2: its
      per-call cost inflates the Python hooks. CPU time also rises with the host's load;
      only interleaved arms count.
    - Where m1b's time goes (MEASURED: macOS `sample`, 10 s, the emulating thread): code
      hooks 48% inclusive (`helper_uc_tracecode` itself 16%: it walks every code hook at
      each hooked instruction), hooked loads and stores 43% inclusive (each restores the CPU
      state from its block and toggles the JIT's write protection before memwatch.c runs).
      A next step works on Unicorn's side: fewer or narrower hooks, priced on a sample.
    - A run checks the snapshots of every milestone whose trace is a prefix of its own.
    - Re-record only the milestones whose routes reach the changed poll points.
    Order of runs meanwhile: gen checks, the routine's test, m1b re-recorded and run, m2,
    then every milestone once before the commit. Acceptance: the full lockstep's wall time
    and one re-record's, before and after, with every check and plant unchanged.
47. Natives that are transliterations (P7.11, owner rule 2026-12-05, AGENTS.md): each
    rewritten as real 68k code, or its measured cause recorded. Acceptance per routine: its
    oracle test and plants, host lockstep on its routes, a profile against the replaced
    version naming where the cycles went, and the A/B.
    - `image_draw`, `stm_image_draw` (`src/runtime/image_draw.i`): the x86 registers'
      roles kept (d0 AX, d1 CX, d3 BX), CX, DX, the record's pixels and cuts in frame slots,
      AX recomputed at every control though only the last one's reaches a resume or the
      RETF. The skipped records' walk was 12-14 instructions a control, 9.6-10.5% of the
      starfield's frame (MEASURED: N3 and the dropped walk arm D, `profile_report.py --pcs
      c_coded`: 268,720 controls in 99 fields; D's 2 fewer instructions a control gave
      15.40 → 14.49%, about 0.8 ms of 85.6, inside the A/B's 3 ms spread). Done for the
      hot loops: the walk keeps the pixels left in d1 and no AX, 7 instructions a control,
      a control of no pixels or past the record walked again exactly from the record's
      head; the drawn controls' bound by one SUB and its borrow. c_coded 15.40 → 11.04%
      of the starfield's frame, the walk 5.7% (MEASURED, arm W, 272,643 controls in 99
      fields). The A/B against N3 is not run yet. The record loops (MEASURED 2026-12-06,
      `perf_menu.py --draws` and `--at`): every frame draws SUPERTM.DRV's starfield
      images into the band at 5C6Bh, clip 0,0-319,125 (E000:0004 once, 7980:000B twice,
      mostly outside the clip), then each caption's pieces or the logo (714A:000A) on
      top; the overlays added 3-11 ms a frame (80 ms alone, 87 Directed by, 91 the logo),
      most of it the unclipped path's per-record work on many short literal records
      (13,986 of the logo's 17,661, mostly 1-4 pixels: two source checks, `u_row`, `mark`
      and `copy_bytes` behind calls, about 45 instructions a record). Done: the row, the
      mark test and copies and fills under 16 bytes in line, one source check for a
      record's rest after its count's, DI's 64 KiB by one ADD's carry. The drawer
      21.7 → 18.7 ms a logo frame, 14.7 → 14.2 a starfield frame; the logo's frames 22
      → 23 in 100 fields (MEASURED, arms W and R, one profile each). Left: the walk
      over rows outside the clip, 277,765 controls in 100 fields (about 4.5 ms of 80),
      at 7 instructions a control: the original's algorithm; the frame slots of the
      clipped and cut paths.
    - `alloc_scan` (`src/runtime/compute_alloc.s`): L, R, K and the sizes live in the guest
      frame's dwords (`addq.l #8,F_L(a0)` a step) where only their final values are read.
    - `strchr`, `strcpy`, `strlen` (`src/runtime/compute_string.s`): the scans are byte at a
      time with two compares a byte (strchr 167,664 bytes in 99 fields, 6 instructions a
      byte); the PUSHF word is built bit by bit each call (12,288 calls, `str_flags` 1.86%).
      To review against the rule: the stack words and the word are read by the POPF.
37. Native routines (P7.11): priced first (the own-cost ceiling, the CD32 counterpart's
    cost), then built one at a time with the owner's authorization. Acceptance per routine:
    an `annotations/hle.csv` row with its oracle, S1–S9, meter and frames A/B.
    Built: P7.11 N1 (TM.DRV's drawer), N2 (strchr, strcpy, strlen), N3 (SUPERTM.DRV's
    drawer, the allocator `WC2.EXE+16254`'s walk with the helper `+56E50` in place), N5
    (TM.DRV's row blit, D24), N6 (the key reader's scan, D25).
    Authorized (owner, 2026-12-02), not built: the pointer helpers `+56E80` (23 far call
    sites) and `+56EB0` (11) as rows of their own, priced first on a profile of N3's image
    (`+56E50`'s stub cell was 3.22% self of a scene load, mostly from the allocator's walk).
    Closed (owner 2026-12-06, D26): open-work 40, the intro's pace (steps in
    [speed-plan.md](speed-plan.md), I1, V1, N3, N5, N6). Left as priced on N6's image
    (MEASURED 2026-12-06, starfield, self share): the c2p 23.0% (Kalms' kernel), the
    drawer's `c_coded` 17.4% (its walk over rows outside the clip 8.3%, the original's
    algorithm), the row blit 6.5% and the compare 6.0% (both memory-bound), the present's
    C 6.6%, FM about 5%, generated code 12.9%. Measured dead ends (interleaved A/B, 3 runs
    an arm, ranges overlapping): the key scan as a native re-entered per scan code (N4:
    the stub and range checks, the string walk and the exit's stack words repeated 256
    times a call, about 950 cycle units an entry); the drawer's skipped-record walk by
    control without the per-pixel loop; strchr's PUSHF word from `__flags_word`.
41. Lockstep m1's end check (P5, found 2026-12-04): `t-host-m1` fails only on "64000 pixels
    stored to video memory and no frame presented" (`tests/host_run.py`, the present check
    from `0c14ffa`): m1 ends after the mode set's clear and before the first present; the
    same with the hle rows `stm_image_draw` and `alloc_scan` removed (MEASURED). m1 last
    passed before `0c14ffa`; later commits ran m1b-m6, mx1, mx2. Acceptance: the check
    decides m1 from the original's display state (no frame shown yet), with a plant that
    still fails a stored, unpresented frame after a present; `t-host-m1` passes.
38. Machines and gate 7 (P7.12): the 68040 and 68060 models, a frame recorder for real
    hardware. The 68040 fixture (`tools/perf_flight.py --cpu 68040 --no-profile`) stopped
    before its mark in 3 runs of 3, while the same keys under a gdb script with flight
    breakpoints from the start reached it in 2 of 2 (MEASURED 2026-11-24, cause unknown). Acceptance: the bar met on the frames fixtures with every fidelity gate green.

## P8: package (0.1 alpha ahead of the gates, D12)

26. Release tests (port-plan P8.3, C7): the full matrix. Acceptance: each row run and
    recorded in `docs/whdload.md` with its result.

## Deferred (owner, D10)

16. Coverage beyond m6 (port-plan P6.2, deferred by D10): reference milestones for every flight scene type,
    the ships flown, cinematics, menus, saves and the ending path; later missions start
    from saves recorded under the reference, kept as local fixture inputs. Acceptance: the
    milestones in `reference/milestones.csv`, each recorded twice byte-identically
    (`tools/reference.py`).
