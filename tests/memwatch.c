/* Memory-access filter for tests/host_run.py: Unicorn memory hooks in C that
 * pass an access to the Python hook only when a byte it touches is one the
 * host run's checks act on, so Python sees exactly the accesses it acts on
 * (a superset: the Python hooks keep their own tests).
 *
 * Reads: a machine byte (host_run.machine_ranges), a byte the IRQ monitor
 * marks with any of `rbits` (irq_monitor.WRITTEN: a handler-written byte).
 * Writes: a masked dead-stack byte, the dead PUSHF word's address, a byte the
 * monitor marks with any of `wbits` (ACCESSED; BUFFER, a byte a handler read
 * through a runtime-class pointer). Inside a delivered handler (`all`) every access goes to Python.
 * VRAM writes in mode 13h (BDA 0449h) are recorded here, one byte per pixel.
 * A main access the monitor would count as a covered sync access (its
 * main_access: not in a service, generated code, IF set, the pc's label's
 * irq-sync rows cover it) and that nothing else watches is counted here per
 * label (`found`) instead; the monitor adds the counts at its finish.
 * Guest memory is reversed: linear byte a is at address top - a. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef bool (*mem_cb)(void *uc, int type, uint64_t addr, int size, int64_t value, void *user);
typedef int (*mem_read_fn)(void *uc, uint64_t addr, void *buf, size_t size);
typedef int (*reg_read_fn)(void *uc, int regid, void *value);

enum { REG_PC = 18, STATE_IF = 11 };    /* tests/uc.py M68K["pc"]; host_run.state(11, 1) */

struct watch {
    uint64_t top;
    uint64_t size;              /* guest bytes */
    const uint8_t *mon;         /* the monitor's mask, NULL before its layout */
    const uint8_t *machine;
    const uint8_t *dead;        /* masked dead-stack bytes */
    uint8_t *vram;              /* 64000: stored in mode 13h since the last present */
    mem_cb read_cb;
    mem_cb write_cb;
    mem_read_fn mem_read;
    int64_t dead_flags;         /* the dead PUSHF word's linear address, -1 none */
    int64_t all;
    int64_t rbits, wbits;
    int64_t seen[2], passed[2]; /* reads, writes */
    /* the covered sync accesses (set by the monitor's layout; labels 0: off) */
    int64_t in_service;         /* host_run.in_service */
    uint64_t code_lo, code_hi;  /* host_run.code: the generated code */
    reg_read_fn reg_read;
    const uint32_t *label_at;   /* the guest labels' 68k addresses, sorted */
    int64_t labels;
    const uint32_t *sync_start; /* label k's ranges: [sync_start[k], sync_start[k + 1]) */
    const uint32_t *sync_lo, *sync_hi;     /* linear, inclusive */
    int64_t *found;             /* per label */
    int64_t counted;
    int64_t buffer_bits;        /* irq_monitor.BUFFER: a write of one goes to Python */
};

static bool covered(void *uc, int64_t lin, int size, struct watch *w)
{
    uint32_t pc = 0;
    uint8_t f = 0;
    if (!w->labels || w->in_service || w->reg_read(uc, REG_PC, &pc) ||
        pc < w->code_lo || pc >= w->code_hi ||
        w->mem_read(uc, w->top + STATE_IF, &f, 1) || !f) {
        return false;
    }
    int64_t lo = 0, hi = w->labels;     /* the last label at or below pc */
    while (lo < hi) {
        int64_t mid = (lo + hi) / 2;
        if (w->label_at[mid] <= pc) {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    if (lo == 0) {
        return false;
    }
    int64_t k = lo - 1;
    for (uint32_t r = w->sync_start[k]; r < w->sync_start[k + 1]; ++r) {
        if (w->sync_lo[r] <= lin && lin + size - 1 <= w->sync_hi[r]) {
            ++w->found[k];
            ++w->counted;
            return true;
        }
    }
    return false;
}

bool watch_read(void *uc, int type, uint64_t addr, int size, int64_t value, struct watch *w)
{
    uint64_t lin = w->top - addr - (uint64_t)size + 1;
    ++w->seen[0];
    if (!w->all) {
        bool machine = false, mon = false;
        for (int k = 0; k < size; ++k) {
            uint64_t a = lin + (uint64_t)k;
            if (a < w->size) {
                machine = machine || w->machine[a];
                mon = mon || (w->mon && (w->mon[a] & w->rbits));
            }
        }
        if (!machine && (!mon || covered(uc, (int64_t)lin, size, w))) {
            return true;
        }
    }
    ++w->passed[0];
    return w->read_cb(uc, type, addr, size, value, NULL);
}

bool watch_write(void *uc, int type, uint64_t addr, int size, int64_t value, struct watch *w)
{
    int64_t lin = (int64_t)(w->top - addr - (uint64_t)size + 1);
    ++w->seen[1];
    if (!w->all && !(w->dead_flags >= lin && w->dead_flags < lin + size)) {
        bool other = false, mon = false;  /* a dead or buffer byte; a monitor byte */
        for (int k = 0; k < size; ++k) {
            uint64_t a = (uint64_t)lin + (uint64_t)k;
            if (a < w->size) {
                other = other || w->dead[a] || (w->mon && (w->mon[a] & w->buffer_bits));
                mon = mon || (w->mon && (w->mon[a] & w->wbits));
            }
        }
        if (!other && (!mon || covered(uc, lin, size, w))) {
            return true;
        }
    }
    ++w->passed[1];
    return w->write_cb(uc, type, addr, size, value, NULL);
}

bool watch_vram(void *uc, int type, uint64_t addr, int size, int64_t value, struct watch *w)
{
    uint8_t mode = 0;
    (void)type;
    (void)value;
    if (w->mem_read(uc, w->top - 0x449, &mode, 1) || mode != 0x13) {
        return true;
    }
    int64_t off = (int64_t)(w->top - addr - (uint64_t)size + 1) - 0xA0000;
    for (int k = 0; k < size; ++k) {
        if (off + k >= 0 && off + k < 64000) {
            w->vram[off + k] = 1;
        }
    }
    return true;
}
