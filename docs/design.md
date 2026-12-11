# Design

Status: project setup. No approach is validated on this game yet; the defaults below follow
the nearest sibling port (Secret Weapons of Luftwaffe) and stand until the owner changes them.

## Approach

The original is 16-bit real-mode DOS x86: `WC2.EXE` is Borland C++ 1991, large model,
80186, with 124 VROOMM overlays and sound drivers loaded from files (MEASURED,
[source-inventory.md](source-inventory.md)). The playbook's choice for x86 DOS is offline
translation to 68020 assembly, oracle-tested against x86, or routine-by-routine recovery
into native code (Slicks). Default: the translator, reusing Secret Weapons of Luftwaffe's
x86 → IR → 68020 pipeline and its guardrails (guest code reaches the Amiga only as
translator output). Phases, the copy map and proposed decisions: [port-plan.md](port-plan.md).

Facts that decide feasibility, open unless marked ([open-work.md](open-work.md)):

- the executable: measured as installed; `WC2.LZC` is the resource container's LZW (`make inspect`);
- memory: measured ([feasibility.md](feasibility.md) "Memory"), the Fast RAM requirement
  in D1;
- the external surface: VGA mode 13h access, sound drivers (`*.DRV`), speech, timer rate,
  self-modifying or runtime-loaded code;
- the relation to Wing Commander I (same engine lineage; the WC1 PC disks are supplied as a
  cross-reference, as Their Finest Hour was for Secret Weapons of Luftwaffe): measured
  statically in [wc1-wc2-comparison.md](wc1-wc2-comparison.md); its hot paths are open.

## Owner decisions

Changed only by the owner.

