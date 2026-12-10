; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-07 (design.md D28).
;
; rt_hle_length: the 3D maths module's vector length (WC2.EXE+0EDBD, 0E9B:040D, a far
; routine), from its entry (PUSH BP) to the POP BP before its RETF (+0EE5A; the RETF
; +0EE5B generated). The original: BP DI SI pushed; the vector's three longs at
; DS:[SS:[SP+4]] made absolute; the largest M as its unsigned compares pick it (X only
; above Y, Z only above the larger of those) and the two others A, B (A: Z when X is
; the largest, else X; B: Y when X or Z is the largest, else Z); then twice the near
; pair: the ratio lookup
; (+0ECEE: DI:SI over DX:AX through the threshold tree, AX the table's result, DX 0, ES
; the nearest's index unless the zero path) and the near multiply (+0ED8E: DX:AX times
; SI:CX, bytes 1 to 4 to DX:AX). With DX 0 the multiply's two high partial products
; are 0 and its lost carry cannot occur, so it is (r * M) >> 8 exactly: m1 from the
; ratio of A to M, the result from the ratio of B to m1. AX DX the result, CX BX the
; last product's second and low words, ES the last nearest's index, the flags those
; of the last ADC DX, 0 on 0 (ZF and PF set, the rest clear).
; The stack words the original leaves below SP, by offset: SP-2 BP, -4 DI, -6 SI, -8
; 04A8h (the last call's return), -10 the last product's low word, -12 04A3h, -14 the
; first product's low word, -16 the first ratio call's return (0477h, 0485h, 0497h by
; the largest), -18 the vector's offset (the first ratio's PUSH BX).
; Here: the reads, the walks and the products in registers, the stack written last.
;
; Declined (d7 = 0) before any write: TF set; SS or DS at D001h or above; SP below 18
; or above FFFAh; SS:SP-18 to SP meeting CS:0000 to the RETF or DS:0E96h to 11FFh (the
; tables); the vector's offset above FFF4h or its 12 bytes meeting SS:SP-18 to SP; a
; walk past 4,096 steps (the original would not end). The DIV cannot overflow: after the
; shifts the dividend is below 10000h and the divisor at least 1.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. The word at seg:off is
; -1(base, (off xor 7FFFh).w); the word at SS:SP-k is k-1(a2, d4.w), and a long at
; k-1(a2, d4.w) is the word at SP-k over the word at SP-k-2 (guest memory reversed).

	include	"equates.i"

	xdef	rt_hle_length

LEN_END	equ	$4ac			; CS:0000 to the RETF (0E9B:04AB)
T_LEFT	equ	$e96			; DS:[0E96h + 2i]: the left child, [0E97h + 2i] the right
T_THR	equ	$f4a			; DS:[0F4Ah + 2i]: the threshold
T_ROOT	equ	$fa2			; DS:[0FA2h]: the root's threshold (index 2Ah)
T_OUT	equ	$ffe			; DS:[0FFEh + 2i]: the result
T_ZERO	equ	$10b0			; DS:[10B0h]: the result for a zero
T_LIMIT	equ	$1200			; past the tables read
FRAME	equ	18			; the stack bytes written below SP

; Working set after the checks: a4 M then m1, d5 A then B, a5 B then the first
; product's low word, d3 the vector's offset over the first call's return, a0 the
; nearest's index (negative: ES kept); the entry's d0-d5 a4 a5 on the native stack.
rt_hle_length:
	tst.b	G_TF(a6)
	bne	.no
	movem.l	d0-d5/a4-a5,-(sp)
	move.w	d4,d7
	eori.w	#$7fff,d7		; SP
	cmp.w	#FRAME,d7
	bcs	.bad
	cmp.w	#$fffa,d7
	bhi	.bad
	moveq	#0,d1
	move.w	G_SS(a6),d1
	cmp.w	#$d001,d1
	bcc	.bad
	lsl.l	#4,d1
	and.l	#$ffff,d7
	add.l	d1,d7			; SS:SP (linear)
	move.l	d7,d1
	sub.l	#FRAME,d1		; SS:SP-18
	and.l	#$ffff,d6
	lsl.l	#4,d6			; CS:0000
	movea.l	d6,a0
	adda.l	#LEN_END,a0
	cmp.l	a0,d1
	bcc.s	.c1
	cmp.l	d6,d7
	bhi	.bad			; meets the code
