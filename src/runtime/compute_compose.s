; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-07 (design.md D28).
;
; rt_hle_compose: SUPERTM.DRV's span copy (0000:7454, SUPERTM.DRV+07460; the cockpit's
; image onto the frame, 403 spans and 28 KiB a drawn frame in flight), from its entry
; to the POP BP before its RETF (+074CC; the RETF +074CD generated). Its arguments at
; SS:SP+4, +6, +8: near pointers in DS to the source's and the target's descriptors
; (each: the segment, its row table's offset in SS) and one in SS to the span list (+4
; x0, +6 y0, then x, y, the length per span until an x of FFFFh). The original: PUSH
; BP, MOV BP, SP, PUSH DS, SI, DI, BP; CS:[7452h] the source's row table; SI pushed
; and popped at each span's head (SS:SP-12 left the end's offset); ES the
; target's segment, DS the source's; per span SI = the source's row word for y - y0
; (SS:[CS:[7452h] + 2y - 2y0]) + x - x0, DI = the target's (SS:[its table + 2y]) + x,
; REP MOVSW and MOVSB over the length; POP BP, DI, SI, DS, BP. Left at the RETF: AX
; FFFFh, BX the last span's target row word's offset (the target's descriptor with no
; spans), CX 2y0, DX x0, ES the target's segment; the flags from CMP AX, FFFFh (ZF PF
; set, CF OF SF AF clear).
;
; Here: each span's bytes as longs to a long-aligned target, one rt_vram_mark a span
; where it meets the frame (D9); the stack words and CS:[7452h] as the original writes
; them. Declined (d7 = 0) before any write: TF or DF set; SS, DS, or either segment at
; D001h or above; SP below 12 or above FFF6h; a descriptor past DS's 64 KiB, in the
; stack words written (SS:SP-12 to SP) or in CS:0000 to the RETF; the span list's or a
; row table's word past SS's 64 KiB or in the stack words; SS's 64 KiB meeting CS:0000
; to the RETF; a span past SI's or DI's 64 KiB; the sources meeting the stack words or
; CS:0000 to the RETF; the targets meeting the sources, SS's 64 KiB or CS:0000 to the
; RETF (each set as the range from its lowest to its highest byte).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. The word at seg:off is
; -1(base, (off xor 7FFFh).w).

	include	"equates.i"

	xdef	rt_hle_compose
	xref	rt_vram_mark

CS_END	equ	$74c2			; CS:0000 to the RETF (SUPERTM.DRV+074CD)
V_STAB	equ	$7452			; CS:[7452h]: the source's row table
FRAME	equ	$a0000			; the mode 13h frame: 64000 bytes
FRAME_N	equ	64000

; the native frame
L_CS16	equ	0			; CS * 16
L_SS16	equ	4
L_DS16	equ	8
L_SRC16	equ	12			; the source's segment * 16
L_DST16	equ	16			; the target's
L_SLO	equ	20			; the sources' lowest byte (linear)
L_SHI	equ	24			; past their highest
L_TLO	equ	28			; the targets'
L_THI	equ	32
L_SP	equ	36			; .w SP
L_SSEG	equ	38			; .w the source's segment
L_TSEG	equ	40			; .w the target's
L_STAB	equ	42			; .w the source's row table
L_TTAB	equ	44			; .w the target's
L_LIST	equ	46			; .w the span list
L_X0	equ	48			; .w
L_Y02	equ	50			; .w 2y0
L_BX	equ	52			; .w BX at the RETF
LOC	equ	54
SAVED	equ	40			; d0-d5/a1/a3-a5

; carry set when [d0, d1) and [d2, d3) share a byte (linear, ends exclusive)
meets:	cmp.l	d3,d0
	bcc.s	.x
	cmp.l	d1,d2
.x:	rts

; carry set when the word at SS:d7.w meets the stack words SS:SP-12 to SP (SP within
; 12..FFF6h; SP 12 takes the word at FFFFh as meeting); d6 clobbered; called from the
; frame (its offsets + 4)
instack:
	move.w	d7,d6
	sub.w	L_SP+4(sp),d6
	add.w	#13,d6			; the word's offset - (SP - 13): 0-12 meets
	cmp.w	#13,d6
	rts

