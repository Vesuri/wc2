## Wing Commander II — repository-level targets.

.PHONY: all help test-host test-amiga test-amiga-speech test-amiga-onsets t-sab-amiga-onsets test-amiga-sfx-cache t-sb-play t-sab-sb-play extract install inspect hash check-ref prepare-reference reference-staging compare \
	reference-emulator reference map gen gen-check lint test test-decode test-x86 test-m68k test-blocks test-sabotage \
	test-guards host amiga smoke size install-data test-install-data amiga-release amiga-diag whdload test-whdload test-release-workbench release release-check \
	github-release test-release-installer gates-audio sound-fm sfx-price test-sfx-capture t-amiga-sfx clean

REFERENCE_ROOT ?= tmp/pc-root
INSTALL_OUT ?= tmp/pc-install
INSTALL_SECS ?= 1800
INSTALL_HASHES := reference/install.sha256
PYTHON ?= python3
# AmigaXDev's shared Python package.
AMIGA_PYLIB ?= $(HOME)/.local/share/amiga/pylib

all: help

help:
	@echo "Wing Commander II — DOS x86 -> Amiga port investigation"
	@echo
	@echo "  make extract            ref-originals/*.7z -> tmp/union (hash-checked)"
	@echo "  make install            run the original installer headless -> ref/ (hash-checked)"
	@echo "  make install-data       the installer helper, host and 68020 (tools/install-data)"
	@echo "  make test-install-data  its host test and its FS-UAE run against the installed tree"
	@echo "  make inspect            WC2.EXE's MZ header; every disk file unpacked (LZW, speech,"
	@echo "                          .LZC) equals the installer's copy (the P8.2 codecs)"
	@echo "  make hash               re-record $(INSTALL_HASHES) from ref/ (deliberate change only)"
	@echo "  make check-ref          verify ref/ against $(INSTALL_HASHES)"
	@echo "  make prepare-reference  copy ref/ to disposable $(REFERENCE_ROOT)"
	@echo "  make reference-staging  play the disposable copy in DOSBox Staging"
	@echo "  make compare            PC WC1 vs WC2 code and data comparison -> tmp/compare/"
	@echo "  make reference-emulator build instrumented DOSBox-X (tools/patches/ORDER)"
	@echo "  make reference          gate 1: every milestone twice, image proof, identical state"
	@echo "  make map                gate 2 over the traces: VROOMM model and sabotage, sweep,"
	@echo "                          code writes, annotations/indirect.csv, docs/external-surface.md"
	@echo
	@echo "  Translator and Amiga build (Secret Weapons of Luftwaffe's; docs/upstream.md):"
	@echo "  make gen                translate the in-scope modules -> build/gen (none before P1.4)"
	@echo "  make gen-check          G1: headers, digests and byte-identical regeneration of build/gen"
	@echo "  make lint               G2: no guest-address names in hand-written code"
	@echo "  make test               lint, decoder, x86 (forms, blocks, space, boundary) and 68020 (forms, blocks, space, boundary) differentials, the program block test, guards, gen-check"
	@echo "  make test-sabotage      planted faults must fail the x86 and 68020 differentials"
	@echo "  make host               link generated program + runtime for Unicorn 68020 -> build/host/wc2.elf"
	@echo "  make test-host          gate 5 host: lockstep from the MZ entry to m1, m1b, m2, m3, m4, m5 and m6 (tests/host_run.py)"
	@echo "  make test-amiga         gate 5: m1b replayed on the 68030 model (FS-UAE + GDB capture, AMIGA_CPU)"
	@echo "  make test-amiga-speech  the intro's speech on Paula in the production image (68030 model)"
	@echo "  make test-amiga-onsets  the FM note timing: key-on restarts on their CIA tick (68030 model); t-sab-amiga-onsets its plant"
	@echo "  make test-amiga-sfx-cache  the effects ready before the first frame, and their cache (68030 model)"
	@echo "  make gates-audio        the FM re-hoster against Nuked OPL on the host references' OPL logs,"
	@echo "                          the FM unit checks, the effect render and player, and every plant (docs/sound-plan.md)"
	@echo "  make sound-fm           the re-hoster's Paula WAVs of those logs -> tmp/sound/"
	@echo "  make sfx-price          every FM effect captured from the original, played by the re-hoster"
	@echo "  make test-sfx-capture   the runtime's effect capture against the original's in host lockstep, and its plants"
	@echo "  make t-amiga-sfx        the effects on the 68030 model: capture, prerender and player in the replay, and its plants"
	@echo "  make amiga              build amiga/out/Wc2.exe"
	@echo "  make smoke              boot it under FS-UAE + GDB: takeover live, then hand-back"
	@echo "  make size               account for code, data, symbols and relocations in the executable"
	@echo "  Package (docs/whdload.md, docs/release.md):"
	@echo "  make amiga-release      the stripped release image amiga/out/Wc2-release.exe"
	@echo "  make whdload            the slave and its test variants"
	@echo "  make test-whdload       the slave's smoke, boot, load and run checks in FS-UAE"
	@echo "  make test-release-installer  Installer 43 and the helper in FS-UAE, every mode"
	@echo "  make release            from a clean tree: the archives in dist/ and their check"
	@echo "  make github-release     publish the tagged HEAD (the owner's step)"
	@echo "  make clean              remove Amiga build output"

extract:
	tools/extract_originals.sh ref-originals tmp

# ref/ mirrors the installed C: drive (ref/WING2/...), read-only.
install:
	tools/pc_install.sh tmp/union $(INSTALL_OUT) $(INSTALL_SECS)
	rm -f $(INSTALL_OUT)/c/instdone.txt $(INSTALL_OUT)/c/INSTDONE.TXT
	cd $(INSTALL_OUT)/c && shasum -a 256 -c --quiet "$(abspath $(INSTALL_HASHES))"
	test "$$(cd $(INSTALL_OUT)/c && find . -type f | wc -l)" -eq "$$(wc -l < $(INSTALL_HASHES))"
	if [ -d ref ]; then chmod -R u+w ref; fi
	rm -rf ref
	cp -Rp $(INSTALL_OUT)/c ref
	chmod -R a-w ref
	@echo "INSTALL_REF_OK ref/"

