/* The player's view between world steps (interpolation-plan I4.3, design.md D32): the
 * player's basis turned every picture by the fraction of the next step's rotation that
 * has elapsed. Pure fixed point, free of the runtime's m68k inline code, so
 * tests/test_flight_view.py compiles it for the host (src/runtime/flight_view_math.c);
 * the runtime side is src/runtime/flight_view.c.
 *
 * A basis is the guest's three vectors of a slot (DS:4D26h, 506Eh, 53B6h, 3 longs each
 * with 8 fraction bits, unit length 256), here with 14 fraction bits (unit 16384). The
 * guest's basis stays authoritative: the world turns it by its own rotation at each
 * step; the pictures between draw a turned copy (the renderer on copies, D32).
 * Angles: 2^24 a turn. */
#ifndef FLIGHT_VIEW_H
#define FLIGHT_VIEW_H
#include <stdint.h>

#define FLIGHT_TURN     (1L << 24)

typedef struct {
    int32_t v[3][3];    /* v[0] DS:4D26h, v[1] 506Eh, v[2] 53B6h; x, y, z */
} flight_basis;

/* atan2(s, c) for c > 0: the angle of one step that the guest's rotation turns, from its
 * sine and cosine of the step (each 256 a unit). */
int32_t flight_angle(int32_t s, int32_t c);

/* The guest's per-slot rotation order with these angles: the step at DS:60D6h turns
 * (v[1], v[2]), 6162h (v[2], v[0]), 61EEh (v[0], v[1]); each pair (a, b) to
 * (a cos - b sin, b cos + a sin). A pure rotation: lengths and the guest's rounding of
 * its basis kept (no rebuild), so a picture at a step's start is the guest's own basis. */
void flight_turn(flight_basis *out, const flight_basis *in, const int32_t angle[3]);

/* The steering preview (design.md D33): of the keys the guest's steering routine
 * (WC2.EXE+04467) acts on, flight_steer_key (its tables 03CA:0A78h and 0A6Ah: the rolls
 * ',' '.' Ins Del and the keypad's directions; keypad 5 left out, it re-centres the mouse),
 * those the next input's key read posts a press or repeat event for, in its order
 * (ascending scan codes): held[i] and count[i] are the key's DS:D184h and DS:CFECh bytes,
 * rep is DS:A318h + DS:A319h (signed bytes). The key reader (WC2.EXE+10100) posts for a
 * held key (bit 40h, not 80h) when its count is 0 (a press) or rep <= count (a repeat).
 * The keys go to pick; their number is returned. */
#define FLIGHT_STEER_KEYS 12
extern const uint8_t flight_steer_key[FLIGHT_STEER_KEYS];
int flight_steer_keys(const uint8_t held[FLIGHT_STEER_KEYS], const uint8_t count[FLIGHT_STEER_KEYS],
                      int rep, uint8_t pick[FLIGHT_STEER_KEYS]);

void flight_from_q8(flight_basis *b, const int32_t q8[9]);
void flight_to_q8(int32_t q8[9], const flight_basis *b);
#endif