; the marks for [d6, d6 + d0.w) where it meets the frame; d6 d7 a0 clobbered
cp_mark:
	cmp.l	#FRAME+FRAME_N,d6
	bcc.s	.x
	moveq	#0,d7
	move.w	d0,d7
	add.l	d6,d7
	sub.l	#FRAME,d7
	bls.s	.x
	sub.l	#FRAME,d6
	bpl.s	.p
	moveq	#0,d6
.p:	sub.l	d6,d7
	exg	d6,d7			; d7 the offset in A000h, d6 the bytes
	jmp	rt_vram_mark
.x:	rts

cp_decline:
	lea	LOC(sp),sp
	movem.l	(sp)+,d0-d5/a1/a3-a5
cp_no:	moveq	#0,d7
	rts

rt_hle_compose:
	tst.b	G_TF(a6)
	bne	cp_no
	tst.b	G_DF(a6)
	bne	cp_no
	movem.l	d0-d5/a1/a3-a5,-(sp)
	lea	-LOC(sp),sp
	and.l	#$ffff,d6
	lsl.l	#4,d6
	move.l	d6,L_CS16(sp)
	moveq	#0,d7
	move.w	G_SS(a6),d7
	cmp.w	#$d001,d7
	bcc	cp_decline
	lsl.l	#4,d7
	move.l	d7,L_SS16(sp)
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$d001,d7
	bcc	cp_decline
	lsl.l	#4,d7
	move.l	d7,L_DS16(sp)
	move.w	d4,d7
	eori.w	#$7fff,d7
	cmp.w	#12,d7
	bcs	cp_decline		; SP below 12
	cmp.w	#$fff6,d7
	bhi	cp_decline		; SP above FFF6h
	move.w	d7,L_SP(sp)
	move.l	L_SS16(sp),d0
	move.l	d0,d1
	add.l	#$10000,d1
	move.l	L_CS16(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr	meets			; SS's 64 KiB apart from CS:0000 to the RETF
	bcs	cp_decline

	; the descriptors (DS): the segments and the row tables
	move.w	-5(a2,d4.w),d6		; [SP+4]: the source's descriptor
	bsr	desc
	bcs	cp_decline
	move.w	d0,L_SSEG(sp)
	move.w	d1,L_STAB(sp)
	move.w	-7(a2,d4.w),d6		; [SP+6]: the target's
	move.w	d6,L_BX(sp)		; BX with no spans
	bsr	desc
	bcs	cp_decline
	move.w	d0,L_TSEG(sp)
	move.w	d1,L_TTAB(sp)
	moveq	#0,d0
	move.w	L_SSEG(sp),d0
	lsl.l	#4,d0
	move.l	d0,L_SRC16(sp)
	moveq	#0,d0
	move.w	L_TSEG(sp),d0
	lsl.l	#4,d0
	move.l	d0,L_DST16(sp)

	; the span list (SS): x0, y0, the spans
	move.w	-9(a2,d4.w),d7		; [SP+8]
	addq.w	#4,d7
	cmp.w	#$fffa,d7
	bhi	cp_decline		; x0, y0 and the first x past 64 KiB
	bsr	instack
	bcs	cp_decline
	addq.w	#2,d7
	bsr	instack
	bcs	cp_decline
	move.w	d7,d6
	eori.w	#$7fff,d6
	move.w	1(a2,d6.w),L_X0(sp)	; the word at d7 - 2
	move.w	-1(a2,d6.w),d0
	add.w	d0,d0
	move.w	d0,L_Y02(sp)
	addq.w	#2,d7
	move.w	d7,L_LIST(sp)		; the first span
	moveq	#-1,d0
	move.l	d0,L_SLO(sp)
	move.l	d0,L_TLO(sp)
	clr.l	L_SHI(sp)
	clr.l	L_THI(sp)
	move.w	L_LIST(sp),d5		; the span's offset
.pre:	move.w	d5,d7
	bsr	instack			; the x (or the end)
	bcs	cp_decline
	move.w	d5,d6
	eori.w	#$7fff,d6
	cmpi.w	#$ffff,-1(a2,d6.w)
	beq	.ends
	cmp.w	#$fff8,d5
	bhi	cp_decline		; the span's y, length and the next x past 64 KiB
	addq.w	#2,d7
	bsr	instack
	bcs	cp_decline
	addq.w	#2,d7
	bsr	instack
	bcs	cp_decline
	bsr	span			; d0 the length, d6 SI, d7 DI; d1/d2 the row words' offsets
	bcs	cp_decline
	movea.l	d6,a4
	movea.l	d7,a5
	move.w	d1,d7
	bsr	instack			; the row words apart from the stack words
	bcs	cp_decline
	move.w	d2,d7
	bsr	instack
	bcs	cp_decline
	move.l	a4,d6
	move.l	a5,d7
	moveq	#0,d1
	move.w	d0,d1
	beq.s	.pn			; no bytes
	move.l	d6,d2
	add.l	d1,d2
	cmp.l	#$10000,d2
	bhi	cp_decline		; past SI's 64 KiB
	move.l	d7,d2
	add.l	d1,d2
	cmp.l	#$10000,d2
	bhi	cp_decline		; past DI's 64 KiB
	add.l	L_SRC16(sp),d6
	cmp.l	L_SLO(sp),d6
	bcc.s	.p1
	move.l	d6,L_SLO(sp)
.p1:	add.l	d1,d6
	cmp.l	L_SHI(sp),d6
	bls.s	.p2
	move.l	d6,L_SHI(sp)
.p2:	add.l	L_DST16(sp),d7
	cmp.l	L_TLO(sp),d7
	bcc.s	.p3
	move.l	d7,L_TLO(sp)
.p3:	add.l	d1,d7
	cmp.l	L_THI(sp),d7
	bls.s	.pn
	move.l	d7,L_THI(sp)
.pn:	addq.w	#6,d5
	bra	.pre

.ends:	move.l	L_SHI(sp),d1
	beq	.go			; no bytes
	move.l	L_SLO(sp),d0
	bsr	hazard			; the sources apart from the stack words and CS:0000 to the RETF
	bcs	cp_decline
	move.l	L_TLO(sp),d0
	move.l	L_THI(sp),d1
	move.l	L_SLO(sp),d2
	move.l	L_SHI(sp),d3
	bsr	meets			; the targets apart from the sources
	bcs	cp_decline
	move.l	L_SS16(sp),d2
	move.l	d2,d3
	add.l	#$10000,d3
	bsr	meets			; ... from SS's 64 KiB
	bcs	cp_decline
	move.l	L_CS16(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr	meets			; ... from CS:0000 to the RETF
	bcs	cp_decline

.go:	; the pushes: BP, DS, SI, DI, BP (SP-2)
	move.w	d4,d7
	move.l	LOC+20(sp),d6		; d5: BP xor 7FFFh
	eori.w	#$7fff,d6
	move.w	d6,1(a2,d7.w)		; SS:SP-2
	move.w	G_DS(a6),3(a2,d7.w)
	move.w	LOC+32+2(sp),5(a2,d7.w)	; SI (a4)
	move.w	LOC+36+2(sp),7(a2,d7.w)	; DI (a5)
	move.w	L_SP(sp),d6
	subq.w	#2,d6
	move.w	d6,9(a2,d7.w)		; SS:SP-10: BP after MOV BP, SP
	lea	-$7fff(a6),a0
	suba.l	L_CS16(sp),a0
	move.w	L_STAB(sp),$7ffe-V_STAB(a0)	; CS:[7452h]

	lea	1(a6),a3
	suba.l	L_SRC16(sp),a3		; the source's byte at SI is -1(a3 - SI)
	lea	1(a6),a4
	suba.l	L_DST16(sp),a4		; the target's at DI -1(a4 - DI)
	move.w	L_LIST(sp),d5
.span:	move.w	d5,d6
	eori.w	#$7fff,d6
	cmpi.w	#$ffff,-1(a2,d6.w)
	beq	.done
	bsr	span
	move.w	d2,L_BX(sp)		; BX: the target's row word's offset
	movea.l	a3,a0
	suba.l	d6,a0
	movea.l	a4,a1
	suba.l	d7,a1
	add.l	L_DST16(sp),d7
	move.l	d7,-(sp)		; the span's first target byte (linear)
	moveq	#0,d6
	move.w	d0,d6
	cmp.w	#32,d6
	bcs.s	.t
	move.w	a1,d7
	and.w	#3,d7			; to a long target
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
	move.l	(sp)+,d6
	tst.w	d0
	beq.s	.nx
	bsr	cp_mark
.nx:	addq.w	#6,d5
	bra	.span

.done:	move.w	d4,d7
	move.w	d5,11(a2,d7.w)		; SS:SP-12: the loop's PUSH SI, the end's offset
	move.w	L_Y02(sp),d1		; CX: 2y0
	move.w	L_X0(sp),d2		; DX: x0
	move.w	L_BX(sp),d3		; BX
	moveq	#0,d7
	move.w	L_TSEG(sp),d7
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	move.w	#$04,G_FL(a6)		; CMP AX, FFFFh: ZF
	clr.b	G_PF(a6)		; PF: 0's
	clr.b	G_AF(a6)
	lea	LOC+16(sp),sp
	movem.l	(sp)+,d4-d5/a1/a3-a5	; SP, BP, DS, SI, DI as they were (popped)
	lea	-$7fff(a6),a1
	suba.l	d7,a1			; ES's base
	moveq	#-1,d0			; AX
	moveq	#1,d7
	rts

; the descriptor at DS:d6.w: d0 its segment, d1 its row table; carry set (decline)
; when it passes DS's 64 KiB, meets the stack words or CS:0000 to the RETF, or its
; segment is at D001h or above; d2 d3 d6 d7 clobbered; called from the frame
desc:	cmp.w	#$fffc,d6
	bhi.s	.bad
	moveq	#0,d0
	move.w	d6,d0
	add.l	L_DS16+4(sp),d0
	move.l	d0,d1
	addq.l	#4,d1
	move.l	L_CS16+4(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr	meets
	bcs.s	.x
	moveq	#0,d3
	move.w	L_SP+4(sp),d3
	add.l	L_SS16+4(sp),d3
	move.l	d3,d2
	sub.l	#12,d2
	bsr	meets
	bcs.s	.x
	eori.w	#$7fff,d6
	move.w	-1(a3,d6.w),d0
	move.w	-3(a3,d6.w),d1
	cmp.w	#$d001,d0
	bcc.s	.bad
	andi.b	#$fe,ccr
.x:	rts
.bad:	ori.b	#1,ccr
	rts

; the span at SS:d5.w: d0 the length, d6 SI, d7 DI (zero-extended), d1 and d2 the
; source's and the target's row words' offsets; carry set when either offset is FFFFh;
; called from the frame
span:	move.w	d5,d6
	eori.w	#$7fff,d6
	move.w	-1(a2,d6.w),d7		; x
	move.w	-3(a2,d6.w),d2
	add.w	d2,d2			; 2y
	move.w	-5(a2,d6.w),d0		; the length
	move.w	d2,d1
	sub.w	L_Y02+4(sp),d1
	add.w	L_STAB+4(sp),d1		; the source's row word: table + 2y - 2y0
	add.w	L_TTAB+4(sp),d2		; the target's: table + 2y
	cmp.w	#$ffff,d1
	beq.s	.bad
	cmp.w	#$ffff,d2
	beq.s	.bad
	move.w	d1,d6
	eori.w	#$7fff,d6
	move.w	-1(a2,d6.w),d6
	add.w	d7,d6
	sub.w	L_X0+4(sp),d6		; SI
	and.l	#$ffff,d6
	move.w	d2,-(sp)
	eori.w	#$7fff,d2
	add.w	-1(a2,d2.w),d7		; DI
	move.w	(sp)+,d2
	and.l	#$ffff,d7
	andi.b	#$fe,ccr
	rts
.bad:	ori.b	#1,ccr
	rts

; carry set when [d0, d1) meets the stack words or CS:0000 to the RETF; d2 d3
; clobbered; called from the frame
hazard:	move.l	L_CS16+4(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr	meets
	bcs.s	.x
	moveq	#0,d3
	move.w	L_SP+4(sp),d3
	add.l	L_SS16+4(sp),d3
	move.l	d3,d2
	sub.l	#12,d2
	bra	meets
.x:	rts
