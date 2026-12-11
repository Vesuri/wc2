/* Wing Commander II: the shared audio's options (src/audio, AmigaXDev dosaudio). */
#ifndef WC2_PORT_CONFIG_H
#define WC2_PORT_CONFIG_H
#define FM_EFFECT_TICK_NUM 21267u   /* STRAX.DRV's tick: 16572 Hz / (1193182 / 19886 Hz) */
#define FM_EFFECT_TICK_DEN 77u
#define FM_EFFECT_TAIL_TICKS 120u   /* 2 s at most */
#define FM_EFFECT_TICK_HZ (1193182.0 / 19886)
#define FM_EFFECT_FIXES 1
#define FM_STATICS_ALIGNED 0
#define FM_LEVEL_SHIFT 6            /* D20 */
#define FM_RESERVE_SLOTS 0
#ifndef FILE_BUFFER_BYTES
#define FILE_BUFFER_BYTES 8192u
#endif
#define FILE_BUFFER_EOF_STOP 0
#define FILE_BUFFER_RELEASE 0
#define FM_LOOP_INDEX 1            /* 256 slots: renders about half (AmigaXDev cdeccad) */
#define FM_EFFECT_ATTACK_END 1
#define FM_EFFECT_SHORT_FADE 1
#define SB_QUEUE 1
#endif
