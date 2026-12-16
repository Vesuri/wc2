# P7 frames fixture (docs/perf-method.md): a flight window on the image that runs,
# driven by a KEYS script (tools/perf_flight.py) that marks the window start with
# `shot`. From the mark: the PAL field and the scaled objects drawn (STM_0153E,
# SUPERTM.DRV's entry 2, one per object, docs/feasibility.md) at each of the next
# FRAMES visits to the flight frame label R_0813C (reference/milestones.csv m4),
# one gdb stop per frame and per object, outside any capture, then a 100-field
# instruction profile. From the second frame it also counts the guest's input (R_04C58)
# and world wrapper (R_04168) runs, against the scheduler's steps (CALLS, docs/
# flight-timing.md). @FRAMES@ and @OUT@ are filled by tools/perf_flight.py.
set pagination off
set confirm off
break *rt_stop
commands
  silent
  x/s *(char **)($sp+4)
  printf "STOP_ARGS %x %x\n", *(unsigned int *)($sp+8), *(unsigned int *)($sp+12)
  bt 8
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
delete $bpnum
printf "WINDOW_MARK field %u presents %u\n", amiga_frames, amiga_presents
set $obj = 0
break *STM_0153E
break *R_0813C
break *R_04C58
break *R_04168
set $inp = 0
set $wld = 0
set $n = 0
while $n < @FRAMES@
  continue
  if $pc == (unsigned int) &R_0813C
    set $ds = *(unsigned short *)(rt_guest + 1)
    printf "FRAME %d field %u objects %d action %d\n", $n, amiga_frames, $obj, *(short *)(rt_guest - ($ds * 16 + 0x6752) - 1)
    if $n == 1
      printf "VIEW_START copies %u\n", rt_flight_view_pictures
      printf "STEPWORK_START %u\n", rt_flight_step_works
      printf "GEOMETRY_START %u\n", rt_flight_geometries
      printf "RESTORE_START %u\n", rt_flight_restores
      printf "SNAPSHOT_START %u %u %u\n", rt_flight_snapshots, rt_flight_occupied, rt_flight_continued
      printf "CLOCK_START field %u last %u issued %u dropped %u rebases %u pictures %u period %u modal %u\n", amiga_frames, ((unsigned int *)&rt_flight_clock)[0], ((unsigned int *)&rt_flight_clock)[4], ((unsigned int *)&rt_flight_clock)[5], ((unsigned int *)&rt_flight_clock)[6], ((unsigned int *)&rt_flight_clock)[7], ((unsigned int *)&rt_flight_clock)[8], ((unsigned int *)&rt_flight_clock)[9]
    end
    set $obj = 0
    set $n = $n + 1
  else
    if $pc == (unsigned int) &R_04C58
      if $n >= 2
        set $inp = $inp + 1
      end
    else
      if $pc == (unsigned int) &R_04168
        if $n >= 2
          set $wld = $wld + 1
        end
      else
        set $obj = $obj + 1
      end
    end
  end
end
delete
printf "CALLS input %d world %d\n", $inp, $wld
printf "VIEW copies %u\n", rt_flight_view_pictures
printf "STEPWORK %u\n", rt_flight_step_works
printf "GEOMETRY %u\n", rt_flight_geometries
printf "RESTORE %u\n", rt_flight_restores
printf "SNAPSHOT %u %u %u\n", rt_flight_snapshots, rt_flight_occupied, rt_flight_continued
printf "CUTS"
set $c = 0
while $c < 16
  printf " %u", rt_flight_cut_class[$c]
  set $c = $c + 1
end
printf "\n"
set $k = 0
while $k < 64
  printf "VIEWLOG %u %u %d %d %d %d %d %d\n", rt_flight_view_log[$k].issued, rt_flight_view_log[$k].debt, rt_flight_view_log[$k].world[0], rt_flight_view_log[$k].world[1], rt_flight_view_log[$k].world[2], rt_flight_view_log[$k].copy[0], rt_flight_view_log[$k].copy[1], rt_flight_view_log[$k].copy[2]
  set $k = $k + 1
end
printf "CLOCK_END field %u last %u issued %u dropped %u rebases %u pictures %u period %u modal %u\n", amiga_frames, ((unsigned int *)&rt_flight_clock)[0], ((unsigned int *)&rt_flight_clock)[4], ((unsigned int *)&rt_flight_clock)[5], ((unsigned int *)&rt_flight_clock)[6], ((unsigned int *)&rt_flight_clock)[7], ((unsigned int *)&rt_flight_clock)[8], ((unsigned int *)&rt_flight_clock)[9]
printf "PROFILE_START field %u\n", amiga_frames
monitor profile 100 "" "@OUT@"
printf "PROFILE_END field %u\n", amiga_frames
printf "WC2_PERF_OK\n"
quit 0
