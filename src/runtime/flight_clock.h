/* The flight scheduler's world clock (src/runtime/flight_clock.c): a header of its own,
 * free of the runtime's m68k inline code, so tests/test_flight_clock.py compiles the
 * clock for the host. */
#ifndef FLIGHT_CLOCK_H
#define FLIGHT_CLOCK_H
#include <stdint.h>
struct flight_clock {
    uint32_t last;      /* DS:D130h at the last pass */
    uint32_t debt;      /* ticks toward the next step (below the frame duration) */
    uint32_t queued;    /* steps due, not yet run */
    uint32_t batch;     /* steps since the last picture */
    uint32_t issued;    /* steps run (diagnostic) */
    uint32_t dropped;   /* steps dropped: past the batch or in a stall */
    uint32_t rebases;   /* epochs seeded: flights entered and stalls */
    uint32_t pictures;  /* passes drawn */
    uint32_t period;    /* DS:00B6h at the last pass (diagnostic) */
    uint32_t modal;     /* rebases after a modal loop inside input (diagnostic) */
};
extern struct flight_clock rt_flight_clock;
extern uint8_t rt_flight_smooth, rt_flight_tick, rt_flight_hold, rt_flight_ready;
extern uint32_t rt_flight_input_at, rt_flight_worlds;
void rt_flight_clock_pass(uint32_t count, uint16_t period);
void rt_flight_clock_input(uint32_t count);
#endif
