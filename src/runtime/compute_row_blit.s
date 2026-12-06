; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-06 (design.md D24).
;
; rt_hle_row_blit: TM.DRV's row blit (0000:1990, TM.DRV+0199C; the intro's band copied
; into video memory and back), from its busy flag's set (+019AF, after PUSH BP, MOV
; BP, SP, PUSH SI, DI, DS and the busy test, which stay generated) to its RETF
; (+01A43). Its arguments: [bp+6] a near pointer in DS to the source's descriptor,
; [bp+8] one in SS to the destination's (each: the segment, the row table's offset
; in SS, xmin, ymin, xmax, ymax). The original: CS:[0] = 1; CS:[194h] the source's
; segment, CS:[18Ah] its xmin, CS:[18Eh] the destination's; ES the destination's
; segment; DX the smaller width, AX the smaller height (unsigned, each max - min +
; 1); BX and BP the row tables' words for each ymin; per row SI = SS:[BX] + xmin,
; DI = SS:[BP] + x, REP MOVSW and MOVSB over DX bytes from DS:SI (the source's
; segment) to ES:DI, BX and BP + 2, DEC AX until 0; CS:[0] = 0; POP DS, DI, SI, BP.
; Left at the RETF: AX 0, CX 0, DX the width, BX past the source's rows, ES the
; destination's segment, DF clear, CF from the last ADD BX, 2, OF SF ZF AF PF from
; the DEC AX to 0.
;
; Here: the rows as longs to a long-aligned destination, one rt_vram_mark per run of
; abutting destination rows where it meets the frame (D9); CS:[0] and the variables
; written as the original writes them, the pops read after the copy. Declined
; (d7 = 0) before any write: TF set; SS, DS, or either segment at D001h or above;
; a descriptor wrapping at 64 KiB; the CS variables (CS:0000-0195h) meeting SS's
; 64 KiB or the source's descriptor (the original writes CS:[0] before it reads
; them); a row table's words wrapping at 64 KiB (AX 0 is 10000h rows); a row's bytes
; past SI's or DI's 64 KiB; the destination's bytes meeting the source's, SS's
; 64 KiB (the row tables) or CS:0000 to the RETF (the variables the loop reads).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. The word at seg:off is
; -1(base, (off xor 7FFFh).w).

	include	"equates.i"

	xdef	rt_hle_row_blit
	xref	rt_vram_mark

CS_VARS	equ	$196			; CS:0000-0195h: the busy flag to the source's segment
CS_END	equ	$1a38			; CS:0000 to the RETF (TM.DRV+01A43)
FRAME	equ	$a0000			; the mode 13h frame: 64000 bytes
FRAME_N	equ	64000

; the native frame
L_CS16	equ	0			; CS * 16
L_SS16	equ	4
L_SSEG16 equ	8			; the source's segment * 16
L_DSEG16 equ	12			; the destination's
L_RUN	equ	16			; the marks' run: its first byte (linear)
L_ROWS	equ	20			; .w AX
L_WID	equ	22			; .w DX
L_SX	equ	24			; .w the source's xmin
L_DX	equ	26			; .w the destination's x
L_SBX	equ	28			; .w BX at the loop head
L_DBP	equ	30			; .w BP at the loop head
L_SSEG	equ	32			; .w
L_DSEG	equ	34			; .w
LOC	equ	36
SAVED	equ	40			; d0-d5/a1/a3-a5
S_D4	equ	LOC+16

; carry set when [d0, d1) and [d2, d3) share a byte (linear, ends exclusive)
meets:	cmp.l	d3,d0
	bcc.s	.x
	cmp.l	d1,d2
.x:	rts

; the marks for the run [d6, d4) where it meets the frame; d6 d7 a0 clobbered
rb_flush:
	cmp.l	#FRAME+FRAME_N,d6
	bcc.s	.x
	move.l	d4,d7
	sub.l	#FRAME,d7
	bls.s	.x
	sub.l	#FRAME,d6
	bpl.s	.p
	moveq	#0,d6