# Playbook §2's gate; needs make extract and make install.
inspect:
	PYTHONPATH='$(AMIGA_PYLIB)' $(PYTHON) -m amigaxdev.dos.mz_info ref/WING2/WC2.EXE
	$(PYTHON) tools/origin_pak.py verify tmp/union ref/WING2

hash:
	cd ref && find . -type f ! -name .DS_Store -print0 | LC_ALL=C sort -z | \
		xargs -0 shasum -a 256 > "$(abspath $(INSTALL_HASHES))"

check-ref:
	cd ref && shasum -a 256 -c --quiet "$(abspath $(INSTALL_HASHES))"
	test "$$(cd ref && find . -type f ! -name .DS_Store | wc -l)" -eq "$$(wc -l < $(INSTALL_HASHES))"

prepare-reference: check-ref
	@mkdir -p $(REFERENCE_ROOT)
	if [ -d $(REFERENCE_ROOT) ]; then chmod -R u+w $(REFERENCE_ROOT); fi
	rsync -a --delete ref/ $(REFERENCE_ROOT)/
	chmod -R u+w $(REFERENCE_ROOT)

reference-staging: prepare-reference
	dosbox-staging --noprimaryconf --nolocalconf -conf reference/dosbox-staging.conf
	$(MAKE) check-ref

# docs/wc1-wc2-comparison.md; needs make extract and make install.
compare:
	@mkdir -p tmp/compare
	. amiga/env.sh && python3 tools/bc_exe.py tmp/wc1/disk01/WC.EXE ref/WING2/WC2.EXE
	. amiga/env.sh && python3 tools/origin_pak.py verify tmp/union ref/WING2 || true
	. amiga/env.sh && python3 tools/wc_compare.py tmp/wc1/disk01/WC.EXE ref/WING2/WC2.EXE \
		--control ref/WING2/INSTALL.EXE --csv tmp/compare/funcs.csv | tee tmp/compare/report.txt

reference-emulator:
	tools/build_dosbox_x.sh

# Gate 1 (docs/pc-reference-loop.md): reference/milestones.csv, two runs each.
reference: check-ref
	. amiga/env.sh && $(PYTHON) tools/reference.py

# Gate 2 (docs/port-plan.md P2): the static and live map over the milestone traces.
MAP_SABOTAGE := second-chance wrap sweep position
map:
	cd tools && $(PYTHON) vroomm_check.py
	cd tools && for s in $(MAP_SABOTAGE); do \
		out=$$($(PYTHON) vroomm_check.py --sabotage $$s); rc=$$?; echo "$$out" | tail -1; \
		[ $$rc -eq 0 ] || exit 1; done
	cd tools && $(PYTHON) sweep.py --annotations
	cd tools && $(PYTHON) code_writes.py
	cd tools && $(PYTHON) surface.py --write ../docs/external-surface.md

# --- Translator, tests and builds (Secret Weapons of Luftwaffe 658fc60, docs/upstream.md) ---

gen:
	$(PYTHON) -m translator.gen

gen-check:
	$(PYTHON) -m translator.check gen --regen
	PYTHONPATH=$(HOME)/.local/share/amiga/pylib $(PYTHON) -m amigaxdev.x86tr verify .

lint:
	$(PYTHON) -m translator.check lint

test-decode:
	$(PYTHON) tests/test_decode.py

# The "forms" and "blocks" corpora come from the game's code (image.X86_SCOPE, gate 3;
# the 68020 side: the generated scope, gate 4); test-blocks runs the generated program.
X86_CORPORA ?= forms,space,boundary,blocks
CORPORA ?= forms,space,boundary,blocks
test-x86:
	$(PYTHON) tests/x86_diff.py --only $(X86_CORPORA)

test-m68k:
	$(PYTHON) tests/m68k_diff.py --only $(CORPORA)

test-blocks:
	@$(MAKE) -s -k -j$(BLOCK_JOBS) $(BLOCK_TESTS)

test-guards: gen
	$(PYTHON) tests/test_guards.py

# Checks run in parallel after the one writer of build/gen (gen-check); each logs
# to tmp/test/<name>.log and prints one status line.
# The host is shared (AGENTS.md): a quarter of the cores, at least 2, at nice 10. The
# Python pools take WC2_JOBS too (tests/*_sabotage.py, tools/reference.py).
JOBS ?= $(shell n=$$(sysctl -n hw.ncpu 2>/dev/null || nproc); echo $$(( n / 4 > 2 ? n / 4 : 2 )))
NICE ?= 10
export WC2_JOBS = $(JOBS)
RUN = @mkdir -p tmp/test; if nice -n $(NICE) $(2) > tmp/test/$(1).log 2>&1; then echo "ok    $(1)"; \
	else echo "FAIL  $(1) (tmp/test/$(1).log)"; tail -n 15 tmp/test/$(1).log; exit 1; fi
X86_SHARDS = forms.0/8 forms.1/8 forms.2/8 forms.3/8 forms.4/8 forms.5/8 forms.6/8 forms.7/8 \
	blocks.0/2 blocks.1/2 space.0/1 boundary.0/1
SHARDS = forms.0/8 forms.1/8 forms.2/8 forms.3/8 forms.4/8 forms.5/8 forms.6/8 forms.7/8 \
	blocks.0/2 blocks.1/2 space.0/1 boundary.0/1
