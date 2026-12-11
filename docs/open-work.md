# Open work

The single list of open work. Remove items when done; history is in git.
Plan, phases and gates: [port-plan.md](port-plan.md); each item names its phase.
Items are in work order; numbers are identifiers and are not reused.

## P7: performance (port-plan P7, the CD32 WC1 as the inspiration)

48. Flight pace (P7, owner 2026-12-07): the cockpit view is far slower than the autopilot's.
    MEASURED 2026-12-07 on `cbe7f0c`'s image, 68030 model, `perf_flight.py --keep-capture`
    (100-field profiles; `profile_tree.py` for inclusive costs): quiet flight a drawn frame
    every 133.8 ms (15 in the window), the Nav 1 fight 134.3 ms (12), the autopilot 31 drawn
    frames in its window (a temporary scene, the mark 10 frames after A; no limiter wait).
    Cycle units a drawn frame: autopilot 3.3 M, quiet 6.7 M, fight 8.4 M. Where the fight
    goes (self share unless incl.):
    - the 3D maths module `R:0E9B`: 18.2% (divide `+0E9B4` 8.1%, 2,927 units a call;
      multiply `+0EA42` 3.8%; ratio `+0ECEE` 3.0%; 64-bit root `+0EBF8` 1.3%; length
      `+0EDBD` 1.1%; near multiply `+0ED8E` 0.9%); the same in the autopilot (18.9%);
    - the limiter's wait `+10636`: 13.4% idle (quiet 11.3%): the runs fall in the mode
      where every second visit draws nothing (speed-plan §1, what picks it not known);
    - the D9 marks of the drivers' stores to A000h: `rt_vram_mark` and `vram_span` 6.9%,
      27,976 calls (one a stored byte in the glyph and static loops, about 230 units each);
    - the HUD glyphs `TM.DRV+02C07` 6.5% incl., 72 glyphs a drawn frame (a byte a pixel:
      LODSB, a remap through `cs:2AEFh`, FFh skipped, store): none in the autopilot;
    - the cockpit's composition `SUPERTM.DRV+07460` (span-list copy, REP MOVSW/MOVSB a
      span) 6.1% incl., 509 k units a drawn frame against the autopilot's 279 k, and the
      displays' static `+074D2` 3.6% (a byte a pixel from the BIOS ROM at F000h through
      a pseudo-random walk);
    - geometry `+0DE57` 9.2% incl. (with the maths), EMS `rt_ems_ds_miss` 2.2% and the
      drivers' memory callback `+15831`, the per-tick callers `+48C63` 8.3% and `+3D5F4`
      5.8% incl. (not identified), present 4.2%.
    The CD32 WC1's maths is WC1's module with the same tables (wc1-cross-reference.md);
    its bytes are original material, reference only: its methods (DIVU when the divisor
    fits 16 bits, the 24.8 product by MULS.L and ROR.L #8) guide the natives, and WC2's
    own results are the oracle (the CD32 returns 7FFFFFFFh on a zero divisor and on
    overflow, WC2 does not).
    Steps, in order (costs a drawn visit of the fight, cycle units, about 50 k a ms; the
    natives authorized by D28); each: its oracle or unit test with plants, host lockstep
    on the milestones that run its code, the quiet and fight fixtures in interleaved A/B
    (3 runs an arm, drawn visits and their intervals, non-overlapping):
    At 6 ticks (MEASURED 2026-12-07, `tmp` session ab48, 3 runs an arm, intervals in
    fields): every second visit draws in both scenes, a drawn visit 7 fields (140 ms) and
    the next 3 (60 ms), a drawn frame every 200 ms; the limiter's wait 37% of the quiet
    profile and 23-25% of the fight's. Every visit drawing needs a drawn visit's 140 ms
    under 100 ms: about 2 M units cut (DERIVED). Done: the fixtures' route marks in 6 of 6
    runs (b2d67f4) and sets 6 ticks (aa8f55b); C1, the D9 marks' row spans widened to
    32-pixel blocks and the last span cached (e1a06c2): the fight's marks 5.9-6.2% of the
    profile to 3.5-3.6% and the limiter's wait 23.3-24.7% to 25.0-27.2%, quiet 3.8% to
    2.8-2.9% (ranges apart), about 250 k units a drawn visit (DERIVED; the plan expected
    430 k: the calls remain, a `jsr` and two compares a stored byte, for C2-C4 to remove);
    the visit intervals unchanged at field resolution. C2, the HUD glyphs `TM.DRV+02C07` as
    a native (`compute_glyph.s`, both the remap and the copy): the generated routine about
    7,700 units a call in quiet flight and 8,000-8,600 in the fight, the native about
    3,200 (its share over the generated arm's call counts; quiet 2.0-2.1% of the profile
    to 0.85-0.91%, the fight 3.7-6.2% to 1.1-2.1%, ranges apart; MEASURED 2026-12-07, `tmp`
    session ab49), the remap loop about 40 cycles a pixel; the marks unchanged at about
    3%: a call a row, each a new row (the slow path). In 1 of 3 quiet runs on C2's image
    every visit drew, at 100 ms (5 fields each), the 2 others 7 and 3 fields: quiet flight
    is at the edge. C3, the composition `SUPERTM.DRV+07460` as a native
    (`compute_compose.s`, the spans as longs): its share 4.9-5.7% of the profile to
    1.9-2.4% in both scenes (ranges apart; MEASURED 2026-12-08, `tmp` session ab50, against
    C2's image), about 300 k units a drawn visit saved, about 240 k left (the plan expected
    280 k): the per-span work of the checks' pass and the copy's over 403 spans (DERIVED);
    the visits still 7 and 3 fields.
    C4 and C5 in part (`compute_static.s`, `compute_maths.s`, `compute_root.s`): the static,
    the divide (DIVU.L 64/32 on |a| << 8), the multiply (MULU.L 64; the original's lost
    carry reaches only bits past the result) and the 64-bit root (long registers; T's
    ADC DI, 0 after INC SI takes Q's bit 31 too) as natives. MEASURED 2026-12-10 (`tmp`
    session ab51, 3 runs an arm against 49's image), fight: the divide and the multiply
    together 8.6-8.8% of the profile to about 4.0% (`rt_hle_divide` 0.32-0.34%,
    `rt_hle_multiply` 0.87-0.89%, their shared subroutines `mx_entry` 1.26-1.30%,
    `mx_sign` 0.55-0.56%, `mx_args` 0.36-0.37%, the stubs 0.5%; corrected 2026-12-10:
    the subroutines, listed apart by the profile, were first left out), the static 3.3%
    to 0.3%, the root 1.0% to below the runtime list's cutoff (about 0.3%); the limiter's wait 26.8-26.9% to 36.2-37.8%, quiet 37.4% (one run
    16.7%) to 43.0%: about 10% of the profile freed. The visits unchanged: every second
    visit draws, 200 ms between drawn frames in all six runs on the new image (the
    baseline's one quiet run that drew every visit at 100 ms is the edge noted at C2).
    C5 in part (`compute_length.s`): the vector length `+0EDBD` as one native with the
    ratio lookup and the near multiply it calls twice each (the multiply after the ratio,
    DX 0, is (r * M) >> 8 exactly: two MULU.L 64; two walks of the threshold tree in
    registers; the stack below SP written last). The ratio and the near multiply alone as
    natives were slower than the generated code (MEASURED 2026-12-10, `tmp` session ab52,
    fight: the near multiply 0.67% of the profile to 1.53% with its stub and checks, the
    ratio 2.29% to about 2.6%; a call's stub about 40 units and its checks about 134,
    against the generated near multiply's 220 a call: DERIVED). The length native,
    MEASURED 2026-12-10 (`tmp` session ab53, 3 runs an arm against C4/C5's image): the
    length and its helpers 3.75-3.84% of the fight's profile to 2.25-2.35% (the native
    0.94-0.99%, its walk subroutine `ratio`, listed apart by the profile, 1.26-1.28%, the
    stub 0.09%), quiet 4.36% to 2.63-2.67%; the limiter's wait quiet 42.9-43.0% to
    44.6-44.8%, the fight 35.9-37.5% to 37.0-39.1% (overlapping); drawn frames every 200 ms
    in all twelve runs. About 26 of the ratio's 3,044 calls (fight) come from elsewhere and
    stay generated.
    C5 in part: the divide's and the multiply's shared entry made lean (`compute_maths.s`:
    the overlap check a segment compare when the stack segment lies wholly past or below
    the code, the arguments read in place, no register saves in the multiply). The
    multiply native had been slower than the generated code (MEASURED 2026-12-10,
    `tools/profile_tree.py` on an ab53 fight capture: 449 units a call over 7,026 calls,
    the generated about 390; the cause the entry's checks, about 137 units over 9,141
    calls, the sign and argument subroutines and the stub). MEASURED 2026-12-10 (`tmp`
    session ab54, 3 runs an arm against the length's image): every maths label (the
    stubs, `rt_hle_multiply`, `rt_hle_divide`, `mx_entry`, `mx_sign`, `mx_args`) 3.95-4.07%
    of the fight's profile to 3.11-3.14%, quiet 4.24% to 3.24%; the multiply's share
    with its part of the entry and sign about 2.4% against the generated 2.64-2.76%
    (DERIVED from the calls' split); the limiter's wait fight 37.1-37.6% to 39.7-40.2%,
    quiet 44.6-44.7% to 45.5-45.6%; drawn frames every 200 ms in all twelve runs.
    C6. Priced again: the per-tick callers `+48C63` and `+3D5F4` (not identified), EMS
        (`rt_ems_ds_miss`, `+15831`), geometry `+0DE57`.
    C2-C4 about 0.9 M of a drawn visit, C5 about 1.3 M more (DERIVED from the shares).
    The pacing (MEASURED 2026-12-07, the fixtures' visits of `R_0813C`): the engine holds
    its frame duration on average, 66.4 ms a visit in the fight and 67.5 in quiet flight
    against 4 ticks' 66.7 ms; a drawn visit takes 80-100 ms and the next draws nothing in
    20-40 ms, the limiter padding it: the original's own catch-up (DERIVED), so the
    limiter's wait is not a cost but the light visits' padding. The autopilot's
    animation is not paced by the frame duration and draws every frame.
    Acceptance (D27): with the frame duration set to 6 ticks (Alt+keypad, 7/60 shown;
    the fixtures' route sets it) every visit draws, at 100 ms, in quiet flight and the
    Nav 1 fight on the 68030 model.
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