.c1:	moveq	#0,d2
	move.w	G_DS(a6),d2
	cmp.w	#$d001,d2
	bcc	.bad
	lsl.l	#4,d2			; DS:0000
	move.l	d2,d6
	add.l	#T_LEFT,d6
	movea.l	d6,a0
	adda.l	#T_LIMIT-T_LEFT,a0
	cmp.l	a0,d1
	bcc.s	.c2
	cmp.l	d6,d7
	bhi	.bad			; meets the tables
.c2:	moveq	#0,d3
	move.w	-5(a2,d4.w),d3		; the vector's offset, SS:[SP+4]
	cmp.w	#$fff4,d3
	bhi	.bad
	add.l	d3,d2			; the vector (linear)
	movea.l	d2,a0
	adda.w	#12,a0
	cmp.l	a0,d1
	bcc.s	.c3
	cmp.l	d2,d7
	bhi	.bad			; meets the stack
.c3:	move.l	#$7fff,d6
	sub.l	d3,d6
	lea	(a3,d6.l),a0		; the vector's byte 0 at -0(a0), downwards
	move.l	-3(a0),d0		; X
	bpl.s	.x
	neg.l	d0
.x:	move.l	-7(a0),d1		; Y
	bpl.s	.y
	neg.l	d1
.y:	move.l	-11(a0),d2		; Z
	bpl.s	.z
	neg.l	d2
.z:	swap	d3			; the offset over the return
	cmp.l	d1,d0
	bls.s	.ylarger
	cmp.l	d0,d2
	bhi.s	.zmax
	movea.l	d0,a4			; X the largest: A Z, B Y
	move.l	d2,d5
	movea.l	d1,a5
	move.w	#$0477,d3
	bra.s	.go
.ylarger:
	cmp.l	d1,d2
	bhi.s	.zmax
	movea.l	d1,a4			; Y the largest: A X, B Z
	move.l	d0,d5
	movea.l	d2,a5
	move.w	#$0485,d3
	bra.s	.go
.zmax:	movea.l	d2,a4			; Z the largest: A X, B Y
	move.l	d0,d5
	movea.l	d1,a5
	move.w	#$0497,d3
.go:	movea.w	#-1,a0			; ES kept
	move.l	a4,d4
	bsr	ratio
	bcs	.bad
	tst.w	d2
	bmi.s	.k1
	movea.w	d2,a0
.k1:	move.l	a4,d6
	moveq	#0,d7
	move.w	d0,d7
	mulu.l	d7,d1:d6		; r1 * M
	move.l	d6,d4
	lsr.l	#8,d4
	ror.l	#8,d1
	and.l	#$ff000000,d1
	or.l	d1,d4			; m1: bytes 1 to 4
	movea.l	d4,a4
	move.l	a5,d5			; B
	movea.w	d6,a5			; the first product's low word
	bsr	ratio
	bcs	.bad
	tst.w	d2
	bmi.s	.k2
	movea.w	d2,a0
.k2:	move.l	a4,d6
	moveq	#0,d7
	move.w	d0,d7
	mulu.l	d7,d1:d6		; r2 * m1
	move.l	d6,d7
	lsr.l	#8,d7
	ror.l	#8,d1
	and.l	#$ff000000,d1
	or.l	d1,d7			; DX:AX
	move.l	16(sp),d4		; the guest SP
	move.w	a5,d2
	swap	d2
	move.w	d3,d2
	move.l	d2,13(a2,d4.w)		; SP-14 the first low word, SP-16 the return
	swap	d3
	move.w	d3,17(a2,d4.w)		; SP-18 the vector's offset
	move.w	d6,d2
	swap	d2
	move.w	#$04a3,d2
	move.l	d2,9(a2,d4.w)		; SP-10 the last low word, SP-12 04A3h
	movem.l	(sp)+,d0-d5/a4-a5
	move.w	d6,d3			; BX
	swap	d6
	move.w	d6,d1			; CX
	move.w	d7,d0			; AX
	swap	d7
	move.w	d7,d2			; DX
	move.w	a4,d7
	swap	d7
	move.w	#$04a8,d7
	move.l	d7,5(a2,d4.w)		; SP-6 SI, SP-8 04A8h
	move.w	d5,d7
	eori.w	#$7fff,d7
	swap	d7
	move.w	a5,d7
	move.l	d7,1(a2,d4.w)		; SP-2 BP, SP-4 DI
	move.l	a0,d7
	bmi.s	.flags
	move.w	d7,G_ES(a6)
	lea	-$7fff(a6),a1
	lsl.w	#4,d7
	suba.w	d7,a1			; ES's base
