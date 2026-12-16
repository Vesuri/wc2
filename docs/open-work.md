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
    Left as priced after open-work 47 (the transliterations, closed 2026-12-12; MEASURED
    on `896fd6f`'s image, starfield, 100 fields): the drawer's clipped path `c_coded`
    17.9% of the frame, its walk over rows outside the clip about 8.5% at 6 instructions
    a control (406,726 controls; the format has no row offsets, the original's
    algorithm), its frame-slot instructions 0.74%; the cut path not run; strlen's fixed
    entry and exit about 0.5% of a scene load (9.3 bytes a call).
    The flight's candidates, from open-work 48 (closed by D31), priced again (MEASURED
    2026-12-12 on `373e1a7`'s image, the Nav 1 fight, inclusive): the geometry `+0DE57`
    9.4% (0.97% self, the rest the maths natives), the composer `rt_hle_compose` 9.9%
    (4.9% self), the per-tick callers `+48C63` 3.8% and `+3D5F4` 2.2% (8.3% and 5.8% on
    `cbe7f0c`'s), the drivers' memory callback `+15831` 2.5%, `rt_ems_ds_miss` 0.45%
    self (2.2%). The limiter `+10636` waits 26.6%: every pass draws at the 100 ms tick
    (D31), so flight gains show as frames only with D27's interpolated rendering.
52. Interpolated flight rendering (P7.13, D27's second stage): the 10 Hz world separate
    from rendering, pictures as fast as the machine allows, as the CD32 WC1 (Wing Commander
    project, phases 7–11b). Plan and steps: [interpolation-plan.md](interpolation-plan.md)
    I0–I7. I0 decided (D32: design D, the game's timer, on by default, every seam
    authorized). I1 done ([flight-timing.md](flight-timing.md)). I2 done
    ([framerate-audit.md](framerate-audit.md): 17 cases reproduced, FR-20 open to I7; the
    fixture windows' burner, brake, pause and comms effects still to confirm, by I4's state
    comparison). I3 done (flight-timing.md "Price": about 19 pictures a second left under D
    on the 68030 model, from 10). I4.1 done (the scheduler: flight-timing.md "The
    scheduler"; pictures at a 60 ms median in the fight). I4.2 done (input once a step,
    MEASURED). I4.3 done (the view between steps on a copy, the world's rotation kept, with no
    action and under the burner; the keyboard steering preview, D33). The production
    image starts at the frame duration 6 (D33). I4.4 done (the draw-coupled clocks'
    owners: flight-timing.md "The draw-coupled clocks"). I4.5 done (a modal loop inside
    input rebases with no catch-up: flight-timing.md "Modal states"). I4's gate passed
    (`tools/flight_state_check.py`: flight-timing.md "I4's gate"). I5 (renderer-only
    prediction) in steps I5.1–I5.6 (the plan's "WC2's form"): I5.1 done (the projections
    the world reads rebuilt from its own state after a staged picture: flight-timing.md
    "The geometry for the world"); I5.2 done (the snapshot and WC1's cuts each step:
    flight-timing.md "Snapshot and cuts"); I5.3 done (W-01 once a step: flight-timing.md
    "W-01 at the step"); I5.4's restore done (every scheduled picture's slot writes taken
    back, and a held key's typematic repeat once a catch-up step: flight-timing.md "The
    restore", "Input per step"); I5.4's translation next.
    Acceptance: each step's gate in the plan; I6 E the owner's play-test.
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
