/* Renderer-only prediction (interpolation-plan I5, design.md D32): the arithmetic and the
 * continuity rules, pure fixed point (src/runtime/flight_predict_math.c, compiled for the
 * host by tests/test_flight_predict.py); the runtime side is src/runtime/flight_predict.c.
 *
 * A slot's state as the world leaves it (flight-timing.md "State"): position DS:56FEh and
 * velocity DS:5A46h (3 longs each, 8 fraction bits), class DS:64AAh and lifetime DS:5D8Eh
 * and action DS:6752h (words), model DS:4B3Ch (a byte). */
#ifndef FLIGHT_PREDICT_H
#define FLIGHT_PREDICT_H
#include <stdint.h>

typedef struct {
    int32_t pos[3], vel[3];
    uint16_t cls, life, action;
    uint8_t model;
} flight_slot;

int32_t flight_scale(int32_t v, int32_t num, int32_t den);
int flight_continues(const flight_slot *old, const flight_slot *now);
#endif
