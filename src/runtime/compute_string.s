; Native compute rows (annotations/hle.csv kind compute; docs/native-compute.md) for the
; game's C library string routines, on the generated state-block equates. Owner
; authorization 2026-12-02 (open-work 37). Each starts at the routine's PUSH BP and
; ends before its POPF (strchr, strcpy: a continuation endpoint, as a row admits no
; POPF; the POPF, the pops and the RETF stay generated) or before its RETF (strlen),
; with the original's Pascal arguments (the callee pops them):
;
; rt_hle_strchr (WC2.EXE+56EF0, 56EF:0000): strchr(s far, c) ([bp+6] c, [bp+8] s):
;   PUSH BP, DI, PUSHF; CLD; AX = c with AH 0; LES DI, s; SCASB until AL matches
;   (DEC DI; DX:AX = ES:DI) or the byte is 0 (DX:AX = 0, DI past it), so c = 0
;   finds the end. Left at the POPF: AX, DX, DI, ES (s's segment), DF clear, SP and BP
;   as the pushes leave them.
; rt_hle_strlen (WC2.EXE+56F90, 56F9:0000): strlen(s far) ([bp+6] s): PUSH BP, DI;
;   CLD; LES CX, s; SCASB for 0 from DI = CX; SUB DI, CX; MOV AX, DI; DEC AX; POP DI,
;   POP BP. Left: AX the length, CX s's offset, ES s's segment, DF clear, CF from the
;   SUB and OF SF ZF AF PF from the DEC.
; rt_hle_strcpy (WC2.EXE+56F60, 56F6:0000): strcpy(src far, dst far) ([bp+6] src,
;   [bp+0Ah] dst): PUSH BP, SI, DI, DS, PUSHF; CLD; LES DI, dst; LDS SI, src;
;   BX = SI, DX = DS; LODSB, STOSB until the 0 is copied; AX = BX. Left at the POPF:
;   AX = BX = src's offset, DX and DS src's segment, ES dst's segment, SI and DI past
;   the 0, DF clear, SP and BP as the pushes leave them.
;
; The bytes go as the generated code moves them: a segment below D001h is read and
; written at its plain base, each offset wrapping at 64 KiB. Declined (d7 = 0) before
; any write: TF set; a string's segment at D001h or above (the generated code's EMS
; guard or segment exposure there); for strcpy also SP below 10, a string past its
; segment's end, the copy meeting its source (the result would depend on the order),
; or the source meeting the five stack words (the pushes come before the reads).
; Otherwise the stack words are written as the pushes write them and d7 = 1 (the
; endpoint, or strlen's RETF).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. The word at SS:SP + k is
; -1(a2, d4 - k).

	include	"equates.i"

	xdef	rt_hle_strchr
	xdef	rt_hle_strlen
	xdef	rt_hle_strcpy

; d7.w := the FLAGS word PUSHF stores (the generated __flags_word: bit 1 set, PF the
; even parity of G_PF, CF OF ZF SF from G_FL's CCR image, AF bit 4 of G_AF, TF IF DF,
; bits 12-15 from G_FX); d6 kept.
str_flags:
	move.l	d6,-(sp)
	moveq	#0,d7
	move.b	G_PF(a6),d7
	move.b	d7,d6
	lsr.b	#4,d6
	eor.b	d6,d7
	move.b	d7,d6
	lsr.b	#2,d6
	eor.b	d6,d7
	move.b	d7,d6
	lsr.b	#1,d6
	eor.b	d6,d7			; bit 0: odd parity
	not.b	d7
	and.w	#1,d7
	lsl.w	#2,d7			; PF
	or.w	#2,d7
	move.b	G_FL+1(a6),d6
	btst	#0,d6
	beq.s	.1
	or.w	#$001,d7		; CF (C)
.1:	btst	#1,d6
	beq.s	.2
	or.w	#$800,d7		; OF (V)
.2:	btst	#2,d6
	beq.s	.3
	or.w	#$040,d7		; ZF (Z)
.3:	btst	#3,d6
	beq.s	.4
	or.w	#$080,d7		; SF (N)
.4:	move.b	G_AF(a6),d6
	and.w	#$10,d6
	or.w	d6,d7			; AF
	tst.b	G_TF(a6)
	beq.s	.5
	or.w	#$100,d7
.5:	tst.b	G_IF(a6)
	beq.s	.6
	or.w	#$200,d7
.6:	tst.b	G_DF(a6)
	beq.s	.7
	or.w	#$400,d7
.7:	or.w	G_FX(a6),d7
	move.l	(sp)+,d6
	rts

str_decline:
	moveq	#0,d7
	rts

; ES := d6.w (below D001h), a1 its base
str_es:
	and.l	#$ffff,d6
	move.w	d6,G_ES(a6)
	lsl.l	#4,d6
	lea	-$7fff(a6),a1
	suba.l	d6,a1
	rts

rt_hle_strchr:
	tst.b	G_TF(a6)
	bne	str_decline
	move.w	d4,d7
	subq.w	#8,d7
	move.w	-1(a2,d7.w),d6		; [bp+0Ah]: s's segment
	cmp.w	#$d001,d6
	bcc	str_decline
	move.l	d1,-(sp)
	bsr	str_es
	move.w	d5,d7
	eori.w	#$7fff,d7
	move.w	d4,d6
	addq.w	#2,d6
	move.w	d7,-1(a2,d6.w)		; PUSH BP
	addq.w	#2,d6
	move.w	a5,-1(a2,d6.w)		; PUSH DI
	addq.w	#2,d6
	bsr	str_flags
	move.w	d7,-1(a2,d6.w)		; PUSHF
	move.w	d4,d7
	subq.w	#4,d7
	move.w	-1(a2,d7.w),d0		; [bp+6]: c (AH 0 the terminator: tested directly; AX is set at
					; either exit)
	move.w	d4,d7
	subq.w	#6,d7
	move.w	#$7fff,d6
	sub.w	-1(a2,d7.w),d6		; d6.w = 7FFFh - DI: ES:DI's byte is 0(a1,d6.w)
.scan:	move.b	0(a1,d6.w),d1
	subq.w	#1,d6			; SCASB's DI + 1, wrapping
	cmp.b	d1,d0
	beq.s	.found
	tst.b	d1
	bne.s	.scan
	move.w	#$7fff,d7
	sub.w	d6,d7
	movea.w	d7,a5			; DI past the 0
	moveq	#0,d0
	moveq	#0,d2
	bra.s	.done
.found:	move.w	#$7ffe,d0
	sub.w	d6,d0			; DEC DI; MOV AX, DI
	movea.w	d0,a5
	move.w	G_ES(a6),d2		; MOV DX, ES
.done:	move.l	(sp)+,d1
	clr.b	G_DF(a6)		; CLD
	addq.w	#6,d4			; SP - 6
	move.w	d4,d5
	subq.w	#4,d5
	moveq	#1,d7
	rts

rt_hle_strlen:
	tst.b	G_TF(a6)
	bne	str_decline
	move.w	d4,d7
	subq.w	#6,d7
	move.w	-1(a2,d7.w),d6		; [bp+8]: s's segment
	cmp.w	#$d001,d6
	bcc	str_decline
	bsr	str_es
	move.w	d5,d7
	eori.w	#$7fff,d7
	move.w	d4,d6
	addq.w	#2,d6
	move.w	d7,-1(a2,d6.w)		; PUSH BP
	addq.w	#2,d6
	move.w	a5,-1(a2,d6.w)		; PUSH DI
	clr.b	G_DF(a6)		; CLD
	move.w	d4,d7
	subq.w	#4,d7
	move.w	-1(a2,d7.w),d1		; [bp+6]: CX = s's offset
	move.w	#$7fff,d6
	sub.w	d1,d6
.scan:	move.b	0(a1,d6.w),d7
	subq.w	#1,d6			; SCASB's DI + 1, wrapping
	tst.b	d7
	bne.s	.scan
	move.w	#$7fff,d0
	sub.w	d6,d0			; DI past the 0
	sub.w	d1,d0			; SUB DI, CX
	move.w	ccr,G_FL(a6)
	move.b	d0,G_AF(a6)		; MOV AX, DI; DEC AX as the generated code
	eor.b	#1,G_AF(a6)
	subq.w	#1,d0
	move.w	ccr,d7
	and.b	#$e,d7
	and.b	#$f1,G_FL+1(a6)
	or.b	d7,G_FL+1(a6)
	move.b	d0,G_PF(a6)
	eor.b	d0,G_AF(a6)
	moveq	#1,d7
	rts

; strcpy's frame on the native stack
C_SRC	equ	0			; linear src
C_DST	equ	4			; linear dst
C_N	equ	8			; bytes copied, the 0 included
C_ARGS	equ	12			; the arguments as LES and LDS read them (the copy may
					; overwrite them): dst's segment, offset, src's segment, offset
C_LOC	equ	20

rt_hle_strcpy:
	tst.b	G_TF(a6)
	bne	str_decline
	move.w	d4,d7
	eori.w	#$7fff,d7
	cmp.w	#10,d7
	bcs	str_decline		; the pushes would wrap SS:0
	move.w	d4,d7
	sub.w	#10,d7
	cmp.w	#$d001,-1(a2,d7.w)	; [bp+0Ch]: dst's segment
	bcc	str_decline
	addq.w	#4,d7
	cmp.w	#$d001,-1(a2,d7.w)	; [bp+8]: src's segment
	bcc	str_decline
	movem.l	d1/d3/a0/a4,-(sp)
	lea	-C_LOC(sp),sp
	; src: its length, the 0 included, within its segment
	moveq	#0,d6
	move.w	-1(a2,d7.w),d6
	lsl.l	#4,d6
	addq.w	#2,d7
	moveq	#0,d1
	move.w	-1(a2,d7.w),d1		; [bp+6]: src's offset
	add.l	d1,d6
	move.l	d6,C_SRC(sp)
	movea.l	a6,a0
	suba.l	d6,a0			; src's first byte
	move.l	#$10000,d3
	sub.l	d1,d3			; bytes to the segment's end
	moveq	#0,d6
.len:	addq.l	#1,d6
	cmp.l	d3,d6
	bhi	.no			; no 0 before the segment's end
	tst.b	(a0)
	subq.l	#1,a0
	bne.s	.len
	move.l	d6,C_N(sp)
	; dst: the copy within its segment
	move.w	d4,d7
	sub.w	#10,d7
	moveq	#0,d1
	move.w	-1(a2,d7.w),d1
	lsl.l	#4,d1
	addq.w	#2,d7
	moveq	#0,d3
	move.w	-1(a2,d7.w),d3		; [bp+0Ah]: dst's offset
	add.l	d3,d1
	move.l	d1,C_DST(sp)
	add.l	d6,d3
	cmp.l	#$10000,d3
	bhi	.no
	; the copy [dst, dst + n) does not meet [src, src + n), nor src the stack words
	; (the pushes come before the reads); the generated pops read what the copy left
	move.l	C_DST(sp),d1
	move.l	C_SRC(sp),d3
	move.l	d6,d7
	bsr	str_meet
	bcs	.no
	move.w	d4,d7
	eori.w	#$7fff,d7
	moveq	#0,d3
	move.w	d7,d3
	sub.l	#10,d3
	moveq	#0,d7
	move.w	G_SS(a6),d7
	lsl.l	#4,d7
	add.l	d7,d3			; linear SS:SP - 10
	move.l	C_SRC(sp),d1
	moveq	#10,d7
	bsr	str_meet		; src
	bcs	.no
	move.w	d4,d7
	sub.w	#10,d7
	lea	C_ARGS(sp),a0
	moveq	#3,d6
.arg:	move.w	-1(a2,d7.w),(a0)+	; [bp+0Ch], [bp+0Ah], [bp+8], [bp+6]
	addq.w	#2,d7
	dbra	d6,.arg
	; the pushes
	move.w	d5,d7
	eori.w	#$7fff,d7
	move.w	d4,d6
	addq.w	#2,d6
	move.w	d7,-1(a2,d6.w)		; PUSH BP
	addq.w	#2,d6
	move.w	a4,-1(a2,d6.w)		; PUSH SI
	addq.w	#2,d6
	move.w	a5,-1(a2,d6.w)		; PUSH DI
	addq.w	#2,d6
	move.w	G_DS(a6),-1(a2,d6.w)	; PUSH DS
	addq.w	#2,d6
	bsr	str_flags
	move.w	d7,-1(a2,d6.w)		; PUSHF
	; the copy (disjoint from its source: any order is the original's)
	movea.l	a6,a0
	suba.l	C_SRC(sp),a0
	addq.l	#1,a0
	movea.l	a6,a4
	suba.l	C_DST(sp),a4
	addq.l	#1,a4
	move.l	C_N(sp),d6
.copy:	move.b	-(a0),-(a4)
	subq.l	#1,d6
	bne.s	.copy
	; the registers at the POPF
	move.w	C_ARGS(sp),d6		; ES = dst's segment
	bsr	str_es
	move.w	C_ARGS+2(sp),d6
	add.w	C_N+2(sp),d6
	movea.w	d6,a5			; DI past the 0
	moveq	#0,d6
	move.w	C_ARGS+4(sp),d6		; DS = DX = src's segment
	move.w	d6,d2
	move.w	d6,G_DS(a6)
	lsl.l	#4,d6
	lea	-$7fff(a6),a3
	suba.l	d6,a3
	move.w	C_ARGS+6(sp),d0		; AX = BX = src's offset
	move.w	d0,d6
	add.w	C_N+2(sp),d6		; SI past the 0
	lea	C_LOC(sp),sp
	movem.l	(sp)+,d1/d3/a0/a4
	movea.w	d6,a4
	move.w	d0,d3
	clr.b	G_DF(a6)		; CLD
	add.w	#10,d4			; SP - 10
	move.w	d4,d5
	subq.w	#8,d5			; BP = SP + 8
	moveq	#1,d7
	rts
.no:	lea	C_LOC(sp),sp
	movem.l	(sp)+,d1/d3/a0/a4
	bra	str_decline

; carry set when [d1, d1 + d6) meets [d3, d3 + d7); d3, d7 changed
str_meet:
	add.l	d3,d7			; the other's end
	cmp.l	d7,d1
	bcc.s	.clear			; it ends at or before d1
	move.l	d1,d7
	add.l	d6,d7
	cmp.l	d7,d3
	bcc.s	.clear			; it starts at or past d1 + d6
	ori	#1,ccr
	rts
.clear:	andi	#$fe,ccr
	rts
