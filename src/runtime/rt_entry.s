; Runtime entries of the generated-code contract (docs/translator-design.md):
; guest registers d0-d5/a4/a5 (SP/BP mirrored: offset ^ 7FFFh), segment bases
; a1-a3 = a6 - seg*16 - 7FFFh, guest RAM reversed below a6 (translator/lower.py),
; d6/d7/a0 scratch. C (gcc, 68020 ABI) clobbers d0/d1/a0/a1 only.

; State block offsets (translator/lower.py STATE_EQU)
G_IRQ	equ	9
G_ES	equ	5
G_SS	equ	3
G_DS	equ	1

	xdef	rt_int
	xdef	rt_irq
	xdef	rt_irq_back
	xdef	rt_irq_done
	xdef	rt_irq_async
	xdef	rt_irq_async_back
	xdef	rt_irq_interrupt,rt_irq_interrupt_back,rt_irq7_interrupt
	xdef	rt_irq_abort
	xdef	rt_exit
	xdef	rt_exit_guest
	xdef	rt_bios_int08
	xdef	rt_bios_int15
	xdef	rt_key_hook,rt_key_hook_back
	xdef	rt_idle,rt_idle_poll
	xdef	rt_fault
	xdef	rt_halt
	xdef	rt_trap
	xdef	rt_hle_music_skip
	xdef	rt_hle_opl_delay
	xdef	rt_hle_frame_divider
	xdef	rt_hle_flight_pass,rt_hle_flight_input,rt_hle_flight_world,rt_hle_flight_draw
	xdef	rt_hle_flight_tail,rt_hle_flight_wait,rt_hle_flight_leave
	xdef	rt_hle_flight_count,rt_hle_flight_moved,rt_hle_flight_fresh,rt_hle_flight_frame
	xref	rt_flight_smooth,rt_flight_tick,rt_flight_hold,rt_flight_ready,rt_flight_clock_pass
	xref	rt_flight_clock_input,rt_flight_input_at,rt_flight_worlds
	xref	plat_key_step
	xref	rt_flight_view_on,rt_flight_view_draw,rt_flight_view_restore
	xref	rt_flight_slots_keep,rt_flight_slots_back
	xref	rt_flight_step_work,rt_flight_seeds,rt_flight_seeds_leave,rt_flight_drawing
	xref	rt_flight_stale,rt_flight_geometry,rt_flight_predict_leave
	xref	rt_opl_delay_skip
	xdef	rt_guest_call
	xdef	rt_hle_pointer_tracked
	xdef	rt_hle_sfx_start,rt_hle_sfx_start_done,rt_hle_sfx_init,rt_hle_sfx_init_done
	xref	rt_sfx_start,rt_sfx_init
	xref	rt_sfx_capturing
	xref	rt_sfx_write
	xdef	rt_in8
	xdef	rt_in16
	xdef	rt_out8
	xdef	rt_out16
	xdef	rt_ret_mismatch
	xdef	rt_ret_far_mismatch
	xdef	rt_dispatch_near
	xdef	rt_dispatch_far
	xdef	rt_stop_unknown
	xdef	rt_run_guest
	xdef	rt_vram_mark
	xdef	rt_ems_es
	xdef	rt_ems_es_miss
	xdef	rt_ems_seg
	xdef	rt_ems_restore
	xdef	rt_ems_ds
	xdef	rt_ems_ds_miss
	xdef	rt_ems_ds_leave
	xdef	rt_vdrv_return

	xref	rt_r
	xref	smc_expose
	xref	smc_seg_limit
	xref	rt_guest
	xref	rt_idle_cs,rt_idle_ip,rt_idle_posted
	xref	rt_entry_cs
	xref	rt_entry_ip
	xref	rt_deliver_cs
	xref	rt_deliver_ip
	xref	rt_deliver_code
	xref	rt_int_c,rt_int67_c,rt_bench
	xref	rt_irq_c
	xref	rt_bios_int08_c
	xref	rt_bios_int15_c
	xref	rt_key_hook_enter
	xref	rt_key_hook_leave
	xref	rt_fault_c
	xref	rt_halt_c
	xref	rt_trap_c
	xref	rt_port_in
	xref	rt_port_out
	xref	rt_lookup
	xref	rt_ret_mismatch_c
	xref	rt_stop_unknown_c
	xref	rt_vram_rows
	xref	rt_vram_cache_lo
	xref	rt_vram_cache_hi
	xref	rt_ems_es_c
	xref	rt_ems_segments
	xref	rt_ems_restore_c
	xref	rt_ems_ds_c
	xref	rt_ems_ds_left
	xref	rt_ems_fast
	xref	rt_ems_cache_es
	xref	rt_ems_cache_ds
	xref	rt_vram_top
	xref	rt_vram_bottom
	xref	rt_vdrv_depth
	xref	rt_vram_stray
	xref	rt_video_publish
	xref	rt_opl
	xref	rt_opl_index
	xref	rt_opl_keyon
	xref	rt_opl_keyon_at
	xref	rt_irq0_runs
	xref	rt_music_skip
	xref	rt_pointer_ds
	xref	rt_pointer_tracked
	xref	rt_irq0_enter,rt_irq7_enter
	xref	rt_irq0_leave
	xref	rt_irq_saved
	xref	rt_irq0_running
	xref	rt_irq_mask
	xref	rt_opl_pair
	xref	rt_irq_interrupting

	ifd WC2_REPLAY
	xref rt_replay_enter,rt_replay_return,replay_idle
	endif

	section	.text,code

; guest registers -> rt_r (SP and BP as offsets)
save_regs:
	move.l	a0,-(a7)
	lea	rt_r,a0
	movem.w	d0-d5/a4-a5,(a0)
	eori.w	#$7fff,8(a0)
	eori.w	#$7fff,10(a0)
	movea.l	(a7)+,a0
	rts

; rt_r and the state-block segments -> guest registers (upper words
; undefined: sign-extended) and segment bases. A segment whose window
; reaches a self-modified region drops the cell caches (translator/smc.py).
load_regs:
	lea	rt_r,a0
	movem.w	(a0),d0-d5/a4-a5
	eori.w	#$7fff,d4
	eori.w	#$7fff,d5
	moveq	#0,d7
	move.w	G_ES(a6),d7
	bsr.s	seg_check
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1
	moveq	#0,d7
	move.w	G_SS(a6),d7
	bsr.s	seg_check
	lsl.l	#4,d7
	lea	-$7fff(a6),a2
	suba.l	d7,a2
	moveq	#0,d7
	move.w	G_DS(a6),d7
	bsr.s	seg_check
	lsl.l	#4,d7
	lea	-$7fff(a6),a3
	suba.l	d7,a3
	rts
seg_check:
	cmp.w	smc_seg_limit,d7
	bcc.s	.ok
	jsr	smc_expose
.ok:	rts

; Software interrupt: d6 = CS << 16 | vector, d7 = next IP. A machine service
; runs in C; a vector the guest owns runs its handler on the frame C pushed.
rt_int:
	ifd WC2_REPLAY
	jsr rt_replay_enter
	endif
	cmpi.b	#$67,d6
	bne.s	.full
	cmpi.l	#$c4010004,-$19f(a6)	; vector 67h the reference's (machine.c vectors[])
	bne.s	.full
	tst.b	rt_bench
	beq.s	int67
.full:	addq.b	#1,rt_irq_mask		; services hold the CIA tick (machine.c)
	bsr	save_regs
	move.l	d7,-(a7)
	move.l	d6,-(a7)
	jsr	rt_int_c
	addq.l	#8,a7
