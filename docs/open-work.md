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
    C4. The displays' static `SUPERTM.DRV+074D2`: about 300 k, a byte a pixel through a
        pseudo-random walk over the BIOS ROM at F000h (the host's ROM model bytes, as the
        generated code reads them); after C1, a native if still above 2%. Expected 50 k.
    C5. The 3D maths module `R:0E9B` as natives: about 1.53 M (divide `+0E9B4`, multiply
        `+0EA42`, near multiply `+0ED8E`, ratio lookup `+0ECEE`, 64-bit root `+0EBF8`,
        length `+0EDBD`): 68030 DIVS.L/DIVU.L and MULS.L in place of the 40-step RCL
        loops, the CD32's methods as the guide, exact to WC2's x86 under Unicorn (random
        and edge corpora: zero, signs, overflow). Expected 250 k, in the autopilot too.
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
50. Fixtures from a save game (owner 2026-12-08): every fixture run creates a pilot
    (`tools/perf_flight.py` `ROUTE`: the intro, the menus, the personnel screen, the
    briefing); the route's front part is where its misses and the hang of a quiet run
    (2026-12-07, killed at the 2 h limit) came from. Facts (MEASURED 2026-12-08 under
    DOSBox-X, `tools/pc_run.py --stage` and `--launch`):
    - A save cannot skip pilot creation: the title menu shows only "Start New Game" with
      or without `SAVEGAME.WC2` (pilot creation's or m6's); the personnel screen's
      [T]ransfer imports a Wing Commander, Secret Missions 1 or 2 pilot; saves load only
      at the quarters terminal, after a pilot exists.
    - The game's debug start (owner 2026-12-08: try it): the argument parser
      (`WC2.EXE+39FE0`, table `CS:0C76`) takes, after `Origin`, `sN` (series, `[00D2]`),
      `mN` or `mA`-`mD` (mission, `[00D0]`, 0-3), both setting `[8BA3]`, and `l`
      (`[00CE]`). `WC2 Origin l s0 m0` fails cold with error 017 (`+50C77` allocates from
      a null `[CF3A]`: the globals `STARTGLB.000` loads in the normal flow).
      `WC2 Origin s0 m0`: "Start New Game" reaches the quarters 600 ticks later (no
      intro, no pilot file); its hotspots: the airlock "Exit to DOS", the middle opening
      "Fly mission" (pointer `mx-2,my+25` from the menu's), the right door inert. Fly
      mission plays the story scenes (`INCIDENT.S00`, `LANDGAME`, `LOVE.V00`, the launch)
      and stops before the first flight frame with error 017 after `SPEECH.S05` fails to
      open (not installed); the normal route's first flight opens `LAUNGAME.V05`/`V12`.
    - The single-mission launch (WC1's switches, wcnews.com update 14189: `WC Origin s1
      m1 as1 l`; series from 1): `WC2 Origin s1 m0 l` with the installed `STARTGLB.000`
      copied to `GAMEDAT/TEMPGLOB.000` (the globals `[CF3A]` that `l` reads) reaches
      the normal route's first flight: the 50th flight frame's DAC identical to m4's,
      its VRAM 59 of 64,000 bytes apart; the first flight frame at 37.8 M instructions
      against m4's 3,308 M. Without `TEMPGLOB.000` it stops with error 017 (the
      control); `s0` stops on `altships.000, packet 98`; `s1 m1 as1 l` flies the
      Concordia leg (2684 km); `as0` changes nothing at m0.
    Next: the fixtures launch `WC2 Origin s1 m0 l` with that copy, after the owner's
    word on flying the debug game (perf-method.md: the plain game until now); then
    the same for the host milestones that fly. Acceptance: the fixtures mark in flight
    from it; 6 of 6 quiet and fight runs; the time to the mark before and after
    (MEASURED).
49. FM key-on timing (P7, from AmigaXDev 5fb1bb8, 2026-12-07): `Audio.cpp` takes the
    key-on edges once a field (`rt_opl_keyon`, `fm_field`, restarts staged for the
    vertical blank), so a restart lands on a field, up to 20 ms from its driver tick.
    AmigaXDev's `share/dos-runtime` adds `rt_opl_keyon_at[9]` (the `rt_irq0_runs` at each
    channel's last key-on edge, written in the OPL key-on path; PORT.md after
    FILE_BUFFER_RELEASE). Here the runtime is SWOTL's copy, not that share: the record
    ported into `rt_entry.s`'s key-on path (upstream.md row; 5fb1bb8's `opl_keyon`, which
    matches this copy's three key-on lines, with `rt_irq0_runs` from `machine.c`; not in
    the snapshot), then scheme 1 (the guest's
    IRQ0 is this port's CIA tick): a restart armed for the tick N after its key-on's,
    its DMA started from that tick's interrupt; a key-on older than the field's ticks at
    the field's start as now; the DMA-off window rule kept. Acceptance: a smoke check that
    a key-on restart lands on its tick, with a plant restarting at the field caught; the
    FM checks and their plants.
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
    - Checks on AmigaXDev's result ledger (`amigaxdev.ledger`, shared-x86-translator.md
      "Fast iteration"), starting from Ultima Underworld's runner (`562a856`, `aab5ffe`:
      `tools/checks.py`, `tests/checks.csv`, `tests/check-groups.csv`, `make status`,
      `check-run`, `check-audit`): each check declares its inputs, the annotation tables
      measured by `--watch annotations --watch build/gen` (a read no input covers fails);
      checks reading generated code take `--tool "python3 -m translator.gen --fresh"`;
      then `amigaxdev.x86tr affected record/plan` selects the checks a body change
      reaches. Acceptance: every `make test` check green through the runner, an audit
      of K green checks rerun from scratch passes, and an undeclared table read fails
      (the control).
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