| ID | Decision | Status |
|---|---|---|
| D1 | Target: AGA Amiga, 68030 minimum, 68040 or better recommended; 8 MiB of Fast RAM, with or without WHDLoad: the measured use rounded up to the next feasible size (4 MiB runs neither; [feasibility.md](feasibility.md) "Memory") | owner, 2026-11-01; Fast RAM 2026-11-23 |
| D2 | Approach: offline x86 → 68020 translator as in Secret Weapons of Luftwaffe | default, from the handoff |
| D3 | Scope: VGA 320×200×256; FM music and effects (`MUSIC.A00`, as played on AdLib/Sound Blaster) resynthesised on Paula, plus the digitised intro speech (`SPEECH.S00`); Roland, PC speaker and the Speech Accessory Pack are out | owner, 2026-10-29 |
| D4 | Version: the 7-disk DOS release in `ref-originals/` ([source-inventory.md](source-inventory.md)) | default |
| D5 | Translator: copied from Secret Weapons of Luftwaffe into this repository (origins in `docs/upstream.md`); a shared translator extracted into AmigaXDev afterwards, if feasible | owner, 2026-11-01 |
| D6 | FM on Paula: Secret Weapons of Luftwaffe's AdLib implementation (OPL register re-hoster, effects prerendered at start-up), then judged by result | owner, 2026-11-01 |
| D7 | Installer: from the 7 disks | owner, 2026-11-01 |
| D8 | Lockstep of services inside IRQ0's handler: the handler keeps SWOTL's private stack (irq-plan I4); SS must be its B000h and compares as the interrupted SS; SP, and BP while it points into the private stack, compare as their offsets below 8000h applied to the interrupted SP; every other register is strict (`tests/host_run.py relocated`, `tests/amiga_replay.c`; sabotage `irq-stack`, `irq-offset`) | owner, 2026-11-10 |
| D9 | Dead-stack exemptions in host lockstep as in X-Wing (`40030a3`, `3dca119`): a service register loaded from, or a RAM byte stored from, a masked dead-stack byte may differ; each exemption is added only when a run needs it, with a sabotage control | owner, 2026-11-14 |
| D10 | Coverage beyond m6 (port-plan P6.2: every flight scene type, ship, cinematic, menu, save, the ending) is deferred; gate 6 runs over m1–m6 | owner, 2026-11-16 |
| D11 | The BIOS ROM segment F000h, which `SUPERTM.DRV`'s noise fill samples ([drivers.md](drivers.md)): the Amiga build fills it from a seeded pseudo-random generator, not from an emulator's BIOS; DOSBox-X's (1.4% of bytes with bit 0 set) is not era-appropriate. Host lockstep keeps the reference machine's bytes as a local fixture, since it compares with that run | owner, 2026-11-17 |
| D13 | FM effects prerendered (D6), from the pricing in open-work 19: captured from the original's driver, rendered and played on Paula as X-Wing's (`0eda68f`, `269828b`), with the HLE rows that needs, observe only (a capture point, the effect start `WC2.EXE+1254D`/`+121E9`), each in `annotations/hle.csv` with its oracle (`tools/sfx_capture.py`). The slave's Chip (`CHIPMEMSIZE`, `$C0000`) rises to what the samples need: the headroom it was kept for | owner, 2026-11-20 |
| D12 | Release 0.1 alpha, version 0.1 dated 19.11.2026: P8 (package) is done ahead of P6b.2 audio (open-work 19), P6b.4 memory (20) and gate 7 (P7); the alpha ships without item 19 (speech, prerendered effects) at the current speed. Its installer works from the 7 disks (the `WC2.LZC` and `SPEECH.S00` codecs, open-work 3 and 7, first), and the full C7 release matrix (port-plan P8.3) runs before it. Later releases keep the gate order | owner, 2026-11-19 |
| D14 | The one-shot effects `fm_effect` does not match stay on the live FM re-hoster, not captured or rendered: the ids `tools/fm_effect_check.cpp` fails at its thresholds (kept), listed in `fx_play.h` `FX_LIVE_IDS` (18, 26, 39, 44, all feedback-7 patches, MEASURED 2026-11-21; 40 passes on the capture from the m4 snapshot re-recorded 2026-12-10, level 96.5%, worst 5.1 dB, and is prerendered, owner 2026-12-11); the check fails if a listed id passes or an unlisted one fails | owner, 2026-11-21; 2026-12-11 |
| D15 | The effects (D13) are captured and prerendered at start-up, as Secret Weapons of Luftwaffe's: at the return of the game's sound init (`WC2.EXE+13641`, HLE `sfx_init`), before the first scene, not at the first effect start (a 15 s pause in the ORIGIN FX fireworks). `sfx.cache` is keyed on the capture's inputs, not its output: a kept cache loads without a capture | owner, 2026-11-22 |
| D16 | Speed bar (port-plan P7.4, tier B1): on the 50 MHz 68030 model a drawn frame every 100 ms, the original's correct game speed (its world moves one fixed step a frame, true to the displayed kps at 10 frames a second, speed-plan §1 "World rate"; the PC's default frame duration, 4/60 s at `WC2.EXE+10642`'s limit `DS:00B6`, runs it 1.5× fast), in quiet flight and at the median Nav 1 fight frame on the frames fixtures (`tools/perf_flight.py`); gate 7 needs it with every fidelity gate green. B2 and B3 are not targets | owner, 2026-11-25 |
| D17 | EMS frame through DS: guarded in listed code, as X-Wing (its `5f720a2`, owner decision 2026-11-13 there): the routines measured running with DS in the EMS frame (`annotations/ems-ds.csv`) have their DS accesses guarded as ES accesses are, so they run on the store pages and their DS loads copy nothing; listed code left with DS in the frame, and a DS load of the frame anywhere else, copies its pages in (a counted fallback, `rt_ems_ds_exits`), except a `restore` row's POP DS of the interrupted DS inside the IRQ hold, which copies nothing when it reloads the DS the hold began with (proved free of DS accesses up to the next DS load or the IRET by `translator/emit.py`; counted otherwise, `rt_ems_restore_falls`) | owner, 2026-11-25; restore rows owner, 2026-11-27 |
| D18 | STRAX.DRV's OPL write delay (`+0714`, the AdLib settle times: 0Ah PIT counts after the index write, 37h after the data write) is skipped on the Amiga: a native replacement (`annotations/hle.csv` `opl_delay`) leaves the registers of one iteration that saw CX counts, rounded up to even, pass; the synthesized FM needs no settle time. Host lockstep and the Amiga replay run the guest loop, so the reference's PIT reads replay in order | owner, 2026-11-26 |
| D19 | Changed-block c2p (port-plan P7.7, open-work 34): the present converts only the 32-pixel blocks inside the marked rows that differ from the guest pixels last presented (the runtime's compare copy, 64,000 bytes of Fast RAM, `video.c`), as the Wing Commander slave's `flight_render.s`; a frame compare, so it revisits SWOTL's S1 (speed-plan §10) | owner, 2026-11-27 |
| D20 | FM level halved: the FM re-hoster's loops and the effects play 6 dB lower, the speech unchanged, as X-Wing (`251d5b0`): the FM music was too loud against the speech ([amiga-arch.md](amiga-arch.md) "Sound") | owner, 2026-12-02 |
| D21 | Release 0.2 alpha, version 0.2 dated 02.12.2026, ahead of gate 7 (P7 open: open-work 37, 40, 38), as D12's 0.1 ahead of the gates: the speech and prerendered effects in (open-work 19 done), the speed work so far; the changelog only the changes a player meets since 0.1; one archive with `Wc2` ([release.md](release.md)) | owner, 2026-12-02 |
| D22 | The retrace `plat_vga_status` reports (port 3DAh) stays on PAL's 50 Hz beam, not the PC VGA's 70 Hz: the waits on it (the ORIGIN PRESENTS fade's, 49% of its window, open-work 40) run at the Amiga's field rate | owner, 2026-12-03 |
| D23 | Speed work authorized for open-work 40 (P7.11): present's compare, the drawer loops, the c2p, the strchr helpers' flag work and the FM synthesis, each built with an `annotations/hle.csv` row where it replaces a guest routine; the FM music stays synthesized live, never prerendered | owner, 2026-12-04 |
| D24 | TM.DRV's row blit `TM.DRV+0199C` (the intro's band copied into VGA memory, 5.5 ms of the starfield's 80 ms frame) authorized as a native routine (P7.11), with its `annotations/hle.csv` row | owner, 2026-12-06 |
| D25 | The key reader's scan `WC2.EXE+10213`-`+10359` (256 scan codes a call, strchr on the 13-code skip string, about 15% of the starfield's frame) as a native whose row also reads each code's keyboard state `DS:[SI+D184h]`, the keyboard handler's footprint (I2): that read is admitted in the row (no interrupt between codes; the references re-recorded without the loop's poll points); a pressed key continues in generated code | owner, 2026-12-06 |
| D26 | The intro's pace is good enough: open-work 40 closed with the ORIGIN PRESENTS group at 38.4-38.6 s (the PC's 24.95 s) and the starfield's frames at about 55 ms (the PC's 26.7) on the 68030 model, after P7.11 N6 | owner, 2026-12-06 |
| D27 | Flight pace, in order: first the game draws every pass of its flight loop at 10 frames a second with the frame duration set to 6 ticks (Alt+keypad, the game shows 7/60; 100 ms, D16's bar, the true kps) in quiet flight and the Nav 1 fight on the 68030 model; the ultimate goal is the limiter replaced by simulation ticks separate from rendering, with interpolation between frames, as in the Amiga Wing Commander (WHDLoad project), once rendering is fast enough to make it possible and worthwhile | owner, 2026-12-07 |
| D28 | Native routines for the flight pace (open-work 48, P7.11), each with its `annotations/hle.csv` row and oracle: the HUD glyphs `TM.DRV+02C07`, the composition `SUPERTM.DRV+07460`, the displays' static `SUPERTM.DRV+074D2`, and the 3D maths module's divide `WC2.EXE+0E9B4`, multiply `+0EA42`, near multiply `+0ED8E`, ratio lookup `+0ECEE`, 64-bit root `+0EBF8` and length `+0EDBD` | owner, 2026-12-07 |
| D29 | Translator: AmigaXDev's shared x86 translator, vendored into `translator/` by `amigaxdev.x86tr sync` (the commit and file hashes in `translator/VENDOR`, checked by `make gen-check`); WC2's facts in `port/`; changes are made in AmigaXDev and synced, never locally (D5's extraction) | owner, 2026-12-08 |
| D30 | The shared Paula backend plays no quarter-field steps (`Audio.cpp` `PO_STEPS` 0, AmigaXDev's default from `b7e3412`): the smoother attacks are not worth their cost. 68030 model, Nav 1 fight, 3 runs each, MEASURED 2026-12-11 on AmigaXDev `b69a0f3`: steps on, FM loop rendering 12.4-14.1%, frame-limiter share 19-21%, 19 passes in 99 fields; off, 5.4-7.4%, 21-32%, 19-21; WC2's old audio 2.0-2.3%, 39-40%, 20-21 | owner, 2026-12-11 |
| D31 | The flight loop draws every pass: its draw divider `DS:00B4` (the render step `WC2.EXE+056C8` draws every N-th pass) is pinned to 1 (`annotations/hle.csv` `frame_divider` at the store `+39AC4`) in place of the startup speed test's choice (`+14930`: TM.DRV image draws counted over one 18.2 Hz tick; N = 2 below a score of 6; the 68030 model scored 1, MEASURED 2026-12-10); the player's frames-skipped hotkey (`+509CE`) still changes it. The frame skip has no meaning for the port: the goal (D27) is rendering as fast as possible with interpolation between the 10 Hz simulation steps, where game speed does not depend on the rendered frame rate | owner, 2026-12-10 |