deliver_or_return:
	subq.b	#1,rt_irq_mask
deliver_or_return_all:
	move.l	d0,-(a7)
	bsr	load_regs
	move.l	(a7)+,d7
	bne.s	deliver_int
rt_exit:	; back to generated code (tests/host_run.py: service returns)
	ifd WC2_REPLAY
	jsr rt_replay_return
	endif
	rts
; INT 67h with the vector the reference's (machine.c rt_int67_c, open-work 40):
; the service changes AX, BX and DX only, unless keyboard interrupts ran at it
int67:
	addq.b	#1,rt_irq_mask
	bsr	save_regs
	move.l	a1,-(a7)		; ES's base (C may change d0-d1/a0-a1)
	move.l	d7,-(a7)
	move.l	d6,-(a7)
	jsr	rt_int67_c
	addq.l	#8,a7
	movea.l	(a7)+,a1
	subq.b	#1,rt_irq_mask
	tst.l	d0
	bne.s	.all
	lea	rt_r,a0
	movem.w	(a0),d0-d3		; AX CX DX BX (save_regs' order)
	moveq	#0,d7
	bra	rt_exit
.all:	moveq	#0,d0
	bra	deliver_or_return_all
deliver_int:	; a software interrupt's guest handler: its IRET may return elsewhere
	move.l	d7,-(a7)		; (VROOMM's INT 3Fh re-runs the stub entry, or
	moveq	#0,d6			; enters the overlay at a redirected return,
	move.w	rt_deliver_cs,d6	; docs/vroomm.md): then re-dispatched there
	moveq	#0,d7
	move.w	rt_deliver_ip,d7
	movea.l	rt_deliver_code,a0
	jsr	(a0)
	cmp.l	(a7)+,d7
	beq	rt_exit_guest
	addq.l	#4,a7			; the generated caller's return: the INT is done
	ifd WC2_REPLAY
	jsr rt_replay_return
	endif
	bra	rt_ret_far_mismatch
deliver_guest:	; d7 = CS << 16 | IP of the pushed frame; the handler's IRET pops it
	move.l	d7,-(a7)
	moveq	#0,d6
	move.w	rt_deliver_cs,d6
	moveq	#0,d7
	move.w	rt_deliver_ip,d7
	movea.l	rt_deliver_code,a0	; rt_lookup's far entry (deliver)
	jsr	(a0)
	cmp.l	(a7),d7
	bne	rt_ret_far_stop		; a hardware interrupt comes back where it struck
	addq.l	#4,a7
rt_exit_guest:
	ifd WC2_REPLAY
	jsr rt_replay_return
	endif
	rts

; Poll point with G_IRQ set (D8): d6 = CS << 16 (| 1 at a loop head), d7 = its IP.
; Posted interrupts run in order: IRQ0's guest handler through rt_irq_async,
; another guest handler on the frame C pushed, then the next; BIOS handlers
; in C.
; rt_irq_c changes no guest register but SP (the frame it pushes) and no
; segment, so only C's d0/d1/a1 are kept around it and SP reloaded (rt_r
; stays current for a stop's register dump).
rt_irq:
	addq.b	#1,rt_irq_mask
	bsr	save_regs
	movem.l	d0-d1/a1,-(a7)
	move.l	d7,-(a7)
	move.l	d6,-(a7)
	jsr	rt_irq_c
	addq.l	#8,a7
	movea.l	d0,a0
	movem.l	(a7)+,d0-d1/a1
	cmpa.w	#0,a0
	beq.s	irq_done
	movem.l	d6-d7,-(a7)
	cmpa.w	#1,a0
	bne.s	.guest
	bsr	rt_irq_async
	bra.s	rt_irq_back
.guest:	subq.b	#1,rt_irq_mask
	move.w	rt_r+8,d4		; SP below the frame, mirrored
	eori.w	#$7fff,d4
	move.l	a0,d7
	bsr	deliver_guest		; the guest handler, IRET checked
rt_irq_back:				; back at the poll point (host run: next interrupt)
	movem.l	(a7)+,d6-d7
	tst.b	G_IRQ(a6)
	bne.s	rt_irq			; more posted at this poll point
	rts
irq_done:
	subq.b	#1,rt_irq_mask
rt_irq_done:				; BIOS handlers only (host run: a service in the
	rts				; keyboard intercept starts a new interval)

; IRQ0 (D8, docs/irq-plan.md I4): the guest handler of IVT 08h on the private
; guest stack IRQ_SS:IRQ_SP (runtime.h RT_IRQ_SS/RT_IRQ_SP) below a frame whose
; CS:IP is the sentinel its IRET (or the BIOS chain's) must pop; the 68k
; registers, the state block and rt_r are saved around it and restored, so
; the interrupted stack is not touched. Sync mode: from rt_irq at a poll point
; (guest registers live, flags in the state block).
IRQ_SS	equ	$b000
IRQ_SP	equ	$8000
rt_irq_async:
	st	rt_irq0_running		; before anything is saved (the CIA tick)
	subq.b	#1,rt_irq_mask		; rt_irq's
	movem.l	d0-d7/a0-a5,-(a7)
	bsr	save_regs
	lea	rt_irq_saved,a0		; state block, then rt_r
	move.l	1(a6),(a0)+
	move.l	5(a6),(a0)+
	move.l	9(a6),(a0)+
	move.l	13(a6),(a0)+
	lea	rt_r,a1
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.w	#IRQ_SS,G_SS(a6)	; the private stack
	move.w	#IRQ_SP,rt_r+8
	jsr	rt_irq0_enter		; frame, IF = TF = 0, the handler at rt_deliver_*
	bsr	load_regs
	move.l	#IRQ_SS<<16|IRQ_SP,d7	; the sentinel
	bsr	deliver_guest		; the guest handler, IRET checked
rt_irq_async_back:			; (host run: the handler returned)
irq_restore:
	lea	rt_irq_saved,a0
	move.l	(a0)+,1(a6)
	move.l	(a0)+,5(a6)
	move.l	(a0)+,9(a6)
	move.l	(a0)+,13(a6)
	lea	rt_r,a1
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	jsr	rt_irq0_leave		; G_IRQ re-armed from what is posted
	movem.l	(a7)+,d0-d7/a0-a5
	rts

; Async mode (I6): the CIA tick's interrupt runs the handler at once when
; rt_irq0_ready allows it, over whatever ran (generated code, a native row,
; the field task): no guest registers are live in 68k registers to save
; into rt_r, which is kept as it is; the handler reads interrupted registers
; only to save them (I2). The SS base is the private stack's; the handler
; loads DS and ES before it uses them. C calling convention.
; rt_irq7_interrupt: the same for INT 0Fh, the DSP block's IRQ 7 (machine.c
; rt_irq7_ready, rt_irq7_enter); a3 holds the entry until it is called.
rt_irq7_interrupt:
	movem.l	d2-d7/a2-a6,-(a7)
	lea	rt_irq7_enter,a3
	bra.s	irq_interrupt
rt_irq_interrupt:
	movem.l	d2-d7/a2-a6,-(a7)
	lea	rt_irq0_enter,a3
irq_interrupt:
	movea.l	rt_guest,a6
	st	rt_irq0_running
	st	rt_irq_interrupting
	pea	irq_interrupt_back(pc)	; irq_restore returns here
	movem.l	d0-d7/a0-a5,-(a7)	; the frame irq_restore pops
	move.l	a7,irq_interrupt_sp
	lea	rt_irq_saved,a0
	move.l	1(a6),(a0)+
	move.l	5(a6),(a0)+
	move.l	9(a6),(a0)+
	move.l	13(a6),(a0)+
	lea	rt_r,a1
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.w	#IRQ_SS,G_SS(a6)
	move.w	#IRQ_SP,rt_r+8
	jsr	(a3)			; rt_irq0_enter or rt_irq7_enter
	lea	rt_r,a0
	movem.w	(a0),d0-d5/a4-a5
	eori.w	#$7fff,d4
	eori.w	#$7fff,d5
	lea	-$7fff-IRQ_SS*16(a6),a2
	move.l	#IRQ_SS<<16|IRQ_SP,d7
	bsr	deliver_guest
rt_irq_interrupt_back:			; (host run: the handler returned)
	bra	irq_restore
irq_interrupt_back:
	sf	rt_irq_interrupting
	movem.l	(a7)+,d2-d7/a2-a6
	rts

; A stop inside the interrupt's handler run (machine.c rt_stop): back to
; rt_irq_interrupt's frame, the interrupted state restored; the stop is raised
; again at the next poll.
rt_irq_abort:
	movea.l	irq_interrupt_sp,a7
	movea.l	rt_guest,a6
	bra	irq_restore

; The BIOS INT 08h handler, reached by a guest handler chaining to the vector
; it replaced (jmp far): the tick, then IRET; d7.l = popped CS:IP for the
; return check of the code that delivered the interrupt.
rt_bios_int08:
	bsr	save_regs
	jsr	rt_bios_int08_c
	move.l	d0,-(a7)
	bsr	load_regs
	move.l	(a7)+,d7
	rts

; The BIOS INT 15h, reached by a guest INT 15h intercept chaining to the
; vector it replaced (jmp far): AH=4Fh, then IRET; d7.l = popped CS:IP.
rt_bios_int15:
	bsr	save_regs
	jsr	rt_bios_int15_c
	move.l	d0,-(a7)
	bsr	load_regs
	move.l	(a7)+,d7
	rts

; The BIOS INT 09h's INT 15h to a guest keyboard intercept (input.c
; bios_int09), C calling convention, from C with rt_r current (rt_irq_c at a
; poll point; rt_int_c at a production service entry). The state block and
; rt_r are saved on the 68k stack; rt_key_hook_enter pushes the reference's
; frames on the interrupted stack and selects the handler; its IRET is
; checked against the INT 15h frame; rt_key_hook_leave takes AL and CF; the
; restore is the stub's pop ax and IRET.
rt_key_hook:
	movem.l	d2-d7/a2-a6,-(a7)
	movea.l	rt_guest,a6
	lea	-32(a7),a7
	movea.l	a7,a0
	move.l	1(a6),(a0)+
	move.l	5(a6),(a0)+
	move.l	9(a6),(a0)+
	move.l	13(a6),(a0)+
	lea	rt_r,a1
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	jsr	rt_key_hook_enter	; d0 = the INT 15h frame's CS:IP
	move.l	d0,-(a7)
	bsr	load_regs
	move.l	(a7)+,d7
	bsr	deliver_guest		; the guest handler, IRET checked
