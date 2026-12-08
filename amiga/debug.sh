#!/usr/bin/env bash
# Source-level debug the Amiga build via FS-UAE's GDB stub.
#   ./debug.sh [path-to-kickstart] [fixture.gdb] [executable]
# AMIGA_CPU=68030 (make test-amiga; the a1200-030 preset, amiga/env.sh) for the
# development model.
# WC2_WORKBENCH=1: started from its icon by Workbench (SYS:WBStartup), tool
# types from WC2_TOOLTYPES (words), instead of WC2_ARGS from the Shell.
# WC2_GAME_ARGS: the game's command tail (e.g. "Origin s1 m0 l", runtime.h
# rt_command_tail), one ARGS tool type beside WC2_TOOLTYPES.
# WC2_STAGE: SRC=DEST copies inside the game directory after it is filled (words;
# e.g. GAMEDAT/STARTGLB.000=GAMEDAT/TEMPGLOB.000 for the single-mission launch).
# WC2_WORKBENCH_DRAWER=DRAWER: an installed WC2 drawer (tools/test_release_installer.py
# --keep) started by Workbench from its WC2.info, a project icon whose default tool is
# data/WC2 (X-Wing 7b3ab9d): the icon and data/ go to SYS:WBStartup as installed.
# WC2_INPUT: the Shell start's input (redirected from S:swotl-input), e.g. the
# line a ReadArgs `?` prompt reads.
# Without a fixture: interactive gdb; `continue` runs the program.
# The stub serves memory reads but silently drops writes: inject inputs from C.
set -uo pipefail
cd "$(dirname "$0")"
. ./env.sh
. "$FSUAE_COMMON"

GDB="${GDB:-m68k-amiga-elf-gdb}"
ROM="${1:-$KICKSTART}"
[ -f "$ROM" ] || { echo "Kickstart ROM not found: $ROM"; exit 1; }
ELF="${WC2_ELF:-out/Wc2.elf}"
[ -f "$ELF" ] || { echo "build first: make"; exit 1; }

# KS 3.1 sets the AGA bits in GfxBase only after SetPatch (docs/amiga-lessons.md L8).
[ -f "$SETPATCH" ] || { echo "SetPatch not found: $SETPATCH"; exit 1; }
RUN="$FSUAE_RUN"; DH0="$RUN/dh0"; DH1="$RUN/dh1"; GDBHOME="$RUN/gdbhome"
mkdir -p "$DH0/c" "$DH0/s" "$DH1" "$RUN/state" "$GDBHOME"
# Do not simplify to `dh1:Wc2`: with the path form gdb resolves symbols
# against the wrong base and no breakpoint is ever hit (Rescue on Fractalus).
# MUSIC: fixtures check the guest path, which the references hold (music_skip off);
# WC2_RELEASE=1 leaves it out for the release image, which refuses it.
GAME="$DH1"; BOOT=(); TRIGGER=Wc2
if [ -n "${WC2_WORKBENCH_DRAWER:-}" ]; then
  [ -f "$WC2_WORKBENCH_DRAWER/WC2.info" ] || { echo "not an installed drawer: $WC2_WORKBENCH_DRAWER"; exit 1; }
  WB="$DH0/WBStartup"; rm -rf "$WB"; mkdir -p "$WB"
  BOOT=(--floppy_drive_0="$WORKBENCH_ADF" --hard_drive_0_priority=10)
  printf '%s\n' 'DH0:c/SetPatch QUIET' 'DF0:C/Assign C: DF0:C' 'Assign LIBS: DF0:Libs' \
    'MakeDir RAM:ENV' 'Assign ENV: RAM:ENV' 'LoadWB' 'EndCLI >NIL:' > "$DH0/s/startup-sequence"
  cp -f "$WC2_WORKBENCH_DRAWER/WC2.info" "$WB/"
  rsync -a --exclude '*.uaem' "$WC2_WORKBENCH_DRAWER/data/" "$WB/data/" && chmod -R u+w "$WB"
  # Workbench names the process after the default tool as the icon writes it (X-Wing,
  # MEASURED: the bare name never matched).
  TRIGGER=data/WC2
