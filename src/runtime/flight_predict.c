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
 * as the original's draw would, and needs none. */
#include "runtime.h"

#define GEOMETRY 0x0BD7, 0x20E7, 0x03CA, 0x1A41  /* +0DE57 from the render's +056DC */

uint8_t rt_flight_stale;            /* the last picture drew a staged pose */
uint32_t rt_flight_geometries;      /* rebuilds run (diagnostic) */

/* rt_entry.s (by sfx_call): the world-read projections from the world's own state. */
void rt_flight_geometry(void)
{
    if (!rt_flight_stale)
        return;
    rt_flight_stale = 0;
    uint32_t r;
    if (!rt_flight_guest(GEOMETRY, 0, 0, &r))
        rt_stop("flight geometry: no dispatch row", 0x0BD720E7u, 0);
    ++rt_flight_geometries;
}
