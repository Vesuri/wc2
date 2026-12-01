# Open work

The single list of open work. Remove items when done; history is in git.
Plan, phases and gates: [port-plan.md](port-plan.md); each item names its phase.
Items are in work order; numbers are identifiers and are not reused.

## P7: performance (port-plan P7, the CD32 WC1 as the inspiration)

35. The other translator steps (P7.8): the profile-chosen annotations regenerated from
    the flight windows (done: G1, O1, S1 with S2's fix; A1 measured, not taken), then the
    forms `lowering_cost.py` ranks on S2's fight fixture capture (MEASURED, 100 fields;
    speed-plan P7.8). The owner's choice (2026-11-30): take (A) the EMS DS guard on string
    instructions and LODS in listed code (its out-of-line paths about 4%, `rt_ems_ds`
    4.89%) and (B) REP's fixed setup at short counts (REP MOVSW 3.34% at 300 cycles an
    execution, REP MOVSB 1.75%, REP STOSW 1.04%, REP STOSB 0.55%; X-Wing's item 12 has
    it too), then item 36. Measured candidates not taken: the compare loop at
    `cmp r16, m16[disp]` 3.19% with `jg` 2.04% (about 700 K executions each; for item
    37), `push r16` 2.28%, `pop r16` 1.64%, `rcl r16, imm` 2.23%. Acceptance per step:
    the meter's change; the differentials, guards and sabotages; the fight fixture on the
    production image.
36. Checkpoint (P7.9): frames on the 68030 model against the bar; the native
    candidates re-ranked. Acceptance: the figures in speed-plan §1.
39. The present's chunky copies (P7.7 follow-up, owner question 2026-12-01). The runtime
    holds two copies besides guest VGA memory (`video.c` `present`): `raw`, the
    compare's history in guest order (D19, W3), and `frame`, the changed blocks
    byte-swapped into forward order with the pointer masked in, which the c2p reads.
    Candidate: X-Wing's `c2p_vga_030.s` (Kalms' `c2p1x1_8_c5_030_2` reading the reversed
    VGA window, the byte order flipped in its merge network; uncommitted in X-Wing on
    2026-12-01: take it from its commit with its `test_c2p_vga.py` and plants). It fits
    `Wc2::finishDisplayUpdate`'s runs and the synchronous conversion in `plat_present`,
    and drops `frame` and the byte swap; `raw` stays (D19's history). WC2's own parts:
    `rt_pointer_mask` masks the guest's pointer out of `frame` for the sprite, so the
    pointer's blocks convert from a small scratch copy in the window's layout; the host
    check (`host_run.py` `plat_present`) reads the window's order. Also measure whether
    flight draws into a guest RAM buffer that is then copied into A000h (TM.DRV writes
    all 251 A000h pages and reads them 22 M times, `external-surface.md`; REP MOVSW is
    3.34% of the fight profile, its sites not yet traced to A000h). If it does, that copy
    is game logic: removing it is item 37's (owner authorization) or an owner decision.
    Acceptance: the copy chain stated as MEASURED; a step only with the fight fixture
    A/B, `amiga/display_audit.sh`, `tests/test_display_queue.py` and the host
    present checks green.
37. Native routines (P7.11): priced first (the own-cost ceiling, the CD32 counterpart's
    cost), then built one at a time with the owner's authorization. Acceptance per routine:
    an `annotations/hle.csv` row with its oracle, S1–S9, meter and frames A/B.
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