elif [ -n "${WC2_WORKBENCH:-}" ]; then
  # Workbench 2.04's C: and Libs: (LoadWB); ENV: as a startup-sequence makes it.
  GAME="$DH0/WBStartup"; rm -rf "$GAME"; mkdir -p "$GAME"
  BOOT=(--floppy_drive_0="$WORKBENCH_ADF" --hard_drive_0_priority=10)
  printf '%s\n' 'DH0:c/SetPatch QUIET' 'DF0:C/Assign C: DF0:C' 'Assign LIBS: DF0:Libs' \
    'MakeDir RAM:ENV' 'Assign ENV: RAM:ENV' 'LoadWB' 'EndCLI >NIL:' > "$DH0/s/startup-sequence"
  # shellcheck disable=SC2086  # one tool type per word
  # shellcheck disable=SC2206
  types=(${WC2_TOOLTYPES:-})
  [ -n "${WC2_GAME_ARGS:-}" ] && types+=("ARGS=$WC2_GAME_ARGS")
  python3 ../tools/tool_icon.py "$GAME/Wc2.info" ${types[@]+"${types[@]}"} || exit 1
else
  rm -rf "$DH0/WBStartup"
  redirect=
  if [ -n "${WC2_INPUT+set}" ]; then
    printf '%s\n' "$WC2_INPUT" > "$DH0/s/swotl-input"; redirect=' <S:swotl-input'
  fi
  music=' MUSIC'; [ -n "${WC2_RELEASE:-}" ] && music=
  printf 'C:SetPatch QUIET\ncd dh1:\nWc2%s%s %s\n' "$redirect" "$music" "${WC2_ARGS:-}" > "$DH0/s/startup-sequence"
fi
cp -f "$SETPATCH" "$DH0/c/SetPatch"
if [ -z "${WC2_WORKBENCH_DRAWER:-}" ]; then
  cp -f "${3:-out/Wc2.exe}" "$GAME/Wc2" || exit 1
  # The game's own data files next to the executable (local only, never committed):
  # the installed game directory C:\WING2, the runtime's file root (dos.c),
  # writable (ref/ is read-only; MODE_OLDFILE opens read-write).
  rsync -a --exclude '*.pdf' ../ref/WING2/ "$GAME/" && chmod -R u+w "$GAME"
  for spec in ${WC2_STAGE:-}; do
    src="${spec%%=*}"; dest="${spec#*=}"
    [ -f "$GAME/$src" ] && [ "$dest" != "$spec" ] || { echo "WC2_STAGE $spec: SRC=DEST in the game directory"; exit 1; }
    cp -f "$GAME/$src" "$GAME/$dest" || exit 1
  done
fi
rm -f "$RUN"/state/*.uss

fsuae_claim_port || exit 1
# Quiet debug run (no sound, window behind the others): fsuae_options in $FSUAE_COMMON.
# A preset brings its own ROM (KICKSTART_A1200); a ROM argument still names it.
wc2_machine || exit 1
[ -z "${1:-}" ] || export KICKSTART_A1200="$ROM"
KICKSTART="$ROM" AMIGA_MODEL=A1200 CPU="${CPU:-}" DEBUG=1
CHIP_KB=2048 FAST_KB="${FAST_KB:-${FAST_MEMORY:-8192}}"
fsuae_options
FSUAE_LOG="$RUN/fsuae-dbg.log" fsuae_launch \
  --hard_drive_0="$DH0" --hard_drive_1="$DH1" ${BOOT[@]+"${BOOT[@]}"} \
  --window_width=720 --window_height=568 \
  --remote_debugger_trigger="$TRIGGER" --state_dir="$RUN/state"

for i in $(seq 1 60); do
  kill -0 "$FSUAE_PID" 2>/dev/null || { echo "FS-UAE exited early; see $RUN/fsuae-dbg.log"; exit 1; }
  lsof -nP -iTCP:"$DEBUG_PORT" -sTCP:LISTEN >/dev/null 2>&1 && break
  sleep 1
done

PREAMBLE="$RUN/connect.gdb"
printf 'set pagination off\nset confirm off\nset remotetimeout 90\ntarget remote 127.0.0.1:%s\n' \
  "$DEBUG_PORT" > "$PREAMBLE"

if [ -n "${2:-}" ]; then
  [ -f "$2" ] || { echo "fixture not found: $2"; fsuae_stop; exit 1; }
  env HOME="$GDBHOME" XDG_CACHE_HOME="$GDBHOME" \
    "$GDB" -q -l 10 -x "$PREAMBLE" -x "$2" "$ELF"
  STATUS=$?
  fsuae_stop
  exit $STATUS
fi
exec env HOME="$GDBHOME" XDG_CACHE_HOME="$GDBHOME" \
  "$GDB" -q -l 10 -x "$PREAMBLE" "$ELF"
