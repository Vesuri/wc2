/* The flight scheduler's world clock (P7.13 I4, owner decisions D27 and D32; the Wing
 * Commander project's timing_advance, src/timing_clock.s, is the model).
 *
 * With rt_flight_smooth (the Amiga build, on unless ORIGINALFRAMES), the flight loop's
 * passes are scheduled here in place of the game's frame limiter: the world steps at the
 * rate the game's frame duration gives (DS:00B6h ticks of its 60 Hz timer, so Alt+keypad
 * +/- sets the world's speed), read from the game's own free-running count DS:D130h, and
 * every pass with no step due draws. annotations/hle.csv flight_pass (the limiter's start,
 * where each pass begins) calls rt_flight_clock_pass; flight_input, flight_world,
 * flight_draw, flight_tail and flight_wait read the mode it leaves.
 *
 * A pass is a tick pass (input and the world run: one world step) or a draw pass (neither
 * runs). Due steps queue; a tick pass that leaves steps queued skips the draw, so up to
 * FLIGHT_BATCH steps run between two drawn pictures; the rest are dropped and counted,
 * never treated as completed world time. A count step above FLIGHT_STALL ticks (a load)
 * drops the debt and rebases. The game's modal loops run inside its input call (the pause's
 * key wait WC2.EXE+50950, the autopilot's fly-by with its own world and draw: docs/
 * flight-timing.md "Modal states"): an input call that takes more than a frame duration
 * of counts is modal time, never world time, and rebases where it returns (flight_world:
 * rt_flight_clock_input), with no catch-up (interpolation-plan I4.5). Every rebase goes
 * through rebase(), whose count rt_flight_clock.rebases is the prediction state's
 * generation: state made for one generation is not used in another. Without
 * rt_flight_smooth nothing here runs. */
#include "flight_clock.h"

#define FLIGHT_BATCH 4          /* steps between two pictures at most (D32's catch-up) */
#define FLIGHT_STALL 60         /* ticks: one second of the 60 Hz count */

uint8_t rt_flight_smooth = 0;   /* the Amiga platform sets it (on unless ORIGINALFRAMES) */
uint8_t rt_flight_tick = 0;     /* this pass steps the world (input and world run) */
uint8_t rt_flight_hold = 0;     /* this pass skips the draw and the tail (steps queued) */
uint8_t rt_flight_ready = 0;    /* 0: the next pass seeds the epoch (flight_leave clears it) */
uint32_t rt_flight_input_at;    /* DS:D130h where this pass's input call began */
uint32_t rt_flight_worlds;      /* world steps the flight loop ran, either mode (flight_world) */

struct flight_clock rt_flight_clock;

/* The one rebase: the epoch at count, nothing due, a new prediction generation. */
static void rebase(struct flight_clock *c, uint32_t count)
{
    c->last = count;
    c->debt = 0;
    c->queued = 0;
    c->batch = 0;
    ++c->rebases;
}

void rt_flight_clock_pass(uint32_t count, uint16_t period)
{
    struct flight_clock *c = &rt_flight_clock;
    uint32_t delta;
    if (period == 0)
        period = 1;
    c->period = period;
    if (!rt_flight_ready) {                /* the first pass of a flight: the epoch */
        rt_flight_ready = 1;
        rebase(c, count);
    }
    delta = count - c->last;              /* the count wraps at 2^32: modular */
    c->last = count;
    if (delta > FLIGHT_STALL) {           /* a stall: no catch-up */
        c->dropped += c->queued + (c->debt + delta) / period;
        rebase(c, count);
        delta = 0;
    }
    c->debt += delta;
    c->queued += c->debt / period;
    c->debt %= period;
    if (c->queued) {
        --c->queued;
        ++c->issued;
        ++c->batch;
        rt_flight_tick = 1;
        if (c->queued && c->batch < FLIGHT_BATCH) {
            rt_flight_hold = 1;
            return;
        }
        c->dropped += c->queued;          /* past the batch: dropped, counted */
        c->queued = 0;
    } else {
        rt_flight_tick = 0;
    }
    rt_flight_hold = 0;
    c->batch = 0;
    ++c->pictures;
}

/* Where a tick pass's input call returns (flight_world): an input call longer than a frame
 * duration of counts ran a modal loop. Its time is dropped (counted, whole steps) and the
 * clock rebased at count; the pass's own step still runs, and the pass draws. */
void rt_flight_clock_input(uint32_t count)
{
    struct flight_clock *c = &rt_flight_clock;
    if (count - rt_flight_input_at <= c->period)
        return;
    c->dropped += c->queued + (c->debt + (count - c->last)) / c->period;
    rebase(c, count);
    ++c->modal;
    if (rt_flight_hold) {                 /* nothing queued now: this pass draws */
        rt_flight_hold = 0;
        ++c->pictures;
    }
}
