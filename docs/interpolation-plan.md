# Interpolated flight rendering (D27's second stage)

The plan for D27's goal: the flight world at a fixed 10 Hz, separate from rendering, and
pictures drawn as fast as the machine allows, moved between the world steps. It repeats
the Wing Commander project's (WHDLoad, CD32 WC1) phases 7, 7b, 9, 10 and 11b, then that
project's scene fixes, in the same order and with the same gates. There every known
problem was fixed. That project's `docs/open-work.md` (phases 7–11b, "Decisions made",
"World speed option"), `docs/internals.md` (each phase's gate, the fixes after them),
`docs/framerate-audit.md` and `docs/timing-design.md` are the reference for every step
below. Each step takes WC1's final form, with the fixes WC1 found later built in from the
start. The order and the gates stay as they were.

"Between the steps" means what WC1 does. Other objects are **extrapolated** from the last
world step (bounded prediction, at most one tick plus the queued fields ahead). They are
not interpolated between two steps, which would show the world a tick (100 ms) late.
The player's orientation and translation advance every field from the field's input
(WC1 owner decision 2026-10-13).

## Rules this plan keeps

- The original runs when the option is off: the pass, its limiter (`WC2.EXE+10642`,
  `+10636`) and its draw divider (D31) as today. The host lockstep with the option off is
  unchanged at every step.
- Every seam is an `annotations/hle.csv` row: observe hooks, replacements with
  continuation exits and re-entries ([native-compute.md](native-compute.md)). Each
  needs the owner's per-row authorization and has an oracle. Generated code is never
  edited. Translator support needed by a seam is made in AmigaXDev (D29).
- The guest's own routines do the arithmetic wherever WC1 reused the native ones: the
  acceleration solver, the rotations, the basis rebuild and the geometry. A seam calls
  them through continuation exits and never copies them. New code is runtime code in real
  68k form (AGENTS.md).
- Prediction never reaches gameplay. Staged poses are restored exactly before input and
  world work. Collision, locks, damage, lifecycle, AI and the gameplay RNG stay on the
  world tick.
- Every check has a positive completion signal and a plant. Every frame figure is a
  matched A/B on the 68030 model ([speed-plan.md](speed-plan.md) §2–§6).
- Before building a harness feature, check X-Wing's row (port-plan "Sibling: X-Wing").

## What is known (2026-12-12)

The flight pass, from the flight session `WC2.EXE+0588D` (DERIVED by reading; roles
INFERRED until I1). The match to the CD32 is by role. WC1's addresses are that project's
(`E:` hunk 0).

| WC2 | What it does | CD32 WC1 |
|---|---|---|
| `+05943`–`+059AC` | The pass loop, while `DS:00B0` = 0 | loop `E:0698` |
| `+05947` `callf 1063:0012` | Limiter start, `DS:00B6` ticks of the 60 Hz timer (D27: 6) | Psygore's TOD limiter `S:17b8` |
| `+0594C` `DS:8FCB` ≠ 0 | Comms branch (`183F`, `1830` overlays) | — |
| `+0597C` call `+04C58` | Input and commands (2,785 B); −1 ends the flight (`DS:00B0` = 5) | input `069e → 19330` |
| `+0598F` call `+04168` | World wrapper (PC WC1 `R:03BE:0735`, 0.833, MEASURED) | world call `06b8` → root `02a8` |
| `+0599A` call `+05739` | Draw: `+05631`, then the cockpit/HUD calls, `+040A1` (PC WC1 `R:03BE:05DB`, 0.909) | draw `06bc` |
| `+0599D` `callf 073C:47C4` | Pass tail `+0BB84` (9.7% of the fight, role unknown) | — |
| `+059A2` `callf 1063:0006` | Limiter wait `+10636` (26.6% of the fight at D27, MEASURED) | — |

The world wrapper `+04168` calls `+0421D` (PC WC1 `R:03BE:07DE`, 0.860), then
`+4744B` (`O:1850+14BB`). If the flight goes on it calls `+47A2A` (`O:1850+1A9A`),
`+4600E` (`O:1850+007E`, PC WC1 `O:112A+008D`, 0.744) and, when `DS:8FCB` = 0, `+06988`
(PC WC1 `R:06AC:0587`, 0.816). It then counts `DS:43C3`. The CD32 root has the same
shape: housekeeping `0260`, lifecycle `76e4`, two-pass world work `7b4e`, camera
`680e`, conditional encounters `1568`, update counter `02d6`. Which WC2 call has which
role is I1's.

The render step `+05631`/`+056C8` counts the draw divider `DS:00B2`/`00B4` (D31) and the
draw counter `DS:43C5`. It calls the per-slot geometry `+0DE57` (CD32 `E:2a086`), the
draw list `+0E7E1` (`E:2c9b6`) and the draw pass `+0E902` (`E:2ca3e`). Around the draw
pass it sets slot 0's class to 0 and back to 12 when `DS:7D52` is set and `DS:7012` = 1.
Like WC1's renderer, it writes the arrays it draws from.

Object slots (DERIVED from their users):

| What | Where | Note |
|---|---|---|
| Positions | `DS:56FE`, 12-byte entries (3 longs) | 70 slots, INFERRED from the spacing up to the velocities |
| Velocities | `DS:5A46`, 12-byte entries | the KPS readout's length `+08146`; changed by vector add `R:0BD7:0561` at `+0D966`, `+0DC44` |
| Classes | `DS:64AA`, a word a slot | 12 is the player (as WC1's type 12) |

The world moves one fixed step a pass: 200 kps is 20 km a pass (speed-plan §1, MEASURED
at m4). No reader of the 60 Hz tick counters `DS:D130`/`D134` is in the motion path
(INFERRED).

## Steps

Each step has a gate, as WC1's phases did. A step's work is committed only after the
previous gate passes. I-numbers are this plan's. The WC1 phase or item each step repeats
is named in its heading.

### I0. Owner decisions (before I4)

Decided (owner, 2026-12-12): [design.md](design.md) D32, every proposal below as written,
with item 4 for all of I4–I7 at once (each seam reported as it lands).

1. **Design D, as WC1's.** A 10 Hz world from an accumulator with bounded catch-up (four
   ticks). The player's orientation and translation advance per field from a
   field-stamped input history. Other objects are extrapolated along their predicted
   heading. Renderer copies are kept apart from the authoritative state.
2. **The world clock.** WC1 counts fields against its 10 Hz. WC2 can use the game's own
   60 Hz timer with `DS:00B6` as the period. Its Alt+keypad frame duration then becomes
   the world speed, as WC1's world speed option (10, 12, 15, 20 ticks a second).
3. **The switch.** A launch option (`ReadArgs` keyword and tooltype). Off is the
   original pass. Also: which setting is the default (WC1: enhanced on).
4. **The seams** listed under each step, authorized together per step.

### I1. Flight windows, time model and state map (WC1 phase 7)

1. Windows on the existing fixtures: m5f (the Nav 1 fight) and quiet flight
   (`tools/perf_flight.py`), at D27's 6 ticks. `KEYS` tapes for held fire, held turn,
   afterburner, braking, pause, a comms message and autopilot, as WC1's
   firing/turning/afterburner/pause set.
2. The pass and the world wrapper MEASURED on m5f by a call trace: the call order, which
   call is housekeeping, lifecycle, world work, camera and encounters. Find the position
   integration (position += velocity), the basis arrays, the rotation routines and the
   basis rebuild (WC1's `E:2acb2/2acf2/2ad32`, `E:2bb30`), and the acceleration solver
   (WC1 `E:7f78–8078`, entries `807a` and `80b6`). Use `tools/wc1_counterparts.py` where
   PC WC1 matches, and read the code where it does not.
3. State map, WC1's list: player (position, basis, velocity, set and actual speed,
   afterburner, energy, shields, armour), other ships, AI, projectiles and missiles,
   locks and targeting, comms video and message timers, cockpit animation, explosions,
   RNG, mission clock, autopilot, landing. Give each item's writers and cadence: per pass,
   per 60 Hz tick, or modal.
4. Confirm the time model: one world step a pass, and no tick-counter reader in the
   motion path. Watch `DS:D130`/`D134` readers on m5f to MEASURE what is now INFERRED.

Gate: `docs/flight-timing.md` (the map, the anchors, the marks), the trace tool committed,
the motion integrator and solver located.

### I2. Frame-rate dependency audit (WC1 phase 7b)

1. Inventory from the world wrapper `+04168`: every call and every dispatch-table entry
   (the decoded flow, `annotations/tables.csv`, `indirect.csv`), each clock listed. A
   clock is a once-a-pass counter, a countdown set in passes, an increment with no
   carried fraction, a sampled threshold (overshoot, tunnelling), an RNG draw a pass, a
   byte counter, or an input edge. `tools/timing_inventory.py`. An unclassified indirect
   transfer fails it.
2. `docs/framerate-audit.md` with WC1's FR-01–FR-23 as the template, keeping its IDs
   where the concept is the same. Add WC2's own items: the 60 Hz tick readers (input
   repeat, timed callbacks), the draw counter `DS:43C5`'s readers (WC1 FR-15), drawing's
   RNG draws, the comms branch `DS:8FCB`, effect starts a pass (`sfx_start`), the divider
   `DS:00B4`, the MFD and VDU animations.
