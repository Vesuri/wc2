# Speed plan (phase 7)

> Copied from Secret Weapons of Luftwaffe `658fc60` ([upstream.md](upstream.md)). Its rules
> and methods apply here; §1 and §9 are WC2's (P7.3); the other sections' addresses,
> measurements, step history and decisions are SWOTL's, kept for reference until a WC2
> phase re-derives them.

Rules, measurement and work order for all speed work on the A1200 build.
An implementing agent follows it literally, one step at a time. Step
details (prices, coverage, plants, FS-UAE checks) are in the step's commit
message (`git log --grep '^R[0-9]'`); round 1 (T1–T15) at `781975e`, the
sections of R16–R34 in this file at `e2cedc6`.
Method background: [perf-method.md](perf-method.md). Open-work item: 14b.

## 1. Target and state

WC2's own (P7.3, 2026-11-25, MEASURED unless marked); SWOTL's §1 history is at its
`658fc60`. Method and instruments: [perf-method.md](perf-method.md); the numbers' files are
`tools/perf_flight.py` runs on the image at `1367440` plus P7.3's tool fixes.

- **Bar** ([design.md](design.md) D16, B1): a drawn frame every 100 ms in quiet flight and
  at the median Nav 1 fight frame on the 50 MHz 68030 model: the original's correct game
  speed ("World rate" below). The limiter: `WC2.EXE+10642` sets a minimum of `DS:00B6` ticks of its 60 Hz
  timer at each frame start, which `+10636` waits out at the end; `DS:00B6` starts at 4
  (the program's; the port's production image starts it at 6, D33, `src/runtime/machine.c`)
  and Alt+keypad +/− changes it from 1 to 19 ("%d/60th SEC FRAME DURATION." with
  `DS:00B6`+1, so the default reads 5/60; MEASURED by reading, 4 ticks a frame MEASURED). At
  12000 cycles every flight frame waits in it ([feasibility.md](feasibility.md)
  "Combat frame cost"): the original's default, 66.7 ms. Below the setting the game runs
  as fast as the machine allows.
- **World rate:** the world moves one fixed step a frame, WC1's units, so game speed is the
  frame rate. At m4 (SET 200, KPS 199 on the reference's screen) the player's velocity is
  (2940, 0, 4200) a visit of `R_0813C`, magnitude 5126.75 in 1/256 km (the nav range is
  that distance >> 8, `WC2.EXE+092D8`): 20.03 km a frame. Each visit's position change is
  the previous visit's velocity, at 4 ticks a visit throughout (MEASURED, DGROUP at 50
  visits of the m4 window). No reader of the tick counters `DS:D130`/`D134` in the motion
  path (INFERRED from the readers' list: input repeat, timed callbacks, the limiter). So
  200 kps is true at 10 frames a second (100 ms, `DS:00B6` = 6, read as 7/60), as in WC1 (the Wing Commander
  project's `docs/internals.md`, "PC speed calibration": 5120 at 200 kps). The default 15
  fps runs the world 1.5× fast. The nav range readout uses the 3D maths module's
  approximate magnitude (`0E9B:040D`, WC1 `R:077E:0461`). With Nav 1 31° off the nose it
  fell 23.33 km a frame, so it calibrates only when flying straight at the point.
- **Checkpoint** (P7.9, 2026-12-01, MEASURED: `tools/ab_runs.py flight`, 3 interleaved
  profiled runs an arm of each scene, HEAD `20179c2` against S2 `9d9255c`; 60 visits of
  `R_0813C` from the mark, a 100-field profile each). A run falls in one of two modes:
  every second visit draws nothing (visits 40–100 ms, drawn frames 140 ms apart, the
  undrawn visits short enough that the limiter `WC2.EXE+10636` waits, 4–8% of the
  profile), or every visit draws (100 ms apart, no limiter wait). What picks the mode is
  not known.

  | Scene | Arm | Visit medians | Drawn-frame medians | Runs drawing every visit |
  |---|---|---|---|---|
  | quiet flight | S2 | 60, 80, 80 ms | 140, 140, 140 ms | 0 of 3 |
  | quiet flight | HEAD | 80, 80, 100 ms | 140, 140, 100 ms | 1 of 3 |
  | the Nav 1 fight | S2 | 80, 60, 80 ms | 140, 140, 140 ms | 0 of 3 |
  | the Nav 1 fight | HEAD | 100, 80, 60 ms | 100, 140, 140 ms | 1 of 3 |

  Against the bar (a drawn frame every 100 ms): met in the runs that draw every visit,
  1.4× in the others. The ranges overlap: no frame claim for H1 and R1 against S2.
  HEAD's profile (fight, the 3 runs): generated code 64–68%, runtime and platform
  29–30% (was 29–32% and about two thirds at P7.3); the largest runtime costs are
  the VGA marks (`vram_span` 3.9–5.9%, `rt_vram_mark` 2.3–3.6%), `present` 4.2–7.3%,
  `fm_field` 1.9%, the DS guard (`rt_ems_ds` and `rt_ems_ds_miss` 1.0–2.9%, 4.9% at S2).
  Meter at HEAD: m4 363.60 M (−14.4% from P7.3's 424.9 M), m5f 382.39 M (−14.3% from
  446.0 M). The native candidates re-ranked: §9. m5f then moved to the single-mission
  start (open-work 50), a new window: 349.61 M at the move (generated 260.00 M, runtime
  89.31 M, poll tests 19.37%); earlier m5f figures compare only with each other.
- **Where it stood at P7.3** (50 MHz 68030 model, the frames fixtures, 60 visits of the flight
  frame label `R_0813C`, P7.2's two runs and P7.3's third, each with a 100-field profile):

  | Scene | A visit to `R_0813C` | Between frames that drew | Objects a drawn frame |
  |---|---|---|---|
  | quiet flight | 160 ms median (mean 143.7) | 280 ms median (means 284.8, 285.5, 285.5) | 4 |
  | the Nav 1 fight | 160 ms median (mean 153.6) | 300 ms median (means 300.0, 303.6, 306.2) | 11–13 |

  Every other visit draws no object on the model, every visit in the reference: the
  picture rate is the drawn frames' (3.3–3.6 a second against 15). That the game drops a
  late frame's drawing is INFERRED.
- **Meter at P7.3** (the host lockstep windows, model cycles; perf-method "Baseline"): m4 424.9 M
  over 49 frames (7.14 M a frame without poll tests), m5f 446.0 M (7.68 M).

Where a visit's time goes (the profiles' cycle shares over the window's visits: fight 12
visits in 99 fields, 166.7 ms each; quiet 13, 153.8 ms; `tools/profile_tree.py` self
costs unless inclusive is said):

| Cost | Fight | Quiet | What |
|---|---:|---:|---|
| EMS page copies and mapping | 40.9 ms (24.5%) | 36.8 ms (23.9%) | `copy` 21.2%, 48 16 KB page copies a visit (0.51 ms each), from INT 67h maps (`rt_int67` 5.7% inclusive) and segment loads that expose a page (`rt_ems_seg` 10.7% inclusive, 188 a visit); `src/runtime/ems.c` |
| generated guest code | 48.8 ms (29.3%) | 48.5 ms (31.5%) | 226 K x86 instructions a visit, 10.8 cycle units each (2.5 68k instructions): `WC2.EXE` 9.0, `STRAX.DRV` 11.7, `TM.DRV` 21.9, `SUPERTM.DRV` 22.6 (`lowering_cost.py`, `profile_report.py`) |
| present (inclusive) | 23.8 ms (14.3%) | 23.8 ms (15.5%) | the palette 11.6 ms (`plat_palette`: the DAC is written every frame, so every present rebuilds 256 colours and the copper list), the copy and c2p call 9.6 ms (`plat_present`), `present` itself 2.6 ms |
| other hunks: the c2p | 17.6 ms (10.5%) | 18.7 ms (12.2%) | the c2p (`c2p1x1_8_c5_bm`, the only code in its own section, MEASURED by the map) and OS calls; that it is mostly the c2p is INFERRED. The game writes 178–192 of the 200 rows a frame (m5f census, median 180; 31.6 KB, 88% from `SUPERTM.DRV+074BE`), so the changed-row marks convert about 90% of the screen |
| PIT and port I/O | 17.4 ms (10.5%) | 11.3 ms (7.4%) | `plat_pit_count` 8.3 ms (5,053 counts in 99 fields of a later run, about 660 cycle units, 13 µs, each, two thirds its three CIA reads; P7.3's 224 were the call tree's scope count; the counts are STRAX.DRV's OPL write delay, below), `rt_port_in`/`rt_port_out` 9.1 ms |
| the field wait (`pace`) | 7.7 ms (4.6%) | 8.1 ms (5.3%) | `rt_video_frame`'s spin (`rt_frame_cap`): INT 33h is called twice a visit (24 in 12), and an AX=3 read in the previous one's field waits for the next (that the second call is that read is INFERRED) |
| marks, FM, effects, IRQ | 16.8 ms | 13.6 ms | `rt_vram_mark` and `vram_span` 4.1 ms, `fm_field` and `render` 5.2 ms (fight), `rt_sfx_read` 2.1 ms, IRQ transitions 3.5 ms |

Not in flight: the 3DAh retrace spin (no `plat_vga_status` in either profile; it was 28.4%
of the intro, P5.4) and the frame limiter (`WC2.EXE+10636`, 0.38%: it passes at once).

The PIT counts (P7.6, MEASURED: `tools/perf_flight.py --keep-capture` on E4, per-PC
cycles of the capture): `STRAX.DRV+0714`–`0746` waits CX PIT counts (latch with `out 43h`,
two `in 40h`, the elapsed counts summed until CX), and its OPL write (`+0747`) calls it
with CX 0Ah. One iteration (two latches, four reads, two `plat_pit_count`) outlasts the
ten counts, so the reads' cost is the wait: `plat_pit_count` 3.21%, `rt_port_in` 1.96%,
`rt_port_out` 1.34%, `rt_out8` 0.54%, the loop 0.55% of the fight window, about 6–7%. The
host meter cannot see it (the host platform's PIT is the harness's). D18 (owner) skips it on the
Amiga: step O1 below.

P7.6 steps (open-work 33; MEASURED, the image of each commit):

| Step | Change | Fight fixture (visit, drawn medians) | Meter |
|---|---|---|---|
| E1 | the EMS frame through DS guarded in listed code (D17, `annotations/ems-ds.csv`, X-Wing `5f720a2`): page copies 2,683 → 32 in 50 m5f frames (host probe), `copy` 21.2% → 5.1% | 160 → 140 ms, 300 → 280 ms (one image, two runs: means 294.5, 304.1) | m5f −1.69% (445.77 M → 438.25 M: runtime −20.03 M, generated +12.52 M), m4 −5.81% (424.52 M → 399.86 M: runtime −32.10 M, generated +7.43 M); both lockstep, 0 problems |
| E2 | an interrupt's handler leaves the frame pages as it found them (`ems.c` `rt_ems_irq_leave`): a correctness fix, as production runs IRQ0 between a guard and its access; host lockstep copies m4 25.36 → 8.65 MB, m5 55.03 → 38.16 MB (the irq monitor's count) | 140 ms, 280 ms (one run: means 150.8, 300.0) | not run: no speed claim |
| E3 | the guard's table in asm (`rt_entry.s` `EMS_GUARD`, `ems.c` `rt_ems_fast`, X-Wing `5f720a2`): one frame page, or two with one displacement, decided without the C call | 140 ms, 260 ms (one run: means 149.5, 301.4; runtime and platform 49.7% → 44.8% of the profile) | with E2 against E1: m5f 438.25 M → 398.73 M (−9.02%), m4 399.86 M → 376.20 M (−5.92%); runtime only, generated unchanged; lockstep m5f, m4 and m5 0 problems |
| E4 | the guard's one-entry cache per segment register (`rt_ems_cache_es/ds`, X-Wing `4c50051`), emptied by every refresh, held over an interrupt's handler with the frame pages (`rt_ems_irq_leave`) | 140 → 120 ms, 260 ms (one run: means 134.2, 269.3; runtime and platform 44.8% → 40.6%) | m5f 398.73 M → 389.54 M (−2.30%), m4 376.20 M → 369.44 M (−1.80%); runtime only; lockstep m5f, m4 and m5 0 problems |
| O1 | STRAX.DRV's OPL write delay skipped (D18, HLE `opl_delay`, `rt_entry.s` `rt_hle_opl_delay`, the Amiga's `rt_opl_delay_skip`): the state of one iteration that saw CX counts, against the original x86 (`tests/test_opl_delay.py`, 3 plants) | A/B, 3 interleaved runs an arm on E4 with the harness's w-step shift (`tools/ab_runs.py`): visit medians 140, 120, 140 → 120, 120, 120 ms (overlapping: no visit claim); drawn medians 280, 260, 260 → 220, 220, 220 ms; the window's fields 436, 394, 413 → 341, 351, 337 (−16%) | not run: the host's PIT is the harness's, so the hook declines there; lockstep m4 and m5 0 problems |
| P1 | the port call path (`rt_in8`/`rt_out8`, `rt_port_in`/`rt_port_out`): not built. `tools/port_calls.py` (host, the meter's window): of the C path's calls, the OPL wait's loop (STRAX `+071C`–`+0732`, gone on the Amiga since O1) is 67,008 of 68,208 in m5f and 100,773 of 101,973 in m4; the rest is TM.DRV+2DE0's DAC writes, 24 a frame (300 × 3C8h, 900 × 3C9h in 50 frames), well under 0.1% of a window; the OPL data and index writes and the EOI already take `rt_out8`'s asm paths | — | the meter's port share (E4: m5f 4.5%, m4 7.2%) is that loop on the host, where the hook declines |
| E5 | the INT 08h chain's restores of the interrupted DS (`annotations/ems-ds.csv` restore rows WC2.EXE+0FD87, STRAX.DRV+1468; `rt_ems_restore`: nothing copied inside the interrupt's hold with the interrupted DS): with listed code interrupted at DS in the frame, each interrupt copied 16 pages (both POPs exposing the 4 pages DS meets, the handler's maps and its return writing them back; MEASURED on the 68030 model: 688 copies in the fight window, all inside IRQ0's handler, 43 of 393 handler returns; counters in `ems.c` read by gdb, not committed) | fight, one profiled run an arm: `copy` 3.30% → below the listing (runtime and platform 36.70% → 33.53%); visits median 100, 100 ms, means 110.5 → 103.1 ms; drawn medians 220 → 200 ms; the window's fields 326 → 304 (one run: no claim) | m5f 389.49 M → 388.63 M (−0.22%), m4 369.40 M → 366.82 M (−0.70%); runtime only; the lockstep runs' EMS copies m5f 11.99 → 0.52 MB, m4 8.65 → 0.52 MB; lockstep m4 and m5 0 problems |
| E6 | `ems.c refresh` without its alias loop while no frame page is live (the usual case after E1, E5), and not at an interrupt's return that leaves the live pages as at entry (`rt_ems_fast` follows the mapping and the live pages alone; the guard caches are put back); controls `ems_guard_problems`' live alias (plant `ems-alias`) and `ems_irq_problems`' table after a hiding return (plant `ems-leave-refresh`) | fight, one profiled run: `refresh` 1.06% → 0.54% of the profile (runtime and platform 33.53% → 31.57%); visits median 100 ms, mean 103.1 → 103.4 ms; the window's fields 304 → 305 (no claim) | against E5: m5f 388.63 M → 387.58 M (−0.27%), m4 366.82 M → 365.85 M (−0.26%); runtime only; lockstep m4 and m5 0 problems |