# Unit tests (docs/upstream.md lists the deferred ones); test_load_image needs ref/.
UNIT_TESTS = test_align test_align_convergence test_amiga_input test_block_boundary test_c2p_vga test_video_blocks \
	test_byteorder_entries test_carry_entries test_compact test_copy_audit test_cost_meter \
	test_display_queue test_dosbox_retf test_fixture_inputs \
	test_gate_runner test_helper_branches test_hunk_size test_joystick_cli \
	test_joystick_events test_joystick_link test_load_image test_joystick_recorder test_joystick_replay \
	test_jump_fusion test_key_release test_m68k_assembly test_next_branch \
	test_oracle_boundary test_oracle_exception_writes test_profile_tools test_reglive test_rep_lowering test_seg_repeat_ems \
	test_rep_replay test_replay_chords test_replay_events test_smc_flow \
	test_dos_sda test_dos_search test_ems test_ems_restore_rows test_opl_delay test_far_return_protocol test_file_dates \
	test_host_launch test_irq_footprint test_irq_in_service test_mouse_irq test_interrupt_frame_mask \
	test_key_chords test_keyboard_prefix test_host_replay_visits test_poll_change test_affected test_replay_hooks \
	test_replay_run_isolation test_undefined_flags
# The program block test in parts (tests/m68k_blocks.py --shard); BLOCK_JOBS bounds
# the parts run at once when test-blocks runs alone.
BLOCK_SHARDS ?= 8
BLOCK_JOBS ?= $(JOBS)
BLOCK_TESTS = $(foreach k,$(shell seq 0 $$(($(BLOCK_SHARDS)-1))),t-blocks.$(k)-of-$(BLOCK_SHARDS))
TESTS = t-lint t-decode t-guards t-checks $(BLOCK_TESTS) $(subst /,-of-,$(X86_SHARDS:%=t-x86-%)) $(subst /,-of-,$(SHARDS:%=t-m68k-%)) \
	$(UNIT_TESTS:%=t-unit-%) t-compute-contract t-compute-code-writes t-image-draw t-string t-alloc t-row-blit t-keys t-glyph t-compose t-static t-maths t-root t-length t-flight-clock t-flight-view t-flight-steer t-flight-draw-clocks t-flight-geometry t-flight-predict

test: gen-check
	@$(MAKE) -s -k -j$(JOBS) $(TESTS)

SAB_TESTS = t-sab-x86 t-sab-m68k t-sab-irq t-sab-opl t-sab-input t-sab-c2p-vga \
	t-sab-compute-contract t-sab-compute-code-writes t-sab-image-draw t-sab-string t-sab-alloc t-sab-row-blit t-sab-keys t-sab-glyph t-sab-compose t-sab-static t-sab-maths t-sab-root t-sab-length t-sab-flight-clock t-sab-flight-view t-sab-flight-steer t-sab-flight-draw-clocks t-sab-flight-geometry t-sab-flight-predict \
	t-sab-video-blocks t-sab-replay-visits
test-sabotage: gen-check
	@$(MAKE) -s -k -j$(JOBS) $(SAB_TESTS)

t-checks:
	$(call RUN,checks,$(PYTHON) tests/test_checks.py)
t-lint:
	$(call RUN,lint,$(PYTHON) -m translator.check lint)
t-decode:
	$(call RUN,decode,$(PYTHON) tests/test_decode.py)
t-blocks.%:
	$(call RUN,blocks.$*,$(PYTHON) tests/m68k_blocks.py --shard $(subst -of-,/,$*))
t-guards:
	$(call RUN,guards,$(PYTHON) tests/test_guards.py)
# t-x86-<corpus>.<k>-of-<n>: one shard of a differential corpus
CORPUS = $(word 1,$(subst ., ,$*))
SHARD = $(subst -of-,/,$(word 2,$(subst ., ,$*)))
t-x86-%:
	$(call RUN,x86-$*,$(PYTHON) tests/x86_diff.py --only $(CORPUS) --shard $(SHARD))
t-m68k-%:
	$(call RUN,m68k-$*,$(PYTHON) tests/m68k_diff.py --only $(CORPUS) --shard $(SHARD))
# its x86 side is reused by the sabotage plants (tests/m68k_sabotage.py)
t-m68k-boundary.0-of-1:
	$(call RUN,m68k-boundary.0-of-1,$(PYTHON) tests/m68k_diff.py --only boundary --shard 0/1 \
		--record tmp/test/x86-side-boundary.pkl)
t-unit-%:
	$(call RUN,$*,$(PYTHON) tests/$*.py)
t-sab-x86:
	$(call RUN,sabotage-x86,$(PYTHON) tests/x86_sabotage.py)
t-sab-m68k:
	$(call RUN,sabotage-m68k,$(PYTHON) tests/m68k_sabotage.py)
# the poll replay's counts (tests/memwatch.c) counted at the poll entry: caught
t-sab-replay-visits:
	$(call RUN,sabotage-replay-visits,$(PYTHON) tests/test_host_replay_visits.py --sabotage)
t-sab-irq:
	$(call RUN,sabotage-irq,$(PYTHON) tests/test_irq_footprint.py --sabotage)
t-sab-opl:
	$(call RUN,sabotage-opl,$(PYTHON) tests/test_opl_delay.py --sabotage)
t-sab-input:
	$(call RUN,sabotage-input,$(PYTHON) tests/test_amiga_input.py --sabotage)
t-sab-c2p-vga:
	$(call RUN,sabotage-c2p-vga,$(PYTHON) tests/test_c2p_vga.py --sabotage)
t-sab-video-blocks:
	$(call RUN,sabotage-video-blocks,$(PYTHON) tests/test_video_blocks.py --sabotage)
# Hand natives (P7.10): the compute-row contract and its oracle (tools/compute_oracle.py),
# from X-Wing f7219dc; the emission case builds the translator's Program in memory.
t-compute-contract:
	$(call RUN,compute-contract,$(PYTHON) tests/test_compute_contract.py)
t-sab-compute-contract:
	$(call RUN,sabotage-compute-contract,$(PYTHON) tests/test_compute_contract.py --sabotage)
t-compute-code-writes:
	$(call RUN,compute-code-writes,$(PYTHON) tests/test_compute_code_writes.py)
t-sab-compute-code-writes:
	$(call RUN,sabotage-compute-code-writes,$(PYTHON) tests/test_compute_code_writes.py --sabotage)
