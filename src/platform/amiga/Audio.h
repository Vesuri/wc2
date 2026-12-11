#ifndef _AUDIO_H
#define _AUDIO_H

#include "Util.h"

// AdLib FM on Paula (docs/sound-plan.md): the FM re-hoster (src/audio/fm_paula.c) turns
// the guest's OPL registers into four voice commands in the field task; the shared Paula
// backend (src/audio/paula_out.c) plays them a fixed delay later, a key-on's restart from its
// IRQ0 tick. DMA stays on, silence is volume 0.
class Audio {
public:
    // The Chip loop pool and the re-hoster (before the takeover); false
    // without the Chip RAM.
    static bool begin();
    static void end();
    // The prerendered effects (fx_play.c): from sfx.cache at plat_sfx_cached,
    // true when it holds them; of the runtime's capture at plat_sfx_captured.
    static bool cachedEffects();
    static void loadEffects();

    // DMA on for the four channels on a silent loop; off again, volume 0.
    static void takeOver();
    static void handBack();

    // The field task after a vertical blank (plat_service; in I/O windows a
    // software interrupt, Wc2.cpp): the next commands.
    static void service();
    // Vertical blank (in I/O windows Exec's VERTB chain): the commands due on Paula.
    static void verticalBlank();
    // Each CIA tick's entry, before the game's IRQ0 (amiga_platform.c cia_tick): the tick's
    // time for its key-ons (rt_opl_keyon_at), and the restarts and steps due.
    static void tick();
};

#endif
