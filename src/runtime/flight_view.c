/* The player's view between world steps (interpolation-plan I4.3, design.md D32): the
 * renderer on a copy. Before a drawn pass's draw (annotations/hle.csv flight_draw,
 * rt_entry.s) the player's basis (slot 0, DS:4D26h, 506Eh, 53B6h) is turned by the
 * fraction of the next world step that has elapsed (the clock's debt over the frame
 * duration, src/runtime/flight_clock.c), the steps of that step from the guest's own
 * rate map (WC2.EXE+04769, run on saved state: the steps input will set from the ramps
 * it left), and the camera slot refreshed from it (the world's camera call, 1850:002A);
 * the draw and the pass tail see the copy; the flight_wait row puts the authoritative
 * basis and the camera slot back. The world's own rotation stays the authority (the
 * original's rounding: tests/test_flight_view.py). The guest routines run as the effect
 * capture's do (sfx.c): far calls on the guest's stack below its SP, through their
 * dispatch rows (annotations/entries.csv), rt_guest_call (rt_entry.s's sfx_call keeps
 * the guest registers and state block around).
 *
 * Owned: the scheduler on, the player in no action (DS:6752h = -1) and no recorder
 * playback (DS:8FCBh = 0); else the pictures draw the world's own state. */
#include "runtime.h"
#include "flight_view.h"

#define D(off) lin(G_DS, (off))

/* slot 0's basis and the camera slot's (67) basis, position and velocity: the copy's
 * extent (the world's camera call writes only these, flight-timing.md "State") */
static const uint16_t kept[8] = {0x4D26, 0x506E, 0x53B6, 0x504A, 0x5392, 0x56DA, 0x5A22, 0x5D6A};
static const uint16_t steps_at[3] = {0x60D6, 0x6162, 0x61EE};
#define STEP_MAX 89

uint8_t rt_flight_view_on;          /* a copy drawn: flight_wait restores */
static uint8_t trig_done, view_off;
static int32_t angle[2 * STEP_MAX + 1];
static uint32_t saved[8][3];
static uint16_t saved_ds;           /* DGROUP when the copy was made */
uint32_t rt_flight_view_pictures;   /* copies drawn (diagnostic) */
/* the last 64 copies (diagnostic, amiga/perf_flight.gdb): the clock's steps run and
 * debt, the world's forward vector (DS:53B6h) and the copy's */
struct flight_view_log { uint32_t issued, debt; int32_t world[3], copy[3]; };
struct flight_view_log rt_flight_view_log[64];

uint32_t rt_guest_call(uint32_t sentinel);
void *rt_lookup(uint32_t cs, uint32_t ip, uint32_t far);

static void push(uint16_t v)
{
    rt_r.sp = (uint16_t)(rt_r.sp - 2);
    wr16(lin(G_SS, rt_r.sp), v);
}

/* The far routine at the program's seg:ip with word arguments (left to right) on the
 * guest's stack; DX:AX back. Its return address is a real one, the program's ret_seg:
 * ret_ip after one of its own calls of the routine (never run: rt_guest_call returns when
 * the routine's RETF reaches it), so the overlay manager's stubs see a root caller. 0
 * and the view off when it has no dispatch row. */
static int call(uint16_t seg, uint16_t ip, uint16_t ret_seg, uint16_t ret_ip,
                const uint16_t *arg, int n, uint32_t *dxax)
{
    uint16_t cs = (uint16_t)(load_segment + seg), ret_cs = (uint16_t)(load_segment + ret_seg);
    uint16_t sp = rt_r.sp;
    void *code = rt_lookup(cs, ip, 1);
    if (!code) {
        view_off = 1;
        return 0;
    }
    while (n--)
        push(arg[n]);
    push(ret_cs);
    push(ret_ip);
    rt_deliver_cs = cs;
    rt_deliver_ip = ip;
    rt_deliver_code = code;
    rt_guest_call((uint32_t)ret_cs << 16 | ret_ip);
    *dxax = (uint32_t)rt_r.dx << 16 | rt_r.ax;
    rt_r.sp = sp;
    return 1;
}