3. Reproduce each item natively: the original x86 routines on Unicorn from a reference
   RAM dump (the compute-oracle harness), with controlled state, at four steady step rates
   and a rate change both ways. Each check first asserts the defect, then flips to equal
   elapsed-time outcomes when its fix lands. Plants: rejecting negative controls.
4. Per item, the possible policies (fixed sub-clock, elapsed countdown with carry, scaled
   step with carry, presentation only) and D's cost.

Gate: every inventory entry reached, all FR items reproduced or closed with their scope,
the plants caught.

### I3. Design price (WC1 phase 8)

D is the owner's (D27, I0). Price it on the 68030 model: the world wrapper's inclusive
cost a pass in the fight (meter and profile), the render remainder, the picture rate
left, and the FR items D must close.

Gate: the I0 rows recorded by the owner.

### I4. Decoupled simulation (WC1 phase 9)

1. **Scheduler.** One row over the pass body, with continuation exits to the input, the
   world wrapper, the draw and the tail, and re-entries after each. Due world ticks come
   from the I0 clock: zero to four a pass, the rest dropped and counted in the diagnostic
   build. One draw a pass. The limiter is not called (B1 below) and the divider stays 1.
2. **Input per tick.** A field-stamped input history recorded where the keyboard and
   joystick are already read (the VERTB server, the field task), a 64-record ring, edges
   preserved. One-shot commands run exactly once. Held controls apply on every tick they
   cover.
