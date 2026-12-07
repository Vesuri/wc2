; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-07 (design.md D28).
;
; rt_hle_glyph: TM.DRV's glyph draw (0000:2BFB, TM.DRV+02C07; the HUD's and the screens'
; text), from its entry to the RETF (+02D20). Its inputs: AL the glyph, CX the rows, DX
; the width, BX a near pointer in DS to the text state (+0 a near pointer in DS to the
; target's descriptor: +0 its segment, +2 its row table's offset in DS, +8 its x limit;
; +2 x; +6 the font's far pointer; +0Ah, +0Bh two colours), SI the first row's offset in
; the row table. The original: returns at once when CS:[0] is set, else CS:[0] = 1;
; CS:[2BEFh] CX, [2BF1h] DX, [2BF3h] BX, [2BF5h] DS, [2BF7h] SI
;
; DX = the descriptor's row table, CS:[2BF9h] its segment; the font's header bytes +2
; and +3 against the colours: both equal, each row copied (REP MOVSW, MOVSB; only AX
; pushed, the table untouched, BP the glyph); else the remap table CS:[2AEFh + font[2]]
; = the first colour, [2AEFh + font[3]] the second, the two indices pushed; per row DI =
; the row table's word at DX + CS:[2BF7h], plus x, the width's bytes from the glyph
; (font + the word at font + 104h/204h + the glyph, packed rows: SI runs on) each
; remapped through CS:[2AEFh], FFh not stored; CS:[2BF7h] + 2, CS:[2BEFh] - 1 until 0;
; the two entries set back to their own index (popped); x + the width, kept at or below
; the limit (signed); CS:[0] = 0. Left at the RETF: AX the limit, CX 0, DX the row
; table, SI the descriptor, DI past the last row's pixels, BP the last glyph byte
; remapped from (the glyph for the copy or no bytes), ES the target's segment, SS:SP-2
; and -4 the indices (the copy: SP-2 the glyph); CF from the limit's compare, OF SF ZF
; AF PF from the DEC of CS:[0] to 0.
;
; Here: the rows remapped and stored in a register loop, the remap table read where it
; is (the two entries written and restored as the original does), one rt_vram_mark per
; row where it meets the frame (D9); CS:[0] and the variables as the original leaves
; them (CS:[0]'s 1 unseen: no read meets TM.DRV, no interrupt comes in a native).
; Declined (d7 = 0) before any write: TF or DF set; CS:[0] set (the generated return);
; no rows (CX 0 is 10000h); DS, SS, the target's or the font's segment at D001h or
; above; SP below 4; the text state, the descriptor or the row table's words past their
; 64 KiB; the glyph's bytes past SI's 64 KiB; a row past DI's 64 KiB; a read (the text
; state, the descriptor, the font's four header bytes, the row table's words, the
; glyph's bytes) meeting CS:0000 to the RETF (the variables and the remap table) or the
; stack words written (SS:SP-4 to SP)
;
; the stack words meeting CS:0000 to the RETF; the target's bytes meeting a read, the
; stack words or CS:0000 to the RETF.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. The word at seg:off is
; -1(base, (off xor 7FFFh).w), the byte (base, (off xor 7FFFh).w).

	include	"equates.i"

	xdef	rt_hle_glyph
	xref	rt_vram_mark

CS_END	equ	$2d15			; CS:0000 to the RETF (TM.DRV+02D20)
TABLE	equ	$2aef			; the remap table, CS:2AEFh
V_ROWS	equ	$2bef			; the variables CS:[2BEFh] to [2BFAh]
V_WID	equ	$2bf1
V_BX	equ	$2bf3
V_DS	equ	$2bf5
V_SI	equ	$2bf7
V_SEG	equ	$2bf9
FRAME	equ	$a0000			; the mode 13h frame: 64000 bytes
FRAME_N	equ	64000
NREG	equ	8			; the reads' regions

; the native frame
L_REG	equ	0			; NREG (lo, hi), linear, ends exclusive
L_CS16	equ	L_REG+8*NREG		; CS * 16
L_SS16	equ	L_CS16+4
L_DS16	equ	L_CS16+8
L_TS16	equ	L_CS16+12		; the target's segment * 16
L_FS16	equ	L_CS16+16		; the font's
L_ROWS	equ	L_CS16+20		; .w CX
L_WID	equ	L_CS16+22		; .w DX at entry
L_TAB	equ	L_CS16+24		; .w the row table (the descriptor's +2)
L_SEG	equ	L_CS16+26		; .w the target's segment
L_DESC	equ	L_CS16+28		; .w the descriptor
L_X	equ	L_CS16+30		; .w x
L_FOFF	equ	L_CS16+32		; .w the font's offset
L_SRC	equ	L_CS16+34		; .w the glyph's first byte (in the font's segment)
L_I2	equ	L_CS16+36		; .w font[2]
L_I3	equ	L_CS16+38		; .w font[3]
L_C2	equ	L_CS16+40		; .b the first colour
L_C3	equ	L_CS16+41		; .b the second
L_LDI	equ	L_CS16+42		; .w DI at the last row's start
L_BP	equ	L_CS16+44		; .w BP at the RETF
L_COPY	equ	L_CS16+46		; .b set: the copy (both colours the font's)
LOC	equ	L_CS16+48
SAVED	equ	40			; d0-d5/a1/a3-a5
S_D0	equ	LOC
S_D3	equ	LOC+12
S_D4	equ	LOC+16
S_A4	equ	LOC+32

; carry set when [d0, d1) and [d2, d3) share a byte (linear, ends exclusive)
meets:	cmp.l	d3,d0
	bcc.s	.x
	cmp.l	d1,d2
.x:	rts

; carry set when [d0, d1) meets CS:0000 to the RETF or the stack words written
; (SS:SP-4 to SP); d2 d3 clobbered; called from the frame (its offsets + 4)
hazard:	move.l	L_CS16+4(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr.s	meets
	bcs.s	.x
	moveq	#0,d3
	move.w	S_D4+2+4(sp),d3
	eori.w	#$7fff,d3		; SP
	add.l	L_SS16+4(sp),d3
	move.l	d3,d2
	subq.l	#4,d2
	bra.s	meets
.x:	rts

; d0 = the region [L, L + d1) of the font's byte at the offset d0.w into (a4)+
fbyte:	and.l	#$ffff,d0
	add.l	L_FS16+4(sp),d0
	move.l	d0,(a4)+
	add.l	d1,d0
	move.l	d0,(a4)+
	rts

; the marks for the row [d6, d6 + d1.w) where it meets the frame; d6 d7 a0 clobbered
gl_mark:
	cmp.l	#FRAME+FRAME_N,d6
	bcc.s	.x
	moveq	#0,d7
	move.w	d1,d7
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

gl_decline:
	lea	LOC(sp),sp
	movem.l	(sp)+,d0-d5/a1/a3-a5
gl_no:	moveq	#0,d7
	rts

rt_hle_glyph:
	tst.b	G_TF(a6)
	bne	gl_no
	tst.b	G_DF(a6)
	bne	gl_no
	tst.w	d1
	beq	gl_no			; no rows: 10000h
	movem.l	d0-d5/a1/a3-a5,-(sp)
	lea	-LOC(sp),sp
	move.w	d1,L_ROWS(sp)
	move.w	d2,L_WID(sp)
	and.l	#$ffff,d6
	lsl.l	#4,d6
	move.l	d6,L_CS16(sp)
	lea	-$7fff(a6),a0
	suba.l	d6,a0			; CS's base
	tst.w	$7ffe(a0)		; CS:[0] set: the generated RETF
	bne	gl_decline
	moveq	#0,d7
	move.w	G_SS(a6),d7
	cmp.w	#$d001,d7
	bcc	gl_decline
	lsl.l	#4,d7
	move.l	d7,L_SS16(sp)
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$d001,d7
	bcc	gl_decline
	lsl.l	#4,d7
	move.l	d7,L_DS16(sp)
	move.w	d4,d7
	eori.w	#$7fff,d7
	cmp.w	#4,d7
	bcs	gl_decline		; SP below 4
	cmp.w	#$fff4,d3
	bhi	gl_decline		; the text state's 12 bytes past DS's 64 KiB
	move.w	d3,d6
	eori.w	#$7fff,d6
	move.w	-1(a3,d6.w),d7		; [BX]: the descriptor
	cmp.w	#$fff6,d7
	bhi	gl_decline		; its 10 bytes past DS's 64 KiB
	move.w	d7,L_DESC(sp)
	move.w	-3(a3,d6.w),L_X(sp)	; [BX+2]
	move.w	-7(a3,d6.w),L_FOFF(sp)	; [BX+6]
	move.b	-10(a3,d6.w),L_C2(sp)	; [BX+0Ah]
	move.b	-11(a3,d6.w),L_C3(sp)	; [BX+0Bh]
	moveq	#0,d0
	move.w	-9(a3,d6.w),d0		; [BX+8]: the font's segment
	cmp.w	#$d001,d0
	bcc	gl_decline
	lsl.l	#4,d0
	move.l	d0,L_FS16(sp)
	move.w	L_DESC(sp),d6
	eori.w	#$7fff,d6
	moveq	#0,d0
	move.w	-1(a3,d6.w),d0		; the target's segment
	cmp.w	#$d001,d0
	bcc	gl_decline
	move.w	d0,L_SEG(sp)
	lsl.l	#4,d0
	move.l	d0,L_TS16(sp)
	move.w	-3(a3,d6.w),L_TAB(sp)	; its row table

	; the font's header bytes: font[2], font[3], the glyph's offset at +104h/+204h
	movea.l	a6,a0
	suba.l	L_FS16(sp),a0
	suba.w	#$7fff,a0		; the font's base
	moveq	#0,d1
	move.w	L_FOFF(sp),d6
	addq.w	#2,d6
	eori.w	#$7fff,d6
	move.b	(a0,d6.w),d1
	move.w	d1,L_I2(sp)
	moveq	#0,d2
	move.w	L_FOFF(sp),d6
	addq.w	#3,d6
	eori.w	#$7fff,d6
	move.b	(a0,d6.w),d2
	move.w	d2,L_I3(sp)
	sf	L_COPY(sp)
	cmp.b	L_C2(sp),d1
	bne.s	.glyph
	cmp.b	L_C3(sp),d2
	bne.s	.glyph
	st	L_COPY(sp)		; the copy
.glyph:	moveq	#0,d5
	move.b	S_D0+3(sp),d5		; the glyph (AH cleared)
	move.w	L_FOFF(sp),d6
	add.w	d5,d6
	add.w	#$104,d6
	eori.w	#$7fff,d6
	moveq	#0,d7
	move.b	(a0,d6.w),d7		; the offset's low byte
	move.w	L_FOFF(sp),d6
	add.w	d5,d6
	add.w	#$204,d6
	eori.w	#$7fff,d6
	move.b	(a0,d6.w),d6
	lsl.w	#8,d6
	move.b	d7,d6			; and high
	add.w	L_FOFF(sp),d6		; SI: the glyph's first byte
	move.w	d6,L_SRC(sp)

	; the reads' regions
	lea	L_REG(sp),a4
	moveq	#0,d0
	move.w	d3,d0
	add.l	L_DS16(sp),d0
	move.l	d0,(a4)+
	add.l	#12,d0
	move.l	d0,(a4)+		; the text state
	moveq	#0,d0
	move.w	L_DESC(sp),d0
	add.l	L_DS16(sp),d0
	move.l	d0,(a4)+
	add.l	#10,d0
	move.l	d0,(a4)+		; the descriptor
	moveq	#1,d1
	move.w	L_FOFF(sp),d0
	addq.w	#2,d0
	bsr	fbyte			; font[2]
	move.w	L_FOFF(sp),d0
	addq.w	#3,d0
	bsr	fbyte			; font[3]
	move.w	L_FOFF(sp),d0
	add.w	d5,d0
	add.w	#$104,d0
	bsr	fbyte			; the offset's low byte
	move.w	L_FOFF(sp),d0
	add.w	d5,d0
	add.w	#$204,d0
	bsr	fbyte			; and high
	moveq	#0,d0
	move.w	L_ROWS(sp),d0
	mulu.w	L_WID(sp),d0
	move.l	d0,d1			; the glyph's bytes
	moveq	#0,d7
	move.w	L_SRC(sp),d7
	add.l	d1,d7
	cmp.l	#$10000,d7
	bhi	gl_decline		; past SI's 64 KiB
	move.w	L_SRC(sp),d0
	bsr	fbyte			; the glyph's bytes
	moveq	#0,d1
	move.w	L_ROWS(sp),d1
	add.l	d1,d1
	moveq	#0,d0
	move.w	L_TAB(sp),d0
	add.w	S_A4+2(sp),d0		; the first row's word: the table + SI
	move.l	d0,d7
	add.l	d1,d7
	cmp.l	#$10000,d7
	bhi	gl_decline		; the row words past DS's 64 KiB
	add.l	L_DS16(sp),d0
	move.l	d0,(a4)+
	add.l	d1,d0
	move.l	d0,(a4)+		; the row table's words

	; the reads apart from CS:0000 to the RETF and the stack words
	lea	L_REG(sp),a4
	moveq	#NREG-1,d5
.reads:	move.l	(a4)+,d0
	move.l	(a4)+,d1
	bsr	hazard
	bcs	gl_decline
	dbf	d5,.reads
	moveq	#0,d1
	move.w	S_D4+2(sp),d1
	eori.w	#$7fff,d1		; SP
	add.l	L_SS16(sp),d1
	move.l	d1,d0
	subq.l	#4,d0
	move.l	L_CS16(sp),d2
	move.l	d2,d3
	add.l	#CS_END,d3
	bsr	meets			; the stack words apart from CS:0000 to the RETF
	bcs	gl_decline

	; the rows within DI's 64 KiB; the target's lowest and highest
	moveq	#-1,d2			; the lowest row
	moveq	#0,d3			; and highest
	moveq	#0,d1
	move.w	L_WID(sp),d1
	move.w	L_TAB(sp),d5
	add.w	S_A4+2(sp),d5
	eori.w	#$7fff,d5		; the row's word
	move.w	L_ROWS(sp),d0
.pre:	moveq	#0,d7
	move.w	-1(a3,d5.w),d7
	add.w	L_X(sp),d7		; DI
	move.w	d7,L_LDI(sp)
	move.l	d7,d6
	add.l	d1,d6
	cmp.l	#$10000,d6
	bhi	gl_decline		; past DI's 64 KiB
	add.l	L_TS16(sp),d7
	cmp.l	d2,d7
	bcc.s	.p1
	move.l	d7,d2
.p1:	cmp.l	d3,d7
	bls.s	.p2
	move.l	d7,d3
.p2:	subq.w	#2,d5
	subq.w	#1,d0
	bne.s	.pre
	tst.l	d1
	beq.s	.go			; no bytes: nothing stored
	add.l	d1,d3
	move.l	d2,d0
	move.l	d3,d1
	bsr	hazard			; the target apart from CS:0000 to the RETF and the stack words
	bcs	gl_decline
	lea	L_REG(sp),a4
	moveq	#NREG-1,d5
.dst:	move.l	(a4)+,d2
	move.l	(a4)+,d3
	bsr	meets			; ... and from every read
	bcs	gl_decline
	dbf	d5,.dst

.go:	lea	-$7fff(a6),a0
	suba.l	L_CS16(sp),a0		; CS's base
	move.w	L_WID(sp),$7ffe-V_WID(a0)
	move.w	S_D3+2(sp),$7ffe-V_BX(a0)
	move.w	G_DS(a6),$7ffe-V_DS(a0)
	move.w	L_SEG(sp),$7ffe-V_SEG(a0)
	move.w	S_D4+2(sp),d7
	tst.b	L_COPY(sp)
	beq.s	.rm
	moveq	#0,d6
	move.b	S_D0+3(sp),d6
	move.w	d6,1(a2,d7.w)		; the copy: SS:SP-2 the glyph (PUSH AX)
	bra.s	.tabled
.rm:	move.w	L_I2(sp),1(a2,d7.w)	; the two indices pushed: SS:SP-2 font[2], SP-4 font[3]
	move.w	L_I3(sp),3(a2,d7.w)
	lea	$7fff-TABLE(a0),a0	; the remap table's entry 0; entry i at -i(a0)
	move.w	L_I2(sp),d7
	neg.w	d7
	move.b	L_C2(sp),(a0,d7.w)
	move.w	L_I3(sp),d7
	neg.w	d7
	move.b	L_C3(sp),(a0,d7.w)
	lea	-255(a0),a0		; entry i at (a0, 255 - i)
.tabled:

	lea	1(a6),a4
	suba.l	L_FS16(sp),a4
	moveq	#0,d7
	move.w	L_SRC(sp),d7
	suba.l	d7,a4			; the glyph's next byte at -1(a4)
	lea	1(a6),a5
	suba.l	L_TS16(sp),a5		; the target's byte at DI at -1(a5 - DI)
	moveq	#0,d1
	move.w	L_WID(sp),d1
	move.w	L_TAB(sp),d5
	add.w	S_A4+2(sp),d5
	eori.w	#$7fff,d5		; the row's word
	move.w	L_ROWS(sp),d4
	moveq	#0,d6
	move.b	S_D0+3(sp),d6
	move.w	d6,L_BP(sp)		; BP: the glyph while no byte is read
	moveq	#0,d6
.row:	moveq	#0,d3
	move.w	-1(a3,d5.w),d3
	add.w	L_X(sp),d3		; DI
	movea.l	a5,a1
	suba.l	d3,a1			; the target's next byte at -1(a1)
	move.w	d1,d0
	beq.s	.next
	subq.w	#1,d0
	tst.b	L_COPY(sp)
	bne.s	.cp
.px:	move.b	-(a4),d6		; LODSB
	not.b	d6
	move.b	(a0,d6.w),d2		; remapped
	cmp.b	#$ff,d2
	beq.s	.skip
	move.b	d2,-(a1)
	dbf	d0,.px
	bra.s	.mark
.skip:	subq.l	#1,a1
	dbf	d0,.px
	bra.s	.mark
.cp:	move.b	-(a4),-(a1)		; the copy: MOVSW, MOVSB
	dbf	d0,.cp
	bra.s	.mk
.mark:	move.b	(a4),d6			; the last byte read
	move.w	d6,L_BP(sp)
.mk:	move.l	d3,d6
	add.l	L_TS16(sp),d6
	move.l	a0,-(sp)
	bsr	gl_mark
	movea.l	(sp)+,a0
	moveq	#0,d6
.next:	subq.w	#2,d5
	subq.w	#1,d4
	bne.s	.row

	lea	-$7fff(a6),a0
	suba.l	L_CS16(sp),a0		; CS's base
	tst.b	L_COPY(sp)
	bne.s	.kept0
	lea	$7fff-TABLE(a0),a1	; the two entries back to their own index
	move.w	L_I3(sp),d6
	move.w	d6,d7
	neg.w	d7
	move.b	d6,(a1,d7.w)
	move.w	L_I2(sp),d6
	move.w	d6,d7
	neg.w	d7
	move.b	d6,(a1,d7.w)
.kept0:
	clr.w	$7ffe-V_ROWS(a0)	; the rows counted down
	move.w	L_ROWS(sp),d7
	add.w	d7,d7
	add.w	S_A4+2(sp),d7
	move.w	d7,$7ffe-V_SI(a0)	; SI + 2 a row
	move.w	S_D3+2(sp),d3		; BX
	move.w	d3,d6
	eori.w	#$7fff,d6
	move.w	-3(a3,d6.w),d7
	add.w	L_WID(sp),d7
	move.w	d7,-3(a3,d6.w)		; [BX+2] + the width
	move.w	-1(a3,d6.w),d2		; SI = [BX]: the descriptor
	movea.w	d2,a4
	eori.w	#$7fff,d2
	move.w	-9(a3,d2.w),d0		; AX: its +8, the limit
	cmp.w	d0,d7			; CMP [BX+2], AX
	scs	d2			; CF
	ble.s	.kept
	move.w	d0,-3(a3,d6.w)		; kept to the limit
.kept:	clr.w	$7ffe(a0)		; CS:[0] = 0
	moveq	#$04,d7			; ZF: the DEC to 0
	tst.b	d2
	beq.s	.cf
	moveq	#$15,d7			; CF (and X)
.cf:	move.w	d7,G_FL(a6)
	clr.b	G_PF(a6)		; PF: 0's
	clr.b	G_AF(a6)
	move.w	L_TAB(sp),d2		; DX: the row table
	clr.w	d1			; CX
	move.w	L_LDI(sp),d7
	tst.w	L_WID(sp)
	beq.s	.di
	add.w	L_WID(sp),d7
.di:	movea.w	d7,a5			; DI past the last row
	move.w	L_BP(sp),d5
	eori.w	#$7fff,d5		; BP
	move.l	S_D4(sp),d4		; SP
	moveq	#0,d7
	move.w	L_SEG(sp),d7
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1			; ES's base
	lea	LOC+SAVED(sp),sp
	moveq	#1,d7
	rts