rt_key_hook_back:			; (host run: the handler returned)
	bsr	save_regs
	jsr	rt_key_hook_leave
	movea.l	a7,a0
	move.l	(a0)+,1(a6)
	move.l	(a0)+,5(a6)
	move.l	(a0)+,9(a6)
	move.l	(a0)+,13(a6)
	lea	rt_r,a1
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	lea	32(a7),a7
	movem.l	(a7)+,d2-d7/a2-a6
	rts

; DOS's console wait in sync builds (input.c rt_key_wait), C calling
; convention, from a service with rt_r current: the interrupts the reference
; took in DOSBox-X's INT 28h idle stub (its HLT with IF set), delivered by
; rt_irq as at a poll point with the stub's CS:IP (rt_idle_cs, rt_idle_ip).
; The host run posts them at rt_idle_poll, the Amiga replay in replay_idle; d0 = 1
; if one was posted.
rt_idle:
	movem.l	d2-d7/a2-a6,-(a7)
	ifd WC2_REPLAY
	pea	1.w			; a pass: posts the reference's next idle interrupt
	jsr	replay_idle		; (tests/amiga_replay.c)
	addq.l	#4,a7
	endif
	movea.l	rt_guest,a6
	bsr	load_regs
	moveq	#0,d7
	move.w	rt_idle_ip,d7
	moveq	#0,d6
	move.w	rt_idle_cs,d6
	swap	d6
rt_idle_poll:				; (host run: the reference's next idle interrupt)
	tst.b	G_IRQ(a6)
	sne	rt_idle_posted
	beq.s	.none
.deliver:
	jsr	rt_irq
	ifd WC2_REPLAY
	movem.l	d0-d1/a0-a1,-(a7)	; the rest of the reference's group in this pass:
	clr.l	-(a7)			; the guest registers stay live (load_regs would
	jsr	replay_idle		; re-run seg_check), C's scratch kept
	addq.l	#4,a7
	move.l	d0,d6
	movem.l	(a7)+,d0-d1/a0-a1
	tst.l	d6
	beq.s	.none
	moveq	#0,d7
	move.w	rt_idle_ip,d7
	moveq	#0,d6
	move.w	rt_idle_cs,d6
	swap	d6
	bra.s	.deliver
	endif
.none:	bsr	save_regs
	moveq	#1,d0
	and.b	rt_idle_posted,d0
	movem.l	(a7)+,d2-d7/a2-a6
	rts

; Divide error: d6 = CS << 16 | 0, d7 = IP of the faulting instruction; the
; generated code re-executes it after the guest INT 00h handler returns.
rt_fault:
	addq.b	#1,rt_irq_mask
	bsr	save_regs
	move.l	d7,-(a7)
	move.l	d6,-(a7)
	jsr	rt_fault_c
	addq.l	#8,a7
	bra	deliver_or_return

rt_halt:
	bsr	save_regs
	move.l	d7,-(a7)
	jsr	rt_halt_c

; HLE music_skip (annotations/hle.csv): NE skips the song start of a music
; record. Registers preserved.
rt_hle_music_skip:
	tst.b	rt_music_skip
	rts

; HLE frame_divider (annotations/hle.csv, owner decision D31): the flight loop's draw
; divider (the render step draws every DS:00B4-th pass) is 1, every pass drawn, in
; place of the startup speed test's choice max(1, 2 - score/6) stored by the guest
; MOV DS:[00B4h], AX; AX keeps the game's choice. The MOVE of 1 leaves NE: the store
; is skipped.
rt_hle_frame_divider:
	move.w	#1,($7f4a,a3)		; DS:00B4h (the word at off: -1(base, off xor 7FFFh))
	rts

; HLE flight scheduler rows (annotations/hle.csv flight_*, P7.13 I4, owner decisions D27,
; D32; src/runtime/flight_clock.c). Without rt_flight_smooth every row is EQ: the
; flight loop runs as the original. Guest registers kept except where said; DS is a3.
;
; flight_pass: the limiter's start with its pushed frame duration (PUSH DS:[00B6h],
; CALLF), where each pass begins: NE, the start skipped, and the clock takes the game's
; 60 Hz count DS:D130h and the frame duration DS:00B6h for this pass.
rt_hle_flight_pass:
	tst.b	rt_flight_smooth
	beq.s	.run
	movem.l	d0-d1/a0-a1,-(a7)
	moveq	#0,d0
	move.w	($7f48,a3),d0		; DS:00B6h, a word: (off + 1) xor 7FFFh
	move.l	d0,-(a7)
	move.l	(-$5134,a3),-(a7)	; DS:D130h, a long: (off + 3) xor 7FFFh
	jsr	rt_flight_clock_pass
	addq.l	#8,a7
	movem.l	(a7)+,d0-d1/a0-a1
	andi.b	#$fb,ccr		; NE
