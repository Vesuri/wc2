/* SWOTL runtime: the machine the generated code runs on (DOS 5 / BIOS / EMS /
 * ports as the DOSBox-X reference presents them) and the rt_* entries of the
 * generated-code contract (docs/translator-design.md). Platform services
 * (files, log, exit) come from platform.h. */
#ifndef WC2_RUNTIME_H
#define WC2_RUNTIME_H

#include <stdint.h>

/* Guest registers in the order rt_entry.s stores them (d0-d5, a4, a5). */
struct rt_regs {
    uint16_t ax, cx, dx, bx, sp, bp, si, di;
};

extern struct rt_regs rt_r;
extern uint8_t *rt_guest;          /* a6: TOP, guest linear 0 (reversed); state block above */

#define RT_GUEST_BYTES 0x110000u   /* 1 MiB + HMA (A20 on) */
#define RT_STATE_BYTES 16u
/* EMS pages (ems.c): the reference's 164 (16 KiB, memsize = 4) are counted and
 * allocated (the game takes them all, AH=43h BX=A4h); the store after guest RAM
 * holds only the first RT_EMS_STORE_PAGES. The game maps logical pages 0-61 on
 * the m1-m6 routes (docs/external-surface.md "EMS"); a map of any page outside
 * the store stops, naming it (raise the store then). */
#define RT_EMS_PAGES 0x00a4u
#define RT_EMS_STORE_PAGES 64u
#define RT_EMS_PAGE 0x4000u
#define RT_EMS_BYTES (RT_EMS_STORE_PAGES * RT_EMS_PAGE)

/* State block (translator/lower.py STATE_EQU), native big-endian. */
#define G_CCR  (rt_guest[16])      /* C=CF V=OF Z=ZF N=SF */
#define G_PF   (rt_guest[14])
#define G_AF   (rt_guest[13])
#define G_DF   (rt_guest[12])
#define G_IF   (rt_guest[11])
#define G_TF   (rt_guest[10])
#define G_IRQ  (rt_guest[9])       /* poll points call rt_irq (RT_RAISE_IRQ, machine.c) */
#define G_FX   (*(uint16_t *)(rt_guest + 7))
#define G_ES   (*(uint16_t *)(rt_guest + 5))
#define G_SS   (*(uint16_t *)(rt_guest + 3))
#define G_DS   (*(uint16_t *)(rt_guest + 1))

#define CCR_C 1
#define CCR_Z 4

static inline uint32_t lin(uint16_t seg, uint16_t off) { return ((uint32_t)seg << 4) + off; }

/* Guest memory: the runtime reaches it only through these (docs/speed-plan.md
 * R1). It is reversed (translator/lower.py): the byte at linear a lives at
 * rt_guest - a. A span is the host bytes holding guest a..a+n-1 (in reverse),
 * for platform I/O and opaque page copies; rt_span_order puts a span in guest
 * order and back (the same call both ways). */
/* Self-modified regions (translator/smc.py): a store into one drops their
 * cell caches. smc_lo..smc_hi: the generated program's bounds, linear. */
extern const uint32_t smc_lo, smc_hi;
void smc_expose(void);
static inline void rt_wrote(uint32_t a, uint32_t n)
{
    if (n && a <= smc_hi && a + n - 1 >= smc_lo) {
        smc_expose();
    }
}
/* EMS frame pages are copied in on first access (ems.c): every runtime access
 * that meets the frame reports itself first. */
void rt_ems_touch(uint32_t a, uint32_t n);
void rt_ems_segments(void);
void rt_ems_irq_enter(void);           /* around an interrupt's handler (ems.c) */
void rt_ems_irq_leave(void);
extern uint32_t rt_ems_irq_remaps;
void rt_ems_cache_clear(void);
void rt_ems_cache_restore(void);
extern uint32_t rt_ems_ds_exits;   /* listed code left with DS at the frame (ems.c) */
void rt_ems_sync(void);
extern uint16_t rt_ems_mapped[4];
extern uint8_t rt_ems_live[4];
static inline void rt_frame(uint32_t a, uint32_t n)
{
    if (n && a <= 0xeffffu && a + n > 0xe0000u) {
        rt_ems_touch(a, n);
    }
}
static inline uint8_t rd8(uint32_t a) { rt_frame(a, 1); return *(rt_guest - a); }
static inline void wr8(uint32_t a, uint8_t v) { rt_frame(a, 1); rt_wrote(a, 1); *(rt_guest - a) = v; }
/* A guest word or dword is a native one ending at the guest address, at any
 * alignment (the 68020's; gcc would split it into bytes). */
