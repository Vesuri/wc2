/* The draw-coupled clocks' owners (interpolation-plan I4.4, design.md D32; the Wing
 * Commander project's phase 9 owners, its docs/internals.md "Draw dependencies now have
 * explicit owners"). The original draws once a world step; the scheduler draws more often
 * (flight_clock.c), so whatever the draw and the pass tail advance a picture would run
 * faster. Owners (docs/flight-timing.md "The draw-coupled clocks"):
 *
 * - the world step's work found in the draw and the tail runs once a step, here, called
 *   from the flight_draw row on every pass with a step (held passes too), before the draw:
 *   the draw counter DS:43C5h (the render step's increment, row flight_count, skipped in
 *   the scheduled draw), then as the render does the geometry on the world's own state and
 *   the effect slots' work WC2.EXE+47127 (W-01, the render's call +056E1, row flight_moved;
 *   on its own generator states, apart from the pictures': interpolation-plan I5.3, WC1's
 *   timing_scene_tick and its private rendering generator), the
 *   message expiry and comms script WC2.EXE+0806A (the draw's call
 *   +05747), the random subsystem faults +2C032 (the tail's call +0BB8B) and the nav
 *   refresh +08EF3 of entry 43C3h % 44E1h (the tail's +0BB90-+0BBA5); rows flight_moved
 *   skip their calls in the scheduled draw and tail. The order is the original's (the
 *   draw's increment and messages, then the tail's two);
 * - the cockpit's toggles and advances run on the first picture after a step only (rows
 *   flight_fresh, flight_frame in rt_entry.s);
 * - the draw and the tail run on their own copies of the three generators' states (the
 *   congruential DS:A904h, the shift register DS:0B12h, the C library's rand DS:ABBAh),
 *   seeded from the game's at a flight's first picture, so pictures never draw from the
 *   game's streams.
 *
 * Outside the scheduled pass (ORIGINALFRAMES, the modal loops inside input) the rows run
 * the original code. */
#include "runtime.h"

#define D(off) lin(G_DS, (off))

/* the routines, and the return sites of the program's own calls of them */
#define MESSAGES 0x073C, 0x0CAA, 0x03CA, 0x1AAC /* +0806A from the draw's +05747 */
#define FAULTS 0x1764, 0x00F7, 0x073C, 0x47D0   /* the stub cell of +2C032 from the tail's +0BB8B */
#define NAV 0x073C, 0x1B33, 0x073C, 0x47E8      /* +08EF3 from the tail's +0BBA5 */
#define EFFECTS 0x1850, 0x0025, 0x03CA, 0x1A46 /* the stub cell of +47127 from the render's +056E1 */

uint8_t rt_flight_drawing;
static const uint16_t seed_at[3] = {0xA904, 0x0B12, 0xABBA};
struct seeds { uint32_t s[3]; uint8_t in, seeded; uint16_t ds; };
static struct seeds picture, step;  /* the pictures' states, the step's world work's */
uint32_t rt_flight_step_works;      /* steps whose work ran (diagnostic) */
static void swap(struct seeds *b, int in);

static void run(uint16_t seg, uint16_t ip, uint16_t ret_seg, uint16_t ret_ip,
                const uint16_t *arg, int n)
{
    uint32_t r;
    if (!rt_flight_guest(seg, ip, ret_seg, ret_ip, arg, n, &r))
        rt_stop("flight step work: no dispatch row", (uint32_t)seg << 16 | ip, 0);
}

/* rt_entry.s (flight_draw, by sfx_call): a pass with a world step, after the world. */
void rt_flight_step_work(void)
{
    wr16(D(0x43C5), (uint16_t)(rd16(D(0x43C5)) + 1));
    rt_flight_geometry_now();       /* the render's order: the count, the geometry, W-01 */
    swap(&step, 1);                 /* its own states: pictures never move them */
    run(EFFECTS, 0, 0);
    swap(&step, 0);
    run(MESSAGES, 0, 0);
    run(FAULTS, 0, 0);
    int n = (int8_t)rd8(D(0x44E1));
    if (n) {
        uint16_t entry = (uint16_t)((int16_t)rd16(D(0x43C3)) % n);
        run(NAV, &entry, 1);
    }
    ++rt_flight_step_works;
    rt_flight_snapshot();           /* after the step's work: I5.2 */
}

/* Bank b's states in (1) or the game's back (0): seeded from the game's at a flight's
 * first use, then advanced only by the code run while they are in. */
static void swap(struct seeds *b, int in)
{
    if (in && !b->in) {
        b->ds = G_DS;
        if (!b->seeded) {
            for (int k = 0; k < 3; k++)
                b->s[k] = rd32(D(seed_at[k]));
            b->seeded = 1;
        }
        for (int k = 0; k < 3; k++) {
            uint32_t game = rd32(D(seed_at[k]));
            wr32(D(seed_at[k]), b->s[k]);
            b->s[k] = game;
        }
        b->in = 1;
    } else if (!in && b->in) {
        for (int k = 0; k < 3; k++) {
            uint32_t own = rd32(lin(b->ds, seed_at[k]));
            wr32(lin(b->ds, seed_at[k]), b->s[k]);
            b->s[k] = own;
        }
        b->in = 0;
    }
}

/* rt_entry.s: visual 1 before the scheduled draw, 0 after the pass tail and at the loop's
 * exit. The game's states are kept while the draw's are in, and back after. */
void rt_flight_seeds(int visual)
{
    swap(&picture, visual);
}

/* rt_entry.s (flight_leave): the next flight seeds its own states anew. */
void rt_flight_seeds_leave(void)
{
    swap(&picture, 0);
    picture.seeded = step.seeded = 0;
}
