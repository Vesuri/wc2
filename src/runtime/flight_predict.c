/* Renderer-only prediction (interpolation-plan I5, design.md D32; the Wing Commander
 * project's phase 10, its docs/internals.md "Phase 10: renderer-only prediction gate").
 *
 * I5.1, the geometry for the world: the draw's per-slot projection arrays (2 x slot plus
 * DS:4768h screen x or 8001h off screen, 47F4h y, 4880h, the long at 4A24h) are read
 * outside the draw, by the world step (lifecycle, class dispatch, pilot, targeting) and by
 * input's shared routines, and every writer of them in the draw is the geometry
 * WC2.EXE+0DE57's (interpolation-plan I5, "WC2's form"). A picture drawn from a staged pose
 * (the player's turned view, flight_view.c) leaves them computed from that pose; before
 * the next input or world step, and at the loop's exit, the geometry runs again on the
 * world's own state (rt_entry.s's flight_input, flight_world and flight_leave rows), so
 * no staged pose reaches gameplay (WC1: "Geometry is rebuilt from restored poses before
 * edge commands and loop exit"). A picture drawn from the world's own state leaves them
 * as the original's draw would, and needs none.
 *
 * I5.2, the snapshot and the cuts: after each world step's work (flight_tick.c, from the
 * flight_draw row on every pass with a step, held passes too: WC1's common world exit)
 * every slot's position, velocity, class, model, lifetime and action is kept; a slot is
 * predictable for the pictures until the next step when it continues the previous
 * snapshot's object and motion (flight_predict_math.c, WC1's rules), within one rebase
 * generation of the clock (flight_clock.c: flights, stalls, modal loops), one view
 * (DS:9389h) and one DGROUP. */
#include "runtime.h"
#include "flight_predict.h"

#define D(off) lin(G_DS, (off))
#define SLOTS 70

#define GEOMETRY 0x0BD7, 0x20E7, 0x03CA, 0x1A41  /* +0DE57 from the render's +056DC */

uint8_t rt_flight_stale;            /* the last picture drew a staged pose */
uint32_t rt_flight_geometries;      /* rebuilds run (diagnostic) */

/* The geometry on the world's own state now: the step's work (flight_tick.c, before the
 * effect slots' work, as the render orders them: I5.3) and the rebuild below. */
void rt_flight_geometry_now(void)
{
    uint32_t r;
    rt_flight_stale = 0;
    if (!rt_flight_guest(GEOMETRY, 0, 0, &r))
        rt_stop("flight geometry: no dispatch row", 0x0BD720E7u, 0);
}

/* rt_entry.s (by sfx_call): the world-read projections from the world's own state. */
void rt_flight_geometry(void)
{
    if (!rt_flight_stale)
        return;
    rt_flight_geometry_now();
    ++rt_flight_geometries;
}

/* I5.4, the restore (WC1 phase 10's bulk pose backup): a scheduled picture's writes to the
 * slots are taken back. Before the draw (rt_entry.s's flight_draw row, before the player's
 * view is staged) the per-slot arrays DS:46DCh-67DDh (the projections, models, bases,
 * positions, velocities, lifetimes, classes, actions: every slot field a picture writes)
 * and the spawn stamps DS:C432h (2 x slot) are kept whole; after the pass tail (view_restore)
 * they are put back exactly, which takes back the staged poses, the draw's projections and
 * the engine flames it allocates in free slots (W-09: no picture keeps a flame or takes a
 * gameplay slot). MEASURED (tmp scratch probe, fire scene, 68040, 40 pictures): the pass
 * tail writes none of these bytes, the draw nothing else of the slots'. */
#define SLOTS_AT 0x46DC
#define SLOTS_N 0x2102
#define STAMPS_AT 0xC432
#define STAMPS_N (2 * SLOTS)
typedef uint32_t __attribute__((may_alias)) word32;
static uint32_t keep[(SLOTS_N + STAMPS_N) / 4 + 1];
static uint16_t keep_ds;
static uint8_t kept;
uint32_t rt_flight_restores;        /* pictures taken back (diagnostic) */

