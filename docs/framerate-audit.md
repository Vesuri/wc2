# Flight frame-rate dependency audit

P7.13 I2 ([interpolation-plan.md](interpolation-plan.md)), on the Wing Commander project's
`docs/framerate-audit.md` (its phase 7b) as the template: its FR-01–FR-23 ids where the
concept is the same, `W-` ids for WC2's own items. Places are `WC2.EXE+x` (`+x`), DS
offsets bare; the pass, the time model and the state are
[flight-timing.md](flight-timing.md)'s. Evidence: MEASURED (a run), DERIVED (the code
read), INFERRED.

## Method

- **Inventory** (`tools/timing_inventory.py`): from the pass's world wrapper `+04168`, its
  draw `+05739` and its tail `+0BB84`, the static call closure (direct calls, VROOMM
  stubs, switch tables, traced indirect calls, the ship-action handler table `DS:8EB2`
  read from the snapshot), and in it every clock candidate: counters (inc, dec, add or
  sub of a constant, also through a register), tests of the update counter `43C3` and the
  draw counter `43C5`, other reads of them, the three generators' calls, the 60 Hz tick
  reads. MEASURED on m5f's executed bitmap: 1,233 routines (640 reached), 522 entries:
  197 counters (61 reached), 7 modulo tests (6), 20 other update-counter reads (7), 11
  draw-counter reads (4), 140 generator calls (29), 147 tick reads (18). Indirect transfers:
  one table followed, 11 set aside as infrastructure with their reasons in the tool, none
  unclassified (the tool fails on one).
- **Reproduction** (`tools/frame_rate_check.py` on `tools/guest_call.py`): the original's
  routine on Unicorn from the m5f world snapshot ([flight-timing.md](flight-timing.md)),
  with controlled state, stepped for one second of world time at 10, 15, 20 and 50 steps a
  second and across a change both ways (10→50, 50→10 at half a second). Each case asserts
  the defect (outcomes differ between rates). Plants (`--sabotage`), each of which must
  fail the case: `idle` (no step) and `clocked` (a fixed 10 Hz clock whatever the rate,
  as D runs the world; it also previews the flipped check). MEASURED: 17 cases
  reproduced, 34 of 34 plants caught.

The classification below is DERIVED from the listing unless marked; reached means the
instruction ran in m5f.

## Design D's frame

Under D (D27, D32) the world steps at 10 Hz from the game's timer, at most 4 catch-up
steps, whatever the picture rate. Everything the world wrapper owns then runs at the step
rate the original was tuned for, at any frame rate: the step-rate items (FR-01–FR-14,
FR-17) need no rescaling, only one world step per tick and a bounded catch-up. What D
must change is what runs per drawn frame, because D draws more often than it steps:

- the render changes the world (W-01, FR-15, W-02);
- the draw counter `43C5` gates world and display state (FR-15, FR-16, W-03);
- the drawn frame's countdowns (FR-16);
- the player's view between ticks (FR-02, FR-19: I5's prediction);
- the pass-tail work that is world work in disguise (W-04).

## Items