.flags:	move.w	#$04,G_FL(a6)		; ZF
	clr.b	G_PF(a6)		; PF: the result byte 0
	clr.b	G_AF(a6)
	moveq	#1,d7
	rts
.bad:	movem.l	(sp)+,d0-d5/a4-a5
.no:	moveq	#0,d7
	rts

; The ratio lookup: d4.l the dividend DX:AX, d5.l the divisor DI:SI; d0.w AX (the
; result), d2.w ES (the nearest's index; negative on the zero path, ES kept); carry set
; past 4,096 steps. d1 d4-d7 clobbered. d7 CL; then d6 the quotient, d0 the nearest's
; distance, d2 the nearest, d4 the index, d5 the last distance, d1 the steps left.
ratio:
	moveq	#8,d7			; CL
	move.l	d4,d6
	swap	d6
	tst.w	d6			; DX
	bne.s	.down
	tst.w	d4			; AX
	beq	.zero
	cmp.l	#$ffff,d5
	bhi.s	.down			; DI not 0
	tst.w	d5			; DI 0: SI left until its top bit, at most CL times
	beq.s	.up0
	bfffo	d5{16:16},d6
	sub.w	#16,d6			; SI's leading zeros
	cmp.w	d7,d6
	bls.s	.up1
.up0:	move.w	d7,d6
.up1:	lsl.w	d6,d5
	sub.w	d6,d7
	bra.s	.shr
.down:	move.l	d4,d6			; both right until DX and DI are 0
	or.l	d5,d6
	clr.w	d6
	swap	d6
	bfffo	d6{16:16},d6
	neg.w	d6
	add.w	#32,d6			; the shifts
	lsr.l	d6,d4
	lsr.l	d6,d5
.shr:	lsr.w	d7,d4			; SHR AX, CL
	beq.s	.zero
	divu.w	d4,d5			; DIV: the divisor's word over the dividend's
	move.w	d5,d6			; the quotient
	move.w	$7ffe-T_ROOT(a3),d5	; the root's threshold
	moveq	#$2a,d2			; the nearest
	moveq	#0,d4
	move.w	d6,d0
	sub.w	d5,d0			; the distance
	bcs.s	.rl
	move.b	$7ffe-T_LEFT-2*$2a(a3),d4	; the right child
	bra.s	.walk
.rl:	move.b	$7fff-T_LEFT-2*$2a(a3),d4	; the left
	neg.w	d0
.walk:	move.w	#4095,d1
.step:	cmp.b	#$ff,d4
	beq.s	.found
	move.w	d4,d7
	add.w	d7,d7
	neg.w	d7			; -2i
	move.w	d6,d5
	sub.w	$7ffe-T_THR(a3,d7.w),d5	; the quotient - the threshold
	bcs.s	.sl
	move.b	$7ffe-T_LEFT(a3,d7.w),d4	; the right child
	bra.s	.cmp
.sl:	move.b	$7fff-T_LEFT(a3,d7.w),d4	; the left
	neg.w	d5
.cmp:	cmp.w	d0,d5
	bcc.s	.next			; JAE
	move.w	d5,d0			; nearer
	move.w	d7,d2
	neg.w	d2
	lsr.w	#1,d2			; the index
.next:	dbf	d1,.step
	ori.b	#1,ccr			; past 4,096 steps
	rts
.found:	move.w	d2,d7
	add.w	d7,d7
	neg.w	d7
	move.w	$7ffe-T_OUT(a3,d7.w),d0	; AX (MOVE clears the carry)
	rts
.zero:	move.w	$7ffe-T_ZERO(a3),d0	; AX
	moveq	#-1,d2			; ES kept
	rts