3. **Player orientation per field.** A control preview with no side effects (fire goes
   only to committed ticks), signed fractional angle carry, the native axis order, one
   world ramp commit, no duplicate rotation (FR-02). Built in from the start, from WC1's
   later fixes:
   - the basis retained in Q14 and published to the native Q8 once a field ("Smooth player
     steering precision");
   - actions −1, 1 and 3 all previewed ("Afterburner prediction continuity");
   - the steering ramps cleared at flight entry and exit ("Player control state across
     flights").
   As built (flight-timing.md "The player's view between steps"): the world keeps its
   own rotation, because its Q8 rounding sets the player's turn rate (a step of 1 turns
   0.59–1.00 degrees, MEASURED), and each picture draws a copy of the basis turned by the
   elapsed fraction of the next step, whose steps the guest's rate map gives after the
   steering preview (D33: the guest's keyboard steering for each key the next input's key
   read will post an event for, from the key state now, on saved state; MEASURED equal to
   the original input's ramps in 468 cases). WC1's field-stamped input history has no
   counterpart: WC2's keys reach input through its own event ring, which keeps them for
   the next step. Not previewed: releases, the mouse and the joystick. Owned with no action
   (`6752` = −1) or the burner's 1, which the guest's rate map, rotation and steering
   treat as none (MEASURED); the brake sets no action (MEASURED: WC1's action 3 has no
   counterpart). Other actions keep the world's pictures. The WC1 ramp-reset fix
   has no counterpart (no state of the port's own carries across flights).
4. **Owners for the draw-coupled clocks** (from I2): emission by the world counter's
   modulo, message durations per world tick, cockpit indicators by elapsed ticks, and
   drawing's RNG saved and restored around a private visual seed.
   As built (flight-timing.md "The draw-coupled clocks"): the draw counter `43C5`
   counted by world steps (every reader of it the step's, emission's modulo four
   included); the message expiry, the random subsystem faults (WC1's fault and repair
   polling) and the nav refresh run once a step; the cockpit's toggles, counts and the
   comms portrait's sequence and frame advance on a step's first picture only; the draw
   and the tail run on their own copies of the three generators. The render's world work
   (W-01, `+47127`) stays a picture until I5.3, its engine flames (`+2E032`) until I5.4.
5. **Modal states rebase without catch-up:** pause, comms, autopilot, landing, ejection,
   view changes. A shared reset at every rebase invalidates all prediction state ("Prediction
   state at scene boundaries").
   As built (flight-timing.md "Modal states"): the game's modal loops (the pause's key wait,
   the autopilot's fly-by) run inside its input call, so an input call longer than a frame
   duration rebases the clock where it returns, its time dropped, with no catch-up; comms
   is no loop; landing and ejection leave the flight loop. Every rebase goes through one
   function whose count is the prediction state's generation (I5's snapshots are valid in
   one generation only). Nothing carries across pictures before I5, so there is nothing
   else to reset yet.

Acceptance (WC1's):
- Completed world time within ±1% of nominal for normal, slowed and one-field render
  schedules.
- Pause rebases with no catch-up.
- Identical input gives matched state at equal world ticks (owner, 2026-12-15, after I4.4's
  private draw seeds): against the original's pass (`ORIGINALFRAMES`, the pass the host
  lockstep holds to the original under DOSBox-X at 6 ticks a frame) for positions,
  velocities, classes, actions, energy, shields, armour and targets, its residuals
  recorded; the gameplay RNG and every slot between the port's own schedules (WC1's
  method), whose differences are W-01's world work a picture until I5.3. The draw's
  private seeds take the original's draw draws out of the world's sequence, so the RNG
  is not compared with the original's. `tools/flight_state_check.py`.
- The host lockstep with the option off passes on the milestones the seams' code reaches.

I4's gate as measured (2026-12-15, flight-timing.md "I4's gate"): the clock's schedules
within one step of nominal (`tests/test_flight_clock.py`) and the fixtures' world at
0.99–1.0 steps for each step due; the pause rebased with no catch-up (I4.5); over 400
ticks of the fight with fire held, the two schedules' gameplay RNG and strict slots
equal and their residual W-01's; against the original's pass, the RNG from tick 10 and
two ships' state from 360, recorded; the host lockstep with the option off passing on
m1b–m6 (`make check-run`; m1's known end check, open-work 41, is no flight milestone).

### I5. Renderer-only prediction (WC1 phase 10)

1. **Snapshot** at the world wrapper's exit (after `DS:43C3`'s count): poses,
   velocities, classes, models, lifetimes, angular steps, actions.
2. **Staging** before the draw:
   - position + trunc(velocity × fraction / rate), with signed quotient/remainder
     splitting;
   - other objects' rotation by the guest's rotation routines with scaled angular steps,
     and the guest's basis rebuild;
   - the camera rebuilt from the staged player pose.
3. **Restore** after the draw, exactly, before input and world work:
   - per-slot records for the occupied slots and camera slots, with a mask (WC1 D2's form);
   - whatever the draw path allocates or changes in slots, the class write around the
     draw pass included;
   - geometry `+0DE57` rebuilt from the restored poses, so predicted ranges never reach
     targeting.
4. **Cuts:** first snapshot, rebase, view change, class, model or action change,
   lifetime reload, a jump (four prior displacements plus 100 km on an axis), overflow. A
   player jump suppresses the view's prediction. Constructor-certified births ("Cannon
   spawn") are built in.
5. **Draw-side work moved to the world tick** when the draw path does world work (WC1:
   debris regeneration, engine flames, hazard field maintenance; I2 lists WC2's).

WC2's form (2026-12-15; DERIVED from the listing and `tools/call_tree.py` unless marked):

- The draw's outputs read outside it are the per-slot projection arrays (`2 × slot` plus
  `4768` screen x or `8001h` off screen, `47F4` y, `4880`, and the long at `4A24`), read by
  the world (lifecycle `+47548`, class dispatch `+4813C`, pilot `+48706`, targeting
  `+4156E`) and by input's shared routines. Every writer of them in the draw is in the
  geometry `+0DE57`'s closure except the allocations of W-01 (`+47127`) and of the engine
  flames (`+2E032`, class 7, which the geometry skips); the draw pass's `490C`/`4998`
  and the draw list's `0B71`–`0BB4`, `122A`–`127D` have no reader outside the draw. On
  m5f's world snapshot (Unicorn, `tools/guest_call.py`), the world step then the geometry
  alone (`callf 0BD7:20E7`, no arguments, no RNG in its closure) leaves `4768`, `47F4`,
  `4880` and `4A24` equal to the world step then the whole draw on every slot (MEASURED).
  I4.3's turned view already feeds these arrays from a staged camera.
- The engine flames are WC1's class-7 attachments (`E:2914c`): the render's `+2E032`
  (`1764:00CA`) allocates them in free slots through the constructor `+2A57C` for the ships
  on screen, `+2E265` (`1764:0070`) walks them. MEASURED (Unicorn, m5f's world snapshot): a
  draw turned toward ship slot 1 put class 7, model `2Bh`, lifetime 5 in free slot 13, with
  slot 69's basis as scratch. Under the scheduler every picture allocates them, extra ones
  too, into gameplay slots.
- Each world step passes the `flight_draw` row (`+05999`) after its world call, held
  passes included: the snapshot point (WC1's common world exit).
- The other objects' axis rotations are `0BD7:11AF`, `11E0`, `1211` (`+0CF1F`, `+0CF50`,
  `+0CF81`), each `(angle, slot)`, called by `+47C06` in that order for `60D6[]`, `6162[]`,
  `61EE[]`, each followed by the damping `0BD7:20AB`, which the staging leaves out.

Steps:

- **I5.1 Geometry for the world.** Before the next input after a picture drawn from a
  staged pose (I4.3's turned view or a prediction), the geometry guest call on the restored
  state, and at the loop's exit; none after a picture drawn from the world's own state.
  Check: Unicorn, a staged draw then the rebuild leaves the world-read arrays equal to the
  unstaged draw's; a plant leaving the rebuild out is caught.
  As built: `src/runtime/flight_predict.c` (`rt_flight_geometry`, `entries.csv` row for
  `+0DE57`), called from the `flight_input` and `flight_world` rows on a step (the loop
  skips input when `8FCB` or `7D52` is set) and from `flight_leave`, after a picture whose
  view copy was drawn (`rt_flight_stale`, set by `view_restore`).
  `tests/test_flight_geometry.py` (`make t-flight-geometry`, plants `t-sab-flight-geometry`):
  from m5f's world snapshot, a draw with the player's basis turned by the guest's yaw
  (60 steps, bringing ship slot 1 on screen), the basis and camera slot put back and the
  rebuild run leaves `4768`, `47F4`, `4880`, `4A24` of the 28 occupied slots outside 40–54
  equal to the unturned draw's (the turned draw changed screen x of slots 1 and 10); the
  rebuild left out, or run before the restore, is caught (MEASURED).
- **I5.2 Snapshot and cuts** at each step's `flight_draw` row, after the step's work: per
  slot class, model, lifetime, action and pose, WC1's rules (a first snapshot or another
  rebase generation, a view change, a changed class, model or action, a lifetime reload, a
  jump of more than four prior displacements plus 25,600 (100 km in 8 fraction bits), an
  overflow). Unit check on the rules, plants per rule.
  As built: `src/runtime/flight_predict_math.c` (`flight_continues`, `flight_scale`, pure,
  host-compiled), the snapshot `rt_flight_snapshot` at the end of the step's work
  (`flight_tick.c`), history dropped at `flight_leave`. WC1's later "Afterburner prediction
  continuity" built in: actions −1 and 1 (WC1's −1, 1, 3; WC2's brake sets none) do not
  cut. `tests/test_flight_predict.py` (`make t-flight-predict`, plants
  `t-sab-flight-predict`): the scale exact against an independent oracle over 21,000+
  cases with the longword extremes, the rules over 4,041 cases on both sides of every bound
  (608 continue); 11 of 11 plants caught. Fight scene, 68030 (MEASURED): a snapshot each of
  42 steps, 812 of 979 occupied slot-steps continue; over the flight's 335 steps the cuts
  fall on classes 3 (1,008), 4 (465, W-01's recycled effect slots), 2 (14), 12 (10) and
  14 (1).
- **I5.3 W-01 to the step** (WC1's `timing_scene_tick`: "project authoritative geometry
  then run its native routine with the private rendering RNG"): in the step's work, after
  the `43C5` count and in the original's order before the messages, the geometry on the
  world's own state, then the effect slots' work (`1850:0025`, `+47127`) on its own
  generator states (as built: on the pictures' states its spawns followed the picture
  count); the render's call skipped in the scheduled draw (a row, as I4.4's), so a picture
  draws the step's result. Before the restore below, since a picture's restore would
  otherwise take back W-01's lasting work (MEASURED need: the constructor `+2A57C`'s static
  closure writes about 100 per-slot arrays, so the restore cannot be narrowed to the
  flames' fields by reading the code). Check: Unicorn, the step's W-01 equals the
  original draw's on the same state and seeds; the fight's effect slots against I4's gate.
- **I5.4 Translation and restore:** position + trunc(velocity × debt / period) with the
  split quotient, for the predictable slots that move by their velocity (classes 4 and up,
  DERIVED from the per-slot loop), the player's slot included (its jump cuts every slot's);
  the camera slot refreshed by the world's camera call; before the draw the per-slot state
  saved whole (WC1 phase 10's bulk save of poses, allocation metadata and projection
  fields), put back exactly after the pass tail, which takes back the staged poses and
  the engine flames (no picture keeps a flame or takes a free gameplay slot: WC1's
  flames, W-09). As built, the restore first: `46DC`–`67DD` and the spawn stamps `C432`
  (MEASURED: every slot byte a picture writes); its gate exposed I4.2's catch-up input (a
  held key read as up on a step a field after the previous one), fixed by a typematic
  repeat once a step (`plat_key_step`).
- **I5.5 Rotation** of the other predictable slots by trunc(step × debt / period) through
  the guest's axis rotations (the basis rebuild kept).
- **I5.6 Gate** below.

Acceptance: 120 consecutive staged pictures from each of two captures (held fire, held
turn):
- every prediction equals an independent signed computation;
- every saved range is restored exactly;
- within a tick the authoritative state does not change;
- projected coordinates move between ticks;
- next-tick forecast error is measured;
- plants: a corrupted restore and a corrupted prediction are each caught.

### I6. Frame-rate recovery (WC1 phase 11b)

Every item reports end-to-end pictures a second and the fields-a-picture histogram on
the 68030 model.

- **A1.** Frame instrument: a field-stamped ledger of presents (field, line, buffer,
  target field, consumed field, residual debt, prediction numerator) kept by the
  platform and saved after the run. `tools/frame_report.py`. This is P7.12's recorder,
  built here.
- **A3.** Baseline with the option on.
- **B1.** Enhanced flight calls neither the limiter's start nor its wait. The original
  keeps both.
- **B2.** Present without idling: the main thread queues the finished frame and goes on.
  It waits only to reuse a buffer not yet shown. The field task presents (D9), adapting
  WC1's request/acknowledge.
- **B3.** Two buffers, no triple buffering.
- **C1.** Predict to the queued picture's display field:
  - target = current field + 1 + pending;
  - numerator = residual debt + 10 × (target − consumed);
  - bound one tick plus two fields;
  - checked by `display_time_check.py`, which rejects a wrong fraction and a wrong target.
- **C2.** Player translation per field: the guest's acceleration solver scaled per field
  with a signed remainder per axis. It is taken out of the world's motion step and
  committed every field. Fuel, actions and timers stay on the tick. Oracle: the solver run
  at 10 Hz, with WC1's tolerance table (5% of the speed envelope, 10% of two seconds'
  travel, exact fuel).
- **C3.** Heading-aware extrapolation: a ship's velocity is predicted with the guest
  thrust solver toward the predicted heading. Eligible: ship slots in stable actions
  −1, 1 and 3. Projectiles and effects keep constant velocity.
- **C4.** Displayed intervals separated from internal work. Gate: median = p95 = one
  field in steady flight.
- **D1, D2.** Profile, then the prediction overhead: per-slot saves, and skipping the
  redundant geometry rebuild while keeping its range-history copy. WC1's D3–D5 are
  rendering costs; WC2's are P7's own items (the changed-block c2p, the composition).
- **E.** The owner's play-test and the owner's bar for the fight.

### I7. Scene fixes (WC1's after 11b)

Each was a real defect in WC1. Check each in WC2: reproduce it first (a capture or native
check that fails on the build before the fix), then fix it, then plant. Those not built
in by I4–I6:

- player cannon bolts drawn over the completed step, two fields late ("Player cannon
  muzzle presentation"), and their near plane;
- hazard fields (asteroids, mines) maintained once a world tick; swept cannon contacts
  with field objects;
- explosion size sampled between script steps, with the receding-scale hold ("Explosion
  size sampling");
- exhaust attachments at render cadence;
- external cameras: sample the camera's endpoints and never run the camera dispatcher a
  picture ("External flight camera presentation");
- autopilot fly-by through the scheduler ("Waypoint autopilot fly-by");
- WC2's launch, landing, ejection, death and cutscene clocks, each on its own owner
  (WC1: launch, cockpit death reaction, ejection, carrier return);
- waypoint marker layering.

## Where it goes

An open-work item names I0–I7 with this file as its plan. P7 step 13 points here.
I1–I3 are desk work and measurement. Their docs and tools can be committed before the
owner's I0 rows. I4 needs them.