| Id | WC2 places | Kind | Status | D's policy |
|---|---|---|---|---|
| FR-01 translation | motion `+47C91`: velocity add `+47F77`, position add `+47FB5` | step increment, no carried fraction | reproduced (FR-01: displacement 92,326 at 10, 461,632 at 50) | world at 10 Hz; prediction presents between ticks (I5) |
| FR-02 orientation | rotation `+47C06` (`60D6`, `6162`, `61EE` steps, damped by `0BD7:20AB`), basis rebuild `+0CE36`, steering `+0D96F` | step rotation and decay | reproduced (FR-02: 317° at 10, 1,590° at 50 for a held step) | world at 10 Hz; player's view field-stamped (I5) |
| FR-03 fuel and afterburner | `+2E6DD` in `+2E4E8` (`677A`/`677C`, every third pass) | sampled threshold | closed with FR-07: the same routine and the same `43C3` modulo gate; fuel variable INFERRED | world at 10 Hz; commands at tick boundaries |
| FR-04 action-1 timer | `670C` at `+47D57` (10 at `+2DFCA`), action 3 at `+47DE3` | countdown in steps | reproduced (FR-04: zero at 1.0 s at 10, 0.2 s at 50) | world at 10 Hz |
| FR-05 object life | `5D8E` at `+4743B` (−1 permanent, 0 removes), set `+2D4B7`, `+476D8`; shrink `5F32` halved a step `+4783C` | countdown in steps | reproduced (FR-05) | world at 10 Hz |
| FR-06 missile byte | `5EEC` signed byte at `+4761E`/`+47667` (14h at `+2DB67`) | countdown in steps, byte | reproduced (FR-06, class-11 slot) | world at 10 Hz; launch once at a tick |
| FR-07 recovery | shield `6680` +1 when `43C3 % 14DC[model]` = 0 (`+2E588`); gun cooldown `CD6C` −1 a step `+477E0`, +6 a shot `+43ACA` | sampled threshold, countdown | reproduced (FR-07, FR-07b) | world at 10 Hz; fire at ticks only |
| FR-08 damage response | `6E82` byte countdown `+2B6B7`, `70F8` (28h on hit `+2B314`), `C4BE` (+2 a hit, its decay at `+477AE` masked by `43C3 & 0`: dead in the original) | countdown on events | closed: not reached in m5f; the per-step decrements are the lifecycle's (as FR-10) | world at 10 Hz |
| FR-09 AI decisions | stagger `6766`/`6770`/`7076` in `+3D66B`; the player's target skips odd steps (`+3D6A8`); missile steering every 4th step `+48CE0`; per-decision `rand` draws (`+3AF2D`, `+3BBEC`, `+3D72D`, `+3DEC6`, `+3DFB8`); taunt `rand%1000 < 4` a call `+3E59F` | countdown, sampled threshold, RNG draw a step | reproduced (FR-09: 3 decisions at 10, 16 at 50) | world at 10 Hz keeps the order and the three streams |
| FR-10 action state | `70BC`, `70D0` (age, thresholds 14h/28h), AI timers `C9DA` (twice a step), `C9B2`, heat `7152`, `708A`, `7080`, the handler table `8EB2` by `7012` | countdowns and ages in steps | reproduced (FR-10, FR-10b–e) | world at 10 Hz |
| FR-11 contact hold | `717C` signed (−40, −150 up to −1; positive down to 0) `+3B215`; fly-by hold `071A` (6) `+06AC4` | countdown in steps | closed with FR-10: the same per-step form, run in the AI and the world | world at 10 Hz |
| FR-12 sampled collision | not located as a counter; collision uses the stepped positions | point sampling | closed: D keeps collision on authoritative 10 Hz positions; prediction never enters it (I5's rule) | unchanged |
| FR-13 range transitions | region search every 32 steps `+0426A`→`+0586B`; trigger proximity every 16 `+0427E`→`+4208B`; fly-by `+06A71` | sampled threshold | closed with FR-17 | world at 10 Hz |
| FR-14 effect clock | animation frame `46DC` = base + `(5D8E + 43C3) & 3` in the render's geometry `+0E1DB`; `70D0`-indexed geometry `+0DEC4` | render reads world clock | closed: reads only, at 10 Hz under D (frames hold between ticks, as WC1's debris) | presentation |
| FR-15 draw-coupled emission | damaged ship's emission on `43C5 & 3` = 0 `+48147`→`+48174` (world); zone entry `43C5 % 20` `+41ED2` (from the render, W-01) | world work gated by the draw counter | reproduced (FR-15: draws at the case's rate, world at 10 Hz: 2 at 10, 5 at 20); owned (I4.4: `43C5` counted by steps, [flight-timing.md](flight-timing.md) "The draw-coupled clocks") | gate on the update counter (WC1's world modulo four) |
| FR-16 display clocks | message duration `B17A` a drawn frame `+080B6`; hit flash `C406` `+47793`; HUD blink `090D` on even draws `+0A8CC`; comm video `074C` on odd draws `+0B668` (with an LCG draw `+0B82E`); target view unless `43C5 % 8` `+2896F`; autopilot light every 4th draw `+07B84`; cockpit lights `+07B64` | countdown per draw, draw-counter phases | reproduced (FR-16, FR-16b); owned (I4.4: the message expiry at the step, the toggles and the portrait on fresh pictures) | elapsed ticks for expiry; display phases from the tick, missed pictures coalesce |
| FR-17 polling | `43C3 & 1Fh` `+0426A`, `& 0Fh` `+0427E`, music `+068B0`/`+06945` | sampled threshold | reproduced (FR-17: 1 poll at 10, 2 at 50 a second) | world at 10 Hz |
| FR-18 camera | `CDF6` counts to 14h `+463F0` in `+4600E` | count in steps | closed with FR-10: the world wrapper's own step | world at 10 Hz; camera modes follow the player's view (I5) |
| FR-19 input edges, recorder | input reads the ticks once a pass (`+0FC68`, `+10009`, …); flight recorder `CCAC`/`CCAE`/`CD40` stamped with `43C3` | input edge a pass | closed to I5: commands latched per tick, catch-up never repeats an edge | field-stamped input history (I5) |
| FR-20 modal loops | autopilot fly-by: input runs world and draw about 120 times itself (`+27A8C`); the pause's key wait `+50950` inside input (MEASURED); comms is no loop | own loops | clock owned (I4.5: an input call longer than a frame duration rebases, no catch-up); the fly-by's own pictures open to I7 (scene fixtures `autopilot`, `pause`, `comms`) | modal entry suspends and rebases the clock |
| FR-21 music clock | the IRQ0 handler `+0FD70`, STRAX.DRV's tick; the sequencer `DD58` | 60 Hz IRQ | closed: not on the pass (MEASURED, [flight-timing.md](flight-timing.md)) | unchanged |
| FR-22 event quantities | list counts (`71BC`, `44E1`, …), per-hit amounts | per event | closed: amounts are per event; only their frequency moves, and that is the world's | unchanged |
| FR-23 widths, sentinels | −1 sentinels `5D8E`, `717C`, `B17A`; signed bytes `6766`, `5EEC`; words `43C3`, `43C5` | width | closed under D: no constant is rescaled; new elapsed state in I4 is long | unchanged |
| W-01 the render changes the world | `+47127` from the render `+056E1` (after `inc 43C5`): recycles slots 40–54, spawns (`1764:00A2` stamps `C432 = 43C3`), clears class-4 slots, runs the zone list (`+41FAE`, entry `43C5 % 20`), draws all three generators | world work a drawn frame | DERIVED; reproduced in its gate as FR-15; owned (I5.3: once a step, on its own generator states; flight-timing.md "W-01 at the step") | move to the world step (once a tick); the draw keeps its picture-only part |
| W-02 drawing's random draws | generator calls in the draw's closure (inventory, root `+05739`): `rand` 6 sites (none reached), the shift register 10 (1 reached), the congruential 18 (13 reached, MEASURED) | RNG draw a frame | DERIVED; owned (I4.4: the draw and the tail on their own copies of the three states, the game's unchanged by a picture, MEASURED) | the draw gets its own seeds (WC1's separate draw seed); W-01's draws move with it |
| W-03 draw-counter readers | `43C5`: 11 sites (4 reached), the producer `+056D8` in the render | phase from draws | DERIVED; owned (I4.4: `43C5` counted by steps, so every reader is the step's) | world-bound readers use `43C3`; display readers keep `43C5` |
| W-04 pass-tail world work | `+0BB84`: nav refresh round-robin `43C3 % 44E1` `+0BB9C`; the random subsystem faults `+2C032` (`+0BB8B`) | once a pass | DERIVED; owned (I4.4: both at the step) | run at ticks |
| W-05 60 Hz tick readers | input only: `+0FC68`, `+10359`, `+106D9`, `+10724`, `+10741`, `+10765`, `+10009` (MEASURED over all 157 sites) | input repeat, timed callbacks | closed: neither the world nor the draw reads them | unchanged |
| W-06 the divider | `DS:00B2`/`00B4` at `+056C8` (draw every second pass on a slow speed test) | frame skip | closed by D31 (pinned to 1) | unchanged |
| W-07 comms branch | `8FCB` ≠ 0: position += velocity directly at `+47AFA` | alternate motion | closed with FR-01 (the same step form) | world at 10 Hz |
| W-08 effect starts | `sfx_start` and the FM driver's starts from world code (the emission and death paths reach STRAX.DRV's OPL write delay) | event a step | closed with FR-22: once per event, at ticks under D | unchanged |
| W-09 the engine flames | `+2E032` from the render `+056E6` (`1764:00CA`): class-7 objects allocated in free slots through the constructor `+2A57C` for the ships on screen; `+2E265` (`1764:0070`) walks them (WC1's `E:2914c`) | allocation a drawn frame | MEASURED (Unicorn, m5f's world snapshot: a draw turned toward ship slot 1 allocated class 7, model `2Bh`, lifetime 5 in free slot 13); owned (I5.4: taken back with the slots after every scheduled picture; flight-timing.md "The restore") | renderer-only attachments: taken back after every picture (WC1's flames), no picture keeps one or takes a free gameplay slot |

## Gate (I2)

- Inventory: every entry is classified above or in its tool row; no unclassified indirect
  transfer (MEASURED, `INVENTORY_DONE 522 entries, 0 unclassified`).
- Reproduced: FR-01, 02, 04, 05, 06, 07, 09, 10, 15, 16, 17 (17 cases). Closed with their
  scope: FR-03, 08, 11, 12, 13, 14, 18, 19 (to I5), 21, 22, 23, W-04–W-08. Open to I7:
  FR-20.
- Plants: 34 of 34 caught.

## Cost implications (for I3)

D closes every step-rate item by construction, at the price of the world's full cost per
tick, 10 a second. Its per-frame work is the render and the per-frame items above: W-01
and FR-15 move world work out of the render (no new cost, the same work at ticks), W-02
adds a seed swap a frame, FR-16 and W-03 change a few display gates, and I5's prediction
adds the player's view per field and each object's extrapolated pose.