.p:	sub.l	d6,d7
	exg	d6,d7			; d7 the offset in A000h, d6 the bytes
	jmp	rt_vram_mark
.x:	rts

rb_decline:
	lea	LOC(sp),sp
	movem.l	(sp)+,d0-d5/a1/a3-a5
rb_no:	moveq	#0,d7
	rts

rt_hle_row_blit:
	tst.b	G_TF(a6)
	bne	rb_no
	movem.l	d0-d5/a1/a3-a5,-(sp)
	lea	-LOC(sp),sp
	and.l	#$ffff,d6
	lsl.l	#4,d6
	move.l	d6,L_CS16(sp)
	moveq	#0,d7
	move.w	G_SS(a6),d7
	cmp.w	#$d001,d7
	bcc	rb_decline
	lsl.l	#4,d7
	move.l	d7,L_SS16(sp)
	cmpi.w	#$d001,G_DS(a6)
	bcc	rb_decline
	move.l	d6,d0
	move.l	d6,d1
	add.l	#CS_VARS,d1		; the CS variables ...
	move.l	d7,d2
	move.l	d7,d3
	add.l	#$10000,d3
	bsr	meets			; ... apart from SS's 64 KiB
	bcs	rb_decline
	move.w	d5,d7
	subq.w	#6,d7
	move.w	-1(a2,d7.w),d4		; [bp+6]: the source's descriptor (DS)
	subq.w	#2,d7
	move.w	-1(a2,d7.w),d5		; [bp+8]: the destination's (SS)
	cmp.w	#$fff4,d4
	bhi	rb_decline
	cmp.w	#$fff4,d5
	bhi	rb_decline
	moveq	#0,d2
	move.w	G_DS(a6),d2
	lsl.l	#4,d2
	moveq	#0,d7
	move.w	d4,d7
	add.l	d7,d2
	moveq	#12,d3
	add.l	d2,d3
	bsr	meets			; the CS variables apart from the source's descriptor
	bcs	rb_decline
	eori.w	#$7fff,d4
	eori.w	#$7fff,d5
	move.w	-1(a3,d4.w),d0
	cmp.w	#$d001,d0
	bcc	rb_decline
	move.w	d0,L_SSEG(sp)		; the source's segment (DS in the loop)
	move.w	-1(a2,d5.w),d0
	cmp.w	#$d001,d0
	bcc	rb_decline
	move.w	d0,L_DSEG(sp)		; ES
	move.w	-5(a3,d4.w),d0
	move.w	d0,L_SX(sp)
	move.w	-9(a3,d4.w),d1
	sub.w	d0,d1
	addq.w	#1,d1			; DX: the source's width
	move.w	-5(a2,d5.w),d0
	move.w	d0,L_DX(sp)
	move.w	-9(a2,d5.w),d2
	sub.w	d0,d2
	addq.w	#1,d2			; the destination's
	cmp.w	d2,d1
	bls.s	.w
	move.w	d2,d1
.w:	move.w	d1,L_WID(sp)
	move.w	-11(a2,d5.w),d1
	sub.w	-7(a2,d5.w),d1
	addq.w	#1,d1			; CX: the destination's height
	move.w	-11(a3,d4.w),d0
	sub.w	-7(a3,d4.w),d0
	addq.w	#1,d0			; AX: the source's
	cmp.w	d1,d0
	bls.s	.h
	move.w	d1,d0
