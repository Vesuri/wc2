; Copied unchanged from X-Wing 9d3b303 (src/platform/amiga/c2p_vga_030.s).
; Mikael Kalms' public-domain c2p1x1_8_c5_030_2 (Kalmalyzer/kalms-c2p commit
; d8ecf79a3325615305dd800ae7704b518e0d9dda, normal/c2p1x1_8_c5_030_2.s, AmigaXDev's
; kalms-c2p, SHA-256 pinned in its manifest/kalms-c2p.sha256), converting straight from the
; guest's VGA window. Guest memory is reversed (src/runtime/runtime.h): pixel o of the
; window is at TOP - o, so a 32-pixel group read downwards from one past its first pixel
; gives its longs in guest order with their bytes reversed. X-Wing's changes:
; - pass 1 reads the source with -(a0) and ends at the row's start minus its pixels;
; - the reversed bytes complement both bits of each pixel's byte position. Each bit is
;   held in the register index once (bit 1 from the 16-bit swap to the 2-bit swap, bit 0
;   from the 8-bit swap to the 1-bit swap, in both passes), and there the pair is
;   exchanged, so the network places it uncomplemented;
; - the smcinit and its exec include are dropped; the sections are .text and .bss so
;   the code is in the first hunk;
; - c2p_vga_030 converts a run of rows (below), a full-width run in one call (the window
;   and the planes contiguous), its fast buffer sized for 200 rows; the kernel is named
;   c2p_vga_030_k.
;
; void c2p_vga_030(const uint8_t *top, uint8_t *destination, uint32_t width,
;                  uint32_t rows);
; top: one past the run's first pixel (the host address of pixel o, plus 1; long-aligned
; when o is a multiple of 4). Each next row is SCREEN_WIDTH lower. width a multiple of 32,
; at most 320; rows positive; destination word-aligned in plane 0 of a non-interleaved
; 320x200 bitmap, each next row 40 bytes on. The kernel's prefetch reads the long below
; each row's last group: guest pixels after the row, inside the 64K window.

BPLX	EQU	320
BPLY	EQU	1
BPLSIZE	EQU	8000
CHUNKYXMAX EQU	BPLX
CHUNKYYMAX EQU	200
SRC_ROW	EQU	320
DST_ROW	EQU	40

	section	.text,code

	xdef	c2p_vga_030
c2p_vga_030:
	movem.l	d2-d3/a2-a3,-(sp)
	move.l	20(sp),a2
	move.l	24(sp),a3
	move.l	28(sp),d0
	move.l	32(sp),d2
	moveq	#0,d3
	cmp.l	#SRC_ROW,d0
	bne.s	.rows
	move.l	d2,d1			; a full-width run: one conversion
	bsr	c2p_vga_030_k_init
	move.l	a2,a0
	move.l	a3,a1
	bsr	c2p_vga_030_k
	bra.s	.done
.rows:
	moveq	#1,d1
	bsr	c2p_vga_030_k_init
.row:
	move.l	a2,a0
	move.l	a3,a1
	bsr	c2p_vga_030_k
	suba.w	#SRC_ROW,a2
	adda.w	#DST_ROW,a3
	subq.l	#1,d2
	bne.s	.row
.done:
	movem.l	(sp)+,d2-d3/a2-a3
	rts


; d0.w	chunkyx [chunky-pixels]
; d1.w	chunkyy [chunky-pixels]
; d2.w	(scroffsx) [screen-pixels]
; d3.w	scroffsy [screen-pixels]
; d4.l	(rowlen) [bytes] -- offset between one row and the next in a bpl
; d5.l	(bplsize) [bytes] -- offset between one row in one bpl and the next bpl
; d6.l	(chunkylen) [bytes] -- offset between one row and the next in chunkybuf

	XDEF	c2p_vga_030_k_init
c2p_vga_030_k_init
	movem.l	d2-d3,-(sp)
	andi.l	#$ffff,d0
	mulu.w	d0,d3
	lsr.l	#3,d3
	move.l	d3,c2p_vga_030_k_scroffs
	mulu.w	d0,d1
	move.l	d1,c2p_vga_030_k_pixels
	movem.l	(sp)+,d2-d3
	rts

; a0	c2pscreen
; a1	bitplanes

	XDEF	c2p_vga_030_k
c2p_vga_030_k
	movem.l	d2-d7/a2-a6,-(sp)

	move.l	#$00ff00ff,a6

	add.w	#BPLSIZE,a1
