# SWOTL — Amiga cross-build (m68k-amiga-elf-gcc), A1200 68020/AGA.
#
#   . ./env.sh && make   — build out/Wc2.exe
#   make clean           — remove obj/ and out/
#   ./run.sh             — boot in FS-UAE (A1200, Kickstart 3.1)
#   ./debug.sh [ROM] [fixture.gdb] — source-level debug via the FS-UAE GDB stub
#
# Code lives under $(REPO)/src; this directory holds only build infrastructure.

OUT      = out/Wc2
CC       = m68k-amiga-elf-gcc
AS       = m68k-amiga-elf-as
VASM     = vasmm68k_mot
OBJDUMP  = m68k-amiga-elf-objdump
PYTHON   = python3
SDKDIR   = $(abspath $(dir $(shell which $(CC)))../m68k-amiga-elf/sys-include)
SUPPORT  = $(abspath $(dir $(shell which $(CC)))../../support)
REPO      = ..
AMIGA_PYLIB ?= $(HOME)/.local/share/amiga/pylib
AMIGA_SRC = $(REPO)/src/platform/amiga
FRAMEWORK = $(AMIGA_SRC)/framework
RUNTIME   = $(REPO)/src/runtime
AUDIO_SRC = $(REPO)/src/audio
GEN       = $(REPO)/build/gen

CCFLAGS  = -g -MP -MMD -m68020 -msoft-float -O2 -nostdlib \
	-fomit-frame-pointer -fno-tree-loop-distribution \
	-ffunction-sections -fdata-sections -Wall -Wextra -Werror \
	-Wno-volatile-register-var -I"$(AUDIO_SRC)" -I"$(AMIGA_SRC)"
CPPFLAGS = $(CCFLAGS) -fno-rtti -fno-exceptions -fno-use-cxa-atexit -fcheck-new \
	-std=gnu++17 -fpermissive -Wno-write-strings -Wno-pointer-arith \
	-Wno-ignored-qualifiers -Wno-sign-compare \
	-Wno-parentheses -Wno-unused-parameter \
	-include "$(FRAMEWORK)/SASCCompat.h" \
	-I"$(FRAMEWORK)" -I"$(FRAMEWORK)/compat-include" -I"$(AMIGA_SRC)" -I"$(RUNTIME)"
ASFLAGS  = -mcpu=68020 -g --register-prefix-optional -I"$(SDKDIR)"
VASMFLAGS = -m68020 -Felf -quiet -x -no-opt -nowarn=62 -I"$(SDKDIR)" -Iobj
# Generated code: vasm picks branch sizes (translator/emit.py output, never edited).
VASMGEN  = -m68020 -Felf -quiet -x -nowarn=62
LDFLAGS  = -Wl,--emit-relocs,--gc-sections,-Ttext=0,-Map=$(OUT).map