.h:	move.w	d0,L_ROWS(sp)
	move.w	-7(a3,d4.w),d1
	add.w	d1,d1
	add.w	-3(a3,d4.w),d1		; BX = table + 2 ymin
	move.w	d1,L_SBX(sp)
	move.w	-7(a2,d5.w),d2
	add.w	d2,d2
	add.w	-3(a2,d5.w),d2		; BP
	move.w	d2,L_DBP(sp)
	moveq	#0,d3
	move.w	d0,d3
	subq.l	#1,d3
	and.l	#$ffff,d3
	addq.l	#1,d3			; the rows: AX 0 is 10000h
	add.l	d3,d3
	moveq	#0,d7
	move.w	d1,d7
	add.l	d3,d7
	cmp.l	#$10000,d7		; the source's row table within SS's 64 KiB
	bhi	rb_decline
	moveq	#0,d7
	move.w	d2,d7
	add.l	d3,d7
	cmp.l	#$10000,d7		; the destination's
	bhi	rb_decline

	moveq	#0,d0
	move.w	L_SSEG(sp),d0
	lsl.l	#4,d0
	move.l	d0,L_SSEG16(sp)
	moveq	#0,d0
	move.w	L_DSEG(sp),d0
	lsl.l	#4,d0
	move.l	d0,L_DSEG16(sp)
	moveq	#0,d1
	move.w	L_WID(sp),d1
	move.w	L_SX(sp),d2
	move.w	L_DX(sp),d3
	move.w	L_SBX(sp),d7
	eori.w	#$7fff,d7
	movea.w	d7,a4
	move.w	L_DBP(sp),d7
	eori.w	#$7fff,d7
	movea.w	d7,a5
	move.w	L_ROWS(sp),d0
	moveq	#-1,d4			; the source's lowest row
	moveq	#0,d5			; and highest
	movea.l	d4,a0			; the destination's
	movea.l	d5,a1
.pre:	moveq	#0,d6
	move.w	-1(a2,a4.w),d6
	add.w	d2,d6			; SI
	move.l	d6,d7
	add.l	d1,d7
	cmp.l	#$10000,d7		; within SI's 64 KiB
	bhi	rb_decline
	add.l	L_SSEG16(sp),d6
	cmp.l	d4,d6
	bcc.s	.p1
	move.l	d6,d4
.p1:	cmp.l	d5,d6
	bls.s	.p2
	move.l	d6,d5
.p2:	moveq	#0,d6
	move.w	-1(a2,a5.w),d6
	add.w	d3,d6			; DI
	move.l	d6,d7
	add.l	d1,d7
	cmp.l	#$10000,d7		; within DI's 64 KiB
	bhi	rb_decline
	add.l	L_DSEG16(sp),d6
	cmpa.l	d6,a0
	bls.s	.p3
	movea.l	d6,a0
.p3:	cmpa.l	d6,a1
	bcc.s	.p4
	movea.l	d6,a1
