# Flight timing: the pass, the world step and the state it moves

Interpolation-plan I1 (open-work 52, D32), the counterpart of the Wing Commander project's
phase 7. Addresses are WC2's image offsets (`WC2.EXE+x`, as the profile names them; the
VROOMM overlays after the root at file offset minus the MZ header, `O:stub+off` beside
them). WC1's are that project's: PC WC1 from `make compare` (`tools/wc1_counterparts.py`),
CD32 `E:` hunk 0. Evidence: MEASURED (a run), DERIVED (the code read), INFERRED.

Tools: `tools/call_tree.py` (static call tree and DS operands from the decoded listing),
`tools/flight_probes.py` (the pass's parts and any sites probed under the instrumented
DOSBox-X, `tools/pc_run.py --probes`), `tools/flight_writers.py` (the original's world step on Unicorn from a reference
snapshot, every write into watched state by its instruction), `tools/guest_call.py` (one of
the original's routines called on Unicorn from such a snapshot, with controlled state).

The snapshot (`tmp/pc-runs/i1-m5f-world/trace/snap-m5f-0`, with its EMS pages: the
reference patch `dosbox-x-wc2-ems-snapshot.patch`) is m5f's route with a snapshot at the
world wrapper's 200th entry: `tools/pc_run.py i1-m5f-world --time-limit 2400 --snapshots
m5f-0@WC2.EXE+04168#200 --exit-after m5f-0 --services --polls build/gen/poll-points.csv
--launch "WC2 Origin -k s1 m0 l" --stage ref/WING2/GAMEDAT/STARTGLB.000=GAMEDAT/TEMPGLOB.000
--key-hold 120000 --keys WC2.EXE+813c#1=mx+0,WC2.EXE+fd10#616=a*1500000,WC2.EXE+fd10#600=backspace`.

## The pass (MEASURED, m5f, 331 passes, `tools/flight_probes.py`)

The flight session's loop `+05943`–`+059AC`, while `DS:00B0` = 0. 329 of 331 passes run,
in this order (the entries probed):

| Order | Call | Role |
|---|---|---|
| 1 | `+10642` (`callf 1063:0012`) | Limiter start: records the 60 Hz tick |
| 2 | `+04C58` | Input and commands; −1 ends the flight |
| 3 | `+04168` | World wrapper |
| 4 | `+05739` | Draw: render `+05631` (geometry `+0DE57`, draw list `+0E7E1`, draw pass `+0E902`), then `+040A1`, `+0577A` |
| 5 | `+0BB84` (`callf 073C:47C4`) | Pass tail |
| 6 | `+10636` (`callf 1063:0006`) | Limiter wait |

The other two: the flight's first pass (an extra `+4600E` before the world), and one pass
whose input call ran the world wrapper and the draw 120 times itself: the autopilot's
fly-by (`A` pressed, the key tape's `a*1500000`), a modal loop inside input with its own
world and draw (interpolation-plan I7, WC1's "Waypoint autopilot fly-by").

The pass's time model (MEASURED): one world step a pass, and no game code reads the 60 Hz
counters `DS:D130`–`D137` in the world step or the draw. All 157 instructions of the
listing that name them were probed over the 331 passes (`tools/flight_probes.py --ticks`): inside the world step and the draw only the
timer interrupt's own counting (`+0FD70`–`+0FD7C`, IRQ0 arriving there, 20 and 420 times);
inside input `+0FC68`, `+10359`, `+106D9`, `+10724`, `+10741`, `+10765` once a pass each and
`+10009` three times (its key repeat and timed callbacks: I2); the limiter's start
(`+10650`) and its wait (`+1063A`, about 230,000 reads a pass); the rest never.

## The world wrapper `+04168` (DERIVED; roles INFERRED by the CD32's order)

| Call | PC WC1 | CD32 root `E:02a8` | Role |
|---|---|---|---|
| `+0421D` | `R:03BE:07DE` 0.860 | services `0260` | reads the update counter `DS:43C3` (`test 1Fh`, `test 0Fh`), writes `7D9A`–`7DA3`, `B175`–`B17E` |
| `+4744B` (`O:1850+14BB`) | — | collision, lifecycle `76e4` | a switch on the class (`64AA[]`) |
| `+47A2A` (`O:1850+1A9A`) | — (0.507) | object processing `7b4e` | the per-slot loop below |
| `+4600E` (`O:1850+007E`) | `O:112A+008D` 0.744 | camera `680e` | a switch on `DS:9389` (the view) |
| `+06988` (when `DS:8FCB` = 0) | `R:06AC:0587` 0.816 | encounters `1568` | `test 43C3, 0Fh` |
| `inc DS:43C3` (`+04192`) | | update counter `02d6` | |

`+47A2A` is entered only while the flight goes on (after `+4744B`).

### The per-slot loop `+47A2A` (DERIVED)

Slots 0 to 66 (`cmp si, 42h`), by class `DS:64AA[]`:

- class 0 (empty): when `DS:8FCB` = 0 and `6752[]` = 9, `1830:0052`;
- class 1: `17DB:00AC`; classes 2 and 3: nothing;
- class 4 and above: the class dispatch `+48109` (`O:1850+2179`, WC1 `O:112A+1E7B` 0.715),
  then:
  - `DS:8FCB` ≠ 0: position += velocity directly (`+47AFA`), and slots below 10
    `0BD7:10C6`;
  - `DS:8FCB` = 0, class 8 and above: the class motion `+482E9` (`O:1850+2359`, WC1
    `O:112A+209D` 0.796; a table on class 8–14 at `cs:2CC5`), the rotation `+47C06`, the
    pilot `+48C63` for the player or when `DS:7D52` is set (else `1836:0039` in view 4),
    class 12 with `9129[]`: `1836:005C`; slots below 10 of class 11 and above: `1830:0052`
    or `1764:0197`; view 4 checks; then the motion `+47C91`; class 12 and above:
    `1764:008E`, `1764:00ED`, `1764:0039`.

`DS:8FCB` ≠ 0 is the pass's other branch (the `183F`/`1830` overlays at `+0594C`); which
scene it is (a cinematic flight, a comms video) is I2's.

## The motion (DERIVED; the CD32's seams by counterpart)

| WC2 | PC WC1 | CD32 | What |
|---|---|---|---|
| `+47C91` (`O:1850+1D01`) | `O:112A+19E0` 0.935 | acceleration and integration `7f78–80e0` | per slot: the acceleration toward the set speed (`5FBE[]`, `5FC0[]`, `14E6[]` by model `4B3C[]`), velocity += acceleration (`+47F77`), the player's velocity copied to `DS:469A`, position += velocity (`+47FB5`) |
| `+47F77` `callf 0BD7:0561` | | velocity add `807a` | the velocity seam |
| `+47FB5` `callf 0BD7:0561` | | position add `80b6` | the position seam |
| `0BD7:0561` = `+0C2D1` | `O:110B+04DA` 0.923 | | the 3-long vector add |
| `+47C06` (`O:1850+1C76`) | `O:112A+1955` exact | complete angular update `7c86` | per slot: the rotations by the angular steps `60D6[]`, `6162[]`, `61EE[]` |
| `+0CF1F`, `+0CF50`, `+0CF81` (`0BD7:11AF/11E0/1211`) | `O:110B+124F`… exact | rotations `2acb2/2acf2/2ad32` | rotate the basis (`+0C840`: sine, cosine and nine multiplies) then rebuild it (`+0CE36`) |
| `+0CE36` | | basis rebuild `2bb30` | cross products `+0C68D`, normalise `+0C74E` |
| `+0DE1B` (`0BD7:20AB`) | `O:110B+21D3` identical | angular damping | after each axis |
| `+0D96F` (`0BD7:1BFF`) | `O:110B+1D32` 0.915 | the pilot's steering | from the class motion (`+48588`, `+486C9`): angular steps `60D6/6162/61EE[]` toward a target, then `+0DC44` a velocity add, `1764:00BB` for class 12 |

The maths behind them are D28's natives (`+0E9B4` divide, `+0EA42` multiply, sine and
cosine `+0EAB1`, `+0EB0D`). WC1's prediction calls the same routines through its seams
(I5); here they are the guest's, called through continuation exits.

## State (I1.3)

The world step's writes, MEASURED: `tools/flight_writers.py --all-ds --root-frames 2` on a
reference snapshot at the world wrapper's entry (m5f, the 200th pass; 89,953 instructions
to its return, 4 INT 67h served from the snapshot's EMS pages), grouped by the wrapper's
call and that call's own call:

| Writer | DS ranges written | State |
|---|---|---|
| `+0417C` > `+47BD8` the motion | `56FE`–`5745`, `5A46`–`5A8D`, `57BE`–`57ED`, `58DE`–`593D`, `469A`, `67A3`, `67A6` | positions (only `+47FB5`'s add, the 18 occupied slots), velocities (only `+47F77`'s add, slots 0–5), the player's velocity copy |
| `+0417C` > `+47B2E` the rotation | `4D3E`–`4D49`, `5086`–`5091`, `53CE`–`53D9`, `60DA`, `6166` | the three basis vectors (slot 2 here), arrays at `4D26`, `506E`, `53B6` (70 slots of 12 bytes, 348h apart, as are the positions `56FE` and velocities `5A46` after them); angular steps |
| `+0417C` > `+47B51` the pilot | `0AB0`, `0B12` (the shift-register generator's state), `0E8C`–`0E95`, `43F8`–`440B`, `4D32`…, `5FC2`–`5FD5`, `6574`…, `661E`… | AI steering and its scratch |
| `+0417C` > `+47B26` the class motion | `10B2`, `43EC`–`43F7`, `63D8`–`63DD`, `63E8` | |
| `+0417C` > `+47B9A`, `+47BAD`, `+47BE9`, `+47BEF`, `+47BF5` | `8FCD`, `A919`–`A91C`, `CCAE`–`CCBF`; `6166`, `6636`; `6686`, `668A`; `677A`–`678D`; `66FC`, `6700` | the flight recorder (`CCAE`), per-class work |
| `+0417C` itself | `CCAC` | the loop's pass counter |
| `+04170` lifecycle (`+474F7`, `+47717`, `+47821`, own) | `5D92`–`5DB5`, `5EF1`, `67A2`–`67A7`, `70D0`–`70D9`, `70FE`, `C9B2`–`C9BB` | lifetimes `5D8E[]` (−1 permanent), timers |
| `+04181` the camera (`+46619`, `+469A0`, `+4662C`) | `504A`–`5055`, `5392`–`539D`, `56DA`–`56E5`, `5A22`–`5A2D`, `5D6A`–`5D75` | the camera slot's pose (basis, position, velocity at slot 66 or 67) |
| `+0416B` services (`+042A9`) | `BD80`–`BD9F` | |
| the wrapper `+04192` | `43C3` | the update counter |

Per slot (70 slots of which the loop moves 67, DERIVED):

| State | Where | Writers | Cadence |
|---|---|---|---|
| Position | `56FE`, 3 longs, 8 fraction bits | `+47FB5` (MEASURED), `+47AFA` (`8FCB` ≠ 0, DERIVED) | world step |
| Velocity | `5A46`, 3 longs | `+47F77` (MEASURED); `+0DC44` (pilot), `+489F8`, `+48B72` (class motion) DERIVED | world step |
| Basis | `4D26`, `506E`, `53B6`, 3 longs each, 8 fraction bits (slot 0 MEASURED: `tools/guest_call.py` on the rotation) | the rotation `+47C06` (MEASURED) | world step |
| Class | `64AA`, word | lifecycle (DERIVED) | world step |
| Model | `4B3C`, byte | | |
| Angular steps | `60D6`, `6162`, `61EE`, words | the rotation's damping, the pilot `+0D96F`, input (DERIVED) | world step |
| Action | `6752`, word | the motion `+47C91` | world step |
| Lifetime | `5D8E`, word, −1 permanent | lifecycle `+4743B` | world step |

Global: the update counter `DS:43C3` (the world wrapper), the draw counter `DS:43C5`
(the render step `+056D8`), `CCAC`/`CD40` (the loop's two counters, compared at
`+0595A`: the comms branch), the player's velocity copy `469A`, the view `9389`.
Readers of the update counter's low bits (the draw-coupled and modulo clocks): `+0426A`
(`1Fh`), `+0427E`, `+068B0`, `+06945` (`0Fh`), the geometry's `+0E1DB` (adds it); of the
draw counter: `+07B84`, `+0A8CC`, `+0AE26`, `+0B6C3`–`+0B780` (the `073C` overlay), `+2896F`.
These are I2's inventory's first entries.

WC1's list still to name (I2 classifies their writers): set and actual speed, afterburner,
energy, shields, armour, AI, projectiles and missiles, locks, comms timers, cockpit
animation, explosions, the RNG, the mission clock, autopilot, landing.

## Windows

`tools/perf_flight.py --scene` at D27's 6 ticks. From the Nav 1 fight's mark, the control
held across the window and the profile (`*400` fields) or pressed once: `fire` (Space),
`turn` (left), `burner` (Tab), `brake` (Backspace), `pause` (P), `comms` (C, then 1);
`autopilot` (A from quiet flight: the fly-by). The key script takes its next step only
after a held key's release, so the hold starts after the mark (a 3000-field hold before
it moved the mark past the mission's end: no window, MEASURED).
MEASURED on the 68030 model (40 frames, no profile, 2026-12-12): every scene reaches its
window, frames at a 100 ms median (D31); `fire` draws 11–25 objects a frame against the
fight's 9–13 (the bolts) and `turn` 0–15 (the view sweeps): their controls act. `burner`,
`brake`, `pause` and `comms` draw as the fight (9–13): their effect needs a state read
(the player's speed `5A46`, the pause and comms states), I2's.

## Price (I3, MEASURED)

The fight fixture on the 68030 model (`tools/perf_flight.py --scene fight --keep-capture`,
the frame duration 6, build `cb87ece`): 100 ms a picture (59 intervals, all drawn), 100
fields profiled, 20 passes, 100,986,796 cycle units (`tools/profile_tree.py`, inclusive a
call):

| Part | Cycle units a pass | ms |
|---|---|---|
| draw `+05739`: render `+05631` 897,820 (geometry `+0DE57` 460,013, draw pass `+0E902` 196,239), composition `+040A1` 496,732, present 223,600 | 1,551,450 | 30.7 |
| world wrapper `+04168` (pilot `+48C63` 4 calls, 190,316) | 509,883 | 10.1 |
| tail `+0BB84` | 485,738 | 9.6 |
| input `+04C58` (the tick reader `+106CD` 236,668) | 245,216 | 4.9 |
| limiter wait `+10636` (idle) | 1,361,202 | 27.0 |
| interrupts (`rt_int`, the music among them), the whole window | 6.24% | |

The pass is busy about 73 ms of its 100. Under D (DERIVED from these): ten world steps a
second (input and world, 0.76M each) take 7.55M of the 50.5M cycle units a second, the
interrupts 3.15M; at 2.04M a picture (draw and tail) about 19 pictures a second remain,
before I6's work (the tail's display work, the composition and present are its targets).

## The scheduler (I4.1, D32)

Seven `annotations/hle.csv` rows around the pass (`flight_pass` at the limiter start
`+05943`, `flight_input` `+0597B`, `flight_world` `+0598E`, `flight_draw` `+05999`,
`flight_tail` `+0599D`, `flight_wait` `+059A2`, `flight_leave` at the loop exit `+059AE`),
the clock `src/runtime/flight_clock.c`. Each pass reads the 60 Hz count `DS:D130h` and the
frame duration `DS:00B6h`; a world step is due per frame duration of counts, at most four
a picture (held passes run input and the world with no draw or tail), the rest dropped; a
gap over 60 counts drops its steps and rebases (no catch-up). The limiter is not run. The
option `ORIGINALFRAMES` (ReadArgs and tooltype) gives the original pass: every row then runs
the guest code, the host lockstep's case. Unit check `tests/test_flight_clock.py`
(`make t-flight-clock`, its plants `t-sab-flight-clock`).

The fight fixture on the 68030 model with the scheduler (MEASURED, `tools/perf_flight.py
--scene fight`, the clock read from the window's second frame): the frame duration 6 on
every pass, 39 steps run over 239 counts (0.979 of the 39.8 due: the window's one-step
quantisation), the 60 Hz count at 60.35 Hz of PAL fields; pictures at a 60 ms median
(68 ms mean, 40–120 ms), from the original's 100 ms. A 120-pass trace of the clock's
arguments showed the frame duration 6 throughout and the steps exactly the due ones. One
earlier run of the same fixture read 12.0 Hz (49 steps over 246 counts), before the period
was recorded; not reproduced in the two runs since; the fixture now prints the frame
duration at both ends of its window.

The route's autopilot (`a`, before the window mark) runs its own world-and-draw loop inside
input, about 300 counts without a pass: the clock drops those steps (since I4.5 as a
modal loop: "Modal states").

## Input per step (I4.2)

Input runs once per world step: the scheduler lets the input call run only on a pass
with a step, and a held pass (a step past the first of a batch) runs input and the world
again, so input and the world run in step as in the original (one input a step). MEASURED
in the fight fixture (`tools/perf_flight.py --scene fight`, gdb at `R_04C58` and `R_04168`
from the window's second frame): input 39 runs and the world 39 over the clock's 39 steps,
against 58 pictures. Keys pressed between steps wait in the game's own event ring
(`+0FC21`, read by input) and the BIOS buffer, as on the PC (DERIVED); the keypad code
`43C0` comes from that read each input.

A held key reaches input as the keyboard's typematic repeats (the port's PC defaults: 500
ms, then 10.9 a second, `src/platform/amiga/Input.cpp`): input reads fire as held only when
a make arrived since its last call (`43C0` = `39h`; `B9h` when none: `+048A0`–`+048BC`,
DERIVED). On the PC the repeats fall between the original's steps (100 ms apart); a
catch-up step run a field or two after the previous one saw none and read held fire as up
(MEASURED, fire scene, 68030: `43C0` `B9h` at steps 1–2 fields after the one before, the
gun's refire `66F8` a step late and the player's shots parting from the 68040 run at tick
283). Before each step's input the `flight_input` row calls `plat_key_step`: a key held
past its delay that has not repeated since the previous step's input repeats once, the
cadence going on from it (WC1: "Catch-up samples current held state"). Checks:
`tests/test_amiga_input.py` (its step repeat, three plants); I4's gate below (fire scene,
MEASURED: 19 step repeats at 68030 and 18 at 68040 over 279 steps, the steps 4–7 fields
apart; the input codes equal at every compared tick).

The program's frame duration `DS:00B6h` starts at 4 (a 15 Hz world, speed-plan.md); the
port's production image starts it at 6 (D33: `src/runtime/machine.c` after the load, a
loud stop unless it read 4; sync images keep 4). The fixtures once set 6 by two
Alt+keypad + presses, and one run read 5 (a press not taken); `tools/perf_flight.py`
fails unless the window's frame duration is 6.

## The player's view between steps (I4.3, D32)

The renderer on a copy (`src/runtime/flight_view.c`, the math
`src/runtime/flight_view_math.c`): before a drawn pass's draw (`flight_draw`) the player's
basis is turned by the elapsed fraction (the clock's debt over the frame duration) of the
next step's rotation, the camera slot refreshed from it by the world's own camera call
(1850:002A, which only copies the player's pose into slot 67), and both put back after
the tail (`flight_wait`, and the loop's exit). The next step's angular steps come from
the guest's rate map (`+04769`) run on saved state after the steering preview (D33,
below). Each step's angle is atan2 of the guest's own sine
and cosine of the step (`+0EAB1`, `+0EB0D`, a table of cosines in 1/256 at DS:0BD4h by
whole degrees): a step of 1 turns 0.90 degrees, not 1. The guest routines run as the
effect capture's guest calls (far calls on the guest's stack, `annotations/entries.csv`
rows for their dispatch entries; guest-calls.csv entries are unavailable under the EMS
guard), under `rt_irq_mask`: unmasked, a CIA tick between C setting the call's target and
the call ran IRQ0's handler in its place (upstream.md, P7.13 `sfx_call` row). Owned: the player in no action (`6752` = −1) or the burner's (1) and no recorder playback.
The burner's action 1 (MEASURED, the burner scene: Tab held sets `6752` to 1; the brake
scene leaves it −1) changes only what the second mouse or stick button does in input
(`+04909`, `+04AD8`): the rate map and slot 0's rotation give the same steps and basis
under it as under none, and the steering preview the original input's ramps
(`tests/test_flight_view.py`, 15 cases, action 8 changing the steps as the positive
control; `tests/test_flight_steer.py`, 936 cases under both). Other actions (8, the rate
map's damping; 9, which the rotation tests) keep the world's own pictures. Turning
under the burner is not seen in a fixture: the key script holds one key at a time
(only Alt, Ctrl and Shift chord).

The steering preview (D33, WC1's field-rate control preview): input runs the event
routine `+04846` before the rate map, and its keyboard steering `+04467` moves the ramps
once for each press or repeat event the key read `+10100` posts (DERIVED, the listing).
So the next step's steps follow from the keys held now: each picture, for each key of the
steering's (the rolls `,` `.` Ins Del and the keypad's directions) that is held
(`D184` bit 40h) with a repeat count `CFEC` of 0 or at least `A318` + `A319`, ascending,
the guest's steering runs on saved state with `43C0` the key and `43C1` the code input saw
last (`flight_steer_keys`); then the rate map; the ramps, `DC`, the action, the steps and
both codes are put back. Not previewed, the original's one-step delay kept: a release
(input clears the ramps when no steering device is active), keypad 5 (it re-centres the
mouse), the mouse and the joystick, view 4 and the keypad mapped to the stick (`D174`).
MEASURED (`tests/test_flight_steer.py`, m5f's snapshot): the preview's ramps equal the
original input's in 468 cases (one or two held keys, repeat counts 0–2, start ramps,
Shift; 12 more call an overlay and cannot run there), and with the saved state put back
the machine is unchanged but for 512 bytes of stack; 5 of 5 plants caught. Turn fixture,
one run each, the preview against a build without it: the jump at a step (the last
copy's forward vector against the world's at the next step) mean 2.93 degrees, at most
6.37, against 3.22 and 7.87 (29 and 32 steps; 7.71 and 7.29 with no copy at all): a held
key's ramp sits at 8–9, so the preview mostly matters as a key goes down; the rest of
the jump is the step's time after the last picture.

MEASURED, the turn fixture on the 68030 model (`tools/perf_flight.py --scene turn`, left
held across the window): 48 of 58 pictures drew a copy (the rest at a step or with no
turn due); of consecutive copies within one step, 12 of 12 turned further from the
world's unchanged forward vector than the one before, each between the world's vectors
at its step and the next (at 2/6 of a step, x 101 between 113 and 80, 102 by the
fraction); input and the world 37 runs over 37 steps.

The world keeps its own rotation (WC1 turned its player itself; here the guest's Q8
rotation is the authority): its rounding biases small steps, MEASURED over 40 steps from
a turned start (`tests/test_flight_view.py`'s oracle): a step of 1 turns 0.59–1.00
degrees by axis and sense, 5 turns 0.97–0.98 of its 4.93, 30 within 0.3%. A rotation
done by the port would change the player's turn rate; the copy keeps the world exact and
shows at most the rounding's difference at a step (the jump: 3.97/256 an axis, 6.64/256
all three, against the guest's own rebuild noise of 1.98).

Rotation conventions (MEASURED, `tools/guest_call.py` on the axis routines): the step at
`60D6` turns (`506E`, `53B6`), `6162` (`53B6`, `4D26`), `61EE` (`4D26`, `506E`), each
pair (a, b) to (a cos − b sin, b cos + a sin), in that order, the rebuild `+0CE36` after
each keeping `53B6` (`4D26` = `506E` × `53B6`, `506E` = `53B6` × `4D26`, normalised by
the approximate `+0C74E`: lengths 254–258).

## The draw-coupled clocks (I4.4, D32)

The original draws once a world step; the scheduler draws whenever no step is due, so
whatever the draw `+05739` and the pass tail `+0BB84` advance a picture would run faster
than the world (framerate-audit.md FR-15, FR-16, W-02, W-03, W-04). Their owners follow
the Wing Commander project's phase 9 ("Draw dependencies now have explicit owners"):
`src/runtime/flight_tick.c`, `rt_entry.s`, 17 `annotations/hle.csv` rows. A picture is
fresh when a world step ran on its pass, extra when none did. Outside the scheduled draw
and tail (`ORIGINALFRAMES`, the modal loops inside input) every row runs the original.

| Owner | Places (DERIVED, the listing) | Form |
|---|---|---|
| The world step | the draw counter `43C5` (the render step's `inc` `+056D8`); the message expiry and comms script `+0806A` (the draw's call `+05747`: `B17A` a picture, 1751:0025, 1880:0020); the random subsystem faults `+2C032` (the tail's call `+0BB8B`: shift-register trials, `468D`, `67C0`; WC1's fault and repair polling); the nav refresh `+08EF3` of entry `43C3 % 44E1` (the tail's `+0BB90`–`+0BBA5`) | run once a step from the `flight_draw` row, held passes too, in the original's order; rows `flight_count`, `flight_moved` skip them in the scheduled draw and tail |
| The fresh picture | the light blink's toggle `+07B5E` (`B172`); the HUD blink's toggle `+0A8DE` (`090D`); the HUD's lock count `+0A931` (`092C`, read by the world at `+2D9EA`); the HUD timer `+098E3`, `+099DF` (`46CF`); the panel slide `+083F8`–`+08400` (`B1A2`, `08FE`); the display's picture count `+0B587` (`08F1`); the comms portrait's sequence `+0B6B5`, `+0B708`, `+0B73F`, `+0B756`–`+0B75B`, `+0B778` (`074C`, 1751:0089, 1751:0025) and random frame `+0B82A`–`+0B833` (`B376`) | rows `flight_fresh`, `flight_frame`: skipped on an extra picture, which repeats the step's state (the portrait's frame from `B376`); batched steps coalesce into one advance |
| The draw's own seeds | the congruential `A904`, the shift register `0B12`, the C library's rand `ABBA` (4 bytes each) | the draw and the tail run on their own copies, seeded from the game's at a flight's first picture and swapped out after the tail |

With `43C5` counted by steps its readers see the original's relation to the update counter
`43C3` whatever the picture rate: emission `+48147` by modulo 4 (WC1's world modulo four),
target view `+2896F` by 8, the autopilot light `+07B84` by 4, the HUD blink and the
portrait by 2 (WC1's world parity), the zone list `+41FAE` by 20. Read and set aside as
no clock: the gauges `+0744C` (`BD70`–`BD74` recomputed each call), the draw flag `0918`
(`+09CD0`), the light display cache `B184` (`+07C36`), the list builders `71BC`, `C6C8`
(reset each call), the root's call count `0E94` and `0AB0` (no reader).

Not owned here: the render's world work, which runs a picture until I5.3 moves it to the
step: the effect slots `+47127` (`1850:0025`; W-01: `43D4`–`4403`, slots 40–54, spawns);
the engine flames, which I5.4 takes back after every picture (WC1's renderer-only class-7
attachments, `E:2914c`): `+2E032` (`1764:00CA`) allocates class-7 objects in free slots
through the constructor `+2A57C` for the ships on screen (MEASURED, m5f's world snapshot
under Unicorn: a draw turned toward ship slot 1 put class 7, model `2Bh`, lifetime 5 in
free slot 13, slot 69's basis its scratch), `+2E265` (`1764:0070`) walks the class-7 slots
(`+2E277`); and the draw's presentation state, which I5 restores: the
geometry `+0DE57` and draw list `+0E7E1`, `+0E902` outputs (`0B71`–`0BB4`, `122A`–`127D`,
`46E0`–`4A7F`). Both draw on the draw's own seeds.

Checks:
- `tests/test_flight_draw_clocks.py` (`make t-flight-draw-clocks`, plants
  `t-sab-flight-draw-clocks`): the rows emulated on the original's code under Unicorn from
  m5f's snapshot. The scheduled draw and tail never count `43C5` nor enter `+0806A`,
  `+2C032`, `+08EF3` (the original's do: the positive control), and each fresh row's range,
  run alone, changes the machine on a fresh picture and nothing on an extra one. Each of
  the 17 plants (one row left out) is caught.
- The fight fixture on the 68030 model (MEASURED): the step's work ran 42 times over the
  clock's 42 steps, against 58 pictures. The comms scene gave 41 over 41, the turn scene
  39 over 39.
- Over 24 pictures of the fight (gdb dumps of DGROUP before the draw and after the tail),
  the 7 extra pictures changed only:
  - the draw's own shift register (in place while the draw runs);
  - the presentation state and the render's world work named above;
  - `0E94`.
  Over 40 pictures, the game's three seeds were the same before and after every picture.

## Modal states (I4.5, D32)

The game's modal loops run inside its input call `+04C58`, which then returns to the pass
(MEASURED, `tools/perf_flight.py` scenes with a gdb probe at the `flight_input` and
`flight_world` rows, 2026-12-15):
- the pause, `P`: `+50950` waits in a loop for a key (`05B6:079A`, the key read `+10930`)
  and draws nothing; its input call took 52 and 63 counts in two runs;
- the autopilot's fly-by, `A`: its own world and draw about 120 times (above).

Every other input call in the pause window took 0 counts (41 of 41). The comms menu (`C`)
is no modal loop: its window ran 0.99 steps for each step due (I4.4's measurements).
Landing and ejection end the flight loop (INFERRED: they leave through input's −1), where
`flight_leave` clears the clock and the next flight seeds its epoch.

The rule (`src/runtime/flight_clock.c` `rt_flight_clock_input`): `flight_input` records the
60 Hz count where a step's input call begins, and `flight_world` hands the clock the count
where it returned. An input call longer than a frame duration of counts ran a modal loop.
Its time is modal, never world time: the steps it would owe are dropped (counted), and
the clock rebases at the return with no catch-up. The pass's own step still runs, and the
pass draws. Every rebase (a flight's first pass, a stall over 60 counts, a modal loop) goes
through one function, `rebase()`, whose count `rt_flight_clock.rebases` is the prediction
state's generation: what I5 stages for one generation is not used in another (WC1's
"Prediction state at scene boundaries"). The view's copy (I4.3) is made from the world at
each picture and put back at its tail, and the draw's private seeds (I4.4) are not
prediction state. I5.2's snapshot history is valid within one rebase generation and one
view: a snapshot from another generation or view continues no slot ("Snapshot and cuts").

Checks:
- `tests/test_flight_clock.py`: modal loops of 30 and 240 counts every 10 s (12 rebases,
  each loop's time dropped, the steps run equal to the nominal steps outside them), and an
  input call of exactly a frame duration on every pass (no rebase). Its plants include no
  modal rule and a modal rule at any length; both are caught.
- The pause scene with the probe, on the 68030 model. Before the rule (`cb6991b`): the
  input call took 51 counts, under the stall; the next pass found 9 steps due, ran 4 back
  to back (the batch) and dropped 5. With the rule: the input call took 63 counts, one
  modal rebase, 11 steps dropped, and the next passes ran one step per frame duration.
  The fly-by also rebased as modal.
- The committed pause scene (`tools/perf_flight.py --scene pause`, which reports the clock's
  modal rebases): over its 40 frames, one rebase, through the modal rule, with 9 steps
  dropped and the 50-field pause between two frames. Input and the world ran 27 times over
  27 steps, about the steps the count held outside the pause (0.74 steps run for each step
  due over the whole window, the pause included). The game took the first `P` in 1 of 5
  runs and the second in the others (held 5 and 10 fields), so the scene ends a pause
  either key began, with Enter.

## I4's gate: state at equal world ticks

`tools/flight_state_check.py` runs one image and key script in three arms and dumps
DGROUP whole at the `flight_draw` row's entry the first time the update counter `43C3`
shows each multiple of 10 (`amiga/flight_state.gdb`: after that world step, before its
draw, in either mode):
- normal: the scheduler on the 68030 model;
- fast: the scheduler on the 68040 model, which draws more pictures a step;
- original: `ORIGINALFRAMES` on the 68030 model, the original's pass. The host lockstep
  holds that pass to the original under DOSBox-X.

The flight's keys are timed in world steps: the key script's `sN`, which counts the world
steps the `flight_world` row lets run (`rt_flight_worlds`), so every arm reads each key
at the same step. The comparison is by the state map above: per slot (position, velocity,
basis, class, model, angular steps, action, lifetime, the spawn stamp `C432`), the three
generators, and every other byte below the stack as ranges.
- **The gate (normal against fast):** the gameplay RNG must be equal at every tick, and
  every slot equal but W-01's residual (I5.3).
- **W-01's residual:** the render's world work a picture recycles slots 40–54 and spawns
  through `1764:00A2`, which stamps `C432` with `43C3`. W-01's spawns therefore fall on
  different ticks under different picture rates. Once a spawn stamp outside 40–54
  differs, every slot either arm spawned since is residual too, because those slots no
  longer hold the same objects. Slots spawned before that stay strict.
- **Normal against the original:** recorded, not gated. The draw's private seeds (I4.4)
  take the original's draw draws out of the world's sequence, so the generators part at
  once.

MEASURED, 2026-12-15:

| Scene | Ticks | normal against fast | normal against the original |
|---|---|---|---|
| quiet (no flight keys) | 0–190 | RNG equal; spawns part at 70 (slot 16); no strict slot differs | `A904` and `0B12` differ from 10; slot 3 (spawned at 0) from 90: position, velocity, basis |
| fire (autopilot at step 80, fly-by to Nav 1, fire held from step 100) | 0–400 | RNG equal; spawns part at 70; 17 strict slots at 400, among them the player, slot 1 (class C) and slots 10–12 (class 3), all equal | `A904`, `0B12` from 10, `ABBA` from 230; slot 1 position and velocity from 360; slots 11, 12 action from 360, 380; slot 69 basis from 210 |

All three arms ran 279 world steps through the loop to tick 400, the fly-by's 120 inside
input. The fire scene drew 373 pictures in the normal arm and 554 in the fast one. The
comparator's plants are each caught on these dumps (`--sabotage`): a position byte of
slot 1, the congruential generator's state, a class word of slot 10. Not yet located: the
state map has no rows for energy, shields, armour or targets. They are among the "other"
ranges, which the tool lists but does not gate (I2's classification).

## The geometry for the world (I5.1, D32)

The draw's per-slot projection arrays (`2 × slot` plus `4768` screen x or `8001h` off
screen, `47F4` y, `4880`, the long at `4A24`) are read outside the draw: by the world step
(lifecycle `+47548`, class dispatch `+4813C`, pilot `+48706`, targeting `+4156E`) and by
input's shared routines (DERIVED, the listing and `tools/call_tree.py`'s closures, each cut
at the other roots of the pass). Every writer of them in the draw is the geometry
`+0DE57`'s, apart from the allocations of W-01 and of the engine flames (W-09, class 7,
which the geometry skips). A picture drawn from a staged pose (I4.3's turned view, I5's
predictions) leaves them computed from that pose, so the runtime rebuilds them
(`src/runtime/flight_predict.c`): the geometry, called far (`entries.csv` row `+0DE57`;
return site the render's `+056DC`), on the world's own state from the `flight_input` row on
a step, from the `flight_world` row when the loop skipped input (`8FCB` or `7D52` set), and
from `flight_leave`, only after a picture drew a staged pose (WC1: "Geometry is rebuilt from
restored poses before edge commands and loop exit"). Since I5.4 the restore puts the
world's projections back after every scheduled picture, so no rebuild is due (turn scene,
MEASURED: 0 rebuilds after 47 staged pictures); the rebuild stays for a staged picture
without the restore.

Checks:
- `tests/test_flight_geometry.py` (`make t-flight-geometry`, plants
  `t-sab-flight-geometry`), on the original's code under Unicorn from m5f's world snapshot:
  a draw with the player's basis turned by the guest's yaw (60 steps, bringing ship slot 1
  on screen), the basis and camera slot put back, then the rebuild, leaves `4768`, `47F4`,
  `4880` and `4A24` of the 28 slots occupied at the world's exit outside 40–54 equal to an
  unturned draw's; the turned draw had changed screen x of slots 1 and 10. The rebuild left
  out, or run before the restore, is caught. The turned draw also allocated an engine flame
  (class 7) in free slot 13: I5.4's restore.
- The turn scene on the 68030 model (MEASURED, `tools/perf_flight.py --scene turn`): 41
  rebuilds after 44 staged pictures over 44 steps (none twice in a step). The geometry's
  self share of the profile 1.99% over 44 calls (the draws' and the rebuilds'); the
  rebuild's price against no rebuild is to be measured with I5.4's A/B.

## Snapshot and cuts (I5.2, D32)

At the end of each world step's work (`flight_tick.c`, the `flight_draw` row, held passes
too) the runtime keeps every slot's position, velocity, class, model, lifetime and action
(`src/runtime/flight_predict.c`). A slot is predictable until the next step when it
continues the previous snapshot's object and motion (`flight_predict_math.c`, WC1's rules):
the same class and model, no lifetime reload (signed, −1 permanent), the same action or
two of the thrust actions −1 and 1, and per axis a displacement within four prior velocities
plus 25,600 (100 km) of the prior velocity, without overflow; and the snapshots are of one
rebase generation of the clock (flights, stalls, modal loops), one view (`9389`) and one
DGROUP. The history ends at the loop's exit.

Checks: `tests/test_flight_predict.py` (`make t-flight-predict`, plants
`t-sab-flight-predict`; 11 plants, one a rule, each caught). Fight scene, 68030 (MEASURED,
`tools/perf_flight.py --scene fight`): a snapshot each of the window's 42 steps, 812 of
979 occupied slot-steps continued; over the flight's 335 steps the cuts were class 3
(1,008), 4 (465: W-01's effect slots, respawned at every run of W-01; 461 with W-01 once a step,
I5.3), 2 (14), 12 (10),
14 (1).

## W-01 at the step (I5.3, D32)

The render's world work `+47127` (W-01: the effect slots 40–54 recycled and spawned, the
class-4 slots cleared, the zone list on entry `43C5 % 20`) runs once a world step, in the
step's work (`flight_tick.c`) in the render's order: the `43C5` count, the geometry on the
world's own state, then W-01; the render's call `+056E1` is skipped in the scheduled draw
(row `flight_moved`, as I4.4's), so a picture draws the step's result. W-01 runs on a third
set of the three generators' states (the congruential, the shift register, `rand`), its
own, seeded from the game's at the flight's first step and advanced by nothing else, as
WC1's scene tick runs on its private rendering generator: on the pictures' set (I4.4) its
spawns followed the number of pictures drawn.

Checks: `tests/test_flight_draw_clocks.py` (18 rows, 18 plants caught). I4's gate on the
fire scene (MEASURED, `tools/flight_state_check.py --scene fire`, 279 world steps,
pictures 311 at 68030 and 487 at 68040): the effect slots 40–54 equal between the
schedules at every compared tick (I4's gate: 8 slots differed, from ticks 10–60; on the
pictures' generator set 8 still did, from ticks 10–40). Left: the recycle band (slots
13–39, 55–60), whose allocations the engine flames reorder (I5.4). Fight scene (MEASURED,
`tools/perf_flight.py --scene fight`): 48 snapshots over 48 steps, 934 of 1,122 occupied
slot-steps continued; W-01's class-4 cuts are unchanged (it respawns its slots each run). Against the original's
own pass the band still differs (the original runs W-01 on the game's generators).

## The restore (I5.4, D32)

A scheduled picture's writes to the slots are taken back (WC1 phase 10's bulk pose backup,
`src/runtime/flight_predict.c`): before the draw (the `flight_draw` row, before the
player's view is staged) the per-slot arrays `46DC`–`67DD` (the projections, models, bases,
positions, velocities, lifetimes, classes, actions) and the spawn stamps `C432` (`2 ×
slot`) are kept whole, 8,590 bytes; after the pass tail (`view_restore`: the
`flight_wait` and `flight_leave` rows) they are put back exactly. That takes back the
staged poses, the picture's projections and the engine flames (W-09), which the render
allocates in free slots each picture: no picture keeps a flame or takes a gameplay slot.

What a picture writes (MEASURED, a scratch probe dumping DGROUP before each scheduled
picture, at the pass tail and after it; fire scene, 68040, 80 and 40 pictures): in the slot
arrays only the bytes above and the spawn stamps; the pass tail none of them; outside them
the draw's scratch, the HUD's and the text's state, the timer and the seeds (the
pictures' own, I4.4).

Checks: I4's gate (fire scene, MEASURED: every slot equal between the 68030 and 68040
schedules at all 29 compared ticks to 400, the spawns outside the band never parting; I5.3
left the recycle band 13–39, 55–60 parting from tick 70, the engine flames' allocations).
`tools/perf_flight.py` (MEASURED, 68030): every picture taken back (58 of 58, turn and
fight); `rt_flight_slots_back` 0.64–0.66% of the profile, the keep under 0.5%; the
geometry's rebuilds 0 (41 before, I5.1).

## The player's controls (I4.3; DERIVED, the listing)

- Rate mapping `+04769` (WC1's `E:0742`): the player's angular steps `60D6[0]` = model rate
  `14F4` × ramp `440E` / 8, `6162[0]` = −`14F2` × `4410` / 8, `61EE[0]` = −`14F6` ×
  `4412` / 8; action 8 (`6752` = 8) decays `6162`/`60D6` by `4410`/`440E` and ends the
  action when all three are under the model's rates. Called by input (`+04C81`) after
  the event routine `+04846` (`+04C7A`): the steps come from this input's ramps.
- Keyboard steering `+04467` (WC1's `E:18daa` keyboard part): the scan code `43C0` (the
  keypad's 47h–53h, `,` `.`; tables 03CA:0A78h, 0A6Ah) chooses one or two directions; the
  ramps `440E` (pitch), `4410` (yaw), `4412` (roll) step by 1 toward ±9 (Shift: to ±9),
  an opposite ramp to 0; keypad 5 clears them and re-centres the mouse (`+0454C`). Called
  by the event routine `+04846` for each press (type 4) and repeat (type 6) event
  (`+04B90`); the key reader `+10100` posts a press for a newly held key and a repeat when
  its count reaches `A318` + `A319` (input sets both to 1).
- Input `+04C58` calls `+42920` first (when `9389` = 4): the tick reader `+106CD` (the key
  reader `+10100` through `D112`, the joystick through `D10E`), then `+0FC21` (the event
  ring), `+42E30` and `+43C8D`.