typedef uint16_t __attribute__((may_alias)) rt_u16;
typedef uint32_t __attribute__((may_alias)) rt_u32;
static inline uint16_t rd16(uint32_t a)
{
    uint16_t v;
    rt_frame(a, 2);
    __asm__("move.w %1,%0" : "=d"(v) : "m"(*(const rt_u16 *)(rt_guest - a - 1)));
    return v;
}
static inline void wr16(uint32_t a, uint16_t v)
{
    rt_frame(a, 2);
    rt_wrote(a, 2);
    __asm__("move.w %1,%0" : "=m"(*(rt_u16 *)(rt_guest - a - 1)) : "d"(v));
}
static inline uint32_t rd32(uint32_t a)
{
    uint32_t v;
    rt_frame(a, 4);
    __asm__("move.l %1,%0" : "=d"(v) : "m"(*(const rt_u32 *)(rt_guest - a - 3)));
    return v;
}
static inline void wr32(uint32_t a, uint32_t v)
{
    rt_frame(a, 4);
    rt_wrote(a, 4);
    __asm__("move.l %1,%0" : "=m"(*(rt_u32 *)(rt_guest - a - 3)) : "d"(v));
}
static inline uint8_t *rt_span(uint32_t a, uint32_t n) { rt_frame(a, n); return rt_guest - a - n + 1; }
/* A span the runtime stores into. */
static inline uint8_t *rt_span_w(uint32_t a, uint32_t n) { rt_wrote(a, n); return rt_span(a, n); }
static inline void rt_span_order(uint8_t *span, uint32_t n)
{
    for (uint8_t *lo = span, *hi = span + n; hi - lo > 1; ) {
        uint8_t t = *lo;
        *lo++ = *--hi;
        *hi = t;
    }
}
static inline void rt_fill(uint32_t a, uint8_t v, uint32_t n)
{
    for (uint8_t *p = rt_span_w(a, n); n--; ) {
        *p++ = v;
    }
}

static inline void set_cf(int on) { G_CCR = on ? (G_CCR | CCR_C) : (G_CCR & ~CCR_C); }
static inline void set_zf(int on) { G_CCR = on ? (G_CCR | CCR_Z) : (G_CCR & ~CCR_Z); }
#define AL(r) ((uint8_t)(r))
#define AH(r) ((uint8_t)((r) >> 8))
#define SET_AL(r, v) ((r) = ((r) & 0xff00) | (uint8_t)(v))
#define SET_AH(r, v) ((r) = ((r) & 0x00ff) | (uint16_t)((uint8_t)(v)) << 8)

/* Generated program (build/gen/program.s). */
struct rt_dispatch_row {
    uint16_t cs, ip, overlay, far;    /* far: a far transfer may enter (R14e) */
    void *code;
};
extern const uint32_t dispatch_count;
extern const struct rt_dispatch_row dispatch_table[];
extern const uint32_t load_segment;
extern const uint32_t overlay_count;     /* VROOMM overlays (emit.py) */
extern const uint16_t overlay_stubs[];   /* each one's stub segment, id 1 first */

/* Reference: environment block; its MCB is the first one DOS gives programs. */
#define RT_ENV_SEG 0x07ca

/* Reference: INT 21h AH=1Bh returns DS:BX here, at the media descriptor byte. */
#define MEDIA_SEG 0x0410
#define MEDIA_OFF 0x0059

/* machine.c */
uint16_t rt_flags_word(void);
void rt_set_flags_word(uint16_t f);
/* Machine model, EXEC of SWOTL.EXE. `mem`: RT_GUEST_BYTES + RT_STATE_BYTES +
 * RT_EMS_BYTES (guest RAM reversed, the state block, the EMS store). */
void rt_start(uint8_t *mem);
extern uint16_t rt_entry_cs, rt_entry_ip;