# TM.DRV's image drawer native (image_draw, src/runtime/compute_image.s, open-work 37)
# against the original on the recorded entries (tools/native_entries.py image TM.DRV+eb8
# 1,20,100 --milestones m1b,m5f) and synthetic images, both EMS harness modes; plants.
t-image-draw:
	$(call RUN,image-draw,$(PYTHON) tests/test_image_draw.py)
t-sab-image-draw:
	$(call RUN,sabotage-image-draw,$(PYTHON) tests/test_image_draw.py --sabotage)
# The C library's strchr, strcpy and strlen natives (src/runtime/compute_string.s, open-work 37)
t-string:
	$(call RUN,string,$(PYTHON) tests/test_string.py)
t-sab-string:
	$(call RUN,sabotage-string,$(PYTHON) tests/test_string.py --sabotage)
# The block allocator's walk (alloc_scan, src/runtime/compute_alloc.s, open-work 37) against
# the original on the recorded entries (tools/native_entries.py alloc WC2.EXE+162f4
# 1,20,100,1000 --milestones m2) and synthetic heaps, both EMS harness modes; plants.
t-alloc:
	$(call RUN,alloc,$(PYTHON) tests/test_alloc.py)
t-sab-alloc:
	$(call RUN,sabotage-alloc,$(PYTHON) tests/test_alloc.py --sabotage)
# The flight scheduler's world clock (src/runtime/flight_clock.c, design.md D32,
# docs/interpolation-plan.md I4) on the host: its steps against the 60 Hz count and the
# frame duration over paced, slowed, overloaded, stalled and wrapping schedules.
t-flight-clock:
	$(call RUN,flight-clock,$(PYTHON) tests/test_flight_clock.py)
t-sab-flight-clock:
	$(call RUN,sabotage-flight-clock,$(PYTHON) tests/test_flight_clock.py --sabotage)
# The player's view between world steps (src/runtime/flight_view_math.c, interpolation-plan
# I4.3) against the original's rotation on Unicorn from m5f's world snapshot
# (tmp/pc-runs/i1-m5f-world, docs/flight-timing.md "State").
t-flight-view:
	$(call RUN,flight-view,$(PYTHON) tests/test_flight_view.py)
t-sab-flight-view:
	$(call RUN,sabotage-flight-view,$(PYTHON) tests/test_flight_view.py --sabotage)
# The steering preview (design.md D33, flight_steer_keys) against the original's input
# (WC2.EXE+04846) on the same snapshot.
t-flight-steer:
	$(call RUN,flight-steer,$(PYTHON) tests/test_flight_steer.py)
t-sab-flight-steer:
	$(call RUN,sabotage-flight-steer,$(PYTHON) tests/test_flight_steer.py --sabotage)
# The draw-coupled clocks' rows (interpolation-plan I4.4, flight_count, flight_moved,
# flight_fresh, flight_frame) on the original's draw and tail on the same snapshot.
t-flight-draw-clocks:
	$(call RUN,flight-draw-clocks,$(PYTHON) tests/test_flight_draw_clocks.py)
t-sab-flight-draw-clocks:
	$(call RUN,sabotage-flight-draw-clocks,$(PYTHON) tests/test_flight_draw_clocks.py --sabotage)
t-flight-geometry:
	$(call RUN,flight-geometry,$(PYTHON) tests/test_flight_geometry.py)
t-sab-flight-geometry:
	$(call RUN,sabotage-flight-geometry,$(PYTHON) tests/test_flight_geometry.py --sabotage)
t-flight-predict:
	$(call RUN,flight-predict,$(PYTHON) tests/test_flight_predict.py)
t-sab-flight-predict:
	$(call RUN,sabotage-flight-predict,$(PYTHON) tests/test_flight_predict.py --sabotage)
# TM.DRV's row blit (row_blit, src/runtime/compute_row_blit.s, design.md D24) against the
# original on the recorded entries (tools/native_entries.py row-blit TM.DRV+19af 1,20,100
# --milestones m2) and synthetic blits, both EMS harness modes; plants.
t-row-blit:
	$(call RUN,row-blit,$(PYTHON) tests/test_row_blit.py)
t-sab-row-blit:
	$(call RUN,sabotage-row-blit,$(PYTHON) tests/test_row_blit.py --sabotage)
# The key reader's scan (key_scan, src/runtime/compute_keys.s, open-work 40, D25) against the
# original on the recorded entries (tools/native_entries.py keys WC2.EXE+10213 1,20,100,1000
# --milestones m2) and synthetic key states and strings, both EMS harness modes; plants.
t-keys:
	$(call RUN,keys,$(PYTHON) tests/test_keys.py)
t-sab-keys:
	$(call RUN,sabotage-keys,$(PYTHON) tests/test_keys.py --sabotage)
# TM.DRV's glyph draw (glyph, src/runtime/compute_glyph.s, open-work 48 C2, D28) against the
# original on the recorded entries (tools/native_entries.py glyph TM.DRV+2c07 1,10,50
# --milestones m3) and synthetic glyphs, both EMS harness modes; plants.
t-glyph:
	$(call RUN,glyph,$(PYTHON) tests/test_glyph.py)
t-sab-glyph:
	$(call RUN,sabotage-glyph,$(PYTHON) tests/test_glyph.py --sabotage)
# SUPERTM.DRV's span copy (compose, src/runtime/compute_compose.s, open-work 48 C3, D28)
# against the original on the recorded entries (tools/native_entries.py compose
# SUPERTM.DRV+7460 1,20,100 --milestones m4) and synthetic span lists, both EMS harness
# modes; plants.
t-compose:
	$(call RUN,compose,$(PYTHON) tests/test_compose.py)
t-sab-compose:
	$(call RUN,sabotage-compose,$(PYTHON) tests/test_compose.py --sabotage)
