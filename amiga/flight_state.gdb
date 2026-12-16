# The flight state check's dumps (tools/flight_state_check.py, interpolation-plan I4's
# gate): DGROUP whole, reversed as the guest RAM is, at the flight_draw row's entry the
# first time the world's update counter DS:43C3h shows each multiple of @EVERY@ up to
# @LAST@: after that world step, before its draw and its step work, in either mode (the
# row runs with the scheduler or without). @DIR@: OUT relative to amiga/, where gdb runs.
set pagination off
set confirm off
break *rt_stop
commands
  silent
  x/s *(char **)($sp+4)
  bt 8
  quit 1
end
break Wc2::handBack
commands
  silent
  printf "WC2_STATE_HANDBACK\n"
  quit 1
end
break *rt_hle_flight_draw
set $last = 0x10000
set $done = 0
while $done == 0
  continue
  set $ds = *(unsigned short *)(rt_guest + 1)
  set $t = *(unsigned short *)(rt_guest - ($ds * 16 + 0x43C3) - 1)
  if $t != $last
    set $last = $t
    if $t % @EVERY@ == 0 && $t <= @LAST@
      set $lo = (unsigned int) rt_guest - ($ds * 16 + 0xFFFF)
      eval "dump binary memory @DIR@/t%u.bin %u %u", $t, $lo, $lo + 0x10000
      printf "DUMP tick %u field %u worlds %u issued %u pictures %u ds %x step repeats %u\n", $t, amiga_frames, rt_flight_worlds, ((unsigned int *)&rt_flight_clock)[4], ((unsigned int *)&rt_flight_clock)[7], $ds, amiga_step_repeats
    end
    if $t >= @LAST@
      set $done = 1
    end
  end
end
printf "WC2_STATE_OK\n"
quit 0