/* services */
void rt_int21(uint16_t cs, uint16_t ip);
void rt_int10(void);
extern uint8_t rt_dac[768];      /* video.c: 6-bit R, G, B */
void rt_dac_out(uint16_t port, uint8_t v);  /* video.c: ports 3C7h-3C9h */
uint8_t rt_dac_in(void);
/* video.c: set to 1 (with RT_RAISE_IRQ) at each vertical blank by a platform
 * without a field task (rt_video_refresh at the next poll point; the host);
 * a published frame's changed rows are presented at the game's mouse poll,
 * or outside the graphics driver or when it returns while the game does not
 * poll (D9); 2: due, the platform's per-blank work done */
extern volatile uint8_t rt_present_due;
void rt_video_refresh(void);
void rt_video_frame(void);      /* INT 33h AX=3: the game's frame boundary */
void rt_video_flush(void);      /* diagnostic replay only (WC2_REPLAY): pending rows shown */
/* Production platforms with a vertical blank counter (rt_fields) set
 * rt_frame_cap: the frame boundary returns at most once per field, so each
 * frame takes at least one field of mouse motion (translator-design D9). Sync
 * builds and the host leave it 0. */
extern volatile uint32_t rt_fields;
extern uint8_t rt_frame_cap;
/* Production platforms set rt_mouse_scale: in flight, AX=0Bh motion is scaled
 * to a fixed frame time (input.c MOUSE_FRAME_MS). Sync builds and the host
 * leave it 0. */
extern uint8_t rt_mouse_scale;
/* Vertical mickeys per platform count (input.c): 2 as DOSBox-X, the
 * reference; production platforms with a real mouse set 1 (a PC driver's
 * AX=0Bh counts are equal per inch on both axes). */
extern uint8_t rt_mickeys_y;
/* Where a field task may interrupt the display path: empty; a test seam
 * (tests/test_display_queue.py runs the field task there). */
#define RT_FIELD_POINT() ((void)0)
void rt_int67(void);
void rt_dos_init(void);
void rt_dos_close(void);
uint16_t rt_psp(void);

/* hardware interrupts (machine.c): the platform appends a vector (08h tick,
 * 09h key make, 89h key break) at rt_irq_tail, then RT_RAISE_IRQ. While the
 * guest has IF = 0, rt_irq clears G_IRQ but keeps rt_irq_pending; every path
 * that sets IF copies rt_irq_pending into G_IRQ (sti, __set_flags,
 * rt_set_flags_word), so G_IRQ is never set without rt_irq_pending. */
#define RT_IRQ_RING 32
extern volatile uint8_t rt_irq_ring[RT_IRQ_RING];
extern volatile uint8_t rt_irq_tail;
extern volatile uint8_t rt_irq_pending;
#define RT_RAISE_IRQ() (rt_irq_pending = 1, *(volatile uint8_t *)&G_IRQ = 1)
void rt_bios_int08(void);
void rt_bios_int15(void);       /* a guest INT 15h intercept's chain (machine.c) */
/* Async IRQ0 (docs/irq-plan.md I6): the platform's tick interrupt calls
 * rt_irq_interrupt (rt_entry.s) when rt_irq0_ready, else posts vector 08h;
 * production (I8) then runs the posted ticks it may take (rt_irq0_take).
 * rt_irq0_running: a handler runs (either entry); rt_irq_mask: runtime services
 * in progress; rt_opl_pair: the main thread's OPL index/data pair is open;
 * rt_irq_hold: a generated non-atomic sync instruction runs. */
extern volatile uint8_t rt_irq0_running, rt_irq_mask, rt_opl_pair, rt_irq_hold, rt_irq_interrupting;
extern volatile uint8_t rt_key_hook_running;    /* machine.c rt_key_hook_enter/leave */
int rt_irq0_ready(void);
int rt_irq0_take(void);
void rt_irq_interrupt(void);
/* Production IRQ 7 at the end of a DSP block (machine.c): run from the
 * platform's block timer as IRQ0's handler is (rt_irq7_interrupt). */
extern volatile uint32_t rt_irq7_runs;
int rt_irq7_ready(void);
void rt_irq7_interrupt(void);
void rt_irq_abort(void) __attribute__((noreturn));
/* IRQ0 entry (rt_entry.s rt_irq_async, docs/irq-plan.md I4): the guest handler
 * of IVT 08h runs on a private guest stack, below a frame whose CS:IP is this
 * sentinel (B000:8000 down: backed, outside the compared RAM, unused by the
 * reference in mode 13h); the interrupted registers, state block and rt_r are
 * restored after it. rt_entry.s IRQ_SS/IRQ_SP. */
