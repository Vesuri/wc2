; Native compute rows (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-07 (design.md D28).
;
; The 3D maths module's far routines (WC2.EXE segment 0E9Bh), each from its entry to the
; POP BP before its RETF (the RETF generated). Arguments: two signed 32-bit values at
; SS:SP+4 (a, low word first) and SP+8 (b). Both push BP, SI and DI and pop them again;
; the signs' count n (0, 1 or 2) decides the result's: negated when n is 1 by NEG AX,
; ADC DX, 0, NEG DX (the flags from that NEG), else the flags from CMP n, 1.
;
; rt_hle_divide (WC2.EXE+0E9B4 to +0EA40, the RETF +0EA41): DX:AX the low 32 bits of
; |a| * 256 / |b| by a restoring division (a 32-bit remainder BP:BX; |a|'s leading zero
; bits first, a = 0 skips the 8 fraction bits); BX the remainder's low word, CX 0 (with
; a = 0 the count n, CH 0), ES n. Here: DIVU.L 64/32 on |a| << 8 with |a|'s top byte
; reduced modulo |b| first (the quotient's bits past 32 are lost in the original too).
; b = 0 (every step without a borrow) declines.
;
; rt_hle_multiply (WC2.EXE+0EA42 to +0EAAF, the RETF +0EAB0): DX:AX bytes 1 to 4 of
; |a| * |b| from four MUL partial products; the carry out of ADC BX, DX is lost, which
; reaches only the product's bits 48 and up (AX's high byte, dropped); BX the product's
; low word (PUSH AX at SS:SP-8, POP BX), CX its second word. Here: MULU.L 32x32 to 64.
;
; Declined (d7 = 0) before any write: TF set; SS at D001h or above; SP below 8 or above
; FFF4h; the stack words SS:SP-8 to SP meeting CS:0000 to the RETF.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. The word at seg:off is
; -1(base, (off xor 7FFFh).w).

	include	"equates.i"

	xdef	rt_hle_divide
	xdef	rt_hle_multiply

DIV_END	equ	$92			; CS:0000 to the divide's RETF (0E9B:0091)
MUL_END	equ	$101			; to the multiply's (0E9B:0100)