# SUPERTM.DRV's static (static, src/runtime/compute_static.s, open-work 48 C4, D28) against
# the original on the recorded entries (tools/native_entries.py static SUPERTM.DRV+74D2
# 1,20 --milestones m5f) and synthetic rectangles, both EMS harness modes; plants.
t-static:
	$(call RUN,static,$(PYTHON) tests/test_static.py)
t-sab-static:
	$(call RUN,sabotage-static,$(PYTHON) tests/test_static.py --sabotage)
# The 3D maths module's divide and multiply (src/runtime/compute_maths.s, open-work 48 C5,
# D28) on the recorded entries (native_entries.py divide WC2.EXE+E9B4 and multiply
# WC2.EXE+EA42, 1,20,100 --milestones m4) and argument corpora; plants.
t-maths:
	$(call RUN,maths,$(PYTHON) tests/test_maths.py)
t-sab-maths:
	$(call RUN,sabotage-maths,$(PYTHON) tests/test_maths.py --sabotage)
# Its 64-bit square root (src/runtime/compute_root.s, open-work 48 C5, D28) on the recorded
# entries (native_entries.py root WC2.EXE+EBF8 1,20,100 --milestones m4) and value corpora.
t-root:
	$(call RUN,root,$(PYTHON) tests/test_root.py)
t-sab-root:
	$(call RUN,sabotage-root,$(PYTHON) tests/test_root.py --sabotage)
# Its vector length with the ratio lookup and near multiply it calls (src/runtime/compute_length.s,
# open-work 48 C5, D28) on the recorded entries (native_entries.py length WC2.EXE+EDBD
# 1,20,100 --milestones m4) and corpora.
t-length:
	$(call RUN,length,$(PYTHON) tests/test_length.py)
t-sab-length:
	$(call RUN,sabotage-length,$(PYTHON) tests/test_length.py --sabotage)

# Host image: the generated program and the runtime for tests/host_run.py (P5).
AMIGA_TOOLCHAIN ?= $(HOME)/.local/opt
VASM     ?= $(HOME)/.local/vasmm68k_mot
CROSS    = $(AMIGA_TOOLCHAIN)/bin/m68k-amiga-elf-
VASMELF  = $(VASM) -quiet -m68020 -Felf -x -nowarn=62
RT_CFLAGS = -m68020 -O2 -ffreestanding -nostdlib -fomit-frame-pointer \
	-fno-tree-loop-distribute-patterns -Wall -Wextra -Werror -Isrc/runtime -DWC2_SYNC