#define RT_IRQ_SS 0xb000
#define RT_IRQ_SP 0x8000
extern uint8_t rt_irq_saved[RT_STATE_BYTES + sizeof(struct rt_regs)];

/* Frame bench (docs/speed-plan.md M2): set by the platform at startup, never
 * in release or fixture runs. PIT ticks then follow guest progress instead
 * of a timer, so every build does the same guest work:
 * - RT_BENCH_FRAME_TICKS per RT_BENCH_FRAME_SERVICES runtime services, spread
 *   over them (the flight makes 4 services per frame; the m4 reference draws
 *   a frame every 9 ticks);
 * - in a spin (RT_BENCH_SPIN or more consecutive visits with IF set to one
 *   loop-head poll point, other sync points not counted): one per
 *   RT_BENCH_POLLS such visits. Poll visits are watched
 *   from each service, PIT channel 0 reload or such tick, for at most
 *   RT_BENCH_WATCH visits outside spins and until a spin ends (SPAZ's rate
 *   calibration counts loop iterations between two ticks: the reference
 *   count; the flight demo waits for a tick after loading its replay). */
#define RT_BENCH_FRAME_TICKS 9
#define RT_BENCH_FRAME_SERVICES 4
#define RT_BENCH_POLLS 8956
#define RT_BENCH_SPIN 8
#define RT_BENCH_WATCH 64
extern uint8_t rt_bench;
void rt_bench_watch(void);

/* The launch's command tail, the text after `WC2` (0: none, the reference
 * launch), set by the platform before the start (the Amiga's ARGS): the PSP's
 * tail at 80h and FCBs 1 and 2 as COMMAND.COM builds them (machine.c). */
extern const char *rt_command_tail;

/* input.c: the platform appends keyboard events (PC set 1 scan code, bit 7
 * break, RT_KEY_E0 for E0-prefixed keys), in sync builds (WC2_SYNC: host,
 * replay, bench) one per 09h interrupt it posts; production posts none and
 * rt_int_c drains them at service entry with IF set (docs/irq-plan.md I8) */
#define RT_KEY_RING 16
#define RT_KEY_E0 0x100
extern volatile uint16_t rt_key_ring[RT_KEY_RING];
extern volatile uint8_t rt_key_tail;
void rt_input_init(void);
void rt_keyboard_irq(uint16_t cs, uint16_t ip);
uint32_t rt_keyboard_drain(uint16_t cs, uint16_t ip);
/* The BIOS INT 09h's call of a guest INT 15h keyboard intercept (machine.c,
 * rt_entry.s rt_key_hook): the interrupted CS:IP and the scan code in, AL and
 * CF out; the handler runs as a hardware interrupt's (rt_irq0_running). */
extern uint16_t rt_hook_cs, rt_hook_ip;
extern uint8_t rt_hook_al, rt_hook_cf;
void rt_key_hook(void);
int rt_guest_vector(uint8_t vector);
int rt_key_available(void);
extern volatile uint32_t rt_key_polls;   /* input.c: the guest's keyboard polls */
extern volatile uint32_t rt_key_waits;   /* input.c: console reads that waited for a key */
/* A read that waits for a key (input.c): returns with one buffered, or stops
 * with `what`. rt_idle (rt_entry.s): one replayed interrupt of the reference's
 * DOS idle wait at RT_IDLE_SEG:RT_IDLE_OFF, RT_IDLE_DEPTH bytes below the INT
 * 21h caller's SP (DOSBox-X's INT 21h and INT 28h frames); 1 if one was posted. */
void rt_key_wait(const char *what, uint8_t vector, uint16_t cs, uint16_t ip);
int rt_idle(void);
extern uint16_t rt_idle_cs, rt_idle_ip;
extern uint8_t rt_idle_posted;
/* MEASURED (host-m4, 585 interrupts in the wait, all alike): the halt at
 * F000:D106; at the interrupt SS:SP is 12 bytes below the caller's, the INT
 * 28h frame DAF2 F000 <flags> above it, then the INT 21h frame. */
