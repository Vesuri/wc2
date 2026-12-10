; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-07 (design.md D28).
;
; rt_hle_root: the 3D maths module's 64-bit square root (WC2.EXE+0EBF8, 0E9B:0248, a near
; routine; from its entry to the LOOP before its RET, +0EC52; the RET +0EC54 generated).
; The original: INC SS:[0E94h]; Q (DX:AX), R (BP:BX) 0; 32 times: the 64-bit value at
; DS:0E8Ch (low word first) shifted left twice into R (R's bits past 32 lost), Q
; doubled, T (DI:SI) 2Q + 1 by SHL, RCL, INC SI and ADC DI, 0 (INC keeps the carry: Q's
; bit 31 enters DI too; past 32 bits lost), and when T is not above R (CMP DI, BP,
; then CMP SI, BX) R - T and Q + 1. Left at the RET: AX DX Q, BX BP R, SI DI the last T,
; CX 0, the value's words 0; the flags from the last iteration's deciding CMP when T was
; above R, else from ADC DX, 0 with the carry clear.
;
; Here: the value, R, Q and T in long registers, the value shifted by ADD and ADDX.
; Declined (d7 = 0) before any write: TF set; SS or DS at D001h or above; the value's
; words or SS:[0E94h] meeting CS:0000 to the RET.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. The word at seg:off is
; -1(base, (off xor 7FFFh).w).

	include	"equates.i"

	xdef	rt_hle_root

CS_END	equ	$2a5			; CS:0000 to the RET (0E9B:02A4)
V_N	equ	$e8c			; DS:[0E8Ch]: the value, 4 words
V_CNT	equ	$e94			; SS:[0E94h]: the calls' count

; carry set when [d0, d0 + d1) meets [d6, d6 + CS_END) (linear)
rt_meets:
	move.l	d0,d7
	add.l	d1,d7
	cmp.l	d6,d7
	bls.s	.no
	move.l	d6,d7
	add.l	#CS_END,d7
	cmp.l	d7,d0
	bcc.s	.no
	ori.b	#1,ccr
	rts
.no:	andi.b	#$fe,ccr
	rts

rt_hle_root:
	tst.b	G_TF(a6)
	bne	.no
	movem.l	d0-d1,-(sp)
	and.l	#$ffff,d6
	lsl.l	#4,d6			; CS * 16
	moveq	#0,d0
	move.w	G_DS(a6),d0
	cmp.w	#$d001,d0
	bcc	.decline
	lsl.l	#4,d0
	add.l	#V_N,d0
	moveq	#8,d1
	bsr	rt_meets		; the value apart from CS:0000 to the RET
	bcs	.decline
	moveq	#0,d0
	move.w	G_SS(a6),d0
	cmp.w	#$d001,d0
	bcc	.decline
	lsl.l	#4,d0
	add.l	#V_CNT,d0
	moveq	#2,d1
	bsr	rt_meets		; the count apart from CS:0000 to the RET
	bcs	.decline
	movem.l	(sp)+,d0-d1

	addq.w	#1,$7ffe-V_CNT(a2)	; INC SS:[0E94h]
	move.l	$7ffe-V_N-6(a3),d7	; the value's high long (words 0E92h, 0E90h)
	move.l	$7ffe-V_N-2(a3),d6	; its low long (0E8Eh, 0E8Ch)
	clr.l	$7ffe-V_N-6(a3)
	clr.l	$7ffe-V_N-2(a3)
	movem.l	d4/a4-a5,-(sp)
	moveq	#0,d0			; Q
	moveq	#0,d3			; R
	moveq	#31,d1
.step:	add.l	d6,d6
	addx.l	d7,d7
	addx.l	d3,d3
	add.l	d6,d6
	addx.l	d7,d7
	addx.l	d3,d3
	add.l	d0,d0
	move.l	d0,d4
	add.l	d4,d4
	bcc.s	.t
	add.l	#$10000,d4		; ADC DI, 0 after INC SI: Q's bit 31
.t:	addq.l	#1,d4			; T
	move.l	d3,d5			; R before
	cmp.l	d4,d3
	bcs.s	.next			; T above R
	sub.l	d4,d3
	addq.l	#1,d0
.next:	dbf	d1,.step

	; the flags of the last iteration
	move.l	d4,d6
	swap	d6			; T's high word
	move.l	d5,d7
	swap	d7			; R's (before)
	cmp.l	d4,d5
	bcc.s	.adc			; T not above R
	cmp.w	d7,d6
	bne.s	.cmp			; CMP DI, BP decided
	move.w	d4,d6
	move.w	d5,d7			; CMP SI, BX
.cmp:	move.w	d6,d1
	sub.w	d7,d1
	move.w	ccr,d1
	and.w	#$0f,d1
	move.w	d1,G_FL(a6)
	move.w	d6,d1
	sub.w	d7,d1
	move.b	d1,G_PF(a6)
	eor.w	d6,d7
	eor.w	d1,d7			; a ^ b ^ the result: AF in bit 4
	move.b	d7,G_AF(a6)
	bra.s	.out
.adc:	move.l	d0,d6
	swap	d6			; DX
	tst.w	d6			; ADC DX, 0 with the carry clear
	move.w	ccr,d1
	and.w	#$0c,d1			; N Z
	move.w	d1,G_FL(a6)
	move.b	d6,G_PF(a6)
	clr.b	G_AF(a6)
.out:	movem.l	(sp)+,d6/a4-a5		; d6: SP
	movea.l	d4,a4			; SI DI: T
	move.l	d4,d7
	swap	d7
	movea.w	d7,a5
	move.l	d3,d7
	swap	d7
	move.w	d7,d5
	eori.w	#$7fff,d5		; BP: R's high word
	move.w	d6,d4			; SP
	moveq	#0,d1			; CX
	move.l	d0,d2
	swap	d2			; DX
	moveq	#1,d7
	rts
.decline:
	movem.l	(sp)+,d0-d1
.no:	moveq	#0,d7
	rts