.run:	rts

; flight_input: the input's call (PUSH CS, CALL): NE on a pass with no step, AX = 0 (the
; loop's MOV DI, AX after it: not -1, no quit); on a step, EQ with the 60 Hz count DS:D130h
; where the call begins (rt_flight_input_at: a modal loop inside input, flight_clock.c).
; Before a step's input, plat_key_step: a key held past its typematic delay has repeated
; since the previous step's input, as on the PC, whose repeats (10.9 a second) fall between
; the original's steps (10 a second); a catch-up step run a field or two after the previous
; one would otherwise read a held key (fire) as up. WC1's catch-up samples the current held
; state (interpolation-plan I4.2; docs/flight-timing.md "Input per step").
rt_hle_flight_input:
	tst.b	rt_flight_smooth
	beq.s	.run
	tst.b	rt_flight_tick
	bne.s	.eq
	clr.w	d0
	andi.b	#$fb,ccr		; NE
	rts
.eq:	bsr	flight_geometry
	movem.l	d0-d1/a0-a1,-(a7)
	jsr	plat_key_step
	movem.l	(a7)+,d0-d1/a0-a1
	move.l	(-$5134,a3),rt_flight_input_at	; DS:D130h
	cmp.w	d0,d0			; EQ
.run:	rts

; Before input or the world on a step, and at the loop's exit: the world-read projections
; rebuilt from the world's own state after a picture drawn from a staged pose
; (flight_predict.c, interpolation-plan I5.1).
flight_geometry:
	tst.b	rt_flight_stale
	beq.s	.none
	movem.l	d0-d7/a0-a6,-(a7)
	lea	rt_flight_geometry,a3
	bsr	sfx_call
	movem.l	(a7)+,d0-d7/a0-a6
.none:	rts

; flight_world: the world wrapper's call (PUSH CS, CALL): NE on a pass with no step; on a
; step, first the input call's length to the clock (rt_flight_clock_input: an input call
; longer than a frame duration ran a modal loop, and the clock rebases with no catch-up).
; Every world step the row lets run is counted, with the scheduler or without
; (rt_flight_worlds: the key script's sN steps, amiga_platform.c).
rt_hle_flight_world:
	tst.b	rt_flight_smooth
	bne.s	.smooth
	addq.l	#1,rt_flight_worlds
	cmp.w	d0,d0			; EQ
	rts
.smooth:
	tst.b	rt_flight_tick
	bne.s	.eq
	andi.b	#$fb,ccr		; NE
	rts
.eq:	addq.l	#1,rt_flight_worlds
	movem.l	d0-d1/a0-a1,-(a7)
	move.l	(-$5134,a3),-(a7)	; DS:D130h
	jsr	rt_flight_clock_input
	addq.l	#4,a7
	movem.l	(a7)+,d0-d1/a0-a1
	bsr	flight_geometry		; the loop skips input with DS:8FCBh or 7D52h set
	cmp.w	d0,d0			; EQ
	rts

; flight_draw (PUSH CS, CALL): on a pass with a world step, first the draw's and the
; tail's world work of that step (flight_tick.c rt_flight_step_work: the draw counter,
; the messages, the subsystem faults, the nav refresh; interpolation-plan I4.4). Then NE
; on a tick pass that leaves steps queued (rt_flight_hold set); else EQ, the draw on the
; player's view between steps (flight_view.c: a copy of the basis and the camera slot;
; the guest's own rate map, camera call, cosine and sine run there as the effect
; capture's guest calls, the registers, state block and rt_r kept by sfx_call), with the
; draw's own random seeds in and rt_flight_drawing set until the pass tail is done.
rt_hle_flight_draw:
	tst.b	rt_flight_smooth
	beq.s	.run
	tst.b	rt_flight_tick
	beq.s	.draw
	movem.l	d0-d7/a0-a6,-(a7)
	lea	rt_flight_step_work,a3
	bsr	sfx_call
	movem.l	(a7)+,d0-d7/a0-a6
.draw:	tst.b	rt_flight_hold
	bne.s	.run
	movem.l	d0-d7/a0-a6,-(a7)
	jsr	rt_flight_slots_keep
	lea	rt_flight_view_draw,a3
	bsr	sfx_call
	pea	1.w
	jsr	rt_flight_seeds
	addq.l	#4,a7
	movem.l	(a7)+,d0-d7/a0-a6
	st	rt_flight_drawing
	cmp.w	d0,d0			; EQ
.run:	rts

; flight_tail (CALLF): NE on a tick pass that leaves steps queued (rt_flight_hold).
rt_hle_flight_tail:
	tst.b	rt_flight_smooth
	beq.s	.run
	tst.b	rt_flight_hold
.run:	rts

; flight_wait: the limiter's wait (CALLF), after the pass tail: the world's basis and
; camera slot back from a drawn copy (flight_view.c), the game's random seeds back
; (flight_tick.c), the scheduled draw over; NE with rt_flight_smooth (Z clear).
rt_hle_flight_wait:
	bsr.s	view_restore
	tst.b	rt_flight_smooth
	rts

view_restore:
	clr.b	rt_flight_drawing
	movem.l	d0-d1/a0-a1,-(a7)
	clr.l	-(a7)
	jsr	rt_flight_seeds
	addq.l	#4,a7
	tst.b	rt_flight_view_on
	beq.s	.none
	jsr	rt_flight_view_restore
.none:	jsr	rt_flight_slots_back
	movem.l	(a7)+,d0-d1/a0-a1
	rts

; flight_leave: the loop's exit, observe only (EQ): the next flight seeds a new epoch and
; its own random seeds; a drawn copy's state back (as flight_wait).
rt_hle_flight_leave:
	bsr.s	view_restore
	bsr	flight_geometry
	movem.l	d0-d1/a0-a1,-(a7)
	jsr	rt_flight_seeds_leave
	jsr	rt_flight_predict_leave
	movem.l	(a7)+,d0-d1/a0-a1
	clr.b	rt_flight_ready
	cmp.w	d0,d0			; EQ
	rts

; HLE rows of the draw-coupled clocks (annotations/hle.csv, interpolation-plan I4.4,
; flight_tick.c). In the scheduled draw and pass tail (rt_flight_drawing):
; flight_count (the render step's INC DS:[43C5h]) and flight_moved (the draw's and the
; tail's calls of the world step's work) NE: the step ran them; elsewhere EQ.
rt_hle_flight_count:
rt_hle_flight_moved:
	tst.b	rt_flight_drawing
	rts