#define RT_IDLE_SEG 0xf000
#define RT_IDLE_OFF 0xd106
#define RT_IDLE_DEPTH 12
#define RT_IDLE_INT28_IP 0xdaf2
uint16_t rt_key_take(void);
void rt_int16(void);
void rt_int33(void);

/* ports.c */
extern volatile uint32_t rt_irq0_runs, rt_irq0_bios;  /* machine.c: IRQ0 deliveries */
extern uint32_t rt_pit_divisor;    /* channel 0 reload, 1..65536 */
extern uint8_t rt_opl[256];         /* AdLib registers as written (rt_entry.s rt_out8) */
extern uint8_t rt_opl_index;
extern uint8_t rt_opl_keyon[15];    /* key-on edges, wrapping: 0-8 the channels', 9-14 the rhythm drums' (fm_paula.h FM_KEYS) */
extern uint32_t rt_opl_keyon_at[10]; /* per source (fm_paula.h FM_SOURCES): rt_irq0_runs at its last key-on edge */
extern uint8_t rt_music_skip;        /* 1: HLE music_skip skips song starts */
#include "flight_clock.h"   /* the flight scheduler (P7.13 I4, D27, D32) */
/* a far routine of the program called from C (flight_view.c); 0 with no dispatch row */
int rt_flight_guest(uint16_t seg, uint16_t ip, uint16_t ret_seg, uint16_t ret_ip,
                    const uint16_t *arg, int n, uint32_t *dxax);
extern uint8_t rt_flight_drawing;    /* flight_tick.c: the scheduled draw and pass tail run */
void rt_flight_step_work(void);      /* flight_tick.c: the draw's world work, once a step */
void rt_flight_seeds(int visual);    /* flight_tick.c: the draw's own random seeds in or out */
void rt_flight_seeds_leave(void);    /* flight_tick.c: out, and seeded anew next flight */
extern uint8_t rt_flight_stale;      /* flight_predict.c: the last picture drew a staged pose */
void rt_flight_geometry(void);       /* flight_predict.c: the world-read projections rebuilt */
void rt_flight_geometry_now(void);   /* flight_predict.c: the geometry on the world's state, now */
void rt_flight_slots_keep(void);     /* flight_predict.c: the slots kept before a picture (I5.4) */
void rt_flight_slots_back(void);     /* flight_predict.c: and put back after its pass tail */
extern uint32_t rt_flight_restores;
void rt_flight_snapshot(void);       /* flight_predict.c: a world step's state kept, the cuts */
void rt_flight_predict_leave(void);  /* flight_predict.c: no history into the next flight */
extern uint8_t rt_opl_delay_skip;    /* 1: HLE opl_delay skips STRAX.DRV's OPL settle wait (D18) */
extern uint16_t rt_deliver_cs, rt_deliver_ip;
extern void *rt_deliver_code;
extern uint8_t rt_sb_playing;       /* ports.c: a DSP block plays; its IRQ 7 clears it */
extern uint8_t rt_sb_speaker;       /* ports.c: DSP D1h on, D3h off (Paula speech volume) */

/* Effect capture (sfx.c, owner decisions D13, D15): at the game's sound init
 * (HLE sfx_init) with rt_sfx_prerender_on, unless plat_sfx_cached keeps the
 * samples of rt_sfx_key (the CRC-32 of the file bytes the game read before:
 * rt_sfx_input from machine.c and dos.c), each effect id's OPL writes
 * in rt_sfx_capture[rt_sfx_first[id]..+rt_sfx_writes[id]), ticks of
 * STRAX.DRV's 60 Hz timer from its start (0); rt_sfx_ticks[id] the tick its
 * slot was released (0: held, the game stops it); rt_sfx_opl the registers the
 * captures start from. While rt_sfx_capturing, rt_out8's data writes go to
 * rt_sfx_write, not rt_opl, and PIT counter 0 latches read a count falling
 * 40h a latch from FFFFh (rt_sfx_pit_reset, ports.c). */
