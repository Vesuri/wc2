/* The player's view between world steps (interpolation-plan I4.3, design.md D32): the
 * renderer on a copy. Before a drawn pass's draw (annotations/hle.csv flight_draw,
 * rt_entry.s) the player's basis (slot 0, DS:4D26h, 506Eh, 53B6h) is turned by the
 * fraction of the next world step that has elapsed (the clock's debt over the frame
 * duration, src/runtime/flight_clock.c), the steps of that step from the guest's own
 * rate map (WC2.EXE+04769) run on saved state after the steering preview (D33: the
 * guest's steering routine WC2.EXE+04467 for each key the next input's key read posts
 * an event for, flight_steer_keys), the steps the next input will set, and the camera slot refreshed from it (the world's camera call, 1850:002A);
 * the draw and the pass tail see the copy; the flight_wait row puts the authoritative
 * basis and the camera slot back. The world's own rotation stays the authority (the
 * original's rounding: tests/test_flight_view.py). The guest routines run as the effect
 * capture's do (sfx.c): far calls on the guest's stack below its SP, through their
 * dispatch rows (annotations/entries.csv), rt_guest_call (rt_entry.s's sfx_call keeps
 * the guest registers and state block around).
 *
 * Owned: the scheduler on, the player in no action (DS:6752h = -1) or the burner's
 * (1: the rate map, the rotation and the keyboard steering treat it as none,
 * tests/test_flight_view.py, test_flight_steer.py) and no recorder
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
 * when it has no dispatch row. Also the world step's work (flight_tick.c). */
int rt_flight_guest(uint16_t seg, uint16_t ip, uint16_t ret_seg, uint16_t ret_ip,
                    const uint16_t *arg, int n, uint32_t *dxax)
{
    uint16_t cs = (uint16_t)(load_segment + seg), ret_cs = (uint16_t)(load_segment + ret_seg);
    uint16_t sp = rt_r.sp;
    void *code = rt_lookup(cs, ip, 1);
    if (!code)
        return 0;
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

/* The view's calls: the view off when a routine has no dispatch row. */
static int call(uint16_t seg, uint16_t ip, uint16_t ret_seg, uint16_t ret_ip,
                const uint16_t *arg, int n, uint32_t *dxax)
{
    if (rt_flight_guest(seg, ip, ret_seg, ret_ip, arg, n, dxax))
        return 1;
    view_off = 1;
    return 0;
}

/* the routines, and the return sites of the program's own calls of them */
#define RATE 0x03CA, 0x0AC9, 0x03CA, 0x0FE4     /* WC2.EXE+04769 from input's +04C81 */
#define COS 0x0E9B, 0x015D, 0x0BD7, 0x0AE6      /* +0EB0D from the axis rotation's +0C851 */
#define SIN 0x0E9B, 0x0101, 0x0BD7, 0x0AF6      /* +0EAB1 from +0C861 */
#define CAMERA 0x1850, 0x002A, 0x03CA, 0x04E6   /* the stub cell from the world wrapper's +04181 */
#define STEER 0x03CA, 0x07C7, 0x03CA, 0x0EF3    /* +04467 from the event loop's +04B90 */

/* what the preview and the rate map write: the ramps DS:440Eh, 4410h, 4412h, DS:00DCh,
 * the action DS:6752h and the steps; the key codes DS:43C0h, 43C1h */
static const uint16_t preview_at[8] = {0x440E, 0x4410, 0x4412, 0x00DC, 0x6752, 0x60D6, 0x6162, 0x61EE};

/* The steering the next input will run (D33): for each key its key read posts a press
 * or repeat event for, the event loop's 43C0h = the key and the steering call, 43C1h the
 * code input copied at its start (+04853). Not in view 4 (DS:9389h, input's other
 * path) or with the keypad mapped (DS:D174h, the key reader skips those keys). */
static int steer(void)
{
    if (rd16(D(0x9389)) == 4 || rd16(D(0xD174)) != 0)
        return 1;
    uint8_t held[FLIGHT_STEER_KEYS], count[FLIGHT_STEER_KEYS], pick[FLIGHT_STEER_KEYS];
    for (int i = 0; i < FLIGHT_STEER_KEYS; i++) {
        held[i] = rd8(D(0xD184 + flight_steer_key[i]));
        count[i] = rd8(D(0xCFEC + flight_steer_key[i]));
    }
    int rep = (int8_t)rd8(D(0xA318)) + (int8_t)rd8(D(0xA319));
    int n = flight_steer_keys(held, count, rep, pick);
    uint8_t last = rd8(D(0x43C0));
    uint32_t r;
    for (int i = 0; i < n; i++) {
        wr8(D(0x43C1), last);
        wr8(D(0x43C0), pick[i]);
        if (!call(STEER, 0, 0, &r))
            return 0;
    }
    return 1;
}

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
    uint16_t action = rd16(D(0x6752));
    if ((action != 0xFFFF && action != 1) || rd16(D(0x8FCB)) != 0)
        return;
    uint32_t debt = rt_flight_clock.debt, period = rt_flight_clock.period, r;
    if (debt == 0 || period == 0)
        return;                     /* at the step: the world's own basis */
    uint16_t kept_w[8];
    for (int k = 0; k < 8; k++)
        kept_w[k] = rd16(D(preview_at[k]));
    uint8_t code[2] = {rd8(D(0x43C0)), rd8(D(0x43C1))};
    int ok = steer() && call(RATE, 0, 0, &r);
    int16_t step[3];
    for (int k = 0; k < 3; k++)
        step[k] = (int16_t)rd16(D(steps_at[k]));
    for (int k = 0; k < 8; k++)
        wr16(D(preview_at[k]), kept_w[k]);
    wr8(D(0x43C0), code[0]);
    wr8(D(0x43C1), code[1]);
    if (!ok)
        return;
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
    rt_flight_stale = 1;            /* the projections are the copy's (flight_predict.c) */
}
