# Open work

The single list of open work. Remove items when done; history is in git.
Plan, phases and gates: [port-plan.md](port-plan.md); each item names its phase.
Items are in work order; numbers are identifiers and are not reused.

## P7: performance (port-plan P7, the CD32 WC1 as the inspiration)

39. Whether flight draws offscreen before A000h (P7.7 follow-up, owner question 2026-12-01).
    The present's own chain is settled (P7.7 C2, speed-plan): the game's pixels are in guest
    VGA memory, `raw` is the compare's copy (D19) and the c2p reads the window into the
    bitplanes, with no copy between. The VGA marks that bound the compare (`vram_span`,
    `rt_vram_mark`: 6–9.5% of the fight at the P7.9 checkpoint, MEASURED, the largest
    runtime cost) are the chain's other price. Open: measure whether flight draws into a
    guest RAM buffer that is then copied into A000h (TM.DRV writes all 251 A000h pages and
    reads them 22 M times, `external-surface.md`; REP MOVSW is 3.34% of the fight profile,
    its sites not yet traced to A000h). If it does, that copy is game logic: removing it is
    item 37's (owner authorization) or an owner decision. Acceptance: the A000h writes'
    sources in the fight window stated as MEASURED.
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
