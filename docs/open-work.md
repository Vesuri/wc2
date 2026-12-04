# Open work

The single list of open work. Remove items when done; history is in git.
Plan, phases and gates: [port-plan.md](port-plan.md); each item names its phase.
Items are in work order; numbers are identifiers and are not reused.

## P7: performance (port-plan P7, the CD32 WC1 as the inspiration)

37. Native routines (P7.11): priced first (the own-cost ceiling, the CD32 counterpart's
    cost), then built one at a time with the owner's authorization. Acceptance per routine:
    an `annotations/hle.csv` row with its oracle, S1–S9, meter and frames A/B.
    Built: P7.11 N1 (TM.DRV's drawer), N2 (strchr, strcpy, strlen), N3 (SUPERTM.DRV's
    drawer, the allocator `WC2.EXE+16254`'s walk with the helper `+56E50` in place).
    Authorized (owner, 2026-12-02), not built: the pointer helpers `+56E80` (23 far call
    sites) and `+56EB0` (11) as rows of their own, priced first on a profile of N3's image
    (`+56E50`'s stub cell was 3.22% self of a scene load, mostly from the allocator's walk).
40. The intro's pace (P7, owner 2026-12-02): the ORIGIN PRESENTS group lasts 107.6 s on the
    68030 model against the PC's 24.95 s, its first frame 3.88 s after MUSIC.A00's open
    against 0.33 s (MEASURED: `perf_menu.py --scene titles`; the PC's IRQ 8 events in m3's
    trace); 100.8 s with the string natives (P7.11 N2), 69.3 s with the runtime steps
    (I1: the EMS frame's slide in the music tick without page copies, INT 67h's short
    path, DOS reads by longs), 51.5 s with SUPERTM.DRV's drawer and the allocator native
    (P7.11 N3; the A/B's medians). The retrace stays on PAL's 50 Hz (D22). Priced on a
    profile of N3's image (MEASURED, self share): present's compare 8.8% of the starfield,
    the drawer loops about 22%, the c2p 15.8%, the strchr helpers' flag work 1-2%, FM a
    fixed 5-8%; all authorized (owner, 2026-12-04, D23), FM live, never prerendered.
    Also authorized (2026-12-04): the key reader's scan `WC2.EXE+10213` (N4).
    Acceptance per step: the group's length and the starfield's and the station's frame
    medians in interleaved A/B runs; host lockstep m2 and m3.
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