static void copy(uint8_t *to, const uint8_t *from, uint32_t n)
{
    word32 *t = (word32 *)to;
    const word32 *f = (const word32 *)from;
    for (; n >= 4; n -= 4)
        *t++ = *f++;
    to = (uint8_t *)t;
    from = (const uint8_t *)f;
    while (n--)
        *to++ = *from++;
}

/* rt_entry.s (flight_draw): a scheduled picture follows. */
void rt_flight_slots_keep(void)
{
    uint8_t *k = (uint8_t *)keep;
    keep_ds = G_DS;
    copy(k, rt_span(lin(keep_ds, SLOTS_AT), SLOTS_N), SLOTS_N);
    copy(k + SLOTS_N, rt_span(lin(keep_ds, STAMPS_AT), STAMPS_N), STAMPS_N);
    kept = 1;
}

/* rt_entry.s (view_restore: flight_wait, flight_leave): after the pass tail. The
 * projections are the world's again, so no rebuild is due (I5.1). */
void rt_flight_slots_back(void)
{
    if (!kept)
        return;
    const uint8_t *k = (const uint8_t *)keep;
    copy(rt_span_w(lin(keep_ds, SLOTS_AT), SLOTS_N), k, SLOTS_N);
    copy(rt_span_w(lin(keep_ds, STAMPS_AT), STAMPS_N), k + SLOTS_N, STAMPS_N);
    kept = 0;
    rt_flight_stale = 0;
    ++rt_flight_restores;
}

static flight_slot snap[SLOTS];
static uint8_t snap_valid;
static uint16_t snap_view, snap_ds;
static uint32_t snap_gen;
uint8_t rt_flight_predictable[SLOTS];
uint32_t rt_flight_snapshots;       /* diagnostic: snapshots taken, */
uint32_t rt_flight_occupied;        /* occupied slots summed over them, */
uint32_t rt_flight_continued;       /* and those predictable */
uint16_t rt_flight_cut_class[16];   /* diagnostic: cut occupied slots by class (15: 15 and up) */

static void slot_read(flight_slot *o, int s)
{
    for (int k = 0; k < 3; k++) {
        o->pos[k] = (int32_t)rd32(D(0x56FE + 12 * s + 4 * k));
        o->vel[k] = (int32_t)rd32(D(0x5A46 + 12 * s + 4 * k));
    }
    o->cls = rd16(D(0x64AA + 2 * s));
    o->life = rd16(D(0x5D8E + 2 * s));
    o->action = rd16(D(0x6752 + 2 * s));
    o->model = rd8(D(0x4B3C + s));
}

/* flight_tick.c, after a world step's work. */
void rt_flight_snapshot(void)
{
    uint16_t view = rd16(D(0x9389));
    int valid = snap_valid && snap_gen == rt_flight_clock.rebases && snap_view == view && snap_ds == G_DS;
    for (int s = 0; s < SLOTS; s++) {
        flight_slot now;
        slot_read(&now, s);
        rt_flight_predictable[s] = (uint8_t)(valid && now.cls != 0 && flight_continues(&snap[s], &now));
        rt_flight_occupied += now.cls != 0;
        rt_flight_continued += rt_flight_predictable[s];
        if (now.cls && !rt_flight_predictable[s])
            ++rt_flight_cut_class[now.cls < 15 ? now.cls : 15];
        snap[s] = now;
    }
    snap_valid = 1;
    snap_gen = rt_flight_clock.rebases;
    snap_view = view;
    snap_ds = G_DS;
    ++rt_flight_snapshots;
}

/* rt_entry.s (flight_leave): the next flight starts with no history. */
void rt_flight_predict_leave(void)
{
    snap_valid = 0;
    for (int s = 0; s < SLOTS; s++)
        rt_flight_predictable[s] = 0;
}