c2p_vga_030_k_smc1 EQU *-2
	add.l	c2p_vga_030_k_scroffs,a1

	lea	c2p_vga_030_k_fastbuf,a3

	move.l	a0,a2
	sub.l	c2p_vga_030_k_pixels,a2	; X-Wing: the source read downwards
	cmp.l	a0,a2
	beq	.none

	subq.l	#4,a2
	move.l	a1,-(sp)

	move.l	#$f0f0f0f0,d6

	move.l	-(a0),d2
	move.l	d2,d7
	lsl.l	#4,d7
	move.l	-(a0),d0
	move.l	-(a0),d3
	move.l	-(a0),d1
	eor.l	d0,d7
	and.l	d6,d7
	eor.l	d7,d0
	lsr.l	#4,d7
	eor.l	d7,d2
	move.l	d3,d7
	lsl.l	#4,d7
	eor.l	d1,d7
	and.l	d6,d7
	eor.l	d7,d1
	move.l	d2,(a3)+
	lsr.l	#4,d7
	eor.l	d7,d3
	move.l	d3,(a3)+

	move.l	-(a0),d4
	move.l	d4,d7
	lsl.l	#4,d7
	move.l	-(a0),d2
	move.l	-(a0),d5
	move.l	-(a0),d3
	eor.l	d2,d7
	and.l	d6,d7
	eor.l	d7,d2
	lsr.l	#4,d7
	eor.l	d7,d4
	move.l	d5,d7
	lsl.l	#4,d7
	eor.l	d3,d7
	and.l	d6,d7
	eor.l	d7,d3
	move.l	d4,(a3)+
	lsr.l	#4,d7
	eor.l	d7,d5
	move.l	d5,(a3)+

	move.w	d2,d7			; Swap 16x2
	move.w	d0,d2
	swap	d2
	move.w	d2,d0
	move.w	d7,d2

	move.w	d3,d7
	move.w	d1,d3
	swap	d3
	move.w	d3,d1
	move.w	d7,d3
	exg	d0,d2			; X-Wing: byte position bit 1 complemented
	exg	d1,d3

	bra.s	.start1
.x1
	move.l	-(a0),d0
	move.l	-(a0),d3
	move.l	-(a0),d1
	move.l	d7,BPLSIZE(a1)
c2p_vga_030_k_smc2 EQU *-2
	move.l	d2,d7
	lsl.l	#4,d7
	eor.l	d0,d7
	and.l	d6,d7
	eor.l	d7,d0
	lsr.l	#4,d7
	eor.l	d7,d2
	move.l	d3,d7
	lsl.l	#4,d7
	eor.l	d1,d7
	and.l	d6,d7
	eor.l	d7,d1
	move.l	d2,(a3)+
	lsr.l	#4,d7
	eor.l	d7,d3
	move.l	d3,(a3)+
	move.l	d5,a5

	move.l	-(a0),d4
	move.l	d4,d7
	lsl.l	#4,d7
	move.l	-(a0),d2
	move.l	-(a0),d5
	move.l	-(a0),d3
	move.l	a4,(a1)+
	eor.l	d2,d7
	and.l	d6,d7
	eor.l	d7,d2
	lsr.l	#4,d7
	eor.l	d7,d4
	move.l	d5,d7
	lsl.l	#4,d7
	eor.l	d3,d7
	and.l	d6,d7
	eor.l	d7,d3
	lsr.l	#4,d7
	eor.l	d7,d5

	move.w	d2,d7			; Swap 16x2
	move.w	d0,d2
	swap	d2
	move.w	d2,d0
	move.l	d4,(a3)+
	move.w	d7,d2

	move.w	d3,d7
	move.w	d1,d3
	move.l	d5,(a3)+
	swap	d3
	move.w	d3,d1
	move.w	d7,d3
	exg	d0,d2			; X-Wing: byte position bit 1 complemented
	exg	d1,d3

	move.l	a5,-BPLSIZE-4(a1)
c2p_vga_030_k_smc3 EQU *-2
.start1
	move.l	#$33333333,d5

	move.l	d2,d7			; Swap 2x2
	lsr.l	#2,d7
	eor.l	d0,d7
	and.l	d5,d7
	eor.l	d7,d0
	lsl.l	#2,d7
	eor.l	d7,d2

	move.l	d3,d7
	lsr.l	#2,d7
	eor.l	d1,d7
	and.l	d5,d7
	eor.l	d7,d1
	lsl.l	#2,d7
	eor.l	d7,d3

	move.l	a6,d4
	move.l	#$55555555,d5

	move.l	d1,d7
	lsr.l	#8,d7
	eor.l	d0,d7
	and.l	d4,d7
	eor.l	d7,d0
	lsl.l	#8,d7
	eor.l	d7,d1
	exg	d0,d1			; X-Wing: byte position bit 0 complemented

	move.l	d1,d7
	lsr.l	#1,d7
	eor.l	d0,d7
	and.l	d5,d7
	eor.l	d7,d0
	move.l	d0,BPLSIZE*2(a1)
c2p_vga_030_k_smc4 EQU *-2
	add.l	d7,d7
	eor.l	d1,d7

	move.l	d3,d1
	lsr.l	#8,d1
	eor.l	d2,d1
	and.l	d4,d1
	eor.l	d1,d2
	lsl.l	#8,d1
	eor.l	d1,d3
	exg	d2,d3

	move.l	d3,d1
	lsr.l	#1,d1
	eor.l	d2,d1
	and.l	d1,d5
	eor.l	d5,d2
	move.l	d2,a4
	move.l	-(a0),d2
	add.l	d5,d5
	eor.l	d3,d5

	cmpa.l	a0,a2
	bne	.x1
