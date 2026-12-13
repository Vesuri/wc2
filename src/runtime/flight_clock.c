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
 * never treated as completed world time. A count step above FLIGHT_STALL ticks (a load,
 * a modal loop) drops the debt and rebases. Without rt_flight_smooth nothing here runs. */
#include "flight_clock.h"

#define FLIGHT_BATCH 4          /* steps between two pictures at most (D32's catch-up) */
#define FLIGHT_STALL 60         /* ticks: one second of the 60 Hz count */

uint8_t rt_flight_smooth = 0;   /* the Amiga platform sets it (on unless ORIGINALFRAMES) */
uint8_t rt_flight_tick = 0;     /* this pass steps the world (input and world run) */
uint8_t rt_flight_hold = 0;     /* this pass skips the draw and the tail (steps queued) */
uint8_t rt_flight_ready = 0;    /* 0: the next pass seeds the epoch (flight_leave clears it) */

struct flight_clock rt_flight_clock;

void rt_flight_clock_pass(uint32_t count, uint16_t period)
{
    struct flight_clock *c = &rt_flight_clock;
    uint32_t delta;
    if (period == 0)
        period = 1;
    c->period = period;
    if (!rt_flight_ready) {                /* the first pass of a flight: the epoch */
        rt_flight_ready = 1;
        c->last = count;
        c->debt = 0;
        c->queued = 0;
        c->batch = 0;
        ++c->rebases;
    }
    delta = count - c->last;              /* the count wraps at 2^32: modular */
    c->last = count;
    if (delta > FLIGHT_STALL) {           /* a stall: no catch-up */
        c->dropped += c->queued + (c->debt + delta) / period;
        c->debt = 0;
        c->queued = 0;
        ++c->rebases;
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
