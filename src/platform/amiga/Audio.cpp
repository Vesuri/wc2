#include <proto/exec.h>
#include <proto/dos.h>
#include <exec/memory.h>
#include <dos/dos.h>
#include <hardware/dmabits.h>
extern "C" {
#include "runtime.h"
#include "fm_paula.h"
#include "fx_play.h"
#include "sb_play.h"
#include "paula_out.h"
#include "amiga_platform.h"
}
#include "Audio.h"
#include "sfx_build.h"
#include "AmigaHardware.h"

#define PAULA ((volatile struct po_channel*)aud0ptrPointer)

// Voice v plays on Paula channel v (WC2's voice assignment: port-plan P6b.2);
// an effect takes the voice fx_play gives it (prerendered effects, X-Wing's,
// owner decision D13), a Sound Blaster block voice SB_VOICE (sb_play.c, the
// intro's speech, X-Wing's baea334). The shared Paula backend (src/audio/paula_out.c,
// AmigaXDev's) plays every command PO_DELAY fields after the field task that made it and a
// music key-on's restart at its IRQ0 tick's time plus PO_DELAY + 1.5 fields, so notes keep
// the music driver's grid (IRQ0 at 60 Hz, divisor 4DAEh) with one latency, envelopes and
// key-offs included; the effects' and the speech block's voices (lent) take effect at the
// next vertical blank. PO_DELAY 1 (2.5 fields, 50 ms): the old backend's measured lag, 3 CIA
// ticks: on the opening's music 65 key-ons on their tick and 7 late, 2 ticks 54 and 19.
// PO_STEPS 0 (owner decision D30, AmigaXDev's default from b7e3412): the re-hoster's
// quarter-field steps (smoother attacks) are not played; on the 68030 model's Nav 1 fight
// they cost 19-21% frame-limiter share against 21-32% without.
#define POOL_BYTES (FM_POOL_BYTES)
#define SILENCE_BYTES PO_SILENCE_BYTES
#ifndef PO_DELAY
#define PO_DELAY 1
#endif
#ifndef PO_STEPS
#define PO_STEPS 0
#endif

static int8_t* effectChip[RT_SFX_IDS];
static uint32_t effectBytes[RT_SFX_IDS];
static uint8_t effectVolume[RT_SFX_IDS];
static uint16_t effectTicks[RT_SFX_IDS];    // the capture's release tick (fx_play's sample end)
static volatile bool effects = false;
static int8_t* pool = 0;
static const int8_t* silence = 0;
// Speech: two Chip blocks, the next converted while the last may still be
// latched on Paula
static int8_t* sbChip = 0;
static uint8_t sbNext = 0;
#define SB_CHIP_BYTES (2 * SB_BLOCK_BYTES)
static bool running = false;

extern "C" {
volatile uint32_t amiga_audio_effect_fields = 0;  // fields the prerender took (diagnostics)
volatile uint32_t amiga_audio_effect_bytes = 0;   // its Chip bytes (diagnostics)
volatile uint8_t amiga_audio_effect_cached = 0;   // 1 loaded from the cache, 2 written to it (diagnostics)
volatile uint32_t amiga_audio_sb_linear = 0;      // the last speech block's guest address (diagnostics)
volatile uint32_t amiga_audio_sb_bytes = 0;       // and its length (diagnostics)
}

static_assert(sizeof(struct rt_sfx_write) == sizeof(struct fm_write), "capture and fm_effect write layouts");
static_assert(RT_SFX_IDS == FX_IDS && RT_SFX_SLOTS == FX_SLOTS, "runtime and fx_play sizes");

bool Audio::begin()
{
    // largest first (amiga-arch.md "Reserve"): the speech blocks, then the pool
    sbChip = (int8_t*)AllocMem(SB_CHIP_BYTES, MEMF_CHIP | MEMF_CLEAR);
    if (!sbChip) return false;
    pool = (int8_t*)AllocMem(POOL_BYTES + SILENCE_BYTES, MEMF_CHIP | MEMF_CLEAR);
    if (!pool) return false;
    silence = pool + POOL_BYTES;
    po_init(PAULA, silence, PO_DELAY, PO_STEPS);  // before fm_init: it sets fm_steps and fm_keep
    fm_init(pool, POOL_BYTES);
    return true;
}

// A one-shot effect the capture holds is prerendered; the held ones (no
// release in the capture: the game stops them) and those fm_effect does not
// match (fx_play.h FX_LIVE_IDS, not captured) stay on the FM re-hoster.
static bool wanted(uint8_t id)
{
    return rt_sfx_writes[id] && rt_sfx_ticks[id] && !fx_live(id);
}