.x1end
	move.l	d7,BPLSIZE(a1)
c2p_vga_030_k_smc5 EQU *-2
	move.l	a4,(a1)+
	move.l	d5,-BPLSIZE-4(a1)
c2p_vga_030_k_smc6 EQU *-2

	move.l	(sp)+,a1
	add.l	#BPLSIZE*4,a1
c2p_vga_030_k_smc7 EQU *-4

	move.l	c2p_vga_030_k_pixels,d0
	lsr.l	#1,d0
	lea	c2p_vga_030_k_fastbuf,a0
	lea	4(a0,d0.l),a2

	move.l	(a0)+,d0
	move.l	#$55555555,d4
	move.l	#$33333333,d5
	move.l	#$00ff00ff,d6
	move.l	(a0)+,d1
	move.l	(a0)+,d2
	move.l	(a0)+,d3

	move.w	d2,d7			; Swap 16x2
	move.w	d0,d2
	swap	d2
	move.w	d2,d0
	move.w	d7,d2

	move.w	d3,d7
	move.w	d1,d3
	swap	d3
	move.w	d3,d1
	move.w	d7,d3
	exg	d0,d2			; X-Wing: byte position bit 1 complemented
	exg	d1,d3

	move.l	d2,d7			; Swap 2x2
	lsr.l	#2,d7
	eor.l	d0,d7
	and.l	d5,d7
	eor.l	d7,d0
	lsl.l	#2,d7
	eor.l	d7,d2

	move.l	d3,d7
	lsr.l	#2,d7
	eor.l	d1,d7
	and.l	d5,d7
	eor.l	d7,d1
	lsl.l	#2,d7
	eor.l	d7,d3

	move.l	d1,d7
	lsr.l	#8,d7
	bra.s	.start2
.x2
	move.l	(a0)+,d1
	move.l	(a0)+,d2
	move.l	(a0)+,d3
	move.l	d7,BPLSIZE(a1)
c2p_vga_030_k_smc8 EQU *-2
	move.w	d2,d7			; Swap 16x2
	move.w	d0,d2
	swap	d2
	move.w	d2,d0
	move.w	d7,d2

	move.w	d3,d7
	move.w	d1,d3
	swap	d3
	move.w	d3,d1
	move.w	d7,d3
	exg	d0,d2			; X-Wing: byte position bit 1 complemented
	exg	d1,d3

	move.l	d2,d7			; Swap 2x2
	lsr.l	#2,d7
	eor.l	d0,d7
	move.l	a4,(a1)+
	and.l	d5,d7
	eor.l	d7,d0
	lsl.l	#2,d7
	eor.l	d7,d2

	move.l	d3,d7
	lsr.l	#2,d7
	eor.l	d1,d7
	and.l	d5,d7
	eor.l	d7,d1
	lsl.l	#2,d7
	eor.l	d7,d3

	move.l	d1,d7
	lsr.l	#8,d7
	move.l	a5,-BPLSIZE-4(a1)
c2p_vga_030_k_smc9 EQU *-2
.start2

	eor.l	d0,d7
	and.l	d6,d7
	eor.l	d7,d0
	lsl.l	#8,d7
	eor.l	d7,d1
	exg	d0,d1

	move.l	d1,d7
	lsr.l	#1,d7
	eor.l	d0,d7
	and.l	d4,d7
	eor.l	d7,d0
	add.l	d7,d7
	eor.l	d1,d7

	move.l	d3,d1
	move.l	d0,BPLSIZE*2(a1)
c2p_vga_030_k_smc10 EQU *-2
	lsr.l	#8,d1
	eor.l	d2,d1
	and.l	d6,d1
	eor.l	d1,d2
	lsl.l	#8,d1
	eor.l	d1,d3
	exg	d2,d3

	move.l	d3,d1
	lsr.l	#1,d1
	eor.l	d2,d1
	and.l	d4,d1
	eor.l	d1,d2
	add.l	d1,d1
	eor.l	d1,d3

	move.l	(a0)+,d0
	move.l	d2,a4
	move.l	d3,a5

	cmpa.l	a0,a2
	bne	.x2

	move.l	d7,BPLSIZE(a1)
c2p_vga_030_k_smc11 EQU *-2
	move.l	a4,(a1)+
	move.l	a5,-BPLSIZE-4(a1)
c2p_vga_030_k_smc12 EQU *-2

.none
	movem.l	(sp)+,d2-d7/a2-a6
	rts

	section	.bss,bss

c2p_vga_030_k_scroffs	ds.l	1
c2p_vga_030_k_pixels	ds.l	1

c2p_vga_030_k_fastbuf	ds.b	CHUNKYXMAX*CHUNKYYMAX/2