.p4:	subq.w	#2,a4
	subq.w	#2,a5
	subq.w	#1,d0
	bne.s	.pre
	tst.l	d1
	beq.s	.go			; no bytes: nothing to meet
	add.l	d1,d5
	adda.l	d1,a1
	move.l	d4,d0
	move.l	d5,d1
	move.l	a0,d2
	move.l	a1,d3
	bsr	meets			; the destination apart from the source
	bcs	rb_decline
	move.l	a0,d0
	move.l	a1,d1
	move.l	L_SS16(sp),d2
	move.l	d2,d3
	add.l	#$10000,d3
	bsr	meets			; ... from SS's 64 KiB
	bcs	rb_decline
	move.l	L_CS16(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr	meets			; ... from CS:0000 to the RETF
	bcs	rb_decline

.go:	lea	-$7fff(a6),a0
	suba.l	L_CS16(sp),a0		; CS's base
	move.w	#1,$7ffe(a0)		; CS:[0] = 1
	move.w	L_SSEG(sp),$7ffe-$194(a0)
	move.w	L_SX(sp),$7ffe-$18a(a0)
	move.w	L_DX(sp),$7ffe-$18e(a0)
	lea	1(a6),a3
	suba.l	L_SSEG16(sp),a3		; the source's byte at SI is -1(a3 - SI)
	lea	1(a6),a4
	suba.l	L_DSEG16(sp),a4		; the destination's at DI -1(a4 - DI)
	moveq	#0,d1
	move.w	L_WID(sp),d1
	move.w	L_SX(sp),d2
	move.w	L_DX(sp),d3
	move.w	L_SBX(sp),d5
	eori.w	#$7fff,d5		; the source's row table
	move.w	L_DBP(sp),d7
	eori.w	#$7fff,d7
	movea.w	d7,a5			; the destination's
	move.w	L_ROWS(sp),d0
	moveq	#-1,d4			; no run
	move.l	d4,L_RUN(sp)
.row:	moveq	#0,d7
	move.w	-1(a2,a5.w),d7
	add.w	d3,d7			; DI
	movea.l	a4,a1
	suba.l	d7,a1
	add.l	L_DSEG16(sp),d7
	cmp.l	d4,d7
	bne	.new			; not abutting the run
.on:	add.l	d1,d4
	moveq	#0,d6
	move.w	-1(a2,d5.w),d6
	add.w	d2,d6			; SI
	movea.l	a3,a0
	suba.l	d6,a0
	move.w	d1,d6
	cmp.w	#32,d6
	bcs.s	.t
	move.w	a1,d7
	and.w	#3,d7			; to a long destination
	sub.w	d7,d6
	bra.s	.a1
.a0:	move.b	-(a0),-(a1)
.a1:	dbf	d7,.a0
	move.w	d6,d7
	lsr.w	#5,d7
	bra.s	.b1
.b0:	move.l	-(a0),-(a1)
	move.l	-(a0),-(a1)
	move.l	-(a0),-(a1)
	move.l	-(a0),-(a1)
	move.l	-(a0),-(a1)
	move.l	-(a0),-(a1)
	move.l	-(a0),-(a1)
	move.l	-(a0),-(a1)
.b1:	dbf	d7,.b0
	and.w	#31,d6
.t:	move.w	d6,d7
	lsr.w	#2,d7
	bra.s	.l1
.l0:	move.l	-(a0),-(a1)
.l1:	dbf	d7,.l0
	and.w	#3,d6
	bra.s	.c1
.c0:	move.b	-(a0),-(a1)
.c1:	dbf	d6,.c0
	subq.w	#2,d5
	subq.w	#2,a5
	subq.w	#1,d0
	bne.s	.row
	move.l	L_RUN(sp),d6
	bsr	rb_flush

	lea	-$7fff(a6),a0
	suba.l	L_CS16(sp),a0
	clr.w	$7ffe(a0)		; CS:[0] = 0
	move.l	S_D4(sp),d4		; SP
	moveq	#0,d7
	move.w	-1(a2,d4.w),d7		; POP DS
	move.w	d7,G_DS(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a3
	suba.l	d7,a3
	subq.w	#2,d4
	movea.w	-1(a2,d4.w),a5		; POP DI
	subq.w	#2,d4
	movea.w	-1(a2,d4.w),a4		; POP SI
	subq.w	#2,d4
	move.w	-1(a2,d4.w),d5		; POP BP
	eori.w	#$7fff,d5
	subq.w	#2,d4			; SP + 8
	moveq	#0,d7
	move.w	L_DSEG(sp),d7
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1
	clr.w	d0			; AX
	clr.w	d1			; CX
	move.w	L_WID(sp),d2		; DX
	move.w	L_SBX(sp),d3
	add.w	L_ROWS(sp),d3
	add.w	L_ROWS(sp),d3		; BX past the rows
	moveq	#$04,d7			; ZF: the DEC AX to 0
	tst.w	d3
	bne.s	.cf
	moveq	#$15,d7			; CF (and X) from the ADD BX, 2 to 10000h
.cf:	move.w	d7,G_FL(a6)
	clr.b	G_PF(a6)		; PF: 0's
	clr.b	G_AF(a6)
	clr.b	G_DF(a6)		; CLD
	lea	LOC+SAVED(sp),sp
	moveq	#1,d7
	rts
.new:	move.l	d7,-(sp)
	move.l	L_RUN+4(sp),d6
	bsr	rb_flush		; the run before
	move.l	(sp)+,d4
	move.l	d4,L_RUN(sp)
	bra	.on