; flight_fresh (a cockpit toggle or advance): NE in the scheduled draw and tail of a pass
; with no world step (the picture repeats the step's); else EQ.
rt_hle_flight_fresh:
	tst.b	rt_flight_drawing
	beq.s	.run
	tst.b	rt_flight_tick
	beq.s	.skip
	cmp.w	d0,d0			; EQ
.run:	rts
.skip:	andi.b	#$fb,ccr		; NE
	rts

; flight_frame (the comms portrait's random frame: its two pushes, the range call and
; the store to DS:B376h): as flight_fresh, and when skipped AX = DS:B376h, the frame the
; step's first picture drew.
rt_hle_flight_frame:
	bsr.s	rt_hle_flight_fresh
	beq.s	.run
	move.w	(-$3378,a3),d0		; DS:B376h, a word: (off + 1) xor 7FFFh
	andi.b	#$fb,ccr		; NE
.run:	rts

; HLE opl_delay (annotations/hle.csv, D18): STRAX.DRV's OPL write delay. With
; rt_opl_delay_skip (the Amiga production build) and CX at most 4DACh, NE with
; the registers of one iteration that saw CX counts, rounded up to even, pass:
; DX (d2) = SI (a4) = that, AL = 0; CX and every other register kept. Else EQ:
; the guest loop runs.
rt_hle_opl_delay:
	tst.b	rt_opl_delay_skip
	beq.s	.run
	cmp.w	#$4dac,d1
	bhi.s	.eq
	move.w	d1,d2
	addq.w	#1,d2
	andi.w	#$fffe,d2		; the counts step by two (mode 3)
	movea.w	d2,a4
	clr.b	d0
	andi.b	#$fb,ccr		; NE
	rts
.eq:
	cmp.w	d1,d1			; EQ
.run:
	rts

; A guest far call from C: the translated far entry rt_deliver_code
; (rt_deliver_cs:ip) with the guest registers of rt_r and the state block;
; its far return (RETF or IRET) must pop the sentinel CS:IP, the argument.
; The guest registers back in rt_r. C calling convention.
rt_guest_call:
	movem.l	d2-d7/a2-a6,-(a7)
	movea.l	rt_guest,a6
	bsr	load_regs
	move.l	48(a7),d7		; the sentinel (load_regs clobbers d7)
	bsr	deliver_guest
	bsr	save_regs
	movem.l	(a7)+,d2-d7/a2-a6
	rts

; HLE pointer_tracked (annotations/hle.csv): the pointer tracker's exit, DS =
; DGROUP; the lead's motion applied (src/runtime/pointer.c). Observe only: EQ.
; Registers preserved.
rt_hle_pointer_tracked:
	move.w	G_DS(a6),rt_pointer_ds
	movem.l	d0-d1/a0-a1,-(a7)
	jsr	rt_pointer_tracked
	movem.l	(a7)+,d0-d1/a0-a1
	cmp.w	d7,d7
	rts

; HLE sfx_init and sfx_start (annotations/hle.csv, sfx.c): the RETF of the
; game's sound init and of its effect start. The effect capture runs guest
; code: the 68k registers, the state block and rt_r are saved around the C call
; (a3, sfx_call) and restored (X-Wing's). Observe only: EQ.
rt_hle_sfx_init:
	movem.l	d0-d7/a0-a6,-(a7)
	lea	rt_sfx_init,a3
	bsr.s	sfx_call
	movem.l	(a7)+,d0-d7/a0-a6
rt_hle_sfx_init_done:			; tests/host_run.py: the capture's window ends
	cmp.w	d7,d7
	rts

rt_hle_sfx_start:
	movem.l	d0-d7/a0-a6,-(a7)
	lea	rt_sfx_start,a3
	bsr.s	sfx_call
	movem.l	(a7)+,d0-d7/a0-a6
rt_hle_sfx_start_done:
	cmp.w	d7,d7
	rts

; rt_irq_mask is held across the C call: the CIA tick's IRQ0 (rt_irq0_ready) must
; not run over it, since its rt_irq0_enter rewrites rt_deliver_cs/ip/code, which C
; sets for rt_guest_call (a tick between the two entered IRQ0's handler on C's
; frame: STRAX.DRV's IRET popped a FLAGS word with TF, MEASURED in the flight
; fixture); it is posted instead and runs at the guest code's next poll point.
sfx_call:
	addq.b	#1,rt_irq_mask
	bsr	save_regs
	lea	-32(a7),a7
	movea.l	a7,a0
	move.l	1(a6),(a0)+
	move.l	5(a6),(a0)+
	move.l	9(a6),(a0)+
	move.l	13(a6),(a0)+
	lea	rt_r,a1
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	move.l	(a1)+,(a0)+
	jsr	(a3)
	movea.l	rt_guest,a6
	move.b	9(a6),d1		; G_IRQ: a tick posted during the call stays posted
	movea.l	a7,a0
	move.l	(a0)+,1(a6)
	move.l	(a0)+,5(a6)
	move.l	(a0)+,9(a6)
	move.l	(a0)+,13(a6)
	or.b	d1,9(a6)
	lea	rt_r,a1
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	move.l	(a0)+,(a1)+
	lea	32(a7),a7
	subq.b	#1,rt_irq_mask
	rts

; TF set by POPF/IRET: d7 = IP of the instruction.
rt_trap:
	bsr	save_regs
	move.l	d7,-(a7)
	jsr	rt_trap_c

; Ports: d7 port, d6 value (out) / result (in).
rt_in8:
	movem.l	d0-d1/a1,-(a7)
	pea	8.w
	bra.s	port_in
rt_in16:
	movem.l	d0-d1/a1,-(a7)
	pea	16.w
port_in:
	addq.b	#1,rt_irq_mask
	move.l	d7,-(a7)
	jsr	rt_port_in
	addq.l	#8,a7
	subq.b	#1,rt_irq_mask
	move.l	d0,d6
	movem.l	(a7)+,d0-d1/a1
	rts

; A key-on edge on channel d7 - B0h (rt_out8): its count, and the IRQ0 run it came in
; (rt_opl_keyon_at: the platform starts the note from that tick; AmigaXDev 5fb1bb8's
; opl_keyon). Outside rt_out8's hot line so its short branches stay in range.
opl_keyon:
	lea	rt_opl_keyon-$b0,a0
	addq.b	#1,(a0,d7.w)
	lea	rt_opl_keyon_at-$b0*4,a0
	move.l	rt_irq0_runs,(a0,d7.w*4)
	rts

; rt_out8's BDh write d6 (a0 rt_opl, d7 $bd), stored. In rhythm mode (bit 5) each drum bit 0-4
; rising counts in rt_opl_keyon[10 + bit], and any in rt_opl_keyon[9] with its tick (fm_paula.h
; FM_KEYS; AmigaXDev d88cf62's).
opl_rhythm:
	movem.l	d0-d1,-(a7)
	move.b	(a0,d7.w),d0
	move.b	d6,(a0,d7.w)
	btst	#5,d6
	beq.s	.done
	btst	#5,d0
	bne.s	.was
	moveq	#0,d0
.was:	not.b	d0
	and.b	d6,d0
	and.b	#$1f,d0
	beq.s	.done
	lea	rt_opl_keyon,a0
	addq.b	#1,9(a0)
	move.l	rt_irq0_runs,rt_opl_keyon_at+9*4
	moveq	#10,d7
.bit:	lsr.b	#1,d0
	bcc.s	.next
	addq.b	#1,(a0,d7.w)
.next:	addq.w	#1,d7
	tst.b	d0
	bne.s	.bit
.done:	movem.l	(a7)+,d0-d1
	rts

; AdLib byte writes (and per channel the key-on edges, B0-B8 bit 5 rising)
; and the PIC's non-specific EOI here (ports.c); d7 and a0 clobbered.
rt_out8:
	cmp.w	#$389,d7
	beq.s	.opl_data
	cmp.w	#$388,d7
	beq.s	.opl_index
	cmp.w	#$20,d7
	bne.s	.port
	cmp.b	#$20,d6
	bne.s	.port
	rts
.opl_index:
	move.b	d6,rt_opl_index
	tst.b	rt_irq0_running
	bne.s	.opl_handler
	st	rt_opl_pair		; the main thread's pair holds the CIA tick
.opl_handler:
	rts
.opl_data:
	tst.b	rt_sfx_capturing
	bne	opl_capture
	tst.b	rt_irq0_running
	bne.s	.opl_pair_done
	sf	rt_opl_pair
.opl_pair_done:
	lea	rt_opl,a0
	moveq	#0,d7
	move.b	rt_opl_index,d7
	cmp.b	#$bd,d7
	beq	opl_rhythm
	cmp.b	#$b0,d7
	blo.s	.opl_store
	cmp.b	#$b8,d7
	bhi.s	.opl_store
	btst	#5,d6
	beq.s	.opl_store
	btst	#5,(a0,d7.w)
	bne.s	.opl_store
	move.b	d6,(a0,d7.w)
	bra	opl_keyon
.opl_store:
	move.b	d6,(a0,d7.w)
	rts
.port:	movem.l	d0-d1/a1,-(a7)
	pea	8.w
	bra.s	port_out
; The effect capture (sfx.c) runs: the data write goes to rt_sfx_write.
opl_capture:
	movem.l	d0-d1/a0-a1,-(a7)
	moveq	#0,d0
	move.b	d6,d0
	move.l	d0,-(a7)
	move.b	rt_opl_index,d0
	move.l	d0,-(a7)
	jsr	rt_sfx_write
	addq.l	#8,a7
	movem.l	(a7)+,d0-d1/a0-a1
	rts
rt_out16:
	movem.l	d0-d1/a1,-(a7)
	pea	16.w
port_out:
	addq.b	#1,rt_irq_mask
	move.l	d6,-(a7)
	move.l	d7,-(a7)
	jsr	rt_port_out
	lea	12(a7),a7
	subq.b	#1,rt_irq_mask
	movem.l	(a7)+,d0-d1/a1
	rts

; EMS model (ems.c, lower.py ems_guard): before an ES access, and a DS access in
; listed code (annotations/ems-ds.csv), with d7.w the offset and d6.l the bytes
; (0: the whole window), the segment's base register (a1, a3) = its plain base
; plus the displacement (the access runs on the store page, or on the frame with
; its pages copied in); after a DS or SS load, the frame pages its window meets
; are copied in. Every other register kept; the callers keep d6, d7 and the CCR.
; An access within one frame page, or two whose displacements are equal,
; decides here from rt_ems_fast (ems.c refresh): the store displacement, 0 (live
; or unmapped: the frame), or 1 (the C path, which copies it in). Whole windows,
; wraps, accesses that meet the frame from below or span pages that differ take
; the C path; an access above the frame runs plain. From X-Wing 5f720a2.
EMS_GUARD	macro			; \1 segment slot, \2 base register, \3 C path, \4 cache, \5 miss entry
	; The cache (ems.c rt_ems_cache_es/ds, X-Wing 4c50051): the same segment, an
	; access within the offsets of the frame page the last displaced access lay in:
	; its base. d6 and d7 are the caller's to restore (lower.py ems_guard). Generated
	; code checks the cache inline for an access that is no string's and enters at \5
	; on a miss (X-Wing b5dda4c).
	movea.w	\1(a6),\2		; a segment of D001h or above: never the empty 0
	cmpa.w	\4,\2
	bne.s	.miss\@
	tst.l	d6			; the whole window: never cached
	beq.s	.miss\@
	and.l	#$ffff,d7
	cmp.w	\4+2,d7
	bcs.s	.miss\@
	add.l	d7,d6			; the access's end
	cmp.l	\4+4,d6
	bhi.s	.miss2\@
	movea.l	\4+8,\2
	rts
.miss2\@:
	sub.l	d7,d6
.miss\@:
\5:
	tst.l	d6			; the whole window
	beq	.slow\@
	movem.l	d0-d1/a0,-(a7)
	moveq	#0,d1
	move.w	d7,d1
	move.l	d1,d0
	add.l	d6,d0
	cmp.l	#$10000,d0		; the access wraps at FFFFh
	bhi	.slow2\@
	moveq	#0,d0
	move.w	\1(a6),d0
	lsl.l	#4,d0
	add.l	d1,d0
	sub.l	#$e0000,d0		; its first byte, frame-relative
	bcs	.slow2\@
	cmp.l	#$10000,d0
	bcc	.plain\@		; above the frame
	move.l	d0,d1
	add.l	d6,d1
	subq.l	#1,d1			; its last byte
	lsr.l	#8,d0			; page numbers (14 bits); d6 stays the
	lsr.l	#6,d0			; byte count for the C path
	lsr.l	#8,d1
	lsr.l	#6,d1
	cmp.l	#4,d1
	bcc	.slow2\@		; past the frame's end
	sub.l	d0,d1
	beq	.one\@
	subq.l	#1,d1
	bne	.slow2\@		; three pages or more: the C path
	lsl.w	#2,d0			; two pages: one displacement (ems.c store)
	lea	rt_ems_fast,a0
	move.l	4(a0,d0.w),d1
	move.l	(a0,d0.w),d0
	cmp.l	d0,d1
	bne	.slow2\@
	bra	.test\@
.one\@:
	lsl.w	#2,d0
	addq.b	#1,rt_irq_mask		; no refresh between the table and the cache
	lea	rt_ems_fast,a0
	move.l	(a0,d0.w),d1
	btst	#0,d1
	bne	.unmask\@
	; fill the cache: the offsets of frame page k (d0 = 4k) within the segment
	lsl.l	#8,d0
	lsl.l	#4,d0			; 4000h * k
	add.l	#$e0000,d0		; the page's first byte
	moveq	#0,d6
	move.w	\1(a6),d6
	lsl.l	#4,d6
	sub.l	d6,d0			; its offset in the segment (negative: below it)
	move.l	d0,d6
	add.l	#$4000,d6		; the page's end
	cmp.l	#$10000,d6
	bls.s	.end\@
	move.l	#$10000,d6
.end\@:
	move.l	d6,\4+4
	tst.l	d0
	bpl.s	.low\@
	moveq	#0,d0
.low\@:
	move.w	d0,\4+2
	move.l	d1,d6			; the displacement
	movem.l	(a7)+,d0-d1/a0
	moveq	#0,d7
	move.w	\1(a6),d7
	lsl.l	#4,d7
	lea	-$7fff(a6),\2
	suba.l	d7,\2
	adda.l	d6,\2
	move.l	\2,\4+8
	move.w	\1(a6),\4		; valid from here
	subq.b	#1,rt_irq_mask
	rts
.unmask\@:
	subq.b	#1,rt_irq_mask
	bra	.slow2\@
.test\@:
	btst	#0,d0
	bne	.slow2\@
	move.l	d0,d6			; the displacement
	movem.l	(a7)+,d0-d1/a0
	bra	.base\@
.plain\@:
	movem.l	(a7)+,d0-d1/a0
	moveq	#0,d6
	bra	.base\@
.slow2\@:
	movem.l	(a7)+,d0-d1/a0
.slow\@:
	movem.l	d0-d1/a0-a1,-(a7)
	addq.b	#1,rt_irq_mask		; an interrupt's maps wait
	move.l	d6,-(a7)
	move.l	d7,-(a7)
	jsr	\3
	addq.l	#8,a7
	subq.b	#1,rt_irq_mask
	move.l	d0,d6
	movem.l	(a7)+,d0-d1/a0-a1
.base\@:
	moveq	#0,d7
	move.w	\1(a6),d7
	lsl.l	#4,d7
	lea	-$7fff(a6),\2
	suba.l	d7,\2
	adda.l	d6,\2
	rts
	endm
rt_ems_es:
	EMS_GUARD	G_ES,a1,rt_ems_es_c,rt_ems_cache_es,rt_ems_es_miss
rt_ems_ds:
	EMS_GUARD	G_DS,a3,rt_ems_ds_c,rt_ems_cache_ds,rt_ems_ds_miss
; Listed code left with DS at D001h or above (lower.py ems_exit): its frame
; pages copied in, a3 the plain DS base. Every other register kept.
rt_ems_ds_leave:
	movem.l	d0-d1/d7/a0-a1,-(a7)
	addq.b	#1,rt_irq_mask
	jsr	rt_ems_ds_left
	subq.b	#1,rt_irq_mask
	moveq	#0,d7
	move.w	G_DS(a6),d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a3
	suba.l	d7,a3
	movem.l	(a7)+,d0-d1/d7/a0-a1
	rts
rt_ems_seg:
	movem.l	d0-d1/a0-a1,-(a7)
	addq.b	#1,rt_irq_mask
	jsr	rt_ems_segments
	subq.b	#1,rt_irq_mask
	movem.l	(a7)+,d0-d1/a0-a1
	rts
; A restore row's POP DS loaded D001h or above (lower.py putseg, ems-ds.csv
; restore): ems.c rt_ems_restore_c. Every register kept, as rt_ems_seg.
rt_ems_restore:
	movem.l	d0-d1/a0-a1,-(a7)
	addq.b	#1,rt_irq_mask
	jsr	rt_ems_restore_c
	subq.b	#1,rt_irq_mask
	movem.l	(a7)+,d0-d1/a0-a1
	rts

; Indirect transfer outside the compiled compare chain: d6 CS, d7 IP. Jumps to
; the translated entry (a jsr caller's return address stays on a7).
rt_dispatch_near:
	movem.l	d0-d1/a1,-(a7)
	moveq	#0,d0
	bra.s	dispatch
rt_dispatch_far:	; stops at a row no far transfer may enter
	movem.l	d0-d1/a1,-(a7)
	moveq	#1,d0
dispatch:
	addq.b	#1,rt_irq_mask		; rt_lookup's cache
	move.l	d0,-(a7)
	move.l	d7,-(a7)
	move.l	d6,-(a7)
	jsr	rt_lookup
	lea	12(a7),a7
	subq.b	#1,rt_irq_mask
	movea.l	d0,a0
	movem.l	(a7)+,d0-d1/a1
	jmp	(a0)

; A far return (RETF, IRET; R33: CS:IP packed in d7) to another site than its call's:
; VROOMM redirects the returns into an overlay it moves or evicts (docs/vroomm.md,
; "Return trapping"), so it continues there through the far rows (rt_dispatch_far
; stops at an address without one). The return already left the native frame.
rt_ret_far_mismatch:
	moveq	#0,d6
	swap	d7
	move.w	d7,d6
	clr.w	d7
	swap	d7
	bra	rt_dispatch_far
; Return site reached with another guest IP (d7) / CS (d6): stops.
rt_ret_far_stop:
	move.l	d7,d6
	swap	d6
rt_ret_mismatch:
	bsr	save_regs
	move.l	d6,-(a7)
	move.l	d7,-(a7)
	jsr	rt_ret_mismatch_c

; Transfer into code that is not translated: d7 IP, d6 CS (when known).
rt_stop_unknown:
	bsr	save_regs
	move.l	d6,-(a7)
	move.l	d7,-(a7)
	jsr	rt_stop_unknown_c

; Enter the guest at rt_entry_cs:rt_entry_ip with the registers in rt_r and
; the state block. Returns only if the guest's outermost frame returns.
rt_run_guest:
	movem.l	d2-d7/a2-a6,-(a7)
	movea.l	rt_guest,a6
	bsr	load_regs
	moveq	#0,d6
	move.w	rt_entry_cs,d6
	moveq	#0,d7
	move.w	rt_entry_ip,d7
	jsr	rt_dispatch_far
	movem.l	(a7)+,d2-d7/a2-a6
	rts

; D9 display. Before a graphics driver store to segment A000h: bytes
; [d7.w, d7.w + d6.l) (the offset wraps at 64 KiB) widen the changed rows,
; clipped to the 320x200 frame. Per row (rt_vram_rows) the changed columns
; [lo, hi), hi = 0 for none; a store spanning rows marks them whole. A row's
; span is widened to present's 32-pixel blocks (video.c present converts and
; compares whole blocks), and the last one marked (rt_vram_cache_lo/hi, linear,
; reset by present) lets a store inside it return at once: the drivers' loops
; that store a byte at a time (the HUD glyphs, the cockpit's static).
; d6/d7/a0 clobbered.
rt_vram_mark:
	tst.w	rt_vdrv_depth
	bne.s	.inside
	move.l	(a7),-(a7)		; the generated store's return address,
	sub.l	#rt_vram_mark,(a7)	; as an offset any build's map names
	jsr	rt_vram_stray		; video memory outside a driver call
.inside:
	and.l	#$ffff,d7
	cmp.l	rt_vram_cache_lo,d7	; inside the last row span marked: nothing to widen
	blo.s	.slow
	add.l	d7,d6
	cmp.l	rt_vram_cache_hi,d6
	bhi.s	.back
	rts
.back:	sub.l	d7,d6
.slow:	movem.l	d0-d2,-(a7)
	move.l	d7,d0
	add.l	d6,d0			; end, exclusive
	cmp.l	#$10000,d0
	bls.s	.last
	sub.l	#$10000,d0		; wrapped: [d7, 64 KiB), then [0, d0)
	move.l	d0,-(a7)
	move.l	#$10000,d0
	bsr.s	vram_span
	moveq	#0,d7
	move.l	(a7)+,d0
.last:	bsr.s	vram_span
	movem.l	(a7)+,d0-d2
	rts

; [d7, d0) with d0 <= 64 KiB
vram_span:
	cmp.l	#64000,d0
	bls.s	.clip
	move.l	#64000,d0
.clip:	cmp.l	d0,d7
	bhs.w	.done
	subq.l	#1,d0			; last byte
	lea	vram_row(pc),a0		; offset / 320 = (offset >> 6) / 5
	move.w	d7,d1
	lsr.w	#6,d1
	moveq	#0,d2
	move.b	(a0,d1.w),d2		; first row
	move.w	d2,d1
	lsl.w	#6,d1
	sub.w	d1,d7
	lsl.w	#2,d1
	sub.w	d1,d7			; first column
	move.w	d0,d1
	lsr.w	#6,d1
	moveq	#0,d6
	move.b	(a0,d1.w),d6		; last row
	move.w	d6,d1
	lsl.w	#6,d1
	sub.w	d1,d0
	lsl.w	#2,d1
	sub.w	d1,d0			; last column
	cmp.w	rt_vram_top,d2
	bhs.s	.top
	move.w	d2,rt_vram_top
.top:	cmp.w	rt_vram_bottom,d6
	blo.s	.bottom
	move.w	d6,d1
	addq.w	#1,d1
	move.w	d1,rt_vram_bottom
.bottom:
	lea	rt_vram_rows,a0
	lea	(a0,d2.l*4),a0		; row entry: lo.w, hi.w
	cmp.w	d2,d6
	bne.s	.rows
	addq.w	#1,d0			; column end
	and.w	#$ffe0,d7		; widened to present's 32-pixel blocks
	add.w	#31,d0
	and.w	#$ffe0,d0
	tst.w	2(a0)
	beq.s	.new
	cmp.w	(a0),d7
	bhs.s	.lo
	move.w	d7,(a0)
.lo:	cmp.w	2(a0),d0
	bls.s	.cache
	move.w	d0,2(a0)
	bra.s	.cache
.new:	move.w	d7,(a0)
	move.w	d0,2(a0)
.cache:	move.l	d2,d1			; the row's span, linear, for rt_vram_mark's test
	lsl.l	#6,d1
	move.l	d1,d0
	lsl.l	#2,d0
	add.l	d0,d1			; row * 320
	moveq	#0,d0
	move.w	(a0),d0
	add.l	d1,d0
	move.l	d0,rt_vram_cache_lo
	moveq	#0,d0
	move.w	2(a0),d0
	add.l	d1,d0
	move.l	d0,rt_vram_cache_hi
.done:	rts
.rows:	sub.w	d2,d6			; rows - 1
.row:	move.l	#320,(a0)+		; lo 0, hi 320
	dbf	d6,.row
	rts

vram_row:	; row of each 64-byte block of the frame: k / 5
	dc.b	0,0,0,0,0,1,1,1,1,1,2,2,2,2,2,3,3,3,3,3
	dc.b	4,4,4,4,4,5,5,5,5,5,6,6,6,6,6,7,7,7,7,7
	dc.b	8,8,8,8,8,9,9,9,9,9,10,10,10,10,10,11,11,11,11,11
	dc.b	12,12,12,12,12,13,13,13,13,13,14,14,14,14,14,15,15,15,15,15
	dc.b	16,16,16,16,16,17,17,17,17,17,18,18,18,18,18,19,19,19,19,19
	dc.b	20,20,20,20,20,21,21,21,21,21,22,22,22,22,22,23,23,23,23,23
	dc.b	24,24,24,24,24,25,25,25,25,25,26,26,26,26,26,27,27,27,27,27
	dc.b	28,28,28,28,28,29,29,29,29,29,30,30,30,30,30,31,31,31,31,31
	dc.b	32,32,32,32,32,33,33,33,33,33,34,34,34,34,34,35,35,35,35,35
	dc.b	36,36,36,36,36,37,37,37,37,37,38,38,38,38,38,39,39,39,39,39
	dc.b	40,40,40,40,40,41,41,41,41,41,42,42,42,42,42,43,43,43,43,43
	dc.b	44,44,44,44,44,45,45,45,45,45,46,46,46,46,46,47,47,47,47,47
	dc.b	48,48,48,48,48,49,49,49,49,49,50,50,50,50,50,51,51,51,51,51
	dc.b	52,52,52,52,52,53,53,53,53,53,54,54,54,54,54,55,55,55,55,55
	dc.b	56,56,56,56,56,57,57,57,57,57,58,58,58,58,58,59,59,59,59,59
	dc.b	60,60,60,60,60,61,61,61,61,61,62,62,62,62,62,63,63,63,63,63
	dc.b	64,64,64,64,64,65,65,65,65,65,66,66,66,66,66,67,67,67,67,67
	dc.b	68,68,68,68,68,69,69,69,69,69,70,70,70,70,70,71,71,71,71,71
	dc.b	72,72,72,72,72,73,73,73,73,73,74,74,74,74,74,75,75,75,75,75
	dc.b	76,76,76,76,76,77,77,77,77,77,78,78,78,78,78,79,79,79,79,79
	dc.b	80,80,80,80,80,81,81,81,81,81,82,82,82,82,82,83,83,83,83,83
	dc.b	84,84,84,84,84,85,85,85,85,85,86,86,86,86,86,87,87,87,87,87
	dc.b	88,88,88,88,88,89,89,89,89,89,90,90,90,90,90,91,91,91,91,91
	dc.b	92,92,92,92,92,93,93,93,93,93,94,94,94,94,94,95,95,95,95,95
	dc.b	96,96,96,96,96,97,97,97,97,97,98,98,98,98,98,99,99,99,99,99
	dc.b	100,100,100,100,100,101,101,101,101,101,102,102,102,102,102,103,103,103,103,103
	dc.b	104,104,104,104,104,105,105,105,105,105,106,106,106,106,106,107,107,107,107,107
	dc.b	108,108,108,108,108,109,109,109,109,109,110,110,110,110,110,111,111,111,111,111
	dc.b	112,112,112,112,112,113,113,113,113,113,114,114,114,114,114,115,115,115,115,115
	dc.b	116,116,116,116,116,117,117,117,117,117,118,118,118,118,118,119,119,119,119,119
	dc.b	120,120,120,120,120,121,121,121,121,121,122,122,122,122,122,123,123,123,123,123
	dc.b	124,124,124,124,124,125,125,125,125,125,126,126,126,126,126,127,127,127,127,127
	dc.b	128,128,128,128,128,129,129,129,129,129,130,130,130,130,130,131,131,131,131,131
	dc.b	132,132,132,132,132,133,133,133,133,133,134,134,134,134,134,135,135,135,135,135
	dc.b	136,136,136,136,136,137,137,137,137,137,138,138,138,138,138,139,139,139,139,139
	dc.b	140,140,140,140,140,141,141,141,141,141,142,142,142,142,142,143,143,143,143,143
	dc.b	144,144,144,144,144,145,145,145,145,145,146,146,146,146,146,147,147,147,147,147
	dc.b	148,148,148,148,148,149,149,149,149,149,150,150,150,150,150,151,151,151,151,151
	dc.b	152,152,152,152,152,153,153,153,153,153,154,154,154,154,154,155,155,155,155,155
	dc.b	156,156,156,156,156,157,157,157,157,157,158,158,158,158,158,159,159,159,159,159
	dc.b	160,160,160,160,160,161,161,161,161,161,162,162,162,162,162,163,163,163,163,163
	dc.b	164,164,164,164,164,165,165,165,165,165,166,166,166,166,166,167,167,167,167,167
	dc.b	168,168,168,168,168,169,169,169,169,169,170,170,170,170,170,171,171,171,171,171
	dc.b	172,172,172,172,172,173,173,173,173,173,174,174,174,174,174,175,175,175,175,175
	dc.b	176,176,176,176,176,177,177,177,177,177,178,178,178,178,178,179,179,179,179,179
	dc.b	180,180,180,180,180,181,181,181,181,181,182,182,182,182,182,183,183,183,183,183
	dc.b	184,184,184,184,184,185,185,185,185,185,186,186,186,186,186,187,187,187,187,187
	dc.b	188,188,188,188,188,189,189,189,189,189,190,190,190,190,190,191,191,191,191,191
	dc.b	192,192,192,192,192,193,193,193,193,193,194,194,194,194,194,195,195,195,195,195
	dc.b	196,196,196,196,196,197,197,197,197,197,198,198,198,198,198,199,199,199,199,199
	even

; D9: a graphics driver call returned here (SWOTL: the `jmp far` of a PLINK
; thunk; WC2: a `call far [mem]` into TM.DRV or SUPERTM.DRV), d7.l = the
; popped CS:IP for the caller's return check, kept. The outermost return
; publishes what the driver drew.
rt_vdrv_return:
	subq.w	#1,rt_vdrv_depth
	bne.s	.inner
	tst.w	rt_vram_bottom
	beq.s	.inner
	movem.l	d0-d1/a0-a1,-(a7)
	jsr	rt_video_publish
	movem.l	(a7)+,d0-d1/a0-a1
.inner:	rts


	section	.bss,bss
	cnop	0,4
irq_interrupt_sp:
	ds.l	1
