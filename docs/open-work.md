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
    drawer, the allocator `WC2.EXE+16254`'s walk with the helper `+56E50` in place).
    Authorized (owner, 2026-12-02), not built: the pointer helpers `+56E80` (23 far call
    sites) and `+56EB0` (11) as rows of their own, priced first on a profile of N3's image
    (`+56E50`'s stub cell was 3.22% self of a scene load, mostly from the allocator's walk).
40. The intro's pace (P7, owner 2026-12-02): the ORIGIN PRESENTS group lasts 107.6 s on the
    68030 model against the PC's 24.95 s, its first frame 3.88 s after MUSIC.A00's open
    (MEASURED: `perf_menu.py --scene titles`; the PC's IRQ 8 events in m3's
    trace); 100.8 s with the string natives (P7.11 N2), 69.3 s with the runtime steps
    (I1: the EMS frame's slide in the music tick without page copies, INT 67h's short
    path, DOS reads by longs), 51.5 s with SUPERTM.DRV's drawer and the allocator native
    (P7.11 N3; the A/B's medians). The retrace stays on PAL's 50 Hz (D22). Priced on a
    profile of N3's image (MEASURED, self share): present's compare 8.8% of the starfield,
    the drawer loops about 22%, the c2p 15.8%, the strchr helpers' flag work 1-2%, FM a
    fixed 5-8%; all authorized (owner, 2026-12-04, D23), FM live, never prerendered.
    Measured dead end (2026-12-04): the key reader's scan `WC2.EXE+10213` as a native
    with strchr computed in place (N4, authorized that day) passed its oracle test, 21
    plants and host lockstep, and gained nothing: the group 51,300 / 51,260 / 51,320 →
    51,720 / 51,740 / 51,560 ms, starfield and station frame medians unchanged (A/B, 3
    interleaved runs an arm). The key reader runs inside `+106CD`'s work, which runs once
    the tick `[D130h]` passes the deadline `[A354h]` (DERIVED). Why it gained nothing
    (MEASURED 2026-12-06, starfield profiles of the frozen N3 and N4 arms, `perf_menu.py
    --scene starfield --profile`, 100 and 98 fields): generated code 22.41% → 17.92%, the
    runtime 59.22% → 63.85%; strchr 4.59%, `str_flags` 1.91% and most of `__set_flags`
    2.32% gave way to `rt_hle_key_scan` 11.85%, `key_flags` 1.06%, `key_meet` 0.65%. The
    skip string `DS:A346h` holds 13 scan codes (the keypad's) and the gate `[D174h]` is 1
    in the intro, so the native was entered 256 times a reader call (243 re-entries at
    `+1034F` after each code's keyboard-state read at `+10230`, which stays generated as
    the keyboard interrupt's state), each repeating the stub and range checks, the
    string's length walk, the scan and the exit's eight stack words with a parity-built
    FLAGS word: about 950 cycle units an entry (DERIVED: 11.7 M / (48 × 256)). A gain
    needs the per-code cost below strchr's call path: the membership decided without
    re-validating on every re-entry, or the keyboard-state read inside the row (an
    owner question: it is the handler's footprint, I2). Done (N6, owner 2026-12-06, D25):
    the whole scan in one entry, the skip string's codes as a set built once an entry and
    the keyboard state read in the row (`hle.csv` `computes` and `syncs`, the references
    re-recorded): the group 45,460-45,840 → 38,360-38,560 ms, the starfield's frame means
    69.2-71.9 → 54.3-55.5 ms (not overlapping, against V1's image).
    The group's timeline (MEASURED 2026-12-05: `perf_menu.py --scene titles --timeline` on
    N3's image; the PC's presents from host lockstep m2 by service event, timed by m2's
    IRQ 0s at the game's 60 Hz, PIT divisor 4DAEh): the same 489 presents on both; the
    PC's loads end 0.33 s after the open and its first frame comes at 1.33 s, the Amiga's
    at 1.3 s and 2.36 s. Frames 1-401 (the starfield) take 26.7 ms a frame on the PC
    (1 or 2 ticks) and 85.6 on the Amiga: 23.6 s of the 26.4 s difference. Frames 402-486
    run at the PC's 5-tick limiter on both (83.3 and 86.2 ms). The gaps between: 0.90 /
    1.38 s, 3.43 / 3.38 s, 1.30 / 2.10 s; the end 0.32 / 0.74 s. The starfield is
    work-bound: N3's profile has no wait in it, and `+106CD` (46 calls a frame, 0.3% self)
    is a dispatcher called from the frame's work. The earlier record that the starfield and
    the station ran at the limiter's rate was wrong (INFERRED from those calls); the
    station is not re-measured.
    The starfield's frame priced (MEASURED 2026-12-05, N3's profile of frames 1-401,
    inclusive share): SUPERTM.DRV's drawer native 23.9% (its coded records 16.4%, of which
    the walk over skipped records about 10%; the fills 4.9%), TM.DRV's row blit `+0199C`
    8.4% (native since N5, D24: frame means 78.7-81.3 → 72.4-74.5 ms), present 27.7%
    (the compare 9%, the c2p 15.4%), the key reader 14.1% (native since N6), FM and the rest about 22%. A
    present changes 31,284 of 64,000 pixels in 221 rects on average. D23's four steps:
    - The compare runs only over the rows `rt_vram_mark` marked, by longs, but gcc's loop
      (`video.c` `present`) takes 9 instructions a long (241,032 longs in 99 fields, about
      4.5% of the frame) and the changed blocks' copy 3 (158,255, 1.5%): instruction-bound,
      not bandwidth-bound as first recorded (MEASURED: `profile_report.py --pcs present`
      on the D arm). Done (V1): `rt_changed_blocks` in 68k (`video_blocks.s`, CMPM.L
      unrolled 8 a block, the history in guest memory's order): the group −2.7%; the
      starfield's frame means overlap.
    - The c2p kernel runs at about 12 cycles a pixel, Kalms' `c2p1x1_8_c5_030_2` rate; its
      per-call overhead is 0.8%: no step.
    - Measured dead ends (interleaved A/B, 3 runs an arm, each change's oracle test,
      plants and lockstep m1b, m2, m3 ok): the drawer's skipped-record walk by control
      without the per-pixel loop, and strchr's PUSHF word from the translator's
      `__flags_word` in place of the natives' own: the group 51,140-51,360 (N3),
      50,500-51,180 (walk), 50,320-51,340 ms (both); the starfield's frame means
      82.4-85.5, 82.0-84.8, 82.3-84.1 ms. The ranges overlap: no gain claimed, dropped.
      The walk's new cost was not profiled; why about 10% of the frame showed no gain is
      not known.
    N6's starfield priced (MEASURED 2026-12-06, `perf_menu.py --scene starfield --profile
    --keep-capture` on N6's image, 99 fields, self share; `profile_report.py --pcs`): the
    c2p 23.0% (Kalms' kernel, no step); SUPERTM.DRV's drawer `c_coded` 17.4%, of which the
    walk over rows outside the clip 8.3% (399,342 controls, 7 instructions a control, the
    original's algorithm), `fill_bytes` 4.3%, `c_rec` 1.8%; the row blit 6.5% (its long
    copy 4.6%: memory-bound); the compare `rt_changed_blocks` 6.0%; the present's C 6.6%
    (`present` 3.0%, `finishDisplayUpdate` 2.8%, `Wc2::present` 0.8%, spread over per-row
    and per-block control); FM about 5% (`render` 3.2%, `fm_field` 1.8%); generated code
    12.9% (`+4B920` 3.0%, `+499AB` 1.5%); the key scan 0.5%. No authorized step left is
    priced to close 54.8 → 26.7 ms: the largest items are bandwidth (c2p, copy, compare)
    and the walk, whose by-control rewrite already showed no gain.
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