// The effect cache: the rendered samples in the game drawer, keyed by
// everything they come from without the capture (owner decision D15): the
// file bytes the game read before its sound init (runtime.h rt_sfx_key), the
// build (sfx_build.h: the generated code's hashes, the runtime's and the
// render's sources, the flags), fm_effect's version, PAL/NTSC. Big-endian:
// "W2F2", version, key, count; count entries (id, volume, the release tick,
// bytes); the samples in that order.
#define CACHE_NAME "sfx.cache"
#define CACHE_MAGIC 0x57324632u     // "W2F2"
struct CacheEntry {
    uint8_t id, volume;
    uint16_t ticks;
    uint32_t bytes;
};

static uint32_t fnv(uint32_t h, const void* data, uint32_t n)
{
    const uint8_t* p = (const uint8_t*)data;
    while (n--) h = (h ^ *p++) * 16777619u;
    return h;
}

static uint32_t effectsKey()
{
    uint32_t h = 2166136261u, v[3] = {FM_EFFECT_VERSION, SFX_BUILD_KEY, rt_sfx_key};
    h = fnv(h, v, sizeof v);
    h = fnv(h, &fm_ntsc, 1);
    return h;
}

// Stops every play first: the field task may be reading the samples.
static void freeEffects()
{
    Disable();
    effects = false;
    fx_clear();
    Enable();
    for (uint8_t id = 0; id < RT_SFX_IDS; ++id) {
        if (effectChip[id]) FreeMem(effectChip[id], effectBytes[id]);
        effectChip[id] = 0;
    }
    amiga_audio_effect_bytes = 0;
}

static void registerEffects()
{
    for (uint8_t id = 0; id < RT_SFX_IDS; ++id) {
        if (!effectChip[id]) continue;
        amiga_audio_effect_bytes += effectBytes[id];
        fx_effect(id, effectChip[id], effectBytes[id], effectVolume[id], FX_TICK_SAMPLES(effectTicks[id]), silence);
    }
    effects = true;
}

// The cache's samples straight into Chip, in one I/O window; false (nothing
// kept) unless it holds this key and every entry comes back whole.
static bool loadCache(uint32_t key)
{
    uint32_t head[4];
    struct CacheEntry entry[RT_SFX_IDS];
    bool ok = false;
    amiga_io_begin();
    BPTR f = Open((CONST_STRPTR)CACHE_NAME, MODE_OLDFILE);
    if (f) {
        ok = Read(f, head, sizeof head) == sizeof head && head[0] == CACHE_MAGIC &&
             head[1] == FM_EFFECT_VERSION && head[2] == key && head[3] && head[3] <= RT_SFX_IDS &&
             Read(f, entry, head[3] * sizeof entry[0]) == (LONG)(head[3] * sizeof entry[0]);
        for (uint32_t k = 0; ok && k < head[3]; ++k) {
            const struct CacheEntry& e = entry[k];
            ok = e.id < RT_SFX_IDS && !effectChip[e.id] && !fx_live(e.id) && e.ticks && e.bytes >= 2 &&
                 e.bytes <= FX_EFFECT_BYTES && !(e.bytes & 1) &&
                 (effectChip[e.id] = (int8_t*)AllocMem(e.bytes, MEMF_CHIP)) != 0;
            if (!ok) break;
            effectBytes[e.id] = e.bytes;
            effectVolume[e.id] = e.volume;
            effectTicks[e.id] = e.ticks;
            ok = Read(f, effectChip[e.id], e.bytes) == (LONG)e.bytes;
        }
        Close(f);
    }
    amiga_io_end();
    if (!ok) freeEffects();
    return ok;
}

// The rendered samples to the cache in one I/O window and one Write, the file
// made as the game's are: MODE_NEWFILE, Close, MODE_OLDFILE. Without memory
// for the file's image nothing is written; a failed write leaves a file the
// next load refuses.
static void saveCache(uint32_t key)
{
    uint32_t head[4] = {CACHE_MAGIC, FM_EFFECT_VERSION, key, 0}, total = sizeof head;
    struct CacheEntry entry[RT_SFX_IDS];
    for (uint8_t id = 0; id < RT_SFX_IDS; ++id) {
        if (!effectChip[id]) continue;
        struct CacheEntry& e = entry[head[3]++];
        e.id = id;
        e.volume = effectVolume[id];
        e.ticks = effectTicks[id];
        e.bytes = effectBytes[id];
        total += sizeof e + e.bytes;
    }
    amiga_io_begin();
    uint8_t* image = (uint8_t*)AllocMem(total, MEMF_ANY);
    amiga_io_end();
    if (!image) return;
    uint8_t* p = image;
    CopyMem(head, p, sizeof head);
    p += sizeof head;
    CopyMem(entry, p, head[3] * sizeof entry[0]);
    p += head[3] * sizeof entry[0];
    for (uint32_t k = 0; k < head[3]; ++k) {
        CopyMem(effectChip[entry[k].id], p, entry[k].bytes);
        p += entry[k].bytes;
    }
    amiga_io_begin();
    BPTR f = Open((CONST_STRPTR)CACHE_NAME, MODE_NEWFILE);
    if (f) {
        Close(f);
        f = Open((CONST_STRPTR)CACHE_NAME, MODE_OLDFILE);
    }
    if (f) {
        if (Write(f, image, total) == (LONG)total) amiga_audio_effect_cached = 2;
        Close(f);
    }
    FreeMem(image, total);
    amiga_io_end();
}

