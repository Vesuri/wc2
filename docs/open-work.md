# Open work

The single list of open work. Remove items when done; history is in git.
Plan, phases and gates: [port-plan.md](port-plan.md); each item names its phase.
Items are in work order; numbers are identifiers and are not reused.

## P7: performance (port-plan P7, the CD32 WC1 as the inspiration)

37. Native routines (P7.11): priced first (the own-cost ceiling, the CD32 counterpart's
    cost), then built one at a time with the owner's authorization. Acceptance per routine:
    an `annotations/hle.csv` row with its oracle, S1–S9, meter and frames A/B.
    Authorized: `WC2.EXE+56EF0`, `strchr` (owner, 2026-12-02): the key reader
    `WC2.EXE+10100` calls it for each of the 128 scan codes at every input tick, about 22
    generated instructions a byte scanned; DERIVED about 20% of the intro's station shot,
    6% of the starfield, 7% of a scene load.
    Candidates, biggest first (2 s profiles of the intro on the 68030 model,
    `tools/perf_menu.py --scene`, MEASURED): SUPERTM.DRV's run-length drawer (entry
    `+06DC3`, loop `+072CE`-`+07426`; the station 33%, the starfield 23%, the emperor's
    close-up 20.6%), TM.DRV+00E93's format with another origin, clip and row table; the
    allocator `WC2.EXE+16254` (28% of a scene load) with its pointer helpers `+56E50`,
    `+56E80`, `+56EB0`; the C library's other routines (`strlen` `+56F90`, `strcpy`
    `+56F60`, about 1% each in the intro) after one census over the menu, intro and fight
    fixtures.
40. The intro's pace (P7, owner 2026-12-02): the ORIGIN PRESENTS group lasts 107.6 s on the
    68030 model against the PC's 24.95 s, its first frame 3.88 s after MUSIC.A00's open
    against 0.33 s (MEASURED: `perf_menu.py --scene titles`; the PC's IRQ 8 events in m3's
    trace). Runtime steps, biggest first:
    - the EMS page copies of the starfield (24.6%: 192 of 16 KB in 2 s) and the emperor's
      close-up (24.5%): the code that points DS into the frame there listed in
      `annotations/ems-ds.csv` (D17);
    - an INT 67h path without the interrupt's: 4,158 maps from `WC2.EXE+15831` in a scene
      load's 2 s, `rt_int` 26%, about 6,000 cost units of path around 1,000 of service
      (DERIVED, the call tree), taken while vector 67h is the runtime's;
    - DOS reads copying longs with the byte swap (`rt_int21`, about 4% of a load);
    - the owner's decision: a 70 Hz retrace for `plat_vga_status` (the ORIGIN PRESENTS fade
      waits on the retrace 49% of its window; the PC's VGA retraces at 70 Hz, the
      derivation follows PAL's 50 Hz beam).
    Later: present and c2p (11% of the starfield); FM, a fixed 5-8% (prerendered music is
    the owner's call). Acceptance per step: the group's length and the starfield's and the
    station's frame medians in interleaved A/B runs; host lockstep m2 and m3.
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