/* the routines, and the return sites of the program's own calls of them */
#define RATE 0x03CA, 0x0AC9, 0x03CA, 0x0FE4     /* WC2.EXE+04769 from input's +04C81 */
#define COS 0x0E9B, 0x015D, 0x0BD7, 0x0AE6      /* +0EB0D from the axis rotation's +0C851 */
#define SIN 0x0E9B, 0x0101, 0x0BD7, 0x0AF6      /* +0EAB1 from +0C861 */
#define CAMERA 0x1850, 0x002A, 0x03CA, 0x04E6   /* the stub cell from the world wrapper's +04181 */

/* Each step's angle as the guest's rotation turns it: atan2 of its sine and cosine. */
static int trig(void)
{
    for (int s = -STEP_MAX; s <= STEP_MAX; s++) {
        uint16_t arg = (uint16_t)s;
        uint32_t c, sn;
        if (!call(COS, &arg, 1, &c) || !call(SIN, &arg, 1, &sn))
            return 0;
        angle[s + STEP_MAX] = flight_angle((int16_t)sn, (int16_t)c);
    }
    trig_done = 1;
    return 1;
}

/* rt_entry.s (flight_draw, by sfx_call): the copy for this picture. */
void rt_flight_view_draw(void)
{
    if (view_off || !rt_flight_smooth || !rt_flight_ready || rt_flight_view_on)
        return;
    if (!trig_done && !trig())
        return;
    if (rd16(D(0x6752)) != 0xFFFF || rd16(D(0x8FCB)) != 0)
        return;
    uint32_t debt = rt_flight_clock.debt, period = rt_flight_clock.period, r;
    if (debt == 0 || period == 0)
        return;                     /* at the step: the world's own basis */
    uint16_t rate_kept[4];          /* what the rate map writes: DS:6752h, 60D6h, 6162h, 61EEh */
    rate_kept[0] = rd16(D(0x6752));
    for (int k = 0; k < 3; k++)
        rate_kept[k + 1] = rd16(D(steps_at[k]));
    if (!call(RATE, 0, 0, &r))
        return;
    int16_t step[3];
    for (int k = 0; k < 3; k++)
        step[k] = (int16_t)rd16(D(steps_at[k]));
    wr16(D(0x6752), rate_kept[0]);
    for (int k = 0; k < 3; k++)
        wr16(D(steps_at[k]), rate_kept[k + 1]);
    int32_t turn[3];
    int any = 0;
    for (int k = 0; k < 3; k++) {
        if (step[k] > STEP_MAX || step[k] < -STEP_MAX)
            return;
        turn[k] = angle[step[k] + STEP_MAX] / (int32_t)period * (int32_t)debt;
        any |= turn[k] != 0;
    }
    if (!any)
        return;
    int32_t q8[9];
    saved_ds = G_DS;
    for (int v = 0; v < 8; v++)
        for (int j = 0; j < 3; j++)
            saved[v][j] = rd32(D(kept[v] + 4 * j));
    for (int k = 0; k < 9; k++)
        q8[k] = (int32_t)saved[k / 3][k % 3];
    flight_basis b;
    flight_from_q8(&b, q8);
    flight_turn(&b, &b, turn);
    flight_to_q8(q8, &b);
    for (int k = 0; k < 9; k++)
        wr32(D(kept[k / 3] + 4 * (k % 3)), (uint32_t)q8[k]);
    struct flight_view_log *l = &rt_flight_view_log[rt_flight_view_pictures & 63];
    l->issued = rt_flight_clock.issued;
    l->debt = debt;
    for (int j = 0; j < 3; j++) {
        l->world[j] = (int32_t)saved[2][j];
        l->copy[j] = q8[6 + j];
    }
    rt_flight_view_on = 1;
    ++rt_flight_view_pictures;
    call(CAMERA, 0, 0, &r);
}

/* After the pass tail (flight_wait) and at the loop's exit: the world's state back. */
void rt_flight_view_restore(void)
{
    if (!rt_flight_view_on)
        return;
    for (int v = 0; v < 8; v++)
        for (int j = 0; j < 3; j++)
            wr32(lin(saved_ds, kept[v] + 4 * j), saved[v][j]);
    rt_flight_view_on = 0;
}
