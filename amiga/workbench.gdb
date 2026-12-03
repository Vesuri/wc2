# The release image started by Workbench from the installed WC2.info (amiga/debug.sh
# WC2_WORKBENCH_DRAWER; make test-release-workbench, from X-Wing 7b3ab9d): it must reach
# m1's label (WC2.EXE+56010, after the game has read its files) with the Workbench
# message held, so it found its game files in data/. A runtime stop, an exit or a
# return before the label fails.
set pagination off
set confirm off
break plat_exit
commands
  silent
  printf "WC2_WORKBENCH_EXIT\n"
  quit 1
end
break *rt_stop
commands
  silent
  x/s *(char **)($sp+4)
  quit 1
end
break amiga_start_return
commands
  silent
  printf "WC2_PROGRAM_RETURNED %d\n", *(int *)($sp+4)
  quit 1
end
break R_56010
continue
printf "WC2_WORKBENCH_LABEL message=%d\n", amiga_wb_startup != 0
if amiga_wb_startup == 0
  quit 1
end
printf "WC2_WORKBENCH_OK\n"
detach
quit 0