RUNTIME_C = $(wildcard src/runtime/*.c)
HOST_OBJ = build/host/host_s.o build/host/host.o build/host/rt_entry.o build/host/video_blocks.o build/host/compute_image.o build/host/compute_stm_image.o build/host/compute_string.o build/host/compute_alloc.o build/host/compute_row_blit.o build/host/compute_keys.o build/host/compute_glyph.o build/host/compute_compose.o build/host/compute_static.o build/host/compute_maths.o build/host/compute_root.o build/host/compute_length.o \
	$(patsubst src/runtime/%.c,build/host/%.o,$(RUNTIME_C)) build/host/program.o

build/host/program.o: build/gen/program.s $(wildcard build/gen/*.s)
	@mkdir -p $(dir $@)
	cd build/gen && $(VASMELF) -DWC2_SYNC=1 -o ../host/program.o program.s

build/host/rt_entry.o: src/runtime/rt_entry.s
	@mkdir -p $(dir $@)
	$(VASMELF) -Isrc/runtime -o $@ $<

build/host/video_blocks.o: src/runtime/video_blocks.s
	@mkdir -p $(dir $@)
	$(VASMELF) -o $@ $<

# the native compute rows (annotations/hle.csv kind compute) on the generated equates
build/host/compute_%.o: src/runtime/compute_%.s build/gen/equates.i src/runtime/image_draw.i
	@mkdir -p $(dir $@)
	$(VASMELF) -Ibuild/gen -Isrc/runtime -o $@ $<

build/host/host_s.o: src/platform/host/host.s
	@mkdir -p $(dir $@)
	$(VASMELF) -o $@ $<

build/host/host.o: src/platform/host/host.c src/runtime/runtime.h src/runtime/platform.h
	@mkdir -p $(dir $@)
	$(CROSS)gcc $(RT_CFLAGS) -c -o $@ $<

build/host/%.o: src/runtime/%.c src/runtime/runtime.h src/runtime/platform.h
	@mkdir -p $(dir $@)
	$(CROSS)gcc $(RT_CFLAGS) -c -o $@ $<

build/host/wc2.elf: $(HOST_OBJ)
	$(CROSS)ld -Ttext=0x10000 -e _start -o $@ $(HOST_OBJ)

host: gen-check build/host/wc2.elf

# Gate 5 (docs/port-plan.md P5): lockstep against the host references
# (tools/reference.py --host), one run per milestone, in parallel.
HOST_MILESTONES = m1 m1b m2 m3 m4 m5 m5f m6
t-host-%:
	$(call RUN,host-$*,$(PYTHON) tests/host_run.py --milestone $* --timeout 20000)
	@$(PYTHON) tools/affected.py record $*
# The effect capture (src/runtime/sfx.c, HLE sfx_init at the game's sound init) against
# tools/sfx_capture.py from the guest RAM there, in host lockstep to a milestone whose
# reference has the current poll points, and its plants.
SFX_MILESTONE ?= mx1
SFX_PLANTS = restore tick value end starts
t-sfx-capture: host
	$(call RUN,sfx-capture,$(PYTHON) tests/host_run.py --milestone $(SFX_MILESTONE) --timeout 20000 --sfx-capture)
t-sab-sfx-capture-%: host
	$(call RUN,sabotage-sfx-capture-$*,$(PYTHON) tests/host_run.py --milestone $(SFX_MILESTONE) --timeout 20000 --sfx-capture $*)
test-sfx-capture:
	@$(MAKE) -s -k -j$(JOBS) t-sfx-capture $(SFX_PLANTS:%=t-sab-sfx-capture-%)
test-host: host
	@$(MAKE) -s -k -j$(JOBS) $(HOST_MILESTONES:%=t-host-%)
# Change-scoped verification (tools/affected.py, open-work 46): the host milestones whose
# reference ran a guest label whose generated text changed since that milestone last
# passed (or whose other inputs changed), and the block differential on the changed labels
# the corpus executed (build/gen current by its inputs digests; gen-check regenerates).
.PHONY: affected test-affected
affected: gen-check
	@nice -n $(NICE) $(PYTHON) tools/affected.py plan
test-affected: gen-check host
	@goals=$$($(PYTHON) tools/affected.py plan --make) || exit 1; \
	if [ -n "$$goals" ]; then $(MAKE) -s -k -j$(JOBS) $$goals; else echo "affected: nothing to run"; fi
t-blocks-affected:
	$(call RUN,blocks-affected,$(PYTHON) tests/m68k_blocks.py --only $$(cat tmp/checks/affected/blocks.txt))
# host_run's plants (tests/host_run.py SABOTAGE) at a milestone, each caught: m1b, the
# shortest that reaches the IRQ, EMS, keyboard and idle plants; m5 for irq-buffers.
HOST_PLANT_MILESTONES = m1b m5
t-sab-host-m5: host
	$(call RUN,sabotage-host-m5,$(PYTHON) tests/host_run.py --milestone m5 --timeout 20000 --sabotage --plants irq-buffers)
t-sab-host-%: host
	$(call RUN,sabotage-host-$*,$(PYTHON) tests/host_run.py --milestone $* --timeout 20000 --sabotage)

# AdLib FM on Paula (P6b.2): the shared re-hoster (src/audio/fm_paula.c, AmigaXDev's) on the
# host references' OPL logs through AmigaXDev's shared gate (dos-runtime tools/fm-check: each
# voice per field against Nuked OPL rendering the channels it plays, level within 3 dB on 95%,
# pitch within 10 cents on 99%), Nuked from the DOSBox-X tree (tools/build_dosbox_x.sh links
# tools/vendor/dosbox-x). m4's log holds m1b-m3's (the keyed route to the first flight frame);
# m5's the quarters, the flight and the landing, m6's the quarters terminal (both from WC2
# Origin -k s1 m0); mx1 and mx2 are the exit routes.
NUKED = tools/vendor/dosbox-x/src/hardware
FM_CHECK = $(HOME)/.local/share/amiga/dos-runtime/tools/fm-check -c src/platform/amiga -k $(NUKED)
FM_MILESTONES = m4 m5 m6 mx1 mx2
FM_OPL = tmp/pc-runs/host-$(1)/trace/opl.csv
sound-fm:
	mkdir -p tmp/sound
	-for m in $(FM_MILESTONES); do $(FM_CHECK) $(call FM_OPL,$$m) tmp/sound/$$m-paula.wav; done
t-fm-paula-%:
	@mkdir -p tmp/sound
	$(call RUN,fm-paula-$*,$(FM_CHECK) $(call FM_OPL,$*) tmp/sound/$*-paula.wav)
t-sab-fm-paula:
	@mkdir -p tmp/test
	$(call RUN,sabotage-fm-paula,sh -c 'for s in pitch level; do \
		! $(FM_CHECK) $(call FM_OPL,m2) tmp/test/fm-sabotage.wav --sabotage $$s || exit 1; done')
# The FM effects priced on the live re-hoster (D13): each effect's OPL
# writes from the original game code and STRAX.DRV under Unicorn (tools/sfx_capture.py,
# the m4 host reference's flight snapshot), each through fm-check; a report, no gate
# (fm-check's pitch needs steady notes, and the driver moves every effect's pitch a tick).
sfx-price:
	mkdir -p tmp/sound/sfx-paula
	nice -n $(NICE) $(PYTHON) tools/sfx_capture.py > tmp/sound/sfx-capture.txt
	for f in tmp/sound/sfx/*.csv; do n=$$(basename $$f .csv); \
		nice -n $(NICE) $(FM_CHECK) $$f tmp/sound/sfx-paula/$$n.wav | sed "s|^|$$n |"; \
	done | sort -n > tmp/sound/sfx-price.txt; cat tmp/sound/sfx-price.txt
# Prerendered effects (D13) against Nuked OPL on the original's captures
# (tools/sfx_capture.py from the m4 flight snapshot); WAVs in tmp/sound/sfx-wav.
build/tools/fm_effect_check: tools/fm_effect_check.cpp src/audio/fm_paula.c src/audio/fm_paula.h src/platform/amiga/port_config.h src/platform/amiga/fx_play.h
	@mkdir -p build/tools
	cc -O2 -std=c99 -Wall -Wextra -Werror -Isrc/audio -Isrc/platform/amiga -c -o build/tools/fm_effect_paula.o src/audio/fm_paula.c
	c++ -O2 -std=c++17 -Isrc/audio -Isrc/platform/amiga -I$(NUKED) -o $@ $< build/tools/fm_effect_paula.o $(NUKED)/nukedopl.cpp
tmp/sound/sfx-writes.csv: tools/sfx_capture.py
	mkdir -p tmp/sound
	nice -n $(NICE) $(PYTHON) tools/sfx_capture.py > tmp/sound/sfx-capture.txt
t-fm-effect: build/tools/fm_effect_check tmp/sound/sfx-writes.csv
	$(call RUN,fm-effect,sh -c 'mkdir -p tmp/sound/sfx-wav && build/tools/fm_effect_check tmp/sound/sfx-writes.csv tmp/sound/sfx-wav')
t-sab-fm-effect: build/tools/fm_effect_check tmp/sound/sfx-writes.csv
	$(call RUN,sabotage-fm-effect,sh -c 'mkdir -p tmp/test/sfx-wav && for s in pitch level end fade live; do \
		! build/tools/fm_effect_check tmp/sound/sfx-writes.csv tmp/test/sfx-wav --sabotage $$s || exit 1; done')
# The prerender's assembly loop (fm_effect_run.s) on the 68020 core against the C loop.
t-fm-effect-asm: tmp/sound/sfx-writes.csv
	$(call RUN,fm-effect-asm,sh -c '. amiga/env.sh && $(PYTHON) tests/test_fm_effect_asm.py')
t-sab-fm-effect-asm: tmp/sound/sfx-writes.csv
	$(call RUN,sabotage-fm-effect-asm,sh -c '. amiga/env.sh && $(PYTHON) tests/test_fm_effect_asm.py --sabotage')
# The effect player (fx_play.c) on synthetic effect slots.
t-fx-play:
	$(call RUN,fx-play,$(PYTHON) tests/test_fx_play.py)
t-sab-fx-play:
	$(call RUN,sabotage-fx-play,$(PYTHON) tests/test_fx_play.py --sabotage)
# The speech player (sb_play.c, X-Wing's) on synthetic blocks.
t-sb-play:
	$(call RUN,sb-play,$(PYTHON) tests/test_sb_play.py)
t-sab-sb-play:
	$(call RUN,sabotage-sb-play,$(PYTHON) tests/test_sb_play.py --sabotage)
# The read-ahead for the game's files (file_buffer.c, X-Wing's) against a memory file
# with dos.library's semantics.
t-file-buffer:
	$(call RUN,file-buffer,$(PYTHON) tests/test_file_buffer.py)
t-sab-file-buffer:
	$(call RUN,sabotage-file-buffer,$(PYTHON) tests/test_file_buffer.py --sabotage)
# The intro's speech on Paula: the production image into the intro,
# every DSP block played, its samples in Chip, the speaker on (tests/amiga_speech.py).
test-amiga-speech: amiga
	nice -n 10 $(PYTHON) tests/amiga_speech.py
# The FM note timing (src/audio/paula_out.c): the production image through the opening's
# music; key-on restarts started at their IRQ0 tick plus the delay, at most 1 late for 4 at
# it, none untimed (tests/amiga_onsets.py). t-sab-amiga-onsets: the image with no key-on's
# tick known (PLANT=FIELD_ONSETS, its own build directory) must fail it.
test-amiga-onsets: amiga
	nice -n 10 $(PYTHON) tests/amiga_onsets.py
t-sab-amiga-onsets: gen-check
	mkdir -p build/amiga-plant-onsets && ln -sf ../../amiga/Makefile build/amiga-plant-onsets/Makefile
	. amiga/env.sh && $(MAKE) -C build/amiga-plant-onsets REPO=../.. PLANT=FIELD_ONSETS
	nice -n 10 $(PYTHON) tests/amiga_onsets.py --plant build/amiga-plant-onsets
# The prerendered effects at the game's sound init (D15): ready before the first frame,
# captured and cached on the first start, loaded without a capture on the next, another
# key captured again (tests/amiga_sfx_cache.py).
test-amiga-sfx-cache: amiga
	nice -n 10 $(PYTHON) tests/amiga_sfx_cache.py
# Isolated audio changes (AGENTS.md "Validation scope"): the sound checks and their plants.
AUDIO_TESTS = $(FM_MILESTONES:%=t-fm-paula-%) t-sab-fm-paula \
	t-fm-effect t-sab-fm-effect t-fm-effect-asm t-sab-fm-effect-asm t-fx-play t-sab-fx-play \
	t-sb-play t-sab-sb-play t-file-buffer t-sab-file-buffer
gates-audio:
	@$(MAKE) -s -k -j$(JOBS) $(AUDIO_TESTS)

# The tiered check runner (tools/checks.py, tests/checks.csv; open-work 46): results stored
# in AmigaXDev's ledger by the digest of each check's declared inputs. TIER=0 or 1 limits a
# run, NAMES= picks checks, FRESH=1 ignores the store; a phase gate: make check-run FRESH=1,
# then make check-audit.
.PHONY: status check-run check-audit print-checks
status:
	@$(PYTHON) tools/checks.py status $(if $(TIER),--tier $(TIER))
check-run: gen-check host
	@nice -n $(NICE) $(PYTHON) tools/checks.py run $(if $(TIER),--tier $(TIER)) $(if $(FRESH),--fresh) $(NAMES)
check-audit: gen-check host
	@nice -n $(NICE) $(PYTHON) tools/checks.py audit --sample $(or $(SAMPLE),3)
# Every check target the runner covers (tests/test_checks.py holds tests/checks.csv to it).
print-checks:
	@echo $(TESTS) $(SAB_TESTS) $(HOST_MILESTONES:%=t-host-%) $(HOST_PLANT_MILESTONES:%=t-sab-host-%) \
		$(sort $(AUDIO_TESTS)) t-sfx-capture $(SFX_PLANTS:%=t-sab-sfx-capture-%)

# test-amiga (gate 5): the diagnostic replay image (tests/amiga_replay.py) replays
# the host reference's interrupts, REP slices, 3DAh and PIT reads and clocks on the
# 68030 model; its capture at the milestone gets the host run's checks.
AMIGA_MILESTONE ?= m1b
AMIGA_CPU       ?= 68030
test-amiga: host
	. amiga/env.sh && AMIGA_CPU=$(AMIGA_CPU) $(PYTHON) tests/amiga_replay.py --milestone $(AMIGA_MILESTONE)
# The effects on the 68030 model (X-Wing's t-amiga-sfx, 269828b): the replay to
# SFX_MILESTONE with the capture, prerender and player running, each play against the
# game's slots in the guest RAM, the host check with the capture; then the check's
# plants on the saved run (each must fail).
AMIGA_SFX_PLANTS = starts mute reserve
t-amiga-sfx: host
	. amiga/env.sh && AMIGA_CPU=$(AMIGA_CPU) nice -n 10 $(PYTHON) tests/amiga_replay.py --milestone $(SFX_MILESTONE) --sfx
	for p in $(AMIGA_SFX_PLANTS); do $(PYTHON) tests/amiga_replay.py --milestone $(SFX_MILESTONE) --sfx $$p || exit 1; done

amiga: gen-check
	. amiga/env.sh && $(MAKE) -C amiga

GATE_LAUNCH = $(if $(GATE_ISOLATED),$(PYTHON) "$(CURDIR)/tools/gate_launch.py",)
smoke: amiga
	. amiga/env.sh && $(GATE_LAUNCH) amiga/debug.sh "" "$(CURDIR)/amiga/diag_smoke.gdb" | grep -q '^WC2_SMOKE_OK'

size: amiga
	$(PYTHON) tools/hunk_size.py amiga/out/Wc2.exe

# Release image: built in build/amiga-release with RELEASE=1 (the player's options
# only, amiga_platform.c), stripped to amiga/out/Wc2-release.exe. Then the slaves
# (whdload/Makefile) and their FS-UAE checks (tools/test_whdload.py, docs/whdload.md).
amiga-release: amiga
	mkdir -p build/amiga-release && ln -sf ../../amiga/Makefile build/amiga-release/Makefile
	. amiga/env.sh && $(MAKE) -C build/amiga-release REPO=../.. RELEASE=1
	. amiga/env.sh && elf2hunk build/amiga-release/out/Wc2.elf amiga/out/Wc2-release.exe -s
	$(PYTHON) tools/hunk_size.py --release-of build/amiga-release/out/Wc2.exe amiga/out/Wc2-release.exe

# The diagnostic image stripped, for the scripted WHDLoad runs (KeysTest.slave, its KEYS
# argument; never packaged).
amiga-diag: amiga
	. amiga/env.sh && elf2hunk amiga/out/Wc2.elf amiga/out/Wc2-diag.exe -s

whdload:
	$(MAKE) -C whdload all test smoke boot-test load-test keys-test memfree

test-whdload: whdload amiga-release
	. amiga/env.sh && for m in smoke boot load run; do $(PYTHON) tools/test_whdload.py --mode $$m || exit 1; done

# The installed WC2.info started by Workbench (X-Wing 7b3ab9d): the installer from the
# current build into $(RELEASE_INSTALLED) (game data: local only), then the release image
# from its data/ on the 68030 with 8 MiB Fast until m1's label (amiga/workbench.gdb).
RELEASE_INSTALLED = tmp/release-workbench
test-release-workbench: amiga-release whdload install-data
	rm -rf $(RELEASE_INSTALLED) && mkdir -p $(RELEASE_INSTALLED)
	. amiga/env.sh && $(PYTHON) tools/test_release_installer.py fresh --keep $(RELEASE_INSTALLED)/WC2
	. amiga/env.sh && cd amiga && FSUAE_RUN=.run-workbench AMIGA_CPU=68030 FAST_KB=8192 \
		WC2_WORKBENCH_DRAWER=../$(RELEASE_INSTALLED)/WC2 WC2_ELF=../build/amiga-release/out/Wc2.elf \
		nice -n 10 ./debug.sh "" workbench.gdb 2>&1 | tee ../$(RELEASE_INSTALLED)/gdb.log
	grep -q '^WC2_WORKBENCH_OK$$' $(RELEASE_INSTALLED)/gdb.log

# Installer helper (tools/install-data/README.md): the host build and its test against
# the original installer's tree, the 68020 build and its run in FS-UAE.
install-data:
	. amiga/env.sh && $(MAKE) -C tools/install-data all amiga

test-install-data: install-data
	$(MAKE) -C tools/install-data test
	. amiga/env.sh && $(PYTHON) tools/install-data/test_amiga.py build/install-data/WC2InstallData.exe

# Release (docs/release.md): committed sources only, never a diagnostic build. A clean
# release image, slave and helper, the allowlisted package and its independent check:
# $(RELEASE_DIR)/WC2-<version>.lha.
# The tag (lightweight, the version, pushed) is the owner's; github-release publishes the
# tagged HEAD as a normal release marked latest, as X-Wing's 0.1 and the WHDLoad project's.
# GitHub gets the archive and its .sha256 (owner, 2026-12-02: no loose Wc2).
RELEASE_DIR ?= dist
RELEASE_VERSION = $$(cat VERSION)
RELEASE_DATE = $$(sed -n "s/^DATE = '\(.*\)'/\1/p" tools/check_release.py)
release:
	@git diff --quiet HEAD && test -z "$$(git status --porcelain --untracked-files=no)" || \
		{ echo "release needs a clean tree: commit or stash first"; exit 1; }
	rm -rf build/amiga-release build/install-data
	$(MAKE) amiga-release whdload install-data
	$(PYTHON) tools/package_release.py amiga/out/Wc2-release.exe $(RELEASE_DIR)
	$(PYTHON) tools/check_release.py $(RELEASE_DIR)

release-check:
	$(PYTHON) tools/check_release.py $(RELEASE_DIR)

github-release: release-check
	@git rev-parse -q --verify "refs/tags/$(RELEASE_VERSION)" >/dev/null || \
		{ echo "tag the release commit first"; exit 1; }
	@[ "$$(git rev-parse "$(RELEASE_VERSION)^{commit}")" = "$$(git rev-parse HEAD)" ] || \
		{ echo "HEAD is not the commit tagged $(RELEASE_VERSION)"; exit 1; }
	@mkdir -p build
	$(PYTHON) tools/check_release.py --notes > build/release-notes.md
	v=$(RELEASE_VERSION) && cd $(RELEASE_DIR) && shasum -a 256 WC2-$$v.lha > WC2-$$v.lha.sha256
	gh release create $(RELEASE_VERSION) $(RELEASE_DIR)/WC2-$(RELEASE_VERSION).lha \
		$(RELEASE_DIR)/WC2-$(RELEASE_VERSION).lha.sha256 \
		--title "Wing Commander II $(RELEASE_VERSION) ($(RELEASE_DATE))" --latest \
		--notes-file build/release-notes.md --verify-tag

test-release-installer: whdload amiga-release install-data
	. amiga/env.sh && $(PYTHON) tools/test_release_installer.py

clean:
	$(MAKE) -C amiga clean
