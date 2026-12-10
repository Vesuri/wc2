; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-07 (design.md D28).
;
; rt_hle_static: SUPERTM.DRV's static (0000:74C6, SUPERTM.DRV+074D2; the cockpit
; displays' noise in flight), from its entry to the POP BP before its RETF (+0756F; the
; RETF +07570 generated). Its arguments at SS:SP+4, +6, +8: a near pointer in DS to the
; target's descriptor (+0 the segment, +2 its row table's offset in SS, +4 x0, +6 y0,
; +8 x1, +0Ah y1), the passes, the colour (its low byte). The original: PUSH BP, MOV BP,
; SP, SUB SP, 8, PUSH SI, DI, DS; [bp-6] x0, [bp-2] the width x1 + 1 - x0, [bp-4] the
; height y1 + 1 - y0, [bp-8] 2y0; AX the colour in both bytes, BX the row table, ES the
; segment; per pass ([bp+8] down to 0; none when it is 0): PUSH [bp-4], AX, BX, DX;
; the 32-bit seed at CS:[74C2h] (low word) and [74C4h] times 3 plus its low word in the
; high word; SI its high word; POP DX, BX, AX; per row (DX from 2y0 by 2, [bp-4] down to
; 0): DI = SS:[BX + DX] + x0; per pixel LODSB from F000:SI, ADD SI, DI, the colour if
; the byte's bit 0 is set else 0 by STOSB; POP [bp-4], DX = [bp-8]. POP DS, DI, SI, MOV
; SP, BP, POP BP. Left at the RETF: AX the colour over the last pixel's byte, BX the
; row table, CX 0 (the height with no passes), DX 2y0, ES the segment; [bp+8] 0; the
; flags from DEC [bp+8] (ZF PF set, OF SF AF clear, CF from the last row's ADD DX, 2),
; or with no passes from CMP [bp+8], 0 (ZF PF set, the others clear).
;
; Here: per pixel the ROM byte's bit 0 by BTST through ~SI as an unsigned word index
; (SI's step SI + 1 + DI is ~SI + ~DI), the colour or 0 by SNE and AND, the stores
; backward through the reversed guest RAM; one rt_vram_mark a row where it meets the
; frame (D9); the stack words, the seed and [bp+8] as the original leaves them.
; Declined (d7 = 0) before any write: TF or DF set; CS, SS, DS or the segment at D001h
; or above; SP below 24 or above FFF6h; SS's 64 KiB meeting CS:0000 to the RETF; the
; descriptor past DS's 64 KiB or in the stack words SS:SP-16 to SP; with passes: the
; width or the height 0, a row word at SS:FFFFh or in SS:SP-24 to SP+10 (the stack
; words and the arguments), a row past DI's 64 KiB, or the targets meeting SS:SP-24 to
; SP+10, the row words or CS:0000 to the RETF (each set as the range from its lowest to
; its highest byte).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. The word at seg:off is
; -1(base, (off xor 7FFFh).w).

	include	"equates.i"

	xdef	rt_hle_static
	xref	rt_vram_mark

CS_END	equ	$7565			; CS:0000 to the RETF (SUPERTM.DRV+07570)
V_HI	equ	$74c4			; CS:[74C4h] the seed's high word, [74C2h] its low
ROM	equ	$f0000			; F000:0000, the BIOS ROM model's bytes
FRAME	equ	$a0000			; the mode 13h frame: 64000 bytes
FRAME_N	equ	64000

; the native frame
L_CS16	equ	0			; CS * 16
L_SS16	equ	4
L_DS16	equ	8
L_ES16	equ	12			; the segment * 16
L_TLO	equ	16			; the targets' lowest byte (linear)
L_THI	equ	20			; past their highest
L_RLO	equ	24			; the row words'
L_RHI	equ	28
L_SP	equ	32			; .w SP
L_SEG	equ	34			; .w the segment
L_TAB	equ	36			; .w the row table
L_X0	equ	38			; .w
L_Y02	equ	40			; .w 2y0
L_W	equ	42			; .w the width
L_H	equ	44			; .w the height
L_N	equ	46			; .w the passes left
L_AX	equ	48			; .w AX: the colour, the last pixel's byte
L_R	equ	50			; .w the rows left
L_CF	equ	52			; .b the last row's carry
LOC	equ	54
SAVED	equ	40			; d0-d5/a1/a3-a5

; carry set when [d0, d1) and [d2, d3) share a byte (linear, ends exclusive)
meets:	cmp.l	d3,d0
	bcc.s	.x
	cmp.l	d1,d2
.x:	rts

; the mark for [d6, d6 + the width) where it meets the frame; d6 d7 a0 clobbered;
; called from the frame
st_mark:
	cmp.l	#FRAME+FRAME_N,d6
	bcc.s	.x
	moveq	#0,d7
	move.w	L_W+4(sp),d7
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

st_decline:
	lea	LOC(sp),sp
	movem.l	(sp)+,d0-d5/a1/a3-a5
st_no:	moveq	#0,d7
	rts

rt_hle_static:
	tst.b	G_TF(a6)
	bne	st_no
	tst.b	G_DF(a6)
	bne	st_no
	movem.l	d0-d5/a1/a3-a5,-(sp)
	lea	-LOC(sp),sp
	and.l	#$ffff,d6
	cmp.w	#$d001,d6
	bcc	st_decline		; CS
	lsl.l	#4,d6
	move.l	d6,L_CS16(sp)
	moveq	#0,d7
	move.w	G_SS(a6),d7
	cmp.w	#$d001,d7
	bcc	st_decline
	lsl.l	#4,d7
	move.l	d7,L_SS16(sp)
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$d001,d7
	bcc	st_decline
	lsl.l	#4,d7
	move.l	d7,L_DS16(sp)
	move.w	d4,d7
	eori.w	#$7fff,d7
	cmp.w	#24,d7
	bcs	st_decline		; SP below 24
	cmp.w	#$fff6,d7
	bhi	st_decline		; SP above FFF6h
	move.w	d7,L_SP(sp)
	move.l	L_SS16(sp),d0
	move.l	d0,d1
	add.l	#$10000,d1
	move.l	L_CS16(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr	meets			; SS's 64 KiB apart from CS:0000 to the RETF
	bcs	st_decline

	; the descriptor (DS), read after the pushes
	move.w	-5(a2,d4.w),d6		; [SP+4]
	cmp.w	#$fff4,d6
	bhi	st_decline		; the descriptor past DS's 64 KiB
	moveq	#0,d0
	move.w	d6,d0
	add.l	L_DS16(sp),d0
	move.l	d0,d1
	add.l	#12,d1
	moveq	#0,d3
	move.w	L_SP(sp),d3
	add.l	L_SS16(sp),d3
	move.l	d3,d2
	sub.l	#16,d2
	bsr	meets			; the descriptor apart from SS:SP-16 to SP
	bcs	st_decline
	eori.w	#$7fff,d6
	move.w	-1(a3,d6.w),d0		; the segment
	cmp.w	#$d001,d0
	bcc	st_decline
	move.w	d0,L_SEG(sp)
	moveq	#0,d1
	move.w	d0,d1
	lsl.l	#4,d1
	move.l	d1,L_ES16(sp)
	move.w	-3(a3,d6.w),L_TAB(sp)
	move.w	-5(a3,d6.w),d0		; x0
	move.w	d0,L_X0(sp)
	move.w	-9(a3,d6.w),d1		; x1
	addq.w	#1,d1
	sub.w	d0,d1
	move.w	d1,L_W(sp)
	move.w	-7(a3,d6.w),d0		; y0
	move.w	-11(a3,d6.w),d1		; y1
	addq.w	#1,d1
	sub.w	d0,d1
	move.w	d1,L_H(sp)
	add.w	d0,d0
	move.w	d0,L_Y02(sp)
	move.w	-9(a2,d4.w),d0		; [SP+8]: the colour
	and.w	#$ff,d0
	move.w	d0,d1
	lsl.w	#8,d1
	or.w	d1,d0
	move.w	d0,L_AX(sp)
	move.w	-7(a2,d4.w),L_N(sp)	; [SP+6]: the passes
	beq	.go

	tst.w	L_W(sp)
	beq	st_decline		; 65536 pixels a row
	tst.w	L_H(sp)
	beq	st_decline		; 65536 rows
	moveq	#-1,d0
	move.l	d0,L_TLO(sp)
	move.l	d0,L_RLO(sp)
	clr.l	L_THI(sp)
	clr.l	L_RHI(sp)
	move.w	L_Y02(sp),d5		; DX
	move.w	L_H(sp),d2
	subq.w	#1,d2
.pre:	move.w	d5,d6
	add.w	L_TAB(sp),d6		; the row word's offset
	cmp.w	#$ffff,d6
	beq	st_decline		; the row word at SS:FFFFh
	moveq	#0,d0
	move.w	d6,d0
	add.l	L_SS16(sp),d0
	cmp.l	L_RLO(sp),d0
	bcc.s	.p1
	move.l	d0,L_RLO(sp)
.p1:	addq.l	#2,d0
	cmp.l	L_RHI(sp),d0
	bls.s	.p2
	move.l	d0,L_RHI(sp)
.p2:	eori.w	#$7fff,d6
	move.w	-1(a2,d6.w),d6
	add.w	L_X0(sp),d6		; DI
	moveq	#0,d0
	move.w	d6,d0
	moveq	#0,d1
	move.w	L_W(sp),d1
	add.l	d1,d0
	cmp.l	#$10000,d0
	bhi	st_decline		; the row past DI's 64 KiB
	add.l	L_ES16(sp),d0
	cmp.l	L_THI(sp),d0
	bls.s	.p3
	move.l	d0,L_THI(sp)
.p3:	sub.l	d1,d0
	cmp.l	L_TLO(sp),d0
	bcc.s	.p4
	move.l	d0,L_TLO(sp)
.p4:	addq.w	#2,d5
	dbf	d2,.pre

	moveq	#0,d2
	move.w	L_SP(sp),d2
	add.l	L_SS16(sp),d2
	move.l	d2,d3
	sub.l	#24,d2
	add.l	#10,d3
	move.l	L_RLO(sp),d0
	move.l	L_RHI(sp),d1
	bsr	meets			; the row words apart from SS:SP-24 to SP+10
	bcs	st_decline
	move.l	L_TLO(sp),d0
	move.l	L_THI(sp),d1
	bsr	meets			; the targets apart from SS:SP-24 to SP+10
	bcs	st_decline
	move.l	L_RLO(sp),d2
	move.l	L_RHI(sp),d3
	bsr	meets			; ... from the row words
	bcs	st_decline
	move.l	L_CS16(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr	meets			; ... from CS:0000 to the RETF
	bcs	st_decline

.go:	; the pushes and the locals: BP, the width, the height, x0, 2y0, SI, DI, DS
	move.w	d4,d7
	move.l	LOC+20(sp),d6		; d5: BP xor 7FFFh
	eori.w	#$7fff,d6
	move.w	d6,1(a2,d7.w)		; SS:SP-2
	move.w	L_W(sp),3(a2,d7.w)	; [bp-2]
	move.w	L_H(sp),5(a2,d7.w)	; [bp-4]
	move.w	L_X0(sp),7(a2,d7.w)	; [bp-6]
	move.w	L_Y02(sp),9(a2,d7.w)	; [bp-8]
	move.w	LOC+32+2(sp),11(a2,d7.w)	; SI (a4)
	move.w	LOC+36+2(sp),13(a2,d7.w)	; DI (a5)
	move.w	G_DS(a6),15(a2,d7.w)
	moveq	#0,d1
	move.w	L_H(sp),d1		; CX with no passes
	move.w	#$04,G_FL(a6)		; CMP [bp+8], 0: ZF
	tst.w	L_N(sp)
	beq	.done

	lea	-$7fff(a6),a1
	suba.l	L_CS16(sp),a1		; CS's base
	lea	-$fffff(a6),a3		; the ROM's byte at SI is (a3 + ~SI)
	moveq	#0,d3
	move.b	L_AX+1(sp),d3		; the colour
.pass:	move.w	d4,d7
	move.w	L_H(sp),17(a2,d7.w)	; SS:SP-18: PUSH [bp-4]
	move.w	L_AX(sp),19(a2,d7.w)	; PUSH AX
	move.w	L_TAB(sp),21(a2,d7.w)	; PUSH BX
	move.w	L_Y02(sp),23(a2,d7.w)	; PUSH DX
	move.l	$7ffe-V_HI(a1),d0	; the seed: CS:[74C4h] then [74C2h]
	move.l	d0,d6
	add.l	d0,d0
	add.l	d6,d0
	swap	d6
	clr.w	d6
	add.l	d6,d0			; times 3, plus its low word in the high word
	move.l	d0,$7ffe-V_HI(a1)
	swap	d0
	not.w	d0
	and.l	#$ffff,d0		; ~SI
	move.w	L_Y02(sp),d5		; DX
	move.w	L_H(sp),L_R(sp)
.row:	move.w	d5,d6
	add.w	L_TAB(sp),d6
	eori.w	#$7fff,d6
	move.w	-1(a2,d6.w),d6
	add.w	L_X0(sp),d6		; DI
	moveq	#0,d7
	move.w	d6,d7
	move.w	d6,d1
	not.w	d1			; ~DI
	lea	1(a6),a0
	suba.l	L_ES16(sp),a0
	suba.l	d7,a0			; the target's byte at DI is -1(a0)
	add.l	L_ES16(sp),d7
	movea.l	d7,a4			; the row's first target byte (linear)
	move.w	L_W(sp),d6
	subq.w	#1,d6
.px:	btst	#0,(a3,d0.l)		; LODSB from F000:SI
	sne	d7
	and.b	d3,d7
	move.b	d7,-(a0)		; STOSB
	add.w	d1,d0			; SI + 1 + DI
	subq.w	#1,d1
	dbf	d6,.px
	move.b	d7,L_AX+1(sp)		; AL
	move.l	a4,d6
	bsr	st_mark
	addq.w	#2,d5
	scs	L_CF(sp)
	subq.w	#1,L_R(sp)
	bne	.row
	subq.w	#1,L_N(sp)
	bne	.pass
	clr.w	-7(a2,d4.w)		; [bp+8]: 0
	moveq	#0,d1			; CX
	tst.b	L_CF(sp)
	beq.s	.done
	move.w	#$05,G_FL(a6)		; DEC [bp+8]: ZF, and CF from the last ADD DX, 2

.done:	clr.b	G_PF(a6)		; PF: 0's
	clr.b	G_AF(a6)
	move.w	L_Y02(sp),d2		; DX
	move.w	L_TAB(sp),d3		; BX
	move.w	L_AX(sp),d0		; AX
	moveq	#0,d7
	move.w	L_SEG(sp),d7
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	lea	LOC+16(sp),sp
	movem.l	(sp)+,d4-d5/a1/a3-a5	; SP, BP, DS, SI, DI as they were (popped)
	lea	-$7fff(a6),a1
	suba.l	d7,a1			; ES's base
	moveq	#1,d7
	rts