# start.o first: DOS enters the first hunk at offset 0, and the link check below
# holds _start there.
OBJECTS = obj/start.o obj/main.o obj/Wc2.o obj/Input.o obj/Pointer.o obj/Audio.o obj/GCCRuntime.o \
	obj/framework_amiga_hardware.o obj/framework_bitmap.o \
	obj/framework_copper_list.o obj/framework_palette24.o \
	obj/gcc8_c_support.o obj/gcc8_a_support.o obj/memory.o obj/version.o \
	obj/amiga_platform.o obj/fm_paula.o obj/paula_out.o obj/fx_play.o obj/sb_play.o obj/file_buffer.o obj/fm_effect_run.o obj/amiga_run.o obj/c2p_vga_030.o obj/rt_entry.o obj/video_blocks.o obj/compute_image.o obj/compute_stm_image.o obj/compute_string.o obj/compute_alloc.o obj/compute_row_blit.o obj/compute_keys.o obj/compute_glyph.o obj/compute_compose.o obj/compute_static.o obj/compute_maths.o obj/compute_root.o obj/compute_length.o \
	$(patsubst $(RUNTIME)/%.c,obj/rt_%.o,$(wildcard $(RUNTIME)/*.c)) obj/program.o

# Sync image (docs/irq-plan.md I8): the generated sync-point checks and the
# runtime's sync mode (no tick at the CIA interrupt, keys as IRQ1), for the bench
# (make amiga-sync) and every replay image. Production has neither.
ifneq ($(SYNC)$(REPLAY),)
CCFLAGS += -DWC2_SYNC
VASMGEN += -DWC2_SYNC=1
endif

# Release image (make amiga-release): the player's options only, no diagnostic
# arguments or tool types (amiga_platform.c).
ifneq ($(RELEASE),)
CCFLAGS += -DWC2_RELEASE
endif

# A planted display fault (the replay's real-video check, or amiga/display_audit.sh).
ifneq ($(PLANT),)
CCFLAGS += -DWC2_PLANT_$(PLANT)
endif

# Diagnostic image is built in a separate working directory by the replay test.
ifneq ($(REPLAY),)
CCFLAGS += -DWC2_REPLAY -I"$(REPLAY)"
VASMFLAGS += -DWC2_REPLAY=1
OBJECTS += obj/replay_c.o obj/replay_s.o
ifneq ($(wildcard $(REPLAY)/joystick_data.h),)
OBJECTS += obj/joystick_replay.o
LDFLAGS += -Wl,--wrap=rt_port_in,--wrap=rt_port_out
obj/joystick_replay.o: $(REPO)/tests/joystick_replay.c $(REPLAY)/joystick_data.h | obj
	$(CC) $(CCFLAGS) -ffreestanding -I"$(RUNTIME)" -c -o $@ $<
endif
obj/replay_c.o: $(REPO)/tests/amiga_replay.c $(REPLAY)/replay_data.h | obj
	$(CC) $(CCFLAGS) -ffreestanding -I"$(RUNTIME)" -c -o $@ $<
obj/replay_s.o: $(REPO)/tests/amiga_replay.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<
endif

.DEFAULT_GOAL := all
.PHONY: all clean verify-runtime verify-audio FORCE
# Never leave a truncated executable that looks up to date after elf2hunk fails.
.DELETE_ON_ERROR:

all: $(OUT).exe

obj out:
	mkdir -p $@

verify-runtime: obj/gcc8_c_support.o
	PYTHONPATH='$(AMIGA_PYLIB)' $(PYTHON) -m amigaxdev.dos.verify_amiga_runtime $(OBJDUMP) $<

# src/audio is AmigaXDev's tree unedited (its VENDOR hashes).
verify-audio:
	PYTHONPATH='$(AMIGA_PYLIB)' $(PYTHON) -m amigaxdev.dosaudio verify $(REPO)

obj/start.o: $(AMIGA_SRC)/start.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -c -o $@ $<

obj/main.o: $(REPO)/src/main.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/Wc2.o: $(AMIGA_SRC)/Wc2.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/Pointer.o: $(AMIGA_SRC)/Pointer.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/Audio.o: $(AMIGA_SRC)/Audio.cpp obj/sfx_build.h | obj
	$(CC) $(CPPFLAGS) -Iobj -c -o $@ $<

# The effect cache's build key (Audio.cpp, owner decision D15): the code the
# capture and the render run (the generated modules' input and body hashes, the
# runtime's and the audio sources) and the flags. Rewritten only when it changes.
SFX_BUILD_SOURCES = $(sort $(wildcard $(RUNTIME)/*.c $(RUNTIME)/*.h $(RUNTIME)/*.s)) \
	$(addprefix $(AMIGA_SRC)/,Audio.cpp amiga_platform.c fx_play.c fx_play.h port_config.h port_entry.i) \
	$(addprefix $(AUDIO_SRC)/,fm_paula.c fm_paula.h fm_effect_run.s)
obj/sfx_build.h: FORCE | obj
	@key=$$( { grep -h -e '^; inputs ' -e '^; body ' $(sort $(wildcard $(GEN)/*.s)); \
		cat $(SFX_BUILD_SOURCES); echo '$(CCFLAGS)'; } | cksum | cut -d' ' -f1); \
	new="#define SFX_BUILD_KEY $${key}u"; \
	test "$$(cat $@ 2>/dev/null)" = "$$new" || echo "$$new" > $@
FORCE:

obj/Input.o: $(AMIGA_SRC)/Input.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/GCCRuntime.o: $(AMIGA_SRC)/GCCRuntime.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/framework_amiga_hardware.o: $(FRAMEWORK)/AmigaHardware.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/framework_bitmap.o: $(FRAMEWORK)/Bitmap.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/framework_copper_list.o: $(FRAMEWORK)/CopperList.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/framework_palette24.o: $(FRAMEWORK)/Palette24Bit.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/gcc8_c_support.o: $(SUPPORT)/gcc8_c_support.c Makefile | obj
	# Runtime implementations must not be folded into calls to themselves.
	# Its _start loses main's result and the Workbench message: start.c's runs.
	$(CC) $(CCFLAGS) -fno-builtin -Dmemcpy=swotl_support_memcpy -Dmemset=swotl_support_memset \
		-D_start=swotl_unused_shared_start -c -o $@ $<

obj/gcc8_a_support.o: $(SUPPORT)/gcc8_a_support.s | obj
	$(AS) $(ASFLAGS) -o $@ $<

obj/memory.o: $(AMIGA_SRC)/memory.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<

obj/amiga_platform.o: $(AMIGA_SRC)/amiga_platform.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -I"$(RUNTIME)" -I"$(AMIGA_SRC)" -c -o $@ $<

# The shared audio (src/audio, vendored from AmigaXDev: python3 -m amigaxdev.dosaudio; never
# edited here), its options in port_config.h and port_entry.i.
obj/fm_paula.o: $(AUDIO_SRC)/fm_paula.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -DFM_EFFECT_ASM -c -o $@ $<

obj/paula_out.o: $(AUDIO_SRC)/paula_out.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -c -o $@ $<

obj/fx_play.o: $(AMIGA_SRC)/fx_play.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -c -o $@ $<

obj/sb_play.o: $(AUDIO_SRC)/sb_play.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -c -o $@ $<
obj/file_buffer.o: $(AUDIO_SRC)/file_buffer.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -c -o $@ $<

obj/fm_effect_run.o: $(AUDIO_SRC)/fm_effect_run.s $(AMIGA_SRC)/port_entry.i | obj
	$(VASM) $(VASMFLAGS) -I"$(AMIGA_SRC)" -o $@ $<

obj/amiga_run.o: $(AMIGA_SRC)/amiga_run.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<

obj/c2p_vga_030.o: $(AMIGA_SRC)/c2p_vga_030.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<

obj/rt_%.o: $(RUNTIME)/%.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -I"$(RUNTIME)" -c -o $@ $<

obj/rt_entry.o: $(RUNTIME)/rt_entry.s | obj
	$(VASM) $(VASMFLAGS) -I"$(RUNTIME)" -o $@ $<

obj/video_blocks.o: $(RUNTIME)/video_blocks.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<

# the native compute rows (annotations/hle.csv kind compute) on the generated equates
obj/compute_%.o: $(RUNTIME)/compute_%.s $(GEN)/equates.i $(RUNTIME)/image_draw.i | obj
	$(VASM) $(VASMFLAGS) -I"$(GEN)" -I"$(RUNTIME)" -o $@ $<

obj/program.o: $(GEN)/program.s $(wildcard $(GEN)/*.s) | obj
	$(VASM) $(VASMGEN) -I"$(GEN)" -o $@ $<

obj/version.o: $(AMIGA_SRC)/version.s | obj
	$(AS) $(ASFLAGS) -o $@ $<

$(OUT).elf: $(OBJECTS) | out verify-runtime verify-audio
	$(CC) $(CCFLAGS) $(LDFLAGS) $(OBJECTS) -o $@
	@test "$$($(OBJDUMP) -t $@ | awk '$$NF == "_start" && $$4 == ".text" { print $$1 }')" = 00000000 || \
		{ echo "_start is not at the hunk start" >&2; rm -f $@; exit 1; }
	@# A restart's DMA-off window (paula_out.c) polls VHPOSR in plat_paula_wait
	@# (a non-volatile poll compiled to nothing: 0.91 on a 68040).
	@$(OBJDUMP) -d -C --no-show-raw-insn $@ | awk '/<plat_paula_wait>:/ { f = 1; next } \
		f && /^$$/ { exit } f && /dff006/ { w = 1 } END { exit !w }' || \
		{ echo "plat_paula_wait: no VHPOSR poll" >&2; rm -f $@; exit 1; }
	$(OBJDUMP) --disassemble --no-show-raw-ins -S $@ > $(OUT).s 2>/dev/null || true

$(OUT).exe: $(OUT).elf
	elf2hunk $< $@

clean:
	$(RM) -r obj out

-include obj/*.d

