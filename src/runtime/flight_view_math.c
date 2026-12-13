/* The player's view between world steps: fixed-point rotation (flight_view.h). */
#include "flight_view.h"

#define STEPS 22
/* atan(2^-i) in 2^24 a turn, and the CORDIC gain's reciprocal in 28 fraction bits */
static const int32_t atan_step[STEPS] = {
    2097152, 1238021, 654136, 332050, 166669, 83416, 41718, 20860, 10430, 5215, 2608,
    1304, 652, 326, 163, 81, 41, 20, 10, 5, 3, 1};
#define GAIN_Q28 163008219L
#define QUARTER (FLIGHT_TURN / 4)

int32_t flight_angle(int32_t s, int32_t c)
{
    int32_t x = c << 16, y = s << 16, z = 0;
    for (int i = 0; i < STEPS; i++) {
        int32_t xi = x >> i, yi = y >> i;
        if (y > 0) {
            x += yi;
            y -= xi;
            z += atan_step[i];
        } else {
            x -= yi;
            y += xi;
            z -= atan_step[i];
        }
    }
    return z;
}

/* cos and sin of |z| <= a quarter turn, 14 fraction bits */
static void sincos(int32_t z, int32_t *c, int32_t *s)
{
    int32_t x = GAIN_Q28, y = 0;
    for (int i = 0; i < STEPS; i++) {
        int32_t xi = x >> i, yi = y >> i;
        if (z >= 0) {
            x -= yi;
            y += xi;
            z -= atan_step[i];
        } else {
            x += yi;
            y -= xi;
            z += atan_step[i];
        }
    }
    *c = (x + (1L << 13)) >> 14;
    *s = (y + (1L << 13)) >> 14;
}

static void turn_pair(int32_t *a, int32_t *b, int32_t angle)
{
    while (angle) {
        int32_t z = angle > QUARTER / 2 ? QUARTER / 2 : angle < -QUARTER / 2 ? -QUARTER / 2 : angle;
        int32_t c, s;
        angle -= z;
        sincos(z, &c, &s);
        for (int k = 0; k < 3; k++) {
            int32_t ak = a[k], bk = b[k];
            a[k] = (ak * c - bk * s + (1L << 13)) >> 14;
            b[k] = (bk * c + ak * s + (1L << 13)) >> 14;
        }
    }
}

void flight_turn(flight_basis *out, const flight_basis *in, const int32_t angle[3])
{
    static const uint8_t pair[3][2] = {{1, 2}, {2, 0}, {0, 1}};
    if (out != in)
        *out = *in;
    for (int k = 0; k < 3; k++)
        turn_pair(out->v[pair[k][0]], out->v[pair[k][1]], angle[k]);
}

void flight_from_q8(flight_basis *b, const int32_t q8[9])
{
    for (int k = 0; k < 9; k++)
        b->v[k / 3][k % 3] = q8[k] * 64;
}

void flight_to_q8(int32_t q8[9], const flight_basis *b)
{
    for (int k = 0; k < 9; k++)
        q8[k] = (b->v[k / 3][k % 3] + 32) >> 6;
}
