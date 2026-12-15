/* Renderer-only prediction's arithmetic and continuity rules (interpolation-plan I5.2,
 * I5.3; the Wing Commander project's phase 10, its src/timing_scene.s). Pure fixed point,
 * free of the runtime's m68k inline code, so tests/test_flight_predict.py compiles it for
 * the host; the runtime side is src/runtime/flight_predict.c. */
#include "flight_predict.h"

/* v * num / den truncated toward zero, den > 0, 0 <= num <= den: the quotient and the
 * remainder split so no product leaves 32 bits (WC1's timing_scene_scale). */
int32_t flight_scale(int32_t v, int32_t num, int32_t den)
{
    int32_t q = v / den, r = v - q * den;
    return q * num + r * num / den;
}

/* The thrust actions: changes among them are continuous motion, not a cut (WC1's -1, 1,
 * 3; WC2 has none and the burner's 1, the brake setting none: flight-timing.md). */
static int thrust(uint16_t a)
{
    return a == 0xFFFF || a == 1;
}

static int32_t mag(int32_t v, int *ovf)
{
    if (v == INT32_MIN) {
        *ovf = 1;
        return 0;
    }
    return v < 0 ? -v : v;
}

/* 1 when the slot at the new step continues the snapshot's object and motion: the same
 * class and model, no lifetime reload (a lifetime is a signed word counting down, -1
 * permanent), the same action or two thrust actions, and per axis a displacement within
 * four prior velocities plus 25,600 (100 km, 8 fraction bits) of the prior velocity, with
 * no overflow (WC1's snapshot rules). */
int flight_continues(const flight_slot *old, const flight_slot *now)
{
    if (now->cls != old->cls || now->model != old->model)
        return 0;
    if ((int16_t)now->life > (int16_t)old->life)
        return 0;
    if (now->action != old->action && !(thrust(now->action) && thrust(old->action)))
        return 0;
    for (int k = 0; k < 3; k++) {
        int ovf = 0;
        int32_t moved, d;
        if (__builtin_sub_overflow(now->pos[k], old->pos[k], &moved)
            || __builtin_sub_overflow(moved, old->vel[k], &d))
            return 0;
        int32_t dev = mag(d, &ovf), speed = mag(old->vel[k], &ovf);
        if (ovf || speed >= 0x10000000)
            return 0;
        if ((uint32_t)dev > (uint32_t)speed * 4 + 25600)
            return 0;
    }
    return 1;
}