// Prerendered effects at the game's sound init (plat_sfx_cached, game time
// paused): from the cache when it holds this key; else, after the runtime's
// capture (plat_sfx_captured), each id through fm_effect in Fast, then its own
// Chip block, and the cache written. Every wanted id or none: all render or
// none is kept (those effects then stay on FM).
bool Audio::cachedEffects()
{
    if (!pool) return false;
    uint32_t start = amiga_frames;
    freeEffects();
    if (!loadCache(effectsKey())) return false;
    amiga_audio_effect_cached = 1;
    registerEffects();
    amiga_audio_effect_fields = amiga_frames - start;
    return true;
}

void Audio::loadEffects()
{
    if (!pool) return;
    uint32_t start = amiga_frames;
    freeEffects();
    amiga_io_begin();
    int16_t* render = (int16_t*)AllocMem(FX_EFFECT_BYTES * 2, MEMF_ANY);
    amiga_io_end();
    if (!render) return;
    bool ok = true;
    for (uint8_t id = 0; ok && id < RT_SFX_IDS; ++id) {
        if (!wanted(id)) continue;
        uint32_t level = 0;
        uint32_t n = fm_effect(rt_sfx_opl, (const struct fm_write*)&rt_sfx_capture[rt_sfx_first[id]],
                               rt_sfx_writes[id], render, FX_EFFECT_BYTES, &level);
        int8_t* pcm = (int8_t*)render;
        uint32_t bytes = n < 2 ? 2 : (n + 1) & ~1u;
        for (uint32_t k = n; k < bytes; ++k) pcm[k] = 0;
        amiga_io_begin();
        int8_t* chip = (int8_t*)AllocMem(bytes, MEMF_CHIP);
        amiga_io_end();
        if (!chip) {
            ok = false;
            break;
        }
        CopyMem(pcm, chip, bytes);
        effectChip[id] = chip;
        effectBytes[id] = bytes;
        effectVolume[id] = fx_effect_volume(level);
        effectTicks[id] = rt_sfx_ticks[id];
    }
    amiga_io_begin();
    FreeMem(render, FX_EFFECT_BYTES * 2);
    amiga_io_end();
    if (!ok) {
        freeEffects();
        return;
    }
    registerEffects();
    saveCache(effectsKey());
    amiga_audio_effect_fields = amiga_frames - start;
}

extern "C" int amiga_audio_effect_wanted(uint8_t id)
{
    return pool != 0 && !fx_live(id);
}

extern "C" void amiga_audio_effects(void)
{
    Audio::loadEffects();
}

extern "C" int amiga_audio_effects_cached(void)
{
    return Audio::cachedEffects();
}

void Audio::end()
{
    freeEffects();
    sb_clear();
    if (sbChip) FreeMem(sbChip, SB_CHIP_BYTES);
    sbChip = 0;
    if (pool) FreeMem(pool, POOL_BYTES + SILENCE_BYTES);
    pool = 0;
}

void Audio::takeOver()
{
    if (!pool) return;
    Disable();
    po_start();
    running = true;
    Enable();
}

void Audio::handBack()
{
    Disable();
    running = false;
    po_stop();
    Enable();
}

// The platform's half of paula_out.c: a DMACON write, a busy wait in raster lines.
extern "C" void plat_paula_dma(uint16_t bits)
{
    *dmaconPointer = bits;
}

extern "C" void plat_paula_wait(uint16_t lines)
{
    uint16_t line = *vhposrPointer >> 8;
    while (lines) {
        uint16_t now = *vhposrPointer >> 8;
        if (now != line) {
            line = now;
            --lines;
        }
    }
}