#define RT_SFX_IDS 56               /* the effect table (DS:0540h): ids 1-55 */
#define RT_SFX_WRITES 16384
struct rt_sfx_write { uint16_t tick; uint8_t reg, value; };
extern uint8_t rt_sfx_prerender_on;
extern volatile uint8_t rt_sfx_capturing;
extern struct rt_sfx_write rt_sfx_capture[RT_SFX_WRITES];
extern uint16_t rt_sfx_first[RT_SFX_IDS], rt_sfx_writes[RT_SFX_IDS], rt_sfx_ticks[RT_SFX_IDS];
extern uint8_t rt_sfx_opl[256];
extern uint32_t rt_sfx_captures;    /* completed captures */
extern uint32_t rt_sfx_key;         /* set at the sound init */
void rt_sfx_input(const uint8_t *p, uint32_t n);
void rt_sfx_write(uint32_t reg, uint32_t value);
void rt_sfx_init(void);
void rt_sfx_start(void);
void rt_sfx_pit_reset(void);
/* In play (fx_play.c): rt_sfx_starts[id] counts the starts the game made that
 * took a slot (HLE sfx_start), wrapping; rt_sfx_read the game's RT_SFX_SLOTS
 * effect slots and each OPL channel's slot (sfx.c). */
#define RT_SFX_SLOTS 32
extern uint8_t rt_sfx_starts[RT_SFX_IDS];
int rt_sfx_read(uint8_t *active, uint8_t *id, uint8_t *volume, uint8_t *owner);
/* Gameport (port 201h), set by the platform before rt_start: 0 answers as the
 * reference's absent joystick; 1 is stick A, whose axis one-shots time out
 * after rt_joystick_axis[] (X, Y) reads following the trigger and whose
 * buttons are rt_joystick_buttons (bit 0 button 1, bit 1 button 2). */
extern uint8_t rt_joystick;
extern volatile uint16_t rt_joystick_axis[2];
extern volatile uint8_t rt_joystick_buttons;

/* Hardware-sprite pointer (pointer.c, docs/pointer-plan.md). At each present,
 * shown: the guest's pointer was complete in VGA memory and is masked out of
 * the frame; then its top-left pixel (position + hotspot), size, shape (image
 * offset in DGROUP, pixels RT_POINTER_SIZE per row, FDh transparent), its
 * colour besides FEh and its hotspot. The masked box (ends exclusive; y1 0: none) is presented
 * from VGA memory again at the next present (video.c). */
#define RT_POINTER_SIZE 16
struct rt_pointer {
    uint8_t shown, w, h, other;
    int16_t x, y;
    uint16_t image;
    uint16_t masked_x0, masked_y0, masked_x1, masked_y1;
    uint8_t pixels[RT_POINTER_SIZE * RT_POINTER_SIZE];
    int8_t hot_x, hot_y;
};
extern struct rt_pointer rt_pointer;
extern uint32_t rt_pointer_field;    /* rt_fields at the last present with `shown` */
extern uint16_t rt_pointer_ds;       /* DGROUP, from the tracker's exit (HLE pointer_tracked); 0 before */
extern uint8_t rt_pointer_sprite;    /* set by a platform that shows the pointer as sprites */
void rt_pointer_mask(void);       /* the pointer masked in VGA memory for a present's conversion */
void rt_pointer_unmask(void);     /* ... and put back before the present returns */
/* Lead (pointer.c): AX=0Bh's motion (input.c), the tracker's exit (HLE
 * pointer_tracked; rt_pointer_predicted: valid, x, y the lead predicted for it,
 * for tests/host_run.py), and at the vertical blank the guest position with
 * the motion it has not applied, `dx`, `dy` the platform's counts not yet
 * taken by INT 33h. */
extern int16_t rt_mickey_x, rt_mickey_y;
extern int16_t rt_pointer_predicted[3];
void rt_pointer_open(void);
void rt_pointer_close(void);
void rt_pointer_read(int16_t mx, int16_t my);
void rt_pointer_tracked(void);
void rt_pointer_lead(int32_t dx, int32_t dy, int16_t *x, int16_t *y);
/* At each vertical blank, `shown` of the frame on display: the sprites' visibility,
 * which follows it once it has held at two blanks in a row (a field). */
uint8_t rt_pointer_visible(uint8_t shown);

/* stop: report and halt, never resumes */
void rt_stop(const char *what, uint32_t a, uint32_t b) __attribute__((noreturn));
void rt_unsupported(const char *what, uint16_t vector, uint16_t cs, uint16_t ip) __attribute__((noreturn));
void rt_log(const char *s);
void rt_log_hex(const char *label, uint32_t v);

#endif
