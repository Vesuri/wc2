# Open work

The single list of open work. Remove items when done; history is in git.
Plan, phases and gates: [port-plan.md](port-plan.md); each item names its phase.
Items are in work order; numbers are identifiers and are not reused.

## P7: performance (port-plan P7, the CD32 WC1 as the inspiration)

51. Narrow check inputs (owner 2026-12-10): 153 of the 169 rows of `tests/checks.csv`
    declare `@everything` (all of `src/runtime/`, `annotations/`, `build/gen/`,
    `tests/*.py`, `tests/*.csv`, `tools/*.py`, the Makefile), so any commit that adds a
    test or a runtime file stales the whole ledger: MEASURED 2026-12-10, open-work 48 C4
    and C5's `make check-run TIER=2` about 2 h at 4 jobs, of which the host lockstep about
    9 min; the decoder, the synthetic-corpus differentials, the FM checks and the unit
    tests rerun on changes that cannot reach them. The read log of `tools/checks.py`
    covers only `annotations/` and `build/gen/`.
    Steps: the read log over every repository file a check's processes open or import
    (Python modules, the files named to subprocesses, the Makefile recipes run), the
    shared part asked of the AmigaXDev session (`amigaxdev.ledger`); each row's inputs
    from what it reads, its groups split to match; a sabotage of the read log (an
    undeclared read) caught.
    Acceptance: adding a test file and its two rows stales only those rows; a runtime
    source edit stales only the checks that build or run the runtime; a full
    `make check-run TIER=2` and `make check-audit` on the narrowed table pass, and an
    audit sample of 10 green checks rerun from scratch agrees.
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
    Authorized (owner, 2026-12-02), priced and not built: the pointer helpers `+56E80` (23
    far call sites) and `+56EB0` (11), 0.009% self each of a scene load (their stub cells
    `+19630`, `+19660`; `+56E50`'s `+19600` none, the allocator's walk native since N3) and
    not called in the Nav 1 fight (MEASURED 2026-12-12 on `373e1a7`'s image,
    `perf_menu.py --scene intro --profile`, `perf_flight.py --scene fight` with
    `profile_tree.py`).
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
    The flight's candidates, from open-work 48 (closed by D31), priced again (MEASURED
    2026-12-12 on `373e1a7`'s image, the Nav 1 fight, inclusive): the geometry `+0DE57`
    9.4% (0.97% self, the rest the maths natives), the composer `rt_hle_compose` 9.9%
    (4.9% self), the per-tick callers `+48C63` 3.8% and `+3D5F4` 2.2% (8.3% and 5.8% on
    `cbe7f0c`'s), the drivers' memory callback `+15831` 2.5%, `rt_ems_ds_miss` 0.45%
    self (2.2%). The limiter `+10636` waits 26.6%: every pass draws at the 100 ms tick
    (D31), so flight gains show as frames only with D27's interpolated rendering.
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
