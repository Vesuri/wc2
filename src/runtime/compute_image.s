; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md, the
; contract from Secret Weapons of Luftwaffe through X-Wing), on the generated
; state-block equates. Owner authorization 2026-12-02 (open-work 37).
;
; rt_hle_image_draw: TM.DRV's run-length image drawer (0000:0E87, TM.DRV+00E93,
; PC WC1's identical code), from the return of its call to the memory callback
; (CS:[2Eh], the EMS resolver: TM.DRV+00EB8) to its RETF (+00FD9). Its arguments
; ([bp+6] ...): a near pointer in DS to a descriptor (the destination segment, the
; row table's offset in SS, the clip window xmin, ymin, xmax, ymax), x, y, the
; image file's handle (now the resolver's DX:AX) and the image's index. The
; image: a dword offset per index after a word that bounds the index; x right
; and left, y up and down extents; then records of a count word (0 ends; bit 0
; set: run-length coded; count >> 1 its pixels), an x and a y word added to x
; and y; a coded record is control bytes (bit 0 set: a run of the next byte,
; clear: a copy; control >> 1 pixels). A destination row's offset is the row
; table's word for 2 * y plus x. An image within the window takes the unclipped
; path (+00F6D), any other the clipped one (+00FCE): a record outside the
; window is skipped, a literal one is cut to it, a coded one meeting an edge is
; decoded whole into CS:0034h and its visible part copied.
;
; Here: the same records in the original's order, the source through the EMS
; guard (rt_ems_ds) one frame page at a time, the destination's changed bytes
; marked per record (rt_vram_mark, D9) where they lie in the frame; the stack words
; (the pushes' and the PUSH CS before POP ES and POP DS),
; CS:[0], CS:[01A4h-01B5h] and the scratch buffer written as the original writes
; them; the registers and flags the original leaves at the RETF (d7 = 1). A
; record the native cannot do exactly (its words past the guarded bytes or SI's
; 64 KiB, a row-table word at FFFFh, a destination past DI's 64 KiB, a cut past
; the record's pixels, a coded record past the scratch buffer) continues in
; generated code at its loop head before it (d7 = 2 +00F72, 5 +00FDD); a control
; of no pixels or past the record's continues at its token loop's head before it
; (3 +00FA5, 6 +010B3, 7 +010DE, 8 +010FF), each with the registers the original
; has there. Declined (d7 = 0) before any write: TF set; the resolver's DX 0; SS
; at 9001h or above; BP below 20h or above FFE0h; SP not BP - 10; the caller's
; DS at D001h or above or the descriptor wrapping; the destination segment at
; D001h or above; an offset table
; word wrapping; the destination's window meeting SS's or CS:0000-01B5h; the
; descriptor, the resolver's window or the image's meeting the stack words
; (BP - 14 to BP + 12h) or CS:0000-01B5h. The image may share bytes with the
; destination: the records are read and written in the original's order, and a
; copy whose destination is 1 to 3 bytes past its source goes byte by byte (MOVSB's
; result; the long copy's reads would miss its own writes).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.
;
; Inside: d0 AX, d3 BX, d1 counts, d4 the lowest source cursor the guard allows,
; a4 the source cursor (a3 + 8000h - SI: the byte at SI is -1(a4)), a5 the
; destination cursor (ES base + 8000h - DI); the rest of the guest state in the
; frame.

	include	"equates.i"

	xdef	rt_hle_image_draw
	xref	rt_ems_ds
	xref	rt_vram_mark

X_RET	equ	1			; the RETF at +00FD9
X_UREC	equ	2			; +00F72: an unclipped record's LODSW
X_UTOK	equ	3			; +00FA5: its control's LODSB
X_CREC	equ	5			; +00FDD: a clipped record's LODSW
X_CTOK	equ	6			; +010B3: a drawn coded record's control
X_STOK	equ	7			; +010DE: a skipped coded record's control
X_PTOK	equ	8			; +010FF: a cut coded record's control (into CS:0034h)

BUF	equ	$34			; the scratch buffer CS:0034h ...
BUFEND	equ	$1a4			; ... to CS:01A4h, x (the descriptor's copy after it)

SAVED	equ	40			; d0-d5/a1/a3-a5
F_CS16	equ	0			; CS * 16
F_CSB	equ	4			; CS's base (a6 - 7FFFh - CS * 16)
F_SS16	equ	8
F_BPL	equ	12			; linear SS:BP
F_SSBP	equ	16			; host byte of SS:BP: the word at BP + d at -d-1
F_ES16	equ	20			; the destination segment * 16
F_ESC	equ	24			; its base + 8000h: a cursor is this - DI
F_DS16	equ	28			; the image's segment * 16
F_REC	equ	32			; the record's (or token's) first source cursor
F_DESC	equ	36			; linear descriptor
F_RW16	equ	40			; the resolver's segment * 16
F_SVA4	equ	44			; the source cursor across a cut record's copy
F_X	equ	48			; CS:[1A4h]
F_Y	equ	50			; CS:[1A6h]
F_TAB	equ	52			; CS:[1AAh]
F_XMIN	equ	54
F_YMIN	equ	56
F_XMAX	equ	58
F_YMAX	equ	60
F_ESV	equ	62			; CS:[1A8h]
F_DSV	equ	64			; the image's segment
F_DX	equ	66			; DX
F_CX	equ	68			; CX at a clipped record's head
F_N	equ	70			; the coded record's pixels (CX at its first control)
F_FL	equ	72			; G_FL, G_PF, G_AF at the RETF
F_PF	equ	74
F_AF	equ	75
F_MARK	equ	76			; the destination's window meets the frame
F_DSC	equ	78			; the caller's DS
F_AXR	equ	80			; a cut record: CS:[1B4h]
F_LC	equ	82			; its left cut
F_CXP	equ	84			; its copy's bytes
F_DIP	equ	86			; its copy's DI
F_DIR	equ	88			; its row's DI (PUSH DI)
F_BX0	equ	90			; BX at the first record
F_RC	equ	92			; a literal record's right cut is above 0
F_BP	equ	94			; BP
LOC	equ	96
S	equ	4			; frame offsets inside a bsr

; branch to \5 when [\1, \1 + \2) meets [\3, \3 + \4) (linear; \1 \3 frame longs or
; registers other than d6/d7, \2 \4 immediates)
OVL	macro
	move.l	\1,d6
	move.l	\3,d7
	add.l	#\4,d7
	cmp.l	d7,d6
	bcc	.ok\@
	sub.l	#\4,d7
	add.l	#\2,d6
	cmp.l	d6,d7
	bcs	\5
.ok\@:
	endm

; a word at CS:\1 = \2 (d6/d7 kept)
CSW	macro
	movea.l	F_CSB\3(sp),a0
	move.w	\2,$7ffe-\1(a0)
	endm

; the stack word at BP + \1 = \2.w
STW	macro
	movea.l	F_SSBP\3(sp),a0
	move.w	\2,-(\1)-1(a0)
	endm

rt_hle_image_draw:
	tst.b	G_TF(a6)
	bne	.no
	tst.w	d2			; the resolver failed: the original's exit
	beq	.no
	movem.l	d0-d5/a1/a3-a5,-(sp)
	lea	-LOC(sp),sp
	and.l	#$ffff,d6
	lsl.l	#4,d6
	move.l	d6,F_CS16(sp)
	lea	-$7fff(a6),a0
	suba.l	d6,a0
	move.l	a0,F_CSB(sp)
	moveq	#0,d7
	move.w	G_SS(a6),d7
	cmp.w	#$9001,d7
	bcc	img_decline
	lsl.l	#4,d7
	move.l	d7,F_SS16(sp)
	move.w	d5,d6
	eori.w	#$7fff,d6		; BP
	cmp.w	#$20,d6
	bcs	img_decline
	cmp.w	#$ffe0,d6
	bhi	img_decline
	move.w	d4,d7
	eori.w	#$7fff,d7		; SP
	add.w	#10,d7
	cmp.w	d6,d7
	bne	img_decline
	move.w	d6,F_BP(sp)
	and.l	#$ffff,d6
	add.l	F_SS16(sp),d6
	move.l	d6,F_BPL(sp)
	movea.l	a6,a0
	suba.l	d6,a0
	move.l	a0,F_SSBP(sp)
	move.w	-9(a0),F_X(sp)		; [bp+8]
	move.w	-11(a0),F_Y(sp)		; [bp+0Ah]
	move.w	-17(a0),d3		; [bp+10h]: the index
	addq.w	#1,d3
	lsl.w	#2,d3			; BX
	move.w	d3,F_BX0(sp)
	move.w	-7(a0),d6		; [bp+6]: the descriptor
	moveq	#0,d7
	move.w	G_DS(a6),d7
	move.w	d7,F_DSC(sp)
	cmp.w	#$d001,d7
	bcc	img_decline
	cmp.w	#$fff4,d6
	bhi	img_decline
	lsl.l	#4,d7
	and.l	#$ffff,d6
	add.l	d6,d7
	move.l	d7,F_DESC(sp)
	movea.l	a6,a0
	suba.l	d7,a0
	move.w	-1(a0),d7		; the destination segment
	move.w	d7,F_ESV(sp)
	move.w	-3(a0),F_TAB(sp)
	move.w	-5(a0),F_XMIN(sp)
	move.w	-7(a0),F_YMIN(sp)
	move.w	-9(a0),F_XMAX(sp)
	move.w	-11(a0),F_YMAX(sp)
	cmp.w	#$d001,d7
	bcc	img_decline
	cmp.w	#$9001,d7		; the window meets the frame A0000h-AF9FFh
	scc	F_MARK(sp)
	cmp.w	#$afa0,d7
	bcs	.esok
	clr.b	F_MARK(sp)
.esok:	and.l	#$ffff,d7
	lsl.l	#4,d7
	move.l	d7,F_ES16(sp)
	lea	-$7fff(a6),a0
	suba.l	d7,a0
	adda.l	#$8000,a0
	move.l	a0,F_ESC(sp)
	move.l	F_BPL(sp),d5
	sub.l	#14,d5			; the stack words: BP - 14 to BP + 12h
	OVL	F_DESC(sp),12,d5,$20,img_decline
	OVL	F_DESC(sp),12,F_CS16(sp),$1b6,img_decline
	OVL	F_ES16(sp),$10000,F_SS16(sp),$10000,img_decline
	OVL	F_ES16(sp),$10000,F_CS16(sp),$1b6,img_decline
	OVL	F_SS16(sp),$10000,F_CS16(sp),$1b6,img_decline
	moveq	#0,d7
	move.w	d2,d7
	lsl.l	#4,d7
	move.l	d7,F_RW16(sp)
	OVL	F_RW16(sp),$10000,d5,$20,img_decline
	OVL	F_RW16(sp),$10000,F_CS16(sp),$1b6,img_decline
	; the offset table through the resolver's DS (LDS SI)
	move.w	d2,G_DS(a6)
	move.w	d0,d7
	addq.w	#4,d7
	cmp.w	#$ffff,d7
	beq	img_decline_ds
	moveq	#2,d6
	bsr	ds_base
	move.w	#$7ffe-4,d7
	sub.w	d0,d7
	move.w	(a3,d7.w),d1		; [si+4]
	move.w	d1,d7
	sub.w	d3,d7
	move.w	ccr,F_FL(sp)		; CMP [SI+4], BX
	move.b	d7,F_PF(sp)
	eor.b	d1,d7
	eor.b	d3,d7
	move.b	d7,F_AF(sp)
	cmp.w	d3,d1
	bls	img_exitb		; JB, or JE: the original's exit at +00FC2
	move.w	d3,d7
	add.w	d0,d7			; [bx+si]
	cmp.w	#$fffc,d7
	bhi	img_decline_ds
	moveq	#4,d6
	bsr	ds_base
	move.w	#$7ffe,d7
	sub.w	d3,d7
	sub.w	d0,d7
	move.w	(a3,d7.w),d6		; the offset's low word
	swap	d6
	move.w	-2(a3,d7.w),d6		; its high word
	swap	d6
	moveq	#0,d7
	move.w	d0,d7
	add.l	d7,d6
	add.l	F_RW16(sp),d6		; linear (32-bit, as DX:AX)
	moveq	#$f,d7
	and.w	d6,d7
	movea.l	d7,a4			; SI
	move.l	d6,d7
	lsr.l	#4,d7			; DS (low word)
	move.w	d7,F_DSV(sp)
	clr.w	d7
	swap	d7			; DX: the shifted pair's high word
	move.w	d7,F_DX(sp)
	moveq	#0,d7
	move.w	F_DSV(sp),d7
	lsl.l	#4,d7
	move.l	d7,F_DS16(sp)
	OVL	F_DS16(sp),$10000,d5,$20,img_decline_ds
	OVL	F_DS16(sp),$10000,F_CS16(sp),$1b6,img_decline_ds
	; the image's header and first count through its DS
	move.w	F_DSV(sp),G_DS(a6)
	lea	-$7fff(a6),a3		; plain base: the cursor for src_more
	suba.l	F_DS16(sp),a3
	lea	$7fff(a3),a0
	addq.l	#1,a0
	suba.l	a4,a0
	move.l	a0,F_REC(sp)
	moveq	#10,d7
	bsr	src_more
	tst.l	d7
	beq	img_decline_ds
	movea.l	F_REC(sp),a4
	; the extents (+00F28-00F5F): AX and the path
	move.w	-2(a4),d0
	add.w	F_X(sp),d0
	cmp.w	F_XMAX(sp),d0
	bgt	.clip
	move.w	F_X(sp),d0
	sub.w	-4(a4),d0
	cmp.w	F_XMIN(sp),d0
	blt	.clip
	move.w	F_Y(sp),d0
	sub.w	-6(a4),d0
	cmp.w	F_YMIN(sp),d0
	blt	.clip
	move.w	-8(a4),d0
	add.w	F_Y(sp),d0
	cmp.w	F_YMAX(sp),d0
	bgt	.clip
	bsr	commit
	move.w	F_DSV(sp),F_DX(sp)	; MOV DX, DS
	subq.l	#8,a4			; ADD SI, 8
	bra	u_rec
.clip:	bsr	commit
	subq.l	#8,a4
	clr.w	F_CX(sp)
	bra	c_rec
.no:	moveq	#0,d7
	rts

; the writes before the records (+00EB6-00EE7): the resolver's pointer to
; [bp+0Ch], CLD, PUSH CS, the descriptor to CS:01A8h, x, y; ES the destination;
; d3 BX, a5 DI = 01B4h, d1 CX = 0
commit:
	move.l	LOC+S(sp),d7		; AX
	STW	$c,d7,+S
	move.l	LOC+8+S(sp),d7		; DX
	STW	$e,d7,+S
	clr.b	G_DF(a6)
	move.l	F_CS16+S(sp),d7
	lsr.l	#4,d7
	STW	-8,d7,+S
	movea.l	F_CSB+S(sp),a0
	move.w	F_ESV+S(sp),$7ffe-$1a8(a0)
	move.w	F_TAB+S(sp),$7ffe-$1aa(a0)
	move.w	F_XMIN+S(sp),$7ffe-$1ac(a0)
	move.w	F_YMIN+S(sp),$7ffe-$1ae(a0)
	move.w	F_XMAX+S(sp),$7ffe-$1b0(a0)
	move.w	F_YMAX+S(sp),$7ffe-$1b2(a0)
	move.w	F_X+S(sp),$7ffe-$1a4(a0)
	move.w	F_Y+S(sp),$7ffe-$1a6(a0)
	move.w	F_ESV+S(sp),G_ES(a6)
	lea	-$7fff(a6),a1
	suba.l	F_ES16+S(sp),a1
	movea.l	F_ESC+S(sp),a5
	suba.l	#$1b4,a5
	moveq	#0,d1
	rts

; the image's base for DS:[d7.w, d7.w + d6.l) (G_DS): rt_ems_ds at D001h or
; above, else the plain base; d6 d7 clobbered
ds_base:
	cmp.w	#$d001,G_DS(a6)
	bcc	.g
	moveq	#0,d7
	move.w	G_DS(a6),d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a3
	suba.l	d7,a3
	rts
.g:	and.l	#$ffff,d7
	jmp	rt_ems_ds

; d7.l bytes from F_REC within the image's DS: guarded to at least the end of
; the frame page the first lies in (a3, d4, F_REC rebased); d7 = 0: past SI's
; 64 KiB; d5 d6 clobbered
src_more:
	move.l	a3,d6
	add.l	#$8000,d6
	sub.l	F_REC+S(sp),d6
	and.l	#$ffff,d6		; SI at F_REC
	move.l	d6,d5
	add.l	d7,d5
	cmp.l	#$10000,d5
	bhi	.no
	move.l	F_DS16+S(sp),d5
	add.l	d6,d5
	and.l	#$3fff,d5
	sub.l	#$4000,d5
	neg.l	d5			; bytes to the frame page's end
	cmp.l	d7,d5
	bls	.n
	move.l	d5,d7
.n:	move.l	d6,d5
	add.l	d7,d5
	cmp.l	#$10000,d5
	bls	.c
	move.l	#$10000,d7
	sub.l	d6,d7
.c:	movem.l	d6/d7,-(sp)
	exg	d6,d7
	bsr	ds_base
	movem.l	(sp)+,d6/d7
	lea	$7fff(a3),a0
	addq.l	#1,a0
	suba.l	d6,a0
	move.l	a0,F_REC+S(sp)
	add.l	d7,d6
	move.l	a3,d4
	add.l	#$8000,d4
	sub.l	d6,d4			; the lowest cursor the guard allows
	moveq	#1,d7
	rts
.no:	moveq	#0,d7
	rts

; D9: the frame's part of the d1.w bytes at -(a5) marked (rt_vram_mark: d7.w the
; offset in A000h, d6.l the bytes; d6 d7 a0 and the CCR clobbered)
mark:	tst.b	F_MARK+S(sp)
	beq	.x
	move.l	a6,d7
	sub.l	a5,d7
	addq.l	#1,d7			; the first byte's linear address
	sub.l	#$a0000,d7
	moveq	#0,d6
	move.w	d1,d6
	tst.l	d7
	bpl	.p
	add.l	d7,d6			; the bytes from A0000h
	ble	.x
	moveq	#0,d7
.p:	cmp.l	#$fa00,d7
	bcc	.x
	jmp	rt_vram_mark
.x:	rts

; d1.w bytes from -(a4) to -(a5); d1 d6 d7 clobbered
copy_bytes:
	cmp.w	#16,d1
	bcs	.tail
	move.l	a4,d7
	sub.l	a5,d7			; the destination's distance past the source
	subq.l	#1,d7
	cmp.l	#3,d7
	bcs	.byte
	move.w	a5,d7
	and.w	#3,d7			; to a long destination
	beq	.al
	sub.w	d7,d1
	subq.w	#1,d7
.a:	move.b	-(a4),-(a5)
	dbf	d7,.a
.al:	move.w	d1,d7
	lsr.w	#2,d7
	and.w	#3,d1
	moveq	#7,d6
	and.w	d7,d6
	lsr.w	#3,d7
	neg.w	d6
	jmp	.l1(pc,d6.w*2)
.l0:	move.l	-(a4),-(a5)
	move.l	-(a4),-(a5)
	move.l	-(a4),-(a5)
	move.l	-(a4),-(a5)
	move.l	-(a4),-(a5)
	move.l	-(a4),-(a5)
	move.l	-(a4),-(a5)
	move.l	-(a4),-(a5)
.l1:	dbf	d7,.l0
	bra	.tail
.byte:	subq.w	#1,d1
.b:	move.b	-(a4),-(a5)
	dbf	d1,.b
	rts
.tail:	neg.w	d1
	jmp	.t1(pc,d1.w*2)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
	move.b	-(a4),-(a5)
.t1:	rts

; d1.w bytes of d0.b to -(a5); d1 d5 d6 d7 clobbered
fill_bytes:
	cmp.w	#16,d1
	bcs	.tail
	move.b	d0,d7
	lsl.w	#8,d7
	move.b	d0,d7
	move.w	d7,d5
	swap	d7
	move.w	d5,d7
	move.w	a5,d6
	and.w	#3,d6
	beq	.al
	sub.w	d6,d1
	subq.w	#1,d6
.a:	move.b	d0,-(a5)
	dbf	d6,.a
.al:	move.w	d1,d5
	lsr.w	#2,d5
	and.w	#3,d1
	moveq	#7,d6
	and.w	d5,d6
	lsr.w	#3,d5
	neg.w	d6
	jmp	.l1(pc,d6.w*2)
.l0:	move.l	d7,-(a5)
	move.l	d7,-(a5)
	move.l	d7,-(a5)
	move.l	d7,-(a5)
	move.l	d7,-(a5)
	move.l	d7,-(a5)
	move.l	d7,-(a5)
	move.l	d7,-(a5)
.l1:	dbf	d5,.l0
.tail:	neg.w	d1
	jmp	.t1(pc,d1.w*2)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
	move.b	d0,-(a5)
.t1:	rts

; a coded record's controls (+00FA5-00FBE, +010B3-010CD, +010FF-01118): d3 BX
; the pixels left, d0 AX; to \2 when BX is 0, to \1 (a4 at the control) for a
; control of no pixels or past BX
TOKENS	macro
.t\@:	moveq	#0,d1
	move.b	-(a4),d1
	lsr.b	#1,d1			; the control's pixels; C: a run
	bcs	.r\@
	move.w	d1,d7
	subq.w	#1,d7
	cmp.w	d3,d7
	bcc	.x\@
	sub.w	d1,d3
	move.w	d1,d0			; AX: the copy's length
	bsr	copy_bytes
	tst.w	d3
	bne	.t\@
	bra	\2
.r\@:	move.w	d1,d7
	subq.w	#1,d7
	cmp.w	d3,d7
	bcc	.x\@
	sub.w	d1,d3
	move.b	-(a4),d0		; LODSB; MOV AH, AL
	move.b	d0,d7
	lsl.w	#8,d0
	move.b	d7,d0
	bsr	fill_bytes
	tst.w	d3
	bne	.t\@
	bra	\2
.x\@:	addq.l	#1,a4
	bra	\1
	endm

; ---- the unclipped path (+00F72): DX the image's segment ----
u_rec:
	move.l	a4,F_REC(sp)
	move.l	a4,d7
	subq.l	#2,d7
	cmp.l	d4,d7
	bcs	.g1
	moveq	#0,d1
	move.w	-(a4),d1		; LODSW
	beq	u_end
	lsr.w	#1,d1			; n; C: coded
	bcs	u_coded
	move.l	a4,d7
	subq.l	#4,d7
	sub.l	d1,d7
	cmp.l	d4,d7
	bcs	.g2
	bsr	u_row			; d2 DI, d5 AX, d6 BX; Z: no
	beq	u_cont
	move.w	d5,d0
	move.w	d6,d3
	moveq	#0,d7
	move.w	d2,d7
	movea.l	F_ESC(sp),a5
	suba.l	d7,a5
	bsr	mark
.nm:	bsr	copy_bytes
	bra	u_rec
.g2:	addq.l	#4,d1			; the record's bytes: 2 + 4 + n
	addq.l	#2,d1
	move.l	d1,d7
	bra	.g
.g1:	moveq	#2,d7
.g:	movea.l	F_REC(sp),a4
	bsr	src_more
	tst.l	d7
	beq	u_cont
	movea.l	F_REC(sp),a4
	bra	u_rec

u_coded:
	move.l	a4,d7
	subq.l	#4,d7
	sub.l	d1,d7
	sub.l	d1,d7
	cmp.l	d4,d7
	bcs	.g2
	bsr	u_row
	beq	u_cont
	move.w	d5,d0			; AX (SHL AX,1)
	move.w	d1,d3			; BX: MOV BX, CX
	move.w	d1,F_N(sp)
	moveq	#0,d7
	move.w	d2,d7
	movea.l	F_ESC(sp),a5
	suba.l	d7,a5
	bsr	mark
.nm:	TOKENS	u_tokc,u_rec
.g2:	add.l	d1,d1
	addq.l	#6,d1
	move.l	d1,d7
	movea.l	F_REC(sp),a4
	bsr	src_more
	tst.l	d7
	beq	u_cont
	movea.l	F_REC(sp),a4
	bra	u_rec

; an unclipped record's x and y (+00F6D-00F84) for d1.l pixels: d2 DI, d5 AX
; (2 * (y + y0)), d6 BX (the row table's word's offset); Z set: the word at
; FFFFh or DI + d1 past 64 KiB
u_row:
	move.w	-(a4),d2
	add.w	F_X+S(sp),d2
	move.w	-(a4),d5
	add.w	F_Y+S(sp),d5
	add.w	d5,d5
	move.w	d5,d6
	add.w	F_TAB+S(sp),d6
	cmp.w	#$ffff,d6
	beq	.no
	move.w	#$7ffe,d7
	sub.w	d6,d7
	add.w	(a2,d7.w),d2		; ADD DI, SS:[BX]
	moveq	#0,d7
	move.w	d2,d7
	add.l	d1,d7
	cmp.l	#$10000,d7
	bhi	.no
	moveq	#1,d7
	rts
.no:	moveq	#0,d7
	rts

u_end:	; OR AX,AX with AX 0, the JE to +00FC2
	moveq	#0,d0
	move.w	#4,F_FL(sp)
	clr.b	F_PF(sp)
	moveq	#0,d1
	move.w	F_DSV(sp),d2
	bra	img_exit

; continuations into the unclipped path (CX 0 at a record; at a control CX is
; the record's pixels before its first control, else 0)
u_cont:	movea.l	F_REC(sp),a4
	moveq	#0,d1
	move.w	F_DSV(sp),d2
	moveq	#X_UREC,d7
	bra	img_resume
u_tokc:	moveq	#0,d1
	cmp.w	F_N(sp),d3
	bne	.c
	move.w	d3,d1
.c:	move.w	F_DSV(sp),d2
	moveq	#X_UTOK,d7
	bra	img_resume

; ---- the clipped path (+00FDD) ----
c_rec:
	move.l	a4,F_REC(sp)
	move.l	a4,d7
	subq.l	#2,d7
	cmp.l	d4,d7
	bcs	.g1
	moveq	#0,d1
	move.w	-(a4),d1		; LODSW
	lsr.w	#1,d1			; SHR AX,1
	beq	c_end
	scs	d6
	move.l	d1,d7
	tst.b	d6
	beq	.lit
	add.l	d7,d7
.lit:	addq.l	#4,d7
	neg.l	d7
	add.l	a4,d7
	cmp.l	d4,d7
	bcs	.g2
	move.w	-(a4),d2
	add.w	F_X(sp),d2		; DX: x
	move.w	-(a4),d5
	add.w	F_Y(sp),d5		; AX: y
	tst.b	d6
	bne	c_coded
	cmp.w	F_YMIN(sp),d5
	blt	.sy
	cmp.w	F_YMAX(sp),d5
	bgt	.sy
	cmp.w	F_XMAX(sp),d2
	bgt	.sx
	move.w	d2,d6
	add.w	d1,d6
	subq.w	#1,d6
	cmp.w	F_XMIN(sp),d6
	blt	.se
	; drawn (+00FF6-0104C)
	move.w	d5,d6
	add.w	d6,d6
	add.w	F_TAB(sp),d6
	cmp.w	#$ffff,d6
	beq	c_cont
	move.w	d6,d7			; the row table's word read after PUSH DS:
	sub.w	F_BP(sp),d7		; not at [bp-8]
	add.w	#9,d7
	cmp.w	#3,d7
	bcs	c_cont
	move.w	#$7ffe,d7
	sub.w	d6,d7
	move.w	(a2,d7.w),d7
	add.w	d2,d7			; DI
	moveq	#0,d6			; the left cut
	move.w	F_XMIN(sp),d5
	sub.w	d2,d5			; AX = xmin - x: SUB AX, DX; JLE
	ble	.nl
	move.w	d5,d6
.nl:	move.w	d6,F_LC(sp)
	add.w	d1,d2
	subq.w	#1,d2
	sub.w	F_XMAX(sp),d2		; DX = x + n - 1 - xmax: SUB DX, BX; JLE
	sgt	F_RC(sp)
	move.w	d1,d6
	sub.w	F_LC(sp),d6		; CX - the left cut
	tst.b	F_RC(sp)
	beq	.nr
	sub.w	d2,d6			; - the right cut
.nr:	move.w	d6,F_CXP(sp)
	moveq	#0,d6
	move.w	F_LC(sp),d6
	movea.l	d6,a0
	move.w	F_CXP(sp),d6
	adda.l	d6,a0
	cmpa.l	d1,a0
	bhi	c_cont			; the cut past the record
	add.w	F_LC(sp),d7		; DI + the left cut
	and.l	#$ffff,d7
	movea.l	d7,a0
	adda.l	d6,a0
	cmpa.l	#$10000,a0
	bhi	c_cont
	; commit: PUSH DS
	movea.l	F_SSBP(sp),a0
	move.w	F_DSV(sp),7(a0)		; [bp-8]
	move.w	d5,d0			; AX
	move.w	F_XMAX(sp),d3		; BX
	move.w	d2,F_DX(sp)
	clr.w	F_CX(sp)
	movea.l	a4,a0
	suba.l	d1,a0
	move.l	a0,F_SVA4(sp)		; SI past the record
	moveq	#0,d1
	move.w	F_LC(sp),d1
	suba.l	d1,a4			; past the left cut
	move.w	d6,d1			; the copy's bytes
	movea.l	F_ESC(sp),a5
	suba.l	d7,a5
	bsr	mark
.nm:	bsr	copy_bytes
	movea.l	F_SVA4(sp),a4
	bra	c_rec
	; skipped (+0104E): SI past it, CX n
.sy:	move.w	d5,d0			; AX y, BX kept
	bra	.sk
.sx:	move.w	d5,d0			; AX y, BX y
	move.w	d5,d3
	bra	.sk
.se:	move.w	d6,d0			; AX x + n - 1, BX y
	move.w	d5,d3
.sk:	move.w	d2,F_DX(sp)
	move.w	d1,F_CX(sp)
	suba.l	d1,a4
	bra	c_rec
.g2:	tst.b	d6
	beq	.g3
	add.l	d1,d1
.g3:	addq.l	#6,d1
	move.l	d1,d7
	bra	.g
.g1:	moveq	#2,d7
.g:	movea.l	F_REC(sp),a4
	bsr	src_more
	tst.l	d7
	beq	c_cont
	movea.l	F_REC(sp),a4
	bra	c_rec

; a clipped coded record (+01053): d1 n, d2 x, d5 y
c_coded:
	cmp.w	F_YMIN(sp),d5
	blt	.sy
	cmp.w	F_YMAX(sp),d5
	bgt	.sy
	cmp.w	F_XMAX(sp),d2
	bgt	.sx
	move.w	d2,d6
	add.w	d1,d6
	subq.w	#1,d6			; AX = x + n - 1
	cmp.w	F_XMIN(sp),d6
	blt	.se
	move.w	d5,d7
	add.w	d7,d7
	add.w	F_TAB(sp),d7
	cmp.w	#$ffff,d7
	beq	c_cont
	move.w	d7,a0
	sub.w	F_BP(sp),d7		; the row table's word read after PUSH DS:
	add.w	#9,d7			; not at [bp-8]
	cmp.w	#3,d7
	bcs	c_cont
	move.w	#$7ffe,d7
	sub.w	a0,d7
	move.w	(a2,d7.w),d7
	add.w	d2,d7			; DI
	sub.w	F_XMAX(sp),d6		; AX = x + n - 1 - xmax
	move.w	d2,d5
	sub.w	F_XMIN(sp),d5		; DX = x - xmin
	blt	c_cut
	tst.w	d6
	bgt	c_cut
	; whole (+010A5)
	and.l	#$ffff,d7
	move.l	d7,a0
	adda.l	d1,a0
	cmpa.l	#$10000,a0
	bhi	c_cont
	movea.l	F_SSBP(sp),a0
	move.w	F_DSV(sp),7(a0)		; PUSH DS: [bp-8]
	move.w	d6,d0			; AX
	move.w	d1,d3			; BX
	move.w	d1,F_N(sp)
	move.w	d5,F_DX(sp)
	clr.w	F_CX(sp)
	movea.l	F_ESC(sp),a5
	suba.l	d7,a5
	bsr	mark
.nm:	TOKENS	c_tokc,c_rec
	; skipped (+010D2): AX and BX as for a literal record
.sy:	move.w	d5,d0
	bra	.sk
.sx:	move.w	d5,d0
	move.w	d5,d3
	bra	.sk
.se:	move.w	d6,d0
	move.w	d5,d3
.sk:	move.w	d2,F_DX(sp)
.st:	moveq	#0,d6			; the controls: CX the pixels left
	move.b	-(a4),d6		; LODSB
	subq.l	#1,a4			; ADD SI, 1
	lsr.b	#1,d6
	scs	d5
	move.w	d6,d7
	subq.w	#1,d7
	cmp.w	d1,d7
	bcc	.sx2
	move.w	d6,d0			; AX
	tst.b	d5
	bne	.sr
	suba.l	d6,a4			; a copy: ADD SI, AX; DEC SI
	addq.l	#1,a4
.sr:	sub.w	d6,d1
	bne	.st
	clr.w	F_CX(sp)
	bra	c_rec
.sx2:	addq.l	#2,a4
	moveq	#X_STOK,d7
	bra	c_resume		; d1 CX

; a coded record cut at an edge (+010E5): d1 n, d6 AX, d5 DX, d7 DI
c_cut:
	cmp.w	#BUFEND-BUF,d1
	bhi	c_cont			; the decode would reach CS:01A4h
	moveq	#0,d2			; the left cut (DX < 0: -DX)
	tst.w	d5
	bge	.nl
	move.w	d5,d2
	neg.w	d2
.nl:	move.w	d1,a0
	suba.w	d2,a0			; CX + DX
	tst.w	d6
	ble	.nr
	suba.w	d6,a0			; - CS:[1B4h]
.nr:	move.w	a0,F_CXP(sp)
	moveq	#0,d0
	move.w	a0,d0
	and.l	#$ffff,d2
	add.l	d2,d0
	cmp.l	d1,d0
	bhi	c_cont			; the copy past the decoded pixels
	move.w	d7,F_DIR(sp)
	add.w	d2,d7
	move.w	d7,F_DIP(sp)
	and.l	#$ffff,d7
	moveq	#0,d0
	move.w	F_CXP(sp),d0
	add.l	d0,d7
	cmp.l	#$10000,d7
	bhi	c_cont
	move.w	d2,F_LC(sp)
	move.w	d6,F_AXR(sp)
	; commit: CS:[1B4h], PUSH CX, ES, DI; ES = CS, DI = 0034h
	CSW	$1b4,d6
	movea.l	F_SSBP(sp),a0
	move.w	d1,7(a0)		; [bp-8] CX
	move.w	F_ESV(sp),9(a0)		; [bp-0Ah] ES
	move.w	F_DIR(sp),11(a0)	; [bp-0Ch] DI
	move.l	F_CS16(sp),d7
	lsr.l	#4,d7
	move.w	d7,13(a0)		; [bp-0Eh] PUSH CS (POP ES)
	move.w	d6,d0			; AX
	move.w	d1,d3			; BX
	move.w	d1,F_N(sp)
	move.w	d5,F_DX(sp)
	movea.l	F_CSB(sp),a5
	adda.l	#$8000-BUF,a5
	TOKENS	c_cutc,.done
.done:	; POP DI, ES, CX; PUSH DS, SI; the copy from CS:0034h + lc
	movea.l	F_SSBP(sp),a0
	move.w	F_DSV(sp),7(a0)		; [bp-8] DS
	move.l	a3,d7
	add.l	#$8000,d7
	sub.l	a4,d7
	move.w	d7,9(a0)		; [bp-0Ah] SI
	move.l	F_CS16(sp),d7
	lsr.l	#4,d7
	move.w	d7,11(a0)		; [bp-0Ch] PUSH CS (POP DS)
	move.l	a4,F_SVA4(sp)
	movea.l	F_CSB(sp),a4
	adda.l	#$8000-BUF,a4
	moveq	#0,d7
	move.w	F_LC(sp),d7
	suba.l	d7,a4
	moveq	#0,d7
	move.w	F_DIP(sp),d7
	movea.l	F_ESC(sp),a5
	suba.l	d7,a5
	moveq	#0,d1
	move.w	F_CXP(sp),d1
	bsr	mark
.nm:	bsr	copy_bytes
	movea.l	F_SVA4(sp),a4
	moveq	#0,d0			; AX: 0, or CS:[1B4h] when above 0
	move.w	F_AXR(sp),d7
	ble	.ax
	move.w	d7,d0
.ax:	clr.w	F_CX(sp)
	bra	c_rec

c_end:	; SHR AX,1 to 0: ZF, CF the count's bit 0; the JE to +00FC2
	move.w	ccr,d7
	and.w	#$f,d7
	move.w	d7,F_FL(sp)
	clr.b	F_PF(sp)
	moveq	#0,d0
	move.w	F_CX(sp),d1
	move.w	F_DX(sp),d2
	bra	img_exit

; continuations into the clipped path
c_cont:	movea.l	F_REC(sp),a4
	move.w	F_CX(sp),d1
	moveq	#X_CREC,d7
	bra	c_resume
c_tokc:	moveq	#0,d1
	cmp.w	F_N(sp),d3
	bne	.c
	move.w	d3,d1
.c:	moveq	#X_CTOK,d7
c_resume:
	move.w	F_DX(sp),d2
	bra	img_resume
; a cut record's control: SP BP - 12, ES CS, DI in the buffer
c_cutc:	moveq	#0,d1
	cmp.w	F_N(sp),d3
	bne	.c
	move.w	d3,d1
.c:	move.w	F_DX(sp),d2
	move.l	F_CSB(sp),d7
	add.l	#$8000,d7
	sub.l	a5,d7			; DI
	movea.l	d7,a5
	move.l	F_CS16(sp),d7
	lsr.l	#4,d7
	move.w	d7,G_ES(a6)
	movea.l	F_CSB(sp),a1
	move.l	a3,d7			; SI
	add.l	#$8000,d7
	sub.l	a4,d7
	movea.l	d7,a4
	bsr	ds_plain
	move.w	LOC+22(sp),d5		; BP xor 7FFFh as at the entry
	move.w	d5,d4
	eori.w	#$7fff,d4
	sub.w	#12,d4			; SP = BP - 12
	eori.w	#$7fff,d4
	lea	LOC+SAVED(sp),sp
	moveq	#X_PTOK,d7
	rts

; resume in generated code at a loop head: d0 AX, d1 CX, d2 DX, d3 BX, a4 the
; source cursor, a5 the destination cursor, d7 the resume; SP BP - 6, ES the
; destination, DS the image's (plain base)
img_resume:
	move.l	d7,-(sp)
	move.l	a3,d7
	add.l	#$8000,d7
	sub.l	a4,d7
	movea.l	d7,a4			; SI
	move.l	F_ESC+4(sp),d7
	sub.l	a5,d7
	movea.l	d7,a5			; DI
	bsr	ds_plain4
	move.l	(sp)+,d7
	move.w	LOC+22(sp),d5		; BP xor 7FFFh as at the entry
	move.w	d5,d4
	eori.w	#$7fff,d4
	subq.w	#6,d4			; SP = BP - 6
	eori.w	#$7fff,d4
	lea	LOC+SAVED(sp),sp
	rts

; DS = the image's segment, its plain base (G_DS already holds it)
ds_plain4:
ds_plain:
	moveq	#0,d7
	move.w	G_DS(a6),d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a3
	suba.l	d7,a3
	rts

; the JB/JE at +00EEB to the exit: AX y, CX 0, DX the resolver's, ES the destination
img_exitb:
	bsr	commit
	move.w	F_Y(sp),d0
	moveq	#0,d1
	move.l	LOC+8(sp),d2
	; fall into the exit
; +00FC2: CS:[0] = 0, POP DS, DI, SI, BP; the flags in F_FL, F_PF, F_AF; d0 AX
; d1 CX d2 DX d3 BX
img_exit:
	movea.l	F_CSB(sp),a0
	clr.w	$7ffe(a0)		; CS:[0]
	movea.l	F_SSBP(sp),a0
	moveq	#0,d7
	move.w	5(a0),d7		; DS = [bp-6]
	move.w	d7,G_DS(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a3
	suba.l	d7,a3
	movea.w	3(a0),a5		; DI = [bp-4]
	movea.w	1(a0),a4		; SI = [bp-2]
	move.w	-1(a0),d5		; BP = [bp]
	eori.w	#$7fff,d5
	move.w	LOC+22(sp),d4		; SP = BP + 2
	eori.w	#$7fff,d4
	addq.w	#2,d4
	eori.w	#$7fff,d4
	move.w	F_FL(sp),G_FL(a6)
	move.b	F_PF(sp),G_PF(a6)
	move.b	F_AF(sp),G_AF(a6)
	lea	LOC+SAVED(sp),sp
	moveq	#X_RET,d7
	rts

img_decline_ds:
	move.w	F_DSC(sp),G_DS(a6)
img_decline:
	lea	LOC(sp),sp
	movem.l	(sp)+,d0-d5/a1/a3-a5
	moveq	#0,d7
	rts