// The beam's line in the field (VPOSR's V8 and VHPOSR's), for paula_out's time.
static uint16_t beamLine()
{
    uint32_t pos = *(volatile uint32_t*)vposrPointer;
    return (uint16_t)((pos >> 8) & 0x1ff);
}

void Audio::service()
{
    if (!running) return;
    // The OPL state between two ticks' writes (docs/irq-plan.md I5): the
    // field task runs at interrupt level, the tick masked for the copy.
    typedef uint32_t __attribute__((may_alias)) Long;
    static uint8_t opl[256] __attribute__((aligned(4)));
    static uint8_t keyon[FM_KEYS], starts[RT_SFX_IDS] __attribute__((aligned(4)));
    static uint32_t keyonAt[FM_SOURCES];
    static struct fx_driver driver;
    Disable();
    for (uint16_t k = 0; k < 256; k += 4) *(Long*)(opl + k) = *(const Long*)(rt_opl + k);
    for (uint16_t k = 0; k < FM_KEYS; ++k) keyon[k] = rt_opl_keyon[k];
    for (uint16_t k = 0; k < FM_SOURCES; ++k) keyonAt[k] = rt_opl_keyon_at[k];
    for (uint16_t k = 0; k < RT_SFX_IDS; k += 4) *(Long*)(starts + k) = *(const Long*)(rt_sfx_starts + k);
    bool play = effects && rt_sfx_read(driver.active, driver.id, driver.volume, driver.owner);
    uint8_t speaker = rt_sb_speaker;
    Enable();
#ifdef WC2_PLANT_FIELD_ONSETS   // the note timing's plant (make t-sab-amiga-onsets): no key-on's tick known
    for (uint16_t k = 0; k < FM_SOURCES; ++k) keyonAt[k] = 0;
#endif
    // The effects and the speech block first: they take their OPL channels
    // and Paula voices (the effects voices from 0 up, the block SB_VOICE).
    struct fm_voice v[FM_VOICES], t[FM_VOICES];
    uint16_t mask = play ? fx_field(&driver, starts, keyon, t) : 0;
    uint8_t ended = 0;
    Disable();
    uint16_t sb = sb_field(speaker, t, &ended);
    Enable();
    (void)ended;        // IRQ 7 comes from the DSP's own time (amiga_platform.c)
    fm_field(opl, keyon, mask | sb, v);
    uint8_t lent = 0;
    for (uint16_t k = 0; k < FM_VOICES; ++k) {
        if ((mask | sb) & FM_RESERVE(k)) {
            v[k] = t[k];
            lent |= (uint8_t)(1u << k);
        }
    }
    Disable();
    po_field(v, lent, keyon, keyonAt);
    Enable();
}

// Each CIA tick's entry, before the game's IRQ0 runs (amiga_platform.c cia_tick, CIA-B's
// level 6, above the vertical blank): the tick's time for the key-ons it delivers, then what
// is due.
void Audio::tick()
{
    po_tick(rt_irq0_runs, beamLine());
}

// Each vertical blank (level 3; in I/O windows Exec's VERTB chain), the tick held off.
void Audio::verticalBlank()
{
    Disable();
    po_vblank();
    Enable();
}

extern "C" void amiga_audio_service(void)
{
    Audio::service();
}

extern "C" void amiga_audio_tick(void)
{
    Audio::tick();
}

// DSP 14h (ports.c, plat_sb_block): the block's guest bytes (unsigned, guest
// RAM byte-reversed as runtime.h rd8 reads it) converted to signed in the next
// Chip block, padded with a zero to an even length, played from the next field.
extern "C" void amiga_audio_sb_block(uint32_t linear, uint32_t length, uint32_t rate)
{
    // the EMS page frame's bytes go through rt_ems_touch (runtime.h rt_frame)
    if (!sbChip || !pool) {
        rt_stop("Sound Blaster block with no Chip RAM for speech (linear, length)", linear, length);
    }
    if (length > SB_BLOCK_BYTES || linear + length > RT_GUEST_BYTES ||
            (linear < 0xf0000u && linear + length > 0xe0000u)) {
        rt_stop("Sound Blaster block outside the speech buffer (linear, length)", linear, length);
    }
    int8_t* chip = sbChip + sbNext * SB_BLOCK_BYTES;
    const uint8_t* src = rt_guest - linear;
    for (uint32_t k = 0; k < length; ++k) chip[k] = (int8_t)(*(src - k) ^ 0x80);
    if (length & 1) chip[length] = 0;
    sbNext ^= 1;
    amiga_audio_sb_linear = linear;
    amiga_audio_sb_bytes = length;
    Disable();
    sb_block(chip, length, rate, silence);
    Enable();
}
