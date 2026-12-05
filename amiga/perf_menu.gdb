# P7 menu fixture (docs/perf-method.md): the main menu's opening animation, driven by
# a KEYS script (tools/perf_menu.py) that marks with `shot` when BUTTONS.V00 opens and
# again @FIELDS@ fields later. Between the marks: the PAL field at each published
# frame (plat_present), one gdb stop per frame; or, with @PROFILE@ 1, an
# instruction profile of @PFIELDS@ fields (FS-UAE's limit 100) from the first mark instead (@OUT@). Filled by tools/perf_menu.py.
set pagination off
set confirm off
break *rt_stop
commands
  silent
  x/s *(char **)($sp+4)
  quit 1
end
break Wc2::handBack
commands
  silent
  printf "WC2_PERF_HANDBACK\n"
  quit 1
end
break amiga_script_mark
continue
printf "WINDOW_MARK field %u presents %u\n", amiga_frames, amiga_presents
# the frame and the DAC at the mark (guest A0000h+o at rt_guest - A0000h - o), to see the scene
set $g = *(unsigned char **)&rt_guest
dump binary memory @SHOTDIR@/mark-frame.bin $g-0xa0000-63999 $g-0xa0000+1
set $d = (char *)rt_dac
dump binary memory @SHOTDIR@/mark-dac.bin $d $d+768
if @PROFILE@
  delete
  printf "PROFILE_START field %u\n", amiga_frames
  monitor profile @PFIELDS@ "" "@OUT@"
  printf "PROFILE_END field %u\n", amiga_frames
  printf "WC2_PERF_OK\n"
  quit 0
end
# --timeline: the field at each file open (its name) and read (its length) too, and
# each present's rectangles and pixels; all at the entry (the arguments at $sp+4 on)
if @TIMELINE@
  break *plat_present
  break *plat_open
  break *plat_read
else
  break plat_present
end
# --draws: each image drawer native's call (TM.DRV's, SUPERTM.DRV's) at its entry: the
# arguments ([bp+6] the descriptor in DS, x, y, the image's dword, the index; the word
# at SS:BP+k at a2 + (BP xor 7FFFh) - k - 1) and the descriptor's destination segment,
# row table and clip window (the word at DS:o at a3 + 7FFEh - o)
if @DRAWS@
  break *rt_hle_image_draw
  break *rt_hle_stm_image_draw
end
set $n = 0
while 1
  continue
  if $pc == (unsigned int) &amiga_script_mark
    printf "WINDOW_END field %u presents %u\n", amiga_frames, amiga_presents
    printf "WC2_PERF_OK\n"
    quit 0
  end
  if @DRAWS@ && ($pc == (unsigned int) &rt_hle_image_draw || $pc == (unsigned int) &rt_hle_stm_image_draw)
    set $w = (unsigned char *)$a2 - 1
    set $b = (short)$d5
    set $o = *(unsigned short *)($w + (short)($b - 6))
    set $q = (unsigned char *)$a3 + 0x7ffe - $o
    printf "DRAW field %u %s x %d y %d image %04x:%04x index %d dest %04x table %04x clip %d %d %d %d\n", amiga_frames, $pc == (unsigned int) &rt_hle_image_draw ? "tm" : "stm", *(short *)($w + (short)($b - 8)), *(short *)($w + (short)($b - 10)), *(unsigned short *)($w + (short)($b - 14)), *(unsigned short *)($w + (short)($b - 12)), *(unsigned short *)($w + (short)($b - 16)), *(unsigned short *)$q, *(unsigned short *)($q - 2), *(short *)($q - 4), *(short *)($q - 6), *(short *)($q - 8), *(short *)($q - 10)
  else
  if $pc == (unsigned int) &plat_open
    printf "OPEN field %u %s\n", amiga_frames, *(char **)($sp+4)
  else
    if $pc == (unsigned int) &plat_read
      printf "READ field %u bytes %u\n", amiga_frames, *(unsigned int *)($sp+12)
    else
      printf "FRAME %d field %u\n", $n, amiga_frames
      set $n = $n + 1
      if @TIMELINE@
        set $rc = *(unsigned short **)($sp+8)
        set $rn = *(int *)($sp+12)
        set $k = 0
        set $px = 0
        while $k < $rn
          set $px = $px + ($rc[4*$k+2] - $rc[4*$k]) * ($rc[4*$k+3] - $rc[4*$k+1])
          set $k = $k + 1
        end
        printf "RECTS %d pixels %d\n", $rn, $px
      end
    end
  end
  end
end