P7.5 steps (done 2026-11-28: Amiga replay m4 on the W3 tree matched DOSBox-X; MEASURED, the image of each commit):

| Step | Change | Fight fixture (visit, drawn medians) | Meter |
|---|---|---|---|
| W1 | the frame cap waits only at a poll that ends a drawn frame (`video.c` `rt_video_frame`, user 2026-11-27): every flight visit polls twice (INT 33h AX=3), the pointer hook `WC2.EXE+10851` ending the drawn frame and, in the same field with nothing drawn, the empty event queue's position read `+108B8`, which the cap held to the next field (gdb trace on the 68030 model, 18 of 18 visits); `tests/test_display_queue.py` checks undrawn polls return at once (3 new plants) | A/B, 3 interleaved runs an arm against E6 (`tools/ab_runs.py`): drawn medians 200, 200, 200 → 140, 140, 180 ms (not overlapping); visit medians 100, 100, 100 → 140, 140, 100 ms: in two W1 runs every visit drew objects (58 of 59 intervals, 9–13 objects), where E6 drew on every other visit; window fields 305, 310, 305 → 439, 440, 275 | not run: the host leaves the cap off |
| W2 | a DAC port write marks the palette changed only when it changes an entry (`video.c` `rt_dac_out`): in flight TM.DRV+2DCF sets entries 249–254 every frame to the values they hold (gdb on the 68030 model: 0 of 540 component writes in 30 visits changed one), and each such frame rebuilt both copper palettes and queued a palette-only handoff (`plat_palette`); `tests/test_display_queue.py` checks a change reaches `plat_palette` once and a rewrite never (2 plants) | A/B, 3 interleaved runs an arm against W1: drawn medians 180, 180, 180 → 160, 160, 120 ms (not overlapping); visit medians 100, 100, 100 → 100, 100, 120 ms; window fields 277, 276, 275 → 255, 257 in the same mode (every other visit drew), 370 in a run where every visit drew (as W1 in two runs of W1's own A/B: the mode varies from run to run) | not run: the host's `plat_palette` does nothing |
| W3 | the present compares instead of copying (`video.c` `present`, D19 with C1's histories replaced): each marked row's 32-pixel blocks are compared with `raw`, the frame's longs as guest memory held them (64,000 bytes), and only changed blocks are byte-swapped into the frame and passed on, as runs of blocks; `DisplayQueue` keeps a block mask per bitmap and row; a blank is taken only by a frame passed on (one taken by a present with nothing changed stopped every later present on the host: `tests/host_run.py` now fails a run that stores to the frame and presents nothing); host check: a store outside the rectangles leaves the pixel the presents showed; `tests/test_display_queue.py` 23 plants; display audit 40 of 40, plant `BLOCK_INHERIT` caught | A/B, 3 interleaved profiled runs an arm against C1: visit medians 80, 80, 100 → 60, 60, 60 ms (not overlapping); drawn medians 160, 140, 140 → 140, 140, 140 ms; window fields 229, 227, 231 → 214, 214, 213; `present` 3.1–3.4% → 4.5–4.7%, `finishDisplayUpdate` 4.7–5.0% → 0.4–0.5%, outside the first hunk (the c2p) 0.9% → 1.6–2.0% (a block changed and changed back converts again in each bitmap) | m4 +1.00% (365.87 M → 369.54 M), m5f +0.99% (387.64 M → 391.46 M): runtime only, the compare's second read per long; the saving is the platform's compare, outside the meter (D5); accepted by the owner 2026-11-27 |

P7.7 steps (open-work 34; MEASURED, the image of each commit):

| Step | Change | Fight fixture (visit, drawn medians) | Meter |
|---|---|---|---|
| C1 | changed-block conversion (D19, `Wc2.cpp` `finishDisplayUpdate`, the Wing Commander slave's `flight_render.s` method): inside the marked rows each 32-pixel block is compared with the bitmap's history (64,000 bytes of Fast RAM a bitmap) and only changed blocks convert, one Kalms call per run in a row or per wholly changed band; in the fight window 1,546 of 88,707 marked blocks changed (1.7%, counters `amiga_c2p_blocks`/`amiga_c2p_changed` over 60 visits, gdb); `amiga/display_audit.sh` 40 of 40 captures ok, plant `BLOCK_HISTORY` 40 of 40 caught | A/B, 3 interleaved profiled runs an arm against W2: visit medians 100, 120, 100 → 80, 80, 80 ms (not overlapping); drawn medians 160, 120, 160 → 150, 160, 160 ms (overlapping: W2's second run drew every visit); window fields 253, 253 → 231, 232, 234 where every other visit drew; outside the first hunk (the c2p) 17.60% → 0.83% of the profile, `finishDisplayUpdate` 0.36% → 4.64%, `present` 2.95% → 3.12% | not run: Amiga platform only (D5) |
| C2 | the c2p reads guest VGA memory (X-Wing `9d3b303`'s `c2p_vga_030.s`, Kalms' `c2p1x1_8_c5_030_2` reading the reversed window, unchanged, with its `tests/test_c2p_vga.py`: 195 rectangles, 6 plants): `video.c`'s `frame` (64,000 bytes) and its byte swap go, `raw` stays (D19); `plat_present` passes the window (pixel 0's host address), converted before it returns; the pointer, when the game has one, is masked into VGA memory for the conversions and put back (`rt_pointer_mask`, `rt_pointer_unmask`; dormant in WC2: `annotations/pointer.csv` has no rows); `tests/test_display_queue.py` 23 plants; display audit 40 of 40, plant `BLOCK_INHERIT` 40 of 40 caught (81–27,324 pixels) | A/B, 3 interleaved profiled runs an arm against R1: visit medians 60, 80, 60 → 80, 80, 60 ms (overlapping: no frame claim); drawn medians 140 ms in all six; window fields 205, 209, 205 → 204, 206, 203; the c2p 1.80–1.91% (outside the first hunk) → 0.91–0.99% (`c2p_vga_030`, now in the first hunk), outside the first hunk 0.66–2.08%; `present` 4.57–4.98% → 4.25–4.61% | m4 −0.18% (363.60 M → 362.94 M), m5f −0.17% (382.39 M → 381.75 M): runtime only, the byte swap |
| C3 | SUPERTM.DRV's span copy native (`annotations/hle.csv` `compose`, `SUPERTM.DRV+07460` to the POP BP at `+074CC`, the RETF `+074CD` generated; owner 2026-12-07, D28, open-work 48; `src/runtime/compute_compose.s`): the cockpit's image onto the frame, each span's bytes as longs to a long-aligned target, one `rt_vram_mark` a span; the stack words (the pushes and the loop's PUSH SI at SP-12) and CS:[7452h] as written; declines on TF, DF, a segment at D001h or above, SP outside 12..FFF6h, a descriptor, the list or a row word past 64 KiB, at FFFFh or in the stack words, SS's 64 KiB meeting SUPERTM.DRV, a span past SI's or DI's 64 KiB, the sources in the stack words or SUPERTM.DRV, the targets meeting the sources, SS or SUPERTM.DRV; the original under Unicorn x86 as the oracle (`tests/test_compose.py`, 104 runs from 3 entries recorded at m4 and synthetic span lists, 36 plants); references re-recorded (`polls=` `411187dce515fd8b` → `ab819bc6df577afa`); host lockstep m1b, m4, m5, m6, m5f | flight A/B, 3 interleaved runs an arm against C2's image, 6 ticks: the composition's share fight 4.9-5.7% → 1.9-2.2%, quiet 5.7% → 2.4% (not overlapping); visit intervals unchanged (7 and 3 fields; overlapping: no frame-time claim) | not run |
| C4, C5 | natives (D28; open-work 48): SUPERTM.DRV's static (`static`, `SUPERTM.DRV+074D2` to `+0756F`; per pixel BTST through ~SI, one mark a row), the maths module's divide (`divide`, `WC2.EXE+0E9B4` to `+0EA40`; DIVU.L 64/32), multiply (`multiply`, `+0EA42` to `+0EAAF`; MULU.L 64) and 64-bit root (`root`, `+0EBF8` to the LOOP `+0EC52`; long registers); the originals under Unicorn x86 as oracles (`tests/test_static.py` 96 runs from 2 entries at m5f, 44 plants; `tests/test_maths.py` 3,892 runs from 3 entries each at m4, 25 plants; `tests/test_root.py` 720 runs from 3 at m4, 17 plants); references re-recorded for the 7 changed poll points (m4, m5, m5f; m5's Nav 2 keys re-found by `tools/m5_route.py`); host lockstep m4, m5, m5f | flight A/B, 3 interleaved runs an arm against 49's image, 6 ticks: fight divide and multiply 8.6-8.8% → about 4.0% (the natives 1.2%, their shared subroutines `mx_entry`, `mx_sign`, `mx_args` 2.2%, the stubs 0.5%; first reported without the subroutines), static 3.3% → 0.3%, root 1.0% → below the list's cutoff; the limiter's wait 26.8-26.9% → 36.2-37.8% (quiet 37.4% → 43.0%); drawn frames every 200 ms in both arms (no frame-time claim) | not run |
| C5 (length) | native (D28; open-work 48): the maths module's vector length (`length`, `WC2.EXE+0EDBD` to `+0EE5A`) with the ratio lookup `+0ECEE` and the near multiply `+0ED8E` it calls twice each, in one native (`compute_length.s`: three absolute longs, two walks of the threshold tree in registers, two MULU.L 64; the stack below SP written last); the original under Unicorn x86 as oracle (`tests/test_length.py` 1,582 runs from 3 entries at m4, 38 plants); the ratio and the near multiply alone as natives measured slower (ab52) and dropped; poll points unchanged; host lockstep m4, m5, m5f | flight A/B, 3 interleaved runs an arm against C4/C5's image: fight length and helpers 3.75-3.84% → 2.25-2.35% (`rt_hle_length` 0.94-0.99%, its subroutine `ratio` 1.26-1.28%, the stub 0.09%), quiet 4.36% → 2.63-2.67%; the limiter's wait quiet 42.9-43.0% → 44.6-44.8%, the fight overlapping; drawn frames every 200 ms in both arms (no frame-time claim) | not run |
| C5 (maths entry) | the divide's and the multiply's shared entry (`compute_maths.s` `mx_entry`): the stack-over-code check a segment compare when the stack segment lies wholly past or below the code, else by SS:SP; the arguments read in place (`MX_ARGS`); the multiply without register saves; `tests/test_maths.py` 3,910 runs, 33 plants; host lockstep m4, m5, m5f | flight A/B, 3 interleaved runs an arm against the length's image, 6 ticks: every maths label 3.95-4.07% → 3.11-3.14% (fight), 4.24% → 3.24% (quiet); the multiply about 2.4% with its part of the shared subroutines against the generated 2.64-2.76% (DERIVED); drawn frames every 200 ms in both arms (no frame-time claim) | not run |
| D31 | the flight loop's draw divider pinned to 1 (`annotations/hle.csv` `frame_divider`, `rt_entry.s` `rt_hle_frame_divider` at the store `WC2.EXE+39AC4`; owner decision D31): the startup speed test (`+14930`) scored 1 on the 68030 model and chose 2, so the render step `+056C8` drew every second pass; its score feeds only that choice (DERIVED from the generated code to the store). Open-work 48's acceptance met | fight and quiet, 6 ticks, 3 interleaved runs an arm (`tmp` session ab59, against `d989ae6`'s image): drawn frames every 200 ms (28-29 a run) to every pass (58 a run), between drawn frames median 100 ms, mean 99.7-100.7 ms; visit medians 60-120 to 100 ms | — |

P7.8 steps (open-work 35; MEASURED, the image of each commit):

| Step | Change | Meter |
|---|---|---|
| G1 | BP regions (R6) chosen for WC2 (`annotations/bp-regions.csv`, `tools/bp_regions.py` over the m4 and m5f windows' label executions summed, W3's meter runs): 148 components, 171 BP writes, 14,729 instructions copied; static generated code +197,054 bytes; 156 SUPERTM.DRV branches sized `.l`; the production image assembles with the sync image's branch sizes (6497051) | m4 −0.65% (369.54 M → 367.13 M), m5f −0.73% (391.46 M → 388.62 M): generated only, executed bytes −6.05 M / −7.47 M, loop bytes +5.63 M / +7.10 M, taken +7.4 K / +7.5 K; lockstep 0 problems. The meter's guest-instruction warning (m4 −28,335, m5f −27,185) is its alias blind spot: every lost execution is a copy label sharing its address with the next (a `jmp` to the next instruction emitted as no code), checked label by label |
| O1 | Outlined cold ranges (R27) chosen for WC2 (`annotations/outline.csv`, `tools/outline_sites.py` over G1's m4 and m5f runs summed with `cost_meter.py --sum`, on an image built with no outline rows): 72 of 6,580 eligible sites, 328,197 model cycles estimated; not chosen 29 in a cached loop, 14 that move a back edge out of reach; conditionals R32 fused are not sites; static generated code +244 bytes | m4 −0.057% (367.13 M → 366.92 M), m5f −0.119% (388.62 M → 388.16 M): generated only, taken −32.0 K / −58.3 K, executed bytes −0.19 M / −0.66 M; lockstep 0 problems. The guest-instruction warning (m4 +3,121, m5f +2,967) is four `jmp` labels R32 fused in G1 (zero-code aliases) and no longer fused because an outlined range now sits between the `jmp` and its skip label: same guest work, the extra branches inside the meter's cycles, checked label by label |
| S1 | Segment loads that compare first (R30) chosen for WC2 (`annotations/seg-repeat.csv`, `tools/seg_repeat.py`, now on the meter's lockstep windows of m4 and m5f summed, one process each; it had run its own host run from the first snapshot): 61 of 269 executed sites (1,916 in the code), 268,407 executions, 73,114 repeats, 471,878 model cycles estimated; static generated code +1,372 bytes | m4 −0.073% (366.92 M → 366.65 M), m5f −0.098% (388.16 M → 387.78 M): generated only, `mov sreg, r16` −153.9 K / −133.7 K, `pop sreg` −109.5 K / −136.6 K; reads +26 K / +35 K, writes −24 K / −33 K; lockstep 0 problems; the same guest instructions. The production image stopped in the Amiga fight fixture (8 of the sites skipped the EMS check on a repeat): fixed in S2 |
| S2 | R30 keeps a segment load whole where it has the EMS check (`lower.ems_checked`, `putseg_repeat`): DS back from listed code (`ems-ds.csv`, whose guarded accesses leave pages in the store) with the value it held skipped `rt_ems_seg`, and the unguarded accesses read stale frame bytes (the fight fixture: a far return to 2F00:4879, 68020 code read as CS:IP; G1 and O1 builds ran it, S1's stopped); `seg_repeat.py` chooses no such site, the 8 rows removed (53 left); `tests/test_seg_repeat_ems.py` with the old lowering planted. From S2 every step also runs the fight fixture on the production image (`tools/perf_flight.py`): the host lockstep and the meter run only the sync image's m4 and m5f windows | vs O1: m4 −0.060% (366.92 M → 366.70 M), m5f −0.087% (388.16 M → 387.82 M); static generated +1,256 bytes; lockstep 0 problems; the fight fixture runs its window (514 presents) |
| A1 | not taken: branch-target alignment (R8) chosen for WC2 (`tools/align_targets.py` over S2's m4 and m5f runs summed: 896 labels, 845 pads placed, 390 of 2 bytes and 1 of 4; 870 of 896 at their residue in the production ELF, `--check`). `gen.pad` now widens a sized branch its pads push out of range and assembles again (two did; vasm had failed the build) | meter +0.000% / +0.001% (it does not price residues); fight fixture A/B, 3 interleaved profiled runs an arm against S2: visit medians 60, 60, 80 → 80, 80, 80 ms (overlapping: no claim), means 72.2, 71.9, 73.9 → 73.6, 73.9, 73.6 ms, fields 213, 212, 218 → 217, 218, 217. A measured dead end on the 68030 model; the 68040 and 68060 (open-work 38) may differ |
| H1 | The EMS guard's one-entry cache checked inline (X-Wing `b5dda4c`, `b44568b`'s single elements): an operand's access, xlat, and one string element through one operand (LODS, STOS, SCAS, a MOVS or CMPS operand alone in its segment, no REP; its own bytes whatever DF is) compare segment, first offset and end with `rt_ems_cache_es/ds` and take the cached base; a miss calls `rt_ems_es_miss` / `rt_ems_ds_miss` (`EMS_GUARD`'s miss entry); other strings call the runtime as before. `m68k_diff` plants the caches (empty, hit with a shadowed base, missing by end, first offset or segment with another base; DS only in listed code) and three sabotage plants drop each compare | vs S2: m4 −0.426% (366.70 M → 365.13 M), m5f −0.812% (387.82 M → 384.67 M): runtime −4.49 M at m5f, generated +1.34 M (the hit inline); static generated +118,592 bytes; the fight fixture runs its window (517 presents) |
| R1 | REP MOVS and REP STOS with CX at most `REP_SHORT` (3) run the element body (`lower.string_fast`, X-Wing `b44568b`'s other half): below the fast path's fixed cost (REP MOVSW about 34 instructions and 2 per element against the body's 11: break-even 3.6 elements, DERIVED from the emitted code); the census (`host_census.py m5f --strops`): the odd-element tails after word copies run 0 or 1 (SUPERTM.DRV+074C2, +015E0, TM.DRV+01988); the boundary corpus gains REP MOVSB and REP STOSB at counts 1-6 | vs H1: m4 −0.419% (365.13 M → 363.60 M), m5f −0.592% (384.67 M → 382.39 M): REP MOVSB −1.49 M, REP STOSW −0.63 M at m5f; static generated +2,170 bytes; the fight fixture runs its window (516 presents) |

Open-work 40 steps (the intro's pace, closed by D26; MEASURED, the image of each commit):

| Step | Change | Intro A/B (`ab_runs.py`, 3 interleaved runs an arm) | Checks |
|---|---|---|---|
| I1 | The EMS frame's slide in the music tick without page copies (`ems.c` `rt_ems_owed`): WC2's INT 08h callback maps the frame's four pages one logical page down and restores them (the resolver `WC2.EXE+15831`); with every page live at the tick (the intro), each map wrote a live page back and the return copied the four in again, 8 copies of 16 KB a tick (`copy` 24.6% of the starfield). A live page mapped away now keeps its bytes in the frame page, its write-back owed until its frame page is copied into or its slot's store is read (a guard takes the C path to an owed slot, `settle`), and mapped back there it is live without a copy; an interrupt's return settles a mapped slot's (`settle_mapped`). Host probe on m2's lockstep (`copy` calls by caller): 13,088 copies inside the tick's handler → 0 over 4,519 ticks. Also INT 67h's short path (`rt_entry.s` `rt_int`, `machine.c` `rt_int67_c`: while vector 67h is the reference's, no owner lookup, DS's and SS's pages only when one may meet the frame, AX-BX reloaded; `rt_int_c`'s own frame push one span) and DOS reads into guest memory by byte-swapped longs (`dos.c` `reversed`) | ORIGIN PRESENTS group 100,520, 101,000, 101,420 → 69,260, 69,300, 69,460 ms (−31.4% at the medians, not overlapping); starfield frame medians 180, 180, 200 → 120, 120, 120 ms (not overlapping); station 140, 140, 140 → 140, 140, 140 ms (no change) | `test_ems` (DOSBox-X); `host_run` self-checks with the slide and the owed write-back (plants `ems-owed`, `ems-leave-settle`; `int67-short` caught at m1b's service #104); host lockstep m1b, m2, m3, m4, m5f, m6, mx1, mx2; smoke |
| V1 | The present's compare in 68k (`src/runtime/video_blocks.s` `rt_changed_blocks`, called by `video.c` `changed_blocks`): a marked row's 32-pixel blocks against the history by CMPM.L, unrolled 8 a block, a differing block's rest copied; the history `raw` kept in guest memory's order (pixel o at byte 63999 - o) so both cursors run upward; gcc's loop took 9 instructions a long (about 4.5% of the starfield's frame) | ORIGIN PRESENTS group 46,640, 46,680, 46,320 → 45,840, 45,360, 45,300 ms (−2.7% at the medians, not overlapping), against N5's image; starfield frame means 75.4, 71.0, 72.9 → 69.9, 71.5, 71.1 ms (overlapping: no claim) | `tests/test_video_blocks.py` (389 rows against the model, 5 plants); `test_display_queue` (its harness takes the model in C; the old loop's plants replaced by three on the call site, 22 caught); host lockstep m1b, m2, m3 |

P7.11 steps (open-work 37; MEASURED, the image of each commit):

| Step | Change | Menu and fight fixtures | Meter |
|---|---|---|---|
| N1 | TM.DRV's run-length image drawer native (`annotations/hle.csv` `image_draw`, `TM.DRV+00EB8`-`00FD8`, owner 2026-12-02; `src/runtime/compute_image.s`): declines before any write where it would not be exact; its frame stores one `rt_vram_mark` a record; the original bytes under Unicorn x86 as its oracle (`tests/test_image_draw.py`, 80 runs from 6 recorded entries in both EMS modes, 15 plants); host lockstep m1b-m6, mx1, mx2 with the end check's display rule (`tests/host_run.py`, owner 2026-12-02) | A/B, 3 interleaved runs an arm against the image without the row: menu (`perf_menu.py`, 1,000 fields from BUTTONS.V00) interval medians 140, 140, 140 → 80, 80, 80 ms (not overlapping), frames 138, 138, 137 → 197, 207, 212; fight, profiled: visit medians 60, 80, 80 → 60, 80, 60 ms (overlapping: no frame claim), drawn medians 140 ms in all six, window fields 203, 205, 201 → 199, 198, 197; TM.DRV 13.2-13.4% → 2.6-6.2% of the profile, the native 0.47-0.51% | against C2 (no other metered input changed since): m4 −2.23% (362.94 M → 354.84 M), m5f −4.74% (381.75 M → 363.65 M), the native's own cost in the runtime class; lockstep 0 problems; no control meter without the row, as the references now carry the row's poll points |
| N2 | The C library's `strchr`, `strcpy` and `strlen` native (`annotations/hle.csv`, `WC2.EXE+56EF0`, `+56F60`, `+56F90`, owner 2026-12-02; `src/runtime/compute_string.s`): strchr and strcpy end at their POPF with a continuation endpoint; the hook in overlay code loads CS from the stub's slot; declines on TF, a segment at D001h or above, and for strcpy a copy that leaves its segment or meets its source or the stack words; the original bytes under Unicorn x86 as the oracle (`tests/test_string.py`, 102 runs from entries recorded at m1b and m2 and synthetic strings in both EMS modes, 13 plants); audit AF/PF/full-flag counts +3/+4/+3 (a hook's entry takes its resumes' liveness). The references re-recorded without the string loops' poll points take another route at m5 and m6 (icount −2.3%, −4.0%), where the monitor found the original's own races: an `irq-sync.csv` row for the heap check flag's clear (`WC2.EXE+3A9A2`) and 19 writers in `annotations/irq-buffers.csv` (owner 2026-12-03); host lockstep m1b-m6, mx1, mx2 | A/B, 3 interleaved runs an arm against the image without the rows: ORIGIN PRESENTS group (`perf_menu.py --scene titles`) 107,760, 108,020, 107,180 → 99,800, 101,540, 100,840 ms (−6.4% at the medians, not overlapping); station frame medians 180, 160, 160 → 150, 160, 140 ms (overlapping: no claim) | no claim: the fight windows m4 and m5f run other guest work on the new references (36,839,713 → 36,880,055 and 37,314,531 → 37,320,773 guest instructions); the natives' own cost at m5f 51,000 model cycles of 367 M; lockstep 0 problems |
| N3 | SUPERTM.DRV's run-length drawer and the block allocator's walk native (`annotations/hle.csv` `stm_image_draw`, `SUPERTM.DRV+071D0`-`072D8`, and `alloc_scan`, `WC2.EXE+162F4` to the RETF `+165AC`, owner 2026-12-02): the drawer is TM.DRV's body (`src/runtime/image_draw.i`) with SUPERTM.DRV's CS variables, no resolver and SP BP - 6 (`compute_stm_image.s`); the allocator (`compute_alloc.s`) walks the descriptors, splits, grows the table and rounds as the original, the overlay helper `+56E50` computed in place while its stub's entry is the far jump to the overlay; the original bytes under Unicorn x86 as the oracles (`tests/test_image_draw.py` both drivers, 80 + 74 runs, 36 plants; `tests/test_alloc.py`, 74 runs from 4 entries recorded at m2 and synthetic heaps in both EMS modes, 18 plants); audit PF store +1 (3037); references re-recorded without the rows' loop heads (`polls=` `17c25ed56013bc30` → `14a89e9aace7f0b9`); host lockstep m1b, m2, m3, m4, m5, m5f, m6, mx1, mx2; smoke | intro A/B, 3 interleaved runs an arm against I1's image: ORIGIN PRESENTS group 69,060, 69,400, 69,640 → 51,600, 51,500, 51,440 ms (−25.8% at the medians, not overlapping); starfield frame medians 120, 120, 120 → 80, 80, 80 ms; station 160, 140, 140 → 100, 100, 100 ms (both not overlapping) | not run (the intro's scenes) |
| N5 | TM.DRV's row blit native (`annotations/hle.csv` `row_blit`, `TM.DRV+019AF` (after the pushes and the busy test) to the POP BP before its RETF `+01A43`, owner 2026-12-06, D24; `src/runtime/compute_row_blit.s`): the band's rows as longs to a long-aligned destination, one `rt_vram_mark` per run of abutting destination rows; declines before any write on TF, a segment at D001h or above, a wrapping descriptor, row table or row, the CS variables meeting SS or the source's descriptor, or the destination meeting the source, SS or TM.DRV's code; the original bytes under Unicorn x86 as the oracle (`tests/test_row_blit.py`, 106 runs from 3 entries recorded at m2 and synthetic blits in both EMS modes, 31 plants); references re-recorded without the loop head `TM_01A15` (`polls=` `14a89e9aace7f0b9` → `dcca01413f6f720e`); host lockstep m1b, m2, m3, m4, m5, m5f, m6, mx1, mx2 | intro A/B, 3 interleaved runs an arm against the drawer's record loops (`edff41d`): ORIGIN PRESENTS group 48,880, 49,320, 49,060 → 46,120, 46,400, 46,660 ms (−5.4% at the medians, not overlapping); starfield frames in 250 fields 63, 61, 63 → 67, 69, 68, frame means 78.7, 81.3, 79.7 → 74.5, 72.4, 72.8 ms (not overlapping; medians 80 ms in both, quantized to 20 ms fields) | not run (the intro's scenes) |
| N6 | The key reader's scan native (`annotations/hle.csv` `key_scan`, `WC2.EXE+10213` to `+10356`, owner 2026-12-04 and 2026-12-06, D25; `src/runtime/compute_keys.s`): every scan code in one entry, strchr (`+56EF0`, `computes`) as a 256-bit set of the skip string's codes built once an entry, each other code's keyboard state `DS:[SI+D184h]` read in the row (`syncs` `+10230`, the admitted sync access); a code whose state is not 0 continues in generated code at `+10240` and comes back at `+1034F`; declines on TF, a segment at D001h or above, SP outside 10h..FFF0h, BP − SP ≠ 0Ah, a re-entry SI at 100h or above, a string with no 0 before DS:FFFF, or the frame, the call's words, the gate or the stub meeting the key table; the original under Unicorn x86 as the oracle (`tests/test_keys.py`, 118 runs from 4 entries recorded at m2 and synthetic cases, 32 plants); the IRQ monitor passes the native's reads of the admitted range (`irq-admit` plant); references re-recorded (`polls=` `dcca01413f6f720e` → `38937a3912240ac0`); host lockstep m1b, m2, m3, m4, m5, m5f, m6, mx1, mx2 | intro A/B, 3 interleaved runs an arm against V1's image (`45811b5`): ORIGIN PRESENTS group 45,640, 45,460, 45,840 → 38,360, 38,500, 38,560 ms (−15.9% at the medians, not overlapping); starfield frames in 250 fields 73, 71, 70 → 92, 92, 90, frame means 69.2, 70.6, 71.9 → 54.7, 54.3, 55.5 ms (not overlapping; medians 80 → 60 ms) | not run (the intro's scenes) |
| C2 | TM.DRV's glyph draw native (`annotations/hle.csv` `glyph`, `TM.DRV+02C07` to the DEC of CS:[0] at `+02D1B`, the RETF `+02D20` generated; owner 2026-12-07, D28, open-work 48; `src/runtime/compute_glyph.s`): each row remapped through the table at CS:2AEFh in a register loop (FFh not stored) or copied when both colours are the font's, the table's two entries written and restored where they are, one `rt_vram_mark` a row; declines on TF, DF, the busy flag, CX 0, a segment at D001h or above, SP below 4, a structure, the row words, the glyph or a row past 64 KiB, a read in TM.DRV's CS:0000 to the RETF or in the stack words written, the target meeting a read, the stack words or TM.DRV; the original under Unicorn x86 as the oracle (`tests/test_glyph.py`, 148 runs from 3 entries recorded at m3 and synthetic cases, 36 plants); references re-recorded (`polls=` `38937a3912240ac0` → `411187dce515fd8b`); host lockstep m1b, m2, m3, m4, m5, m5f, m6, mx1, mx2 | flight A/B, 3 interleaved runs an arm against C1's image (`e1a06c2`), 6 ticks: the glyphs' share of the profile quiet 2.0-2.1% → 0.85-0.91%, fight 3.7-6.2% → 1.1-2.1% (not overlapping), about 7,700 → 3,200 units a call; visit intervals: quiet run medians 120, 60, 120 → 140, 100, 140 ms, one of C2's runs drawing every visit at 100 ms (overlapping: no frame-time claim) | not run |

## 2. Hard rules

Breaking any of these voids the step, whatever it measures.

1. **No guest code by hand.** No guest routine in C or asm, no edit of
   `build/gen/`, no runtime or platform code that tests a guest address,
   label, segment value or module offset (`if (ip == 0x3C0F)`, helpers named
   after `VGA_03C2D`, tables of guest addresses in `src/`). Guest code
   changes only through `translator/` lowerings or `annotations/`, then
   `make gen`.
2. **Where a change may live:** translator lowerings, the runtime surface
   (`src/runtime/`, named by surface: interrupts, display, ports) and the
   platform layer (`src/platform/amiga/`). **No native replacement of any
   guest routine** (HLE, G3 entries, hand-written 68k or C doing a guest
   routine's work, pattern-matched intrinsics), however small, until the
   user authorizes that routine in the conversation. Nothing in this file,
   open-work, a profile or "the translator work is done" is an
   authorization.
3. **Semantics are not traded for speed.** Every fast path is guarded by
   the exact condition that makes it exact (DF, CX, no 16-bit offset wrap,
   no overlap) and falls back to an exact body otherwise. Flags live after
   the instruction keep their exact x86 values. No dropped return check,
   sync point (except as [irq-plan](irq-plan.md) allows; native-plan U5 retired at its I9), fail-loud stop or wrap
   handling; no "usually true" or "never seen" assumption; no annotation
   asserting what the translator must prove.
4. **D16:** every cell is matched against the writer forms from the guest RAM
   bytes when a walk first reaches it and after every change its cache sees
   (R20, D3); a dropped cache walks exactly.
5. **Relevant gates stay green and unchanged** at every commit. Select checks
   by the change's dependencies and affected contracts under AGENTS.md's
   validation-scope rules; state the selection before running. Isolated audio
   synthesis does not require translator, DOS/input, whole-game host or replay
   suites. `make gates` remains the full-suite option for cross-cutting changes
   or explicit user requests, not a per-step requirement. Never skip a relevant
   failing check, mask, loosen or re-record a test, reference or tolerance to
   make a step pass. R1's representation change (D1) may change how the harness
   maps memory and registers, never what is compared. A plant is retired only
   with its template, after an equivalent plant on the new template is caught.
6. **New lowerings get differential coverage first.** Add the new form to
   the x86 corpora (`make test-m68k`, Unicorn x86-16 vs Unicorn 68020)
   with its guard edges (CX 0, 1, 0xFFFF; SI/DI near 0xFFFF; DF 1;
   mismatch at the first, a middle and the last element), see the test
   fail against a deliberately broken fast path, and add a sabotage plant
   so `make test-sabotage` fails if the guard is removed.
7. **Never compare the port with itself as correctness evidence.** Oracles:
   Unicorn x86, the host run against DOSBox references, the reference
   framebuffer. The display checks (host run: guest stores to A0000h vs the
   present's rectangles; `amiga/display_audit.gdb`: shown bitplanes vs guest
   A0000h) check the presentation, not the game; run the audit after any
   display change.
8. **No unmeasured claims.** Numbers in commits and docs come from runs in
   the same session, measured as §4 says.
9. **Out of bounds** (ask the user first): changing the frame fixture (CPU
   model, Fast RAM, FS-UAE options, fixture, game data and settings, warp
   and speed); presenting a frame before the game publishes it (D9: the
   outermost graphics driver call returns), reading the frame to find
   changes, or skipping published frames other than those between two
   mouse polls (D9 frame boundary, user 2026-10-28); changing the PIT or timer rate
   or the order of interrupt delivery; removing or thinning sync points or
   return checks (exceptions: [irq-plan](irq-plan.md)'s sync points, loop heads in
   native rows and asynchronous IRQ0, user 2026-10-24, RC2/RC3/RC5; native-plan U5
   retired at its I9); shortening the guest's own delay loops
   (SPAZ OPL waits are guest semantics; exception, user 2026-10-24: F9's
   delay loops in O(1) with an exact final state once irq-plan I9 has landed);
   a double buffer or copper display;
   Chip-only memory (19). Exception: the deterministic frame bench (§4,
   user 2026-10-08) posts PIT ticks on a fixed schedule in its own runtime
   mode, as an instrument only.
10. **One step, one commit**, before/after numbers in the message; §1, the §7
    row and `docs/open-work.md` 14b updated in the same commit. Do not start the
    next step on an unproven one.

## 3. Acceptance (D0, user 2026-10-08: any speed or size improvement is welcome)

- Gates green (§2.5).
- **Meter (§4) on the m4 window:** model cycles lower; or equal
  (|Δ| < 0.001%) with a smaller code payload. Report Δ model cycles,
  Δ executed code bytes, Δ data reads/writes, Δ code payload. No minimum gain.
- **Layout and Amiga platform work outside the host meter (D5):** accept
  lower fixed-work 68020 bench cycles, with identical final guest RAM, all relevant
  fidelity gates green and no slowdown. Report the unchanged meter and
  actual code payload; do not infer a frames-fixture gain from the bench.
- **Bench noise (D8):** a bench median at most +0.25% above the base
  (layout-scale; F4's code move gave +0.20%) is noise, not a slowdown,
  when the step is generally faster (meter lower, or the flyby lowers the
  changed work per call) and final guest RAM is identical. Report it; ask
  only above +0.25% or when nothing general improves.
- **Code growth** only with lower model cycles (D2), or lower bench cycles
  for work covered by D5. Stop and ask before
  the payload exceeds 1,325,164 bytes by more than 25% (slave ExpMem margin, [whdload.md](whdload.md) Memory).
- **FS-UAE check** after every third kept step and after any memory-model,
  cell-walk or layout step: a bench run (§4) per arm with a capture; the meter's Δ must have the
  sign of `ab_labels.py`'s mix-adjusted Δ over the changed labels. D5 exempts
  effects the host meter does not represent, not contradictory measurements
  of represented work. If they
  disagree, stop: fix the meter, never tune lowerings to FS-UAE noise.
  Report the bench's frames 4–11 cycles (they include layout effects).
- **Frame-rate claims:** the bench (§4) for build-to-build progress; the
  target itself is the frames fixture (§4, with the interval lists),
  measured at each re-profile. Neither is a per-step gate.

**Stop and ask the user** when: a gate fails for a reason that is not a
plain bug; a step needs any of §2 beyond what was approved; references
need re-recording or an interrupt delivery moves (beyond a U5 row's approved
re-recording); two consecutive steps
are rejected by the meter; meter and FS-UAE disagree on represented work; a step is ambiguous.

**Per step:** price from meter counts (D5: fresh target capture and census);
write the price in a §7 step section before coding (at the commit its
details move to the commit message; the §7 row stays);
coverage first (§2.6; cases appended at the end of corpora, `m68k_blocks`
cases for multi-block changes); implement in `translator/` or
`src/runtime/` or `src/platform/amiga/`; `make gen` if translation inputs changed;
selected gates; meter (D5: bench); keep or revert (revert keeps the
passing new tests; one line in §10); one commit (§2.10); report in a few
lines.

## 4. Measurement

- **Emulator.** `$FSUAE` (`amiga/env.sh`: the shared arm64 `$FSUAE_ARM`
  since 2026-10-24; x86_64 before). Compare FS-UAE numbers from one binary
  only; `ab_runs.py` fingerprints it. Its captures hold absolute PCs
  (`profile_report.hunk_relative`).
- **Frame period (P).** `amiga/perf_frames.gdb` under `amiga/debug.sh`
  (68020, 8 MB Fast): field at each of the first 12 drawn frames of the
  attract demo flight (one gdb stop per frame at the frame loop `R_044E2`).
  P = median of the frame-4…11 intervals × 20 ms. Emulated fields, never
  wall time; the 68020 model (`AMIGA_CPU` unset), never the 68030 for a
  claim; no warp, no `cpu_speed=max`; control = the parent commit, built
  and run in the same session with the same fixture; three runs per arm;
  quote ms per drawn frame. The start field varies run to run (4299, 4334,
  5274 seen: the hard-drive folder completes I/O on host time). Claim a
  frame-rate gain only when the arms' ranges do not overlap; frame times
  fall into trajectory modes (§5.1).
- **Shares.** The same fixture then captures 100 fields
  (`monitor profile` stops at 100) into `tmp/prof/frames.bin`;
  `tools/profile_report.py tmp/prof/frames.bin amiga/out/Swotl.elf
  --objdump m68k-amiga-elf-objdump --count rt_irq --count deliver --count
  plat_present`; per x86 form `tools/lowering_cost.py`. A capture is
  1.1 GB: delete it after the report. Use `lowering_cost.py` semantic guest
  counts for ratios: it excludes helpers
  and recovers zero-code entries using incoming guest control flow. Supply the
  exact generated assembly/IR with `--gen`. Unknown or ambiguous edges fail
  loudly. Older ratios include helper hits and omit zero-code entries;
  `profile_report.py` still reports label-derived counts.
- **Counts.** `tools/host_census.py MILESTONE --strops --vram --labels …`
  (host run, exact, free; never timing) before pricing a loop. Per drawn
  frame (m4): `repe cmpsw` `VGA_03BE9` 19,290 words (the whole view vs the
  previous frame), `rep stosw` `R_0C1CA` 16,075 words, `rep movsw`
  `VGA_03C2D` 151 words to A0000h (median 6 rows).
- **Reference cadence** (DOSBox-X `cycles=fixed 12000`, m4): a drawn frame
  every 9 PIT ticks ≈ 36 ms, ≈ 408K x86 instructions per frame.
- **Meter** (`tools/cost_meter.py`, deterministic): `--out tmp/meter/ARM.json`
  per arm, `--compare A B` for the §3 deltas; also poll tests per class (irq-plan I1); the JSON's `runtime` holds model cycles per runtime symbol (natives against the generated cycles they replace). Weights `tools/cost_model.json`,
  fit at A4 on the `e891ace` bench capture: per code byte 1.038 (0.912 inside
  a loop of ≤ 256 bytes whose back branch was taken in the workload), read
  1.795, write 3.219, taken transfer 5.113 outside such a loop and 1.712 inside,
  word/general mul/div 23.317. Unsigned register long arithmetic uses a separately
  probed total of 4.125025 cycles (no additional fetch/muldiv charge;
  `m68k-optimisation.md`, B3 calibration). R² 0.9224, model −2.25% of measured. U1 selects executed
  back edges; this remains a workload-level cache approximation. The doubling
  plant is caught (419,726 extra instructions, 839,452 extra bytes). The
  per-instruction weight still fits to 0. Recalibrate (`--calibrate CAPTURE
  ELF --write`, then `--plant-check`) at the next re-profile or when the FS-UAE
  check disagrees. `tools/ab_labels.py` serves the FS-UAE check.
- **Bench** (`SWOTL_ARGS=BENCH ./debug.sh "" bench_frames.gdb`, same model, on the
  sync image `make amiga-sync` since irq-plan I8: production has no poll checks and
  refuses `BENCH`; `ab_runs.py` freezes and runs it; runtime.h `rt_bench`): no CIA timer; 9 PIT ticks per 4 runtime services
  (the flight makes 4 per frame, m4 draws a frame every 9 ticks), plus one
  per 8,956 consecutive visits to a poll point in a spin (SPAZ's rate
  calibration gets the reference count 8,956; the demo waits for a tick
  after loading its replay). Every build does the same guest work: demo
  after 1,628 services (reference 261,320), the guest's elapsed ticks 9 per
  frame, frames 0–56 the static opening view (rendered, compared, not
  blitted; the reference's 27 frames at 18 ticks), about 830K guest
  instructions each. Output: field and beam line at frames 0–12, the guest
  RAM at frame 12 (`shasum tmp/bench/ram.bin`; equal to the host run's at
  that frame), a 100-field capture. Two runs: equal RAM hash, frames 4–11
  sums within 2 lines (single frames within 16), window guest
  instructions within 0.02% (measured at its introduction). Not comparable to P
  (different frames and tick rate); compare arms by the frames 4–11 sum.
  Its window (the static opening view) runs no cell walk: the FS-UAE check
  of a walk change uses a frames-fixture capture per arm (cycles per mov
  cell, `move.b d0` executions in the walk).
- **Flyby** (F0, user 2026-10-23): `amiga/perf_flyby.gdb`, five consecutive
  100-field captures from drawn frame 12 of the attract demo (fighters to close
  B-17s); `tools/profile_tree.py` over all five. Supplements the frames fixture
  and bench; runs: `tools/ab_runs.py flyby`.
- **Palette bench (D6).** `SWOTL_ARGS=BENCH ./debug.sh ""
  bench_palette.gdb`, same model and runtime schedule. Measure intervals
  60–67, dump guest RAM at frame 68, then capture 100 fields. Require equal
  final RAM between arms and display publications in the profile. This
  supplements the opening bench and normal frames fixture; neither changes.
- **Stops are free (S0).** Fields from `rt_run_guest` to m1b-logo
  (`VGA_039AD`), 68020: 99–100 with no stop between (3 runs), 99–100 with
  110, 364 and 731 stops (5 runs). `amiga_io_frames` counts the fields
  inside I/O windows (host-timed disk I/O, 7–17 here); the total does not
  move because the guest waits on the PIT.

## 5. Why round 1 stalled (do not repeat)

1. **The per-step measurement could not resolve the steps.** Frame
   intervals fall into trajectory modes (23, 29, 23, 30, … / 28, 24, 34,
   25, … / 30, 26, 36, 27, …); one executable gave run medians 24.5 and
   28.5. Cycles/guest follows the window's instruction mix (14.64–15.45 on
   unchanged or near-unchanged code). T7 and T10–T15 were priced at
   0.0007–0.07% of P, T8 at 0.28%: 10–10,000× below that noise. S5 (cell
   walk 14.1% → 12.0% of CPU) was rejected on the same unresolvable frame time.
2. **Layout noise of the same size.** Moving code changes the cost of
   untouched forms (T8: `jne near` 6.07 → 6.87 cycles; T12: `loop`,
   `shl`). Mix-adjusted per-form A/B from the saved reports (same weights
   for both arms): T3 −0.94%, T4-local −6.24%, T6 −2.19% are real; T7
   +0.26%, T8 +0.51%, T10 +0.23%, T11 −0.14%, T12 +0.72%, T13 +0.50%,
   T4 cross-block −0.63% lie inside ±0.7% layout noise. Their keep/revert
   verdicts were noise, and keeping lucky layouts biased later parents.
3. **Prizes shrank by narrowing.** Each step was confined to block-local
   sites under the unchanged register contract (little-endian memory,
   zero-extended registers, SI/DI in address registers, flags in a memory
   image). That contract is where the cost is (§6): a 19.9% group yielded a
   1.19% candidate, and T10–T15 0.0007–0.07% each.
4. **The 1% threshold** deferred T3/T5 and drove the narrowing. Removed by
   the user (2026-10-08): every speed or size improvement is welcome.
5. **Wrong cost unit.** Steps were priced in 68k instructions; on this
   model the cost is code bytes and data accesses (§6).

## 6. Cost model

Per-PC fit on the replan capture (13,608 non-branch PCs, 5.5M executions):
**cycles ≈ 1.09 × code bytes + 2.27 × data reads + 3.07 × data writes**
(R² 0.83). Outside the 256-byte i-cache a 2-byte register op costs ≈ 2
cycles, 4 bytes ≈ 4, `and.l #$ffff` (6 bytes) ≈ 6. Inside cached loops
bytes are nearly free. Price and accept in executed bytes, data accesses
and taken branches, never in instruction counts. FS-UAE is the user's
instrument; a real 68020 may weigh these differently. The meter's current
weights: §4.

The meter's runtime is the host run's (the reference's interrupts
replayed); the frames capture adds the CIA timer at its own rate.

## 7. Step index

Kept steps, one row each (names cited in code comments; M1 is the meter and label A/B,
M2 the frame bench, §4). The generated-code
contract they produce is in [translator-design.md](translator-design.md);
details in each commit. Δ is the meter's at the step (weights of its time).

| Step | Change | Where | Meter Δ |
|---|---|---|---:|
| T3, T4-local, T6, T10, T11 | round 1: block-local byte order, carry in X, masks, byte copies | `lower.py`, `flags.py` | (frames) |
| T8 | AH-class register writes as one `bfins` | `lower.py` | −0.242% |
| T7 | word MUL/DIV high results only where live | `lower.py` | −0.005% |
| R1a | runtime guest-memory accessors | `src/runtime/` | −0.0001% |
| R1b | reversed guest memory, biased segment bases, mirrored SP/BP (D1) | `lower.py`, runtime, harness | −1.916% |
| R1d | word memory operands folded into the 68k op | `lower.py` | −1.231% |
| R2 | poll point falls through; call in an out-of-line stub | `emit.py` | −1.029% |
| R3a | adc/sbb skip the Z preset where ZF is dead | `lower.py` | −0.991% |
| R3b | flags reach a reader across plain instructions | `flags.py` | −0.188% |
| R4 | guest registers' upper words undefined; zero-extend where consumed | `lower.py`, `compact.py` | −2.646% |
| R5 | return checks to local trampolines; ret pops keep upper words; `rt_lookup` cache per CS:IP | `emit.py`, `lower.py`, runtime | −2.036% |
| R6 | guarded copies address `[bp+d]` directly (D2) | `region.py`, `tools/bp_regions.py` | −1.213% |
| R7 | cell walk runs mov cells as a counted run (matching kept) | `smc.py` | −9.037% |
| R8 | hot branch targets aligned by pads that never run | `tools/align_targets.py`, `gen.pad` | 0 (bench −0.30%) |
| R9 | mul/div without DX masks; operands straight into `mulu` | `lower.py` | −1.615% |
| R10 | runtime: table flag helpers, one-move guest words, OPL/EOI in `rt_out8` | `support.py`, `src/runtime/` | −0.299% |
| R11 | re-profile, meter recalibrated | `tools/cost_model.json` | — |
| R12 | REPE CMPSW and REP STOSW two words per iteration | `lower.py` | −5.207% |
| R13 | repeated index formation or CS base in a run dropped | `reuse.py` | −0.354% |
| R14a–d, g, i | high-byte idioms, CCR through jump chains, memory compares without `lea`, SI/DI self-test, cold divide errors | `lower.py`, `flags.py`, `emit.py` | −2.600% |
| R14e | dispatch rows say near-only or far; returns per row kind | `emit.py`, runtime | −0.140% |
| R14f | displacements folded into d8 under no-wrap guards | `reuse.py` | −0.288% |
| R15 | interrupt delivery in one runtime round trip | `src/runtime/` | −0.092% |
| R16 | alignment convergence, fresh targets and profiler/meter repair | translator, tools | 0 (bench −1.18%, D5) |
| R17 | palette validity per physical back buffer | Amiga platform | outside meter (later bench −2.81–3.61%, D5/D6) |
| R18 | TF/IF/DF extraction with register bitfields; meter operand and A/B selection fixes | `support.py`, tools | −0.0126% |
| R20 | cell cache: cells matched once, runs of destinations stored by longs, exact invalidation (D3) | `smc.py`, `lower.py`, runtime | −15.3114% (bench +0.9424%, user-approved tradeoff) |
| R21 | backward string bodies outlined; forward path falls through | `lower.py` | −0.1080% |
| R22 | first matched walk call returns into its check; fallback outlined | `lower.py` | −0.0246% |
| R24 | REP STOSW: eight longs per pass, long-aligned stores, odd word last | `lower.py` | −1.1239% |
| R25 | native BP kept in a run, dead mirror stores dropped | `reuse.py` | −1.1354% |
| R26 | REPE CMPSW: eight long compares per pass, remainder pairs first | `lower.py` | −0.8031% |
| R27 | cold sides of hot forward jcc out of line, profile-chosen | `emit.py`, `tools/outline_sites.py` | −0.6278% (bench −0.481%) |
| R28 | carry in X kept across an adc/sbb operand setup in d6 | `lower.py` | −0.4796% |
| R29 | CALLF pushes CS:IP as one long; SP wrap out of line | `lower.py` | −0.4660% |
| R30 | segment loads that mostly repeat compare first; store, check and base out of line | `lower.py`, `tools/seg_repeat.py` | −0.5926% (bench −1.816%) |
| R31 | push (pop) runs step SP once; SP wrap out of line | `reuse.py` | −0.0821% |
| R32 | invert conditional over a lone jump; preserve jump entry aliases | `emit.py` | −0.1766% |
| R33 | guarded packed far-return pop and full CS:IP check | `lower.py`, `emit.py`, `rt_entry.s` | −0.7089% (bench −2.318%) |
| R34 | canonical FM phase, 0.75 dB envelopes, stable four-voice allocation | `fm_paula.c` | meter unchanged; bench +0.0453%, user-approved quality tradeoff |
| A2 | semantic guest-entry accounting, helper exclusion and zero-code aliases | `lowering_cost.py` | tooling only |
| A3 | HEAD frame, bench and native-candidate baseline | docs | measurement only |
| A4 | executed-back-edge loop classification and recalibration (U1) | cost meter/model | tooling only |
| B3-cal | separately probed unsigned register long-arithmetic cost | cost meter/model | 0 on saved A4 workload |
| B3 | native candidate prices under both U3 rules; unpriced rows retain ceilings | rendering map | pricing only |
| B4 | consolidate 14 candidates; record U0–U4, authorize only the transform pilot | docs | no code change |
| R35 / N1 | guarded native point transform from authorized xform20; complete byte-write history | runtime, compute oracle | −4.6800% (bench +0.0204%, user-approved tradeoff) |
| N3 | post-transform frames checkpoint: 370, 350, 340 ms; target unmet | docs | measurement only |
| R36 / N2 | guarded projection long path from authorized xproj20; complete byte-write history | runtime, compute tests | −0.2838% (bench +0.0423%; user accepts initial +0.0598% as noise) |
| R37 / N2 | perspective divide from authorized xdiv20; exact intermediate BP and all register results | runtime, compute tests | −0.6499% (bench −0.0219%) |
| R38 / N4 | counted normalization from authorized xpnorm20; proved continuation endpoint and U5 poll | runtime, compute contract/tests | −1.3373% (bench −0.0044%) |
| R40 / N4 | guarded scenery clears from clr_scenery; proved BP continuation guard and U5 endpoint poll | runtime, translator, compute tests | −0.150466% (bench +0.030708%, user accepts as noise) |
| R42 / N4 | guarded sprite packet loop; exact original polls and handler-state re-entry | runtime, translator, compute/replay tests | −0.131085% (bench −0.007312%) |
| R44 / N4 | guarded line pixel loops; exact original polls and handler-state re-entry | runtime, compute tests | −0.040939% (bench −0.016083%) |
| R46 / N4 | priority searches deferred; generated oracle coverage and optional short poll macro retained | tests, translator tooling | No shipped speed change |
| R48 / N4 | guarded edge ordering/merging; wrapping index reuse and exact original polls | runtime, compute tests | −0.100064% (bench +0.001462%, user accepts as noise) |
| Z1 | post-N4 frames checkpoint: 340, 340, 350 ms; target unmet; user paused speed work (U7) | docs | measurement only |
| F1 | EMS map: long-word page copy, exact identical-remap skip | runtime, EMS oracle | c12 meter −27.72% (m4 unchanged) |
| F2 | REP MOVSW by longs; element order kept for CX < 4 and DI 1–3 bytes above SI | `lower.py` | −0.0067% (flyby `rep movsw` −29%) |
| F3a | projection `B017` whole with divide `B4E2`, four returns; folds R36/R37 rows; merged long stores | runtime, compute tests | −1.4854% (bench −0.0921%) |
| F3b | transform `B52D` whole with `B54B`; wrapper pushes stored, SI/DI/BP restored | runtime, compute tests | −1.5848% (bench +0.025%, user accepts as noise) |
| F4 | FM loop cache: split key/stamp arrays, first-free hint, freed-range refit; render loop per feedback/connection | Amiga platform, FM tests | outside meter (flyby `fm_field` −24.4%/call; bench +0.20%, user accepts as noise) |
| ZF3 | post-F3/F4 frames checkpoint: 330, 300, 300 ms against pre-F3 360, 350, 360 (no overlap); target unmet | docs | measurement only |
| F5 | `BFD1` whole, exact polls, guest calls as exits; folds R48. Price (S2, flyby `130bd18`): 575,524 inclusive cycles/call, self 260,523 + ordering 86,293; clear 0.80% of the clip stays (long stores, U3); replaceable ~300K/call; estimate −45–60% of it, 1.5–2.5% of the clip | runtime, translator, compute tests | −0.0167% (bench −0.044%, flyby `BFD1` −2.1%/call) |
| F9 | SPAZ OPL delay loops as exact-poll rows, every iteration, poll and store kept | runtime, annotations, `test_opl_delay` | −1.4996% (bench +0.056%, D8; flyby `0CEE` −36.4%/call) |
| I10 | native rows re-opened poll-free (irq-plan I10), one batch, references re-recorded once; per row below: generated cycles saved and native cost on the same m4 run (`cost_meter.py` `runtime` per symbol) | runtime, translator, compute tests | −4.9158% (bench −0.48%) |
| I10 / BB70 | polygon classify whole up to its RETF, R39's admission guard | runtime, compute tests | generated −3.13M, native 1.47M: −1.66M |
| I10 / BFD1 | rasterizer re-entered after each guest call (`hle.csv` entries); guards once per scanline | runtime, translator, compute tests | −1.18M against the I9 arm (native 9.79M → 13.11M, generated 5.74M → 1.25M) |
| I10 / F290 | tile and scenery selection whole; object calls as exits with re-entries; far-ring sprite objects skipped by their type byte | runtime, compute tests | generated −2.90M, native 2.06M: −0.84M |
| I10 / 109D6 | ground-object vertex loops 10C08–10F5F; B52D/D5A6 calls and their 9C20h sync writes as exits | runtime, translator (`irq.check_rows`), compute tests | generated −3.46M, native 2.80M: −0.66M |
| I10 / FDE0 | terrain polygons whole; transform and classify natives called directly (exit only on decline), other calls as exits | runtime, compute tests | generated −3.96M, native 3.37M: −0.59M |
| I10 / BD68 | edge submission; C962/CD00 calls as exits with re-entries; hook and dispatch overhead leaves little | runtime, compute tests | generated −1.11M, native 1.05M: −0.06M |
| F8 | sprite walk loop 4FD3..5032 in `sprite_row` (user 2026-10-27: code writes through the cell cache's bookkeeping, the generated cell walk called directly); sync set −1 (4FD3), references re-recorded; generated −10.70M, native +8.97M | runtime, translator, compute tests | −1.2038% (bench +0.025%, user accepts as noise) |
| ZI | post-irq-plan frames checkpoint (irq-plan I11): 300, 290, 300 ms against pre-irq-plan 330, 330, 320 (no overlap); target unmet | docs | measurement only |
| I10 / rest | D5A6 prefix and suffix to the projection call; F9 delay loops O(1) (§2.9 exception); D69C BP once; 4DAE packet loop widened to the span setup (`sprite_row`) | runtime, compute tests | −2.43M together (no per-row I9 runtime baseline) |

No priced translator candidate remains. Unchanged (§2): sync points outside native rows
(`(a6)` is guest byte 0; no thinning; no poll checks in production since irq-plan I8), `mulu`/`divu` themselves. The translator helpers
`__set_flags` (POPF/IRET) and `__flags_word` are the largest runtime-side
items left.

## 8. User decisions (D0–D4 2026-10-08)

- **D0.** Per-step acceptance by the meter (§3), instead of FS-UAE frame A/B.
- **D1.** R1's memory model, with the harness converting memory and
  registers. Plants whose templates R1/R4 remove are replaced first, then
  retired: "word loads not byte-swapped", "ror for ror.w on memory dest",
  "native word store skips byte swap", "native byte-order restoration
  omitted", "address word not restored", "stack pointer not restored",
  "address restoration copies stale scratch", "SP not 16-bit", "RETF CS
  pop uses linear SP", "mask trusts dirty upper word".
- **D2.** R6 may grow the code beyond +5% when each guarded copy lowers
  model cycles; the +25% stop in §3 remains.
- **D3.** Cell cache (R7b) with exact invalidation. Re-price approved 2026-10-17:
  RET-aware, consecutive destinations a long at a time; priced −17.2% of the
  meter, built as R20 (−15.31%, §7).
- **D4.** Deterministic frame bench (§4).
- **D5 (2026-10-14).** Bench-based acceptance for layout and Amiga platform
  work outside the host meter; all fidelity gates and no slowdown remain.
- **D6 (2026-10-14).** Add a separate frames-60–67 fixed-work palette bench,
  with equal final guest RAM, exercised palette calls and all fidelity gates.
  Keep the existing bench and normal frame-rate fixture unchanged.
- **D7 (2026-10-14).** R19 flag-word packing rejected (§10). Trap flag:
  TF = 1 stops loudly at POPF/IRET, no single-step delivery
  (translator-design.md).
- **D8 (2026-10-24).** The bench stays frames 4–11 (static opening view).
  Tiny bench regressions count as noise when general performance improves (§3).
- Native replacement: [native-plan.md](native-plan.md); each routine needs the user's
  authorization (§2.2).

## 9. Gap

At the P7.9 checkpoint (2026-12-01, MEASURED, §1): a drawn frame every 100 ms in the runs
that draw every visit, every 140 ms in the others (1.4×). Generated code is now about two
thirds of the profile, so the native candidates lead. Their self shares at HEAD
(`20179c2`; the means of 3 runs a scene, each run's 100-field profile; calls a run):

| Routine | Fight | Quiet | Calls a run (fight) | PC WC1 (§9 at P7.3) |
|---|---:|---:|---:|---|
| the 3D maths module R:0E9B (`+0E9B4`, `+0EA42`, `+0ECEE`, `+0EBF8`, `+0EDBD`, `+0ED8E`) | 18.2% | 19.8% | 2,400–3,700 (`+0E9B4`) | R:077E, identical bytes or same code |
| `TM.DRV+00E93` (sprite blit) | 7.5% | 6.1% | 350–500 | WC1's `TM.DRV+00E9A`, identical |
| `SUPERTM.DRV+07460` (span-list copy) and `+074D2` | 7.0% | 5.3% | 11–21 | PC WC1's `SUPERTM.DRV`, identical |
| `SUPERTM.DRV+01A5B` | — | 3.8% | 2,200–3,700 (quiet) | identical |
| `TM.DRV+02C07` | 3.4% | 2.1% | 270–750 | WC1's, its data moved |
| `WC2.EXE+0C5F2`, `+0364A`, `+0C35F` | 2.9% | 3.5% | 1,300–2,500 | O:110B+0924 same code; none; O:110B+0568 0.923 |
| `STRAX.DRV+0129B` (FM) | 1.0% | 1.1% | 520–540 | 1 of 3 entries shared |

The view's copies (MEASURED 2026-12-02, `tools/host_census.py m5f --vram --strops --segs`,
50 frames of the fight window): flight draws the view into a guest RAM buffer at segment
9458h (`SUPERTM.DRV`'s REP string site `+015DC`, between entries 2 and 1, stores with ES
9458h in each of its 8 most frequent DS values, 2,164 of its 3,293 runs; the rest not
listed), and entry 4's REP MOVSW `+074BE` copies its spans to A000h (DS 9458h, ES A000h in
all 20,150 runs: 88% of the bytes written to A000h, 27.8 KB a frame); `TM.DRV` writes the
rest straight to A000h (`+00EA5` 7.6%, `+02CA4` 1.2%, `+01984` 0.9%). The present then
compares A000h with `raw` and the c2p reads A000h itself (P7.7 C2): the runtime adds no
copy. Entry 4's copy is the game's (PC WC1's code, identical): removing it is a native
routine's (open-work 37) or an owner decision.

The limiter's wait (`WC2.EXE+10636`, 3.5% fight, 5.3% quiet) is idle time, not a
candidate. Of the runtime: the VGA marks (`vram_span`, `rt_vram_mark`) 6–9.5% of the
fight are the largest, then `present` 4–7%.

WC2's own at P7.3 (2026-11-25, MEASURED); SWOTL's §9 is at its `658fc60`. Against the
bar's 100 ms a drawn frame (D16) the model draws one every 280 ms (quiet) and 300 ms
(fight): 2.8× and 3.0×. A visit costs 154–167 ms of work and every second one draws,
so the gap to 100 ms a visit is 1.5–1.7× (§1). The PC's default 66.7 ms would be 4.2× and
4.5×.

The runtime, the platform and the c2p carry about two thirds of a visit (§1 table: EMS
37–41 ms, present 24 ms, c2p 18 ms, I/O 11–17 ms, the field wait 8 ms); generated code
29–32%. No translator step
alone reaches the bar: generated code twice as fast saves about 24 ms a visit (15%).

Hot guest routines in the fight (`tools/profile_tree.py` on the 100-field capture, 12
visits; cycle units, 1.01 M a field; WC1 counterpart from `tools/wc1_counterparts.py` on
`make compare`, similarity of normalised code; the drivers from `tools/wc1_driver_diff.py`: `SUPERTM.DRV`'s
entries are byte-identical in PC WC1 and `TM.DRV`'s code is WC1's with its data moved, [wc1-wc2-comparison.md](wc1-wc2-comparison.md)).
Inclusive rows overlap; do not add them.

| Routine | Own | Inclusive | Calls a visit | Own a call | Inclusive a call | PC WC1 |
|---|---:|---:|---:|---:|---:|---|
| `WC2.EXE+0E9B4` (3D maths module R:0E9B) | 4.00% | 4.00% | 118 | 2,851 | 2,851 | R:077E:000C, identical bytes (span; the function-level 0.930 is a split artefact) |
| `WC2.EXE+0EA42` | 1.81% | 1.81% | 382 | 398 | 398 | R:077E:009A, identical bytes |
| `WC2.EXE+0ECEE` | 1.41% | 1.41% | 160 | 739 | 739 | R:077E:0392, same code (span) |
| `WC2.EXE+0EBF8` | 0.77% | 0.77% | 10 | 6,453 | 6,453 | R:077E:023A, same code (span) |
| `WC2.EXE+0EDBD` | 0.53% | 2.37% | 80 | 561 | 2,488 | R:077E:0461, identical bytes |
| `WC2.EXE+0ED8E` | 0.43% | 0.43% | 160 | 225 | 225 | R:077E:0432, identical bytes (span) |
| `WC2.EXE+0C5F2` | 0.52% | 1.54% | 73 | 594 | 1,776 | WC1 overlay O:110B+0924, same code |
| `WC2.EXE+0C35F` | 0.38% | 0.38% | 76 | 422 | 422 | O:110B+0568, 0.923 |
| `WC2.EXE+0E7E1`, `+0E902` (R:0E78) | 0.46% | 3.25% | 0.5 | 77,377 | 545,795 | R:0758:0041, 0.961 |
| `WC2.EXE+0DE57` | 0.29% | 4.75% | 0.5 | 48,613 | 798,810 | O:110B+22AB, 0.749 |
| `SUPERTM.DRV+07460` (entry 4, span-list copy) | 2.01% | 2.99% | 0.5 | 337,905 | 501,800 | PC WC1's `SUPERTM.DRV`, identical |
| `SUPERTM.DRV+015F5` | — | 2.88% | 6.5 | — | 37,297 | identical |
| `TM.DRV+00E93` (sprite blit) | 1.73% | 9.32% | 16.7 | 8,702 | 47,014 | WC1's `TM.DRV+00E9A`, identical |
| `TM.DRV+02C07` | 0.91% | 1.69% | 13 | 5,861 | 10,950 | WC1's, its data moved |
| `STRAX.DRV+0129B`, `+00714`, `+00B82`, `+00747` (FM) | 3.44% | — | 2–9 | 8–54 K | — | 1 of 3 entries shared |
| `WC2.EXE+0364A` | 0.47% | 3.21% | 61 | 648 | 4,416 | none |
| `WC2.EXE+15831` | 0.42% | 6.59% | 45 | 798 | 12,390 | none (its inclusive cost is EMS maps) |
| `WC2.EXE+04C58`, `+04846`, `+05739`, `+106CD`, `+10851` (the frame) | ≤ 0.01% | 14–19% | 1 | — | 1.2–1.6 M | none |

Quiet flight ranks the same routines (`WC2.EXE+0E9B4` 4.05%, 117 a visit, 2,684 a call;
`SUPERTM.DRV+01A5B` 1.32%, 78 a visit). The 3D maths module (R:0E9B, WC1 R:077E) is the
largest guest code, about 8% of a visit, and is WC1's nearly unchanged: the CD32
counterpart prices its native version ([wc1-cross-reference.md](wc1-cross-reference.md): each routine's PC WC1 and CD32 counterpart; spans from `tools/wc1_span.py`, MEASURED). The frame's own
routines (R:03CA, R:073C, R:106C) have no WC1 counterpart.

The x86 forms with the most cycles (fight, `lowering_cost.py`): `rep movsw` 1.66% (289
units a run), `push r16` 1.45%, `rcl r16, imm` 1.28% (139 K runs, the maths module's long
shifts), `callf` 0.94%, `pop r16` 0.85%, `mul r16` 0.80%, `rep movsb` 0.79%: no single
form is more than 2% of a visit.

## 10. Rejected and not built

(One line each: step, change, measured Δ, reason. Round 1 is in git
history at `781975e` and §5.)

- WC2 P7.6 "EMS `copy` writes only the longs that differ": `copy` 21.25% → 31.59% of the
  fight profile, visit 160 → 200 ms, drawn 300 → 340 ms; m5f meter +8.69% (runtime
  +38.7 M). Reading both pages costs more than the writes it saves; reverted.
- WC2 P7.6 "the EMS guard's cache hit inline in generated code" (X-Wing `b5dda4c`'s hit,
  without its held guards; on E4): 1,938 ES and 320 DS sites; meter m5f 389.54 M →
  389.22 M (−0.08%), m4 369.44 M → 369.62 M (+0.05%): the runtime −0.69 M and −0.44 M,
  the generated code +0.38 M and +0.63 M; fight fixture visit median 120 → 140 ms
  (one run). E4's runtime hit is a few instructions, so only the call is saved; the
  differential (0 mismatches) and its three plants (caught) passed; reverted.

- S1 shape "compare each present against a shadow copy to find changed
  rows": rejected by the user before building; every present would read
  the whole 64000-byte frame. Replaced by marks at the driver's stores
  (D9, translator-design Display).
- S5 "cell walk: mov cells four at a time under one bound check, opcode
  of each still compared": walk 14.1% → 12.0% of CPU, rejected only
  because frame times (trajectory noise) did not separate. Revisited as
  R7 under the meter.
- R1c "SI/DI mirrored like SP/BP": census −1.0% (SI/DI serve as data
  registers far more than as lone indexes); not built.
- R14h "mul with DX dead": DX is live after every hot `mul` (≤ 10K
  executions with DX possibly dead, ≈ 0.01%). Not built.
- R15 shape "per-vector `rt_lookup` cache on interrupt delivery": +≈ 10K
  model cycles (the timer handler's row is an overlay row, so the row search
  still runs per delivery); reverted.
- R19 flag-word packing: priced at 18,726–29,266 model cycles
  (0.0086–0.0135%) and ten code bytes on `25dd32c`; too small (D7).
- R23 loop-tail placement: model −0.1361%, changed-code target −11.3304%,
  code +12 bytes; six opening benches per arm give median +0.0042%, mean
  +0.0326% (overlapping ranges, five pairs slower). No-slowdown acceptance
  not established; placement reverted. Approved alias-boundary and timing-tool
  fixes plus oracle coverage retained; all seven gates passed. Evidence: `tmp/item31-r23/`.
- X1 REP STOSB long fill: not built; zero executions at all 17 emitted entries
  in A3’s three captures and the fresh 49-frame m4 census; zero priced saving
  in the acceptance window. Startup executes four sites (319,670 bytes); no
  startup timing or unreachability claim. Evidence: `tmp/native/X1/`.

- R39 / BB70: deferred by user 2026-10-22; whole-body prototype skipped kept syncs. Repair budget 4,363,049 versus 3,198,000 generated model cycles; no positive price. Generated differential and skipped-sync sabotage retained; evidence `tmp/native/N4-classify/`.

- R41 / F290: user deferred 2026-10-23; narrow tile-selection design estimated at 1,633,529 versus 1,147,792 generated model cycles (JSR/RTS model accesses corrected after 7744ce5). No implementation built; guards and frequent handoffs outweigh the priced arithmetic folds. Evidence: `tmp/native/N4-terrain/`.

- R43 / BD68: user deferred 2026-10-23; approved exact-poll edge scopes budget 843,635 versus 667,905 generated model cycles even with optimistic credits. Frequent external-call handoffs outweigh address reuse; no implementation built. Evidence: `tmp/native/N4-edges/`.

- R45 / FDE0: user deferred 2026-10-23; approved cache-loop design budgets 476,194 versus 434,107 generated model cycles, even with optimistic credits. Frequent cache-miss exits outweigh address reuse; no implementation built. Evidence: `tmp/native/N4-polygons/`.

- R46 / BFD1 priority searches: user deferred 2026-10-23; meter −0.087648%, target mix −3.777903%, but four bench pairs give median +0.049732% with overlapping ranges. No-slowdown acceptance unproved; native hooks removed, generated coverage retained. Evidence: `tmp/native/N4-raster/`.

- R47 / BFD1 expiry and advance: user deferred 2026-10-23; address-reuse budgets 1,304,535 versus 1,048,049 and 1,769,291 versus 1,676,612 model cycles. No implementation built; evidence `tmp/native/N4-raster-remaining/`.