; carry set (decline) unless TF is clear, SP is within 8..FFF4h, SS is below D001h and
; SS:SP-8 to SP stays apart from CS:0000 to d7.l (the RETF's end): at once when the stack
; segment's 64 KB lies wholly past the code or wholly below it, else by SS:SP; d6.l the
; CS at entry; d6 d7 a0 clobbered; on success the pushes BP, SI, DI written
mx_entry:
	tst.b	G_TF(a6)
	bne.s	.bad
	cmp.w	#$7ff7,d4		; SP 8 or above (d4 = 7FFFh - SP)
	bgt.s	.bad
	cmp.w	#-$7ff5,d4		; SP FFF4h or below
	blt.s	.bad
	cmp.w	#$d001,G_SS(a6)
	bcc.s	.bad
	and.l	#$ffff,d6
	lsl.l	#4,d6			; CS:0000 (linear)
	add.l	d6,d7
	movea.l	d7,a0			; the RETF's end
	moveq	#0,d7
	move.w	G_SS(a6),d7
	lsl.l	#4,d7			; SS:0000
	cmp.l	a0,d7
	bcc.s	.ok			; the stack segment past the code
	add.l	#$10000,d7
	cmp.l	d6,d7
	bls.s	.ok			; the stack segment below it
	move.l	d0,-(sp)
	move.w	d4,d0
	ext.l	d0
	sub.l	#$10000-$7fff,d7	; SS:7FFFh
	sub.l	d0,d7			; SS:SP
	move.l	(sp)+,d0
	cmp.l	d6,d7
	bls.s	.ok			; SS:SP at or below CS:0000
	subq.l	#8,d7
	cmp.l	a0,d7
	bcs.s	.bad			; SS:SP-8 to SP meets CS:0000 to the RETF
.ok:	move.w	d5,d6
	eori.w	#$7fff,d6
	move.w	d6,1(a2,d4.w)		; SS:SP-2: BP
	move.w	a4,3(a2,d4.w)		; SI
	move.w	a5,5(a2,d4.w)		; DI (MOVE clears the carry)
	rts
.bad:	ori.b	#1,ccr
	rts

; d6.l = a, d7.l = b from SS:SP+4 and SP+8 (guest memory reversed: a long at the high
; word's address is the value)
	macro	MX_ARGS
	move.l	-7(a2,d4.w),d6		; a
	move.l	-11(a2,d4.w),d7		; b
	endm

; |d6| and |d7| (32-bit), d0 the count of negative ones
mx_abs:	moveq	#0,d0
	tst.l	d6
	bpl.s	.a
	neg.l	d6
	addq.w	#1,d0
.a:	tst.l	d7
	bpl.s	.b
	neg.l	d7
	addq.w	#1,d0
.b:	rts

; the result d6.l and the signs' count d7 (0, 1, 2) into AX (d0), DX (d2) and the flags:
; NEG AX, ADC DX, 0, NEG DX when the count is 1, else CMP count, 1; d6 d7 clobbered
mx_sign:
	cmp.w	#1,d7
	beq.s	.neg
	tst.w	d7
	bne.s	.two
	move.w	#$09,G_FL(a6)		; CMP 0, 1: CF SF
	st	G_PF(a6)		; FFh
	move.b	#$fe,G_AF(a6)		; 0 ^ 1 ^ FFh: AF
	bra.s	.put
.two:	clr.w	G_FL(a6)		; CMP 2, 1
	move.b	#1,G_PF(a6)
	move.b	#2,G_AF(a6)
.put:	move.w	d6,d0			; AX
	swap	d6
	move.w	d6,d2			; DX
	rts
.neg:	move.w	d6,d0
	neg.w	d0			; NEG AX: X the low word not 0
	swap	d6
	moveq	#0,d7
	addx.w	d7,d6			; ADC DX, 0
	move.w	d6,d7
	neg.w	d6			; NEG DX
	move.w	ccr,d2
	and.w	#$0f,d2			; N Z V C: the CCR image
	move.w	d2,G_FL(a6)
	move.b	d6,G_PF(a6)
	eor.b	d6,d7			; 0 ^ DX ^ the result: AF in bit 4
	move.b	d7,G_AF(a6)
	move.w	d6,d2			; DX
	rts

rt_hle_divide:
	move.l	d6,a0
	MX_ARGS
	tst.l	d7
	beq.s	.no			; b = 0
	move.l	a0,d6
	move.l	#DIV_END,d7
	bsr	mx_entry
	bcs.s	.no
	movem.l	d4-d5,-(sp)
	MX_ARGS
	bsr	mx_abs			; d6 |a|, d7 |b|, d0 n
	move.w	d0,G_ES(a6)		; ES n
	moveq	#0,d1
	move.w	d0,d1
	lsl.l	#4,d1
	lea	-$7fff(a6),a1
	suba.l	d1,a1			; ES's base
	moveq	#0,d3			; BX: no remainder
	moveq	#0,d1			; CX
	tst.l	d6
	bne.s	.div
	move.w	d0,d1			; a = 0: CX n (CH 0)
	bra.s	.res
.div:	move.l	d6,d4
	lsl.l	#8,d6			; |a| << 8: the low long
	clr.w	d4
	swap	d4
	lsr.w	#8,d4			; the high: |a|'s top byte
	cmp.l	d7,d4
	bcs.s	.q
	divul.l	d7,d5:d4		; the top byte modulo |b| (the quotient's bits past 32)
	move.l	d5,d4
.q:	divu.l	d7,d4:d6		; d6 the quotient's low long, d4 the remainder
	move.w	d4,d3			; BX
.res:	move.w	d0,d7
	bsr	mx_sign
	movem.l	(sp)+,d4-d5		; SP, BP as they were (popped)
	moveq	#1,d7
	rts
.no:	moveq	#0,d7
	rts

rt_hle_multiply:
	move.l	#MUL_END,d7
	bsr	mx_entry
	bcs.s	.no
	MX_ARGS
	bsr	mx_abs			; d6 |a|, d7 |b|, d0 n
	mulu.l	d7,d2:d6		; |a| * |b|: d2 the high long, d6 the low
	move.w	d6,d3			; BX: the low word
	move.w	d6,7(a2,d4.w)		; SS:SP-8: PUSH AX
	move.l	d6,d1
	swap	d1			; CX: the second word
	lsr.l	#8,d6
	moveq	#24,d7
	lsl.l	d7,d2
	or.l	d2,d6			; bytes 1 to 4
	move.w	d0,d7
	bsr	mx_sign
	moveq	#1,d7
	rts
.no:	moveq	#0,d7
	rts
