; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-02 (open-work 37).
;
; rt_hle_alloc_scan: the game's block allocator (WC2.EXE+16254, 15AD:0784, compiled
; C, 28% of a scene load on the 68030 model) from its scan's loop head (+162F4) to
; the RETF (+165AC). Its frame: [bp+6] the size (dword, rounded as the flags in SI
; ask), SI the flags, [bp-4] L the descriptor walked (a linear address), [bp-8] R
; the result's linear address, [bp-0Ch] a size, [bp-10h] K, [bp-14h] F the flags
; dword a block taken gets, [bp-18h] P and [bp-1Ch] Q far pointers. DGROUP: [DF50h]
; the heap's base, [DF54h] its length (E = their sum, the descriptors' end),
; [DF58h] the descriptor table's start, [A92Eh] the spare descriptors. A descriptor
; is 8 bytes: the block's linear address, its size (bits 0-19) and flags (bit 31
; used). Each descriptor is reached through the pointer helper WC2.EXE+56E50
; (56E5:0000, linear to segment:offset, RETF 4), the one entry of the overlay
; whose stub is 195E (the far call 195E:0020 through the stub's entry).
;
; The walk: a used descriptor or one smaller than the size is passed; an equal one
; is taken (its flags or F, R its address); a larger one is split: the table's last
; free descriptor gives up 8 bytes when it ends at the table's start and is larger
; than 8 (one more spare), the table grows by one descriptor when the spares do not
; cover it (the start moves down 8; the descriptors from it to L move down 8), the
; descriptor before L takes the size with F, L's moves up by the size. At the end
; R is rounded (SI & 3: 1 even, 2 paragraph) when not 0 and the helper converts it
; (DX:AX); POP SI, LEAVE.
;
; Written as the original writes them: the frame's words, the five stack words of
; the last helper call (R, CS:IP 0ADAh, BP), the descriptors, [DF58h], [A92Eh];
; left as the original leaves them: AX DX (the helper's result), BX CX ES (the last
; writes on the path taken), SI, BP, SP, OF SF ZF CF PF (the helper's AND AX, 0Fh;
; AF is undefined there and kept). d7 = 1 (the RETF).
;
; Declined (d7 = 0) before any write: TF set; SS or DS at D001h or above; SP not
; BP - 1Eh, or the frame (BP - 28h to BP + 0Bh) wrapping; the helper's stub entry
; not the far jump to its overlay (EA 0000 and the stub's word 10h, as the
; generated stub cell reads it; else the generated code takes the overlay trap);
; L past E; the bytes the walk can reach (min(L, start) - 8 to E + 16) below 0, at
; A0000h or above, or meeting the frame, DGROUP's DF50h-DF5Bh or A92Eh-A92Fh, or the
; stub.
;
; The walk and the table's move-down keep L, K and the descriptor's address in
; registers (open-work 47); the frame's dwords, ES and BX are written once, with the
; values the original's last step leaves.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest
; byte L at TOP - L); d6.l = CS at entry; d6, d7, a0 scratch. Here a0 is the frame:
; the word at SS:BP + k is -k-1(a0), the dword -k-3(a0); a descriptor at linear X
; has a1 = TOP - X, its dword k at -k-3(a1).

	include	"equates.i"

	xdef	rt_hle_alloc_scan

STUBSEG	equ	$195e+LOADSEG		; the helper's overlay stub
RET_IP	equ	$0ada			; the IP after the last helper call (+165AA)
HEAPEND	equ	$a0000			; the walk stays below video memory
D_BASE	equ	$7ffc-$df50		; DGROUP dwords and words off a3
D_LEN	equ	$7ffc-$df54
D_START	equ	$7ffc-$df58
D_SPARE	equ	$7ffe-$a92e
F_L	equ	1			; frame dwords off a0: [bp-4] ...
F_R	equ	5			; [bp-8]
F_SIZE	equ	9			; [bp-0Ch]
F_K	equ	13			; [bp-10h]
F_F	equ	17			; [bp-14h]
F_P	equ	21			; [bp-18h]
F_Q	equ	25			; [bp-1Ch]
F_QOFF	equ	27			; the word [bp-1Ch]
F_SI	equ	29			; the word [bp-1Eh]: SI pushed
F_REQ	equ	-9			; [bp+6]
F_ARG	equ	31			; the helper's argument, SP - 4 = BP - 22h
F_RET	equ	35			; its CS:IP, BP - 26h
F_BP	equ	39			; its BP, the word BP - 28h

alloc_decline:
	movem.l	(sp)+,d0-d3/d6
	moveq	#0,d7
	rts

; d7.l a linear address: d6.l := the helper's segment:offset ((d7 >> 4) & FFFFh,
; d7 & 0Fh), a1 := TOP - (d7 & FFFFFh); d7 kept
alloc_far:
	move.l	d7,d6
	and.l	#$fffff,d6
	movea.l	a6,a1
	suba.l	d6,a1
	lsl.l	#8,d6
	lsl.l	#4,d6
	rol.w	#4,d6
	rts

; d6.l the far pointer LES loads: BX (d3) its offset, ES its segment
alloc_les:
	move.w	d6,d3
	swap	d6
	move.w	d6,G_ES(a6)
	rts

; d2.l, d3.l a protected range [d2, d3): carry set when it meets [d6, d7)
alloc_meet:
	cmp.l	d7,d2
	bge.s	.no
	cmp.l	d3,d6
	bge.s	.no
	ori.b	#1,ccr
	rts
.no:	andi.b	#$fe,ccr
	rts

rt_hle_alloc_scan:
	movem.l	d0-d3/d6,-(sp)
	tst.b	G_TF(a6)
	bne	alloc_decline
	cmpi.w	#$d001,G_SS(a6)
	bcc	alloc_decline
	cmpi.w	#$d001,G_DS(a6)
	bcc	alloc_decline
	move.w	d5,d7
	eori.w	#$7fff,d7		; BP
	cmpi.w	#$28,d7
	bcs	alloc_decline
	cmpi.w	#$fff5,d7
	bcc	alloc_decline
	move.w	d4,d6
	eori.w	#$7fff,d6
	addi.w	#$1e,d6
	cmp.w	d6,d7
	bne	alloc_decline
	lea	-STUBSEG*16(a6),a0	; the stub: its byte k at -k(a0)
	cmpi.b	#$ea,-$20(a0)
	bne	alloc_decline
	tst.b	-$21(a0)
	bne	alloc_decline
	tst.b	-$22(a0)
	bne	alloc_decline
	move.w	-$24(a0),d6
	cmp.w	-$11(a0),d6
	bne	alloc_decline
	movea.l	a2,a0
	adda.w	d5,a0			; the frame
	move.l	F_L(a0),d6
	move.l	D_START(a3),d7
	cmp.l	d7,d6
	ble.s	.lo
	move.l	d7,d6
.lo:	subq.l	#8,d6			; the lowest byte reached
	bmi	alloc_decline
	move.l	D_BASE(a3),d7
	add.l	D_LEN(a3),d7
	bvs	alloc_decline
	moveq	#16,d0
	add.l	d0,d7			; past the highest
	bvs	alloc_decline
	cmp.l	#HEAPEND,d7
	bgt	alloc_decline
	move.l	d7,d2
	sub.l	d0,d2			; E
	cmp.l	F_L(a0),d2
	blt	alloc_decline		; L past E: its first read outside the range
	moveq	#0,d2
	move.w	G_SS(a6),d2
	lsl.l	#4,d2
	moveq	#0,d0
	move.w	d5,d0
	eori.w	#$7fff,d0
	add.l	d0,d2
	subi.l	#$28,d2
	moveq	#$34,d3
	add.l	d2,d3
	bsr	alloc_meet		; the frame and the helper's stack words
	bcs	alloc_decline
	moveq	#0,d2
	move.w	G_DS(a6),d2
	lsl.l	#4,d2
	move.l	d2,d0
	add.l	#$df50,d2
	moveq	#12,d3
	add.l	d2,d3
	bsr	alloc_meet		; the heap's DGROUP dwords
	bcs	alloc_decline
	move.l	d0,d2
	add.l	#$a92e,d2
	moveq	#2,d3
	add.l	d2,d3
	bsr	alloc_meet		; the spares
	bcs	alloc_decline
	move.l	#STUBSEG*16,d2
	moveq	#$25,d3
	add.l	d2,d3
	bsr	alloc_meet		; the stub
	bcs	alloc_decline
	movem.l	(sp)+,d0-d3
	move.l	(sp)+,d6
	move.w	d6,-(sp)		; CS for the last helper call's return
	move.l	d2,-(sp)		; AX's and DX's high words, kept
	move.l	d0,-(sp)
	move.l	D_BASE(a3),d0
	add.l	D_LEN(a3),d0		; E

.walk:	move.l	F_REQ(a0),d2		; the size asked
	move.l	F_L(a0),d3		; L, BX free until the walk's exit
	move.l	d3,d7
	bsr	alloc_far		; a1: L's descriptor
; +162F4: a descriptor a step, L in d3 and its descriptor at a1; the frame's L, P
; and size, ES and BX are written once, as the walk's last step leaves them
.loop:	move.l	-7(a1),d6		; the size and flags dword
	bmi.s	.pass			; used
	move.l	d6,d7
	and.l	#$fffff,d7
	cmp.l	d7,d2
	ble.s	.found			; not too small
.pass:	subq.l	#8,a1			; +1652F
	addq.l	#8,d3
	cmp.l	d3,d0
	bgt.s	.loop
	move.l	d3,F_L(a0)		; none: the last step's P, size, ES and BX
	move.l	d3,d7
	subq.l	#8,d7
	bsr	alloc_far
	move.l	d6,F_P(a0)
	bsr	alloc_les
	move.l	-7(a1),d7
	and.l	#$fffff,d7
	move.l	d7,F_SIZE(a0)
	bra	.end
.found:	move.l	d3,F_L(a0)
	move.l	d7,F_SIZE(a0)
	move.l	d3,d7
	bsr	alloc_far
	move.l	d6,F_P(a0)
	bsr	alloc_les
	cmp.l	F_SIZE(a0),d2
	blt.s	.split
	move.l	F_F(a0),d7		; +1650F: taken whole
	or.l	d7,-7(a1)
	move.l	-3(a1),F_R(a0)
	bra	.end
.next:	move.l	F_L(a0),d3		; +1652F from the split's test: on with the walk
	addq.l	#8,d3
	move.l	d3,F_L(a0)
	cmp.l	d3,d0
	ble	.end			; P, size, ES, BX, CX as the split left them
	move.l	d3,d7
	bsr	alloc_far
	move.l	F_REQ(a0),d2
	bra	.loop

.split:	bsr	.top			; +16363
	cmp.l	D_START(a3),d6
	blt.s	.room
	move.l	d0,d7			; +16395: Q = helper(E - 8)
	subq.l	#8,d7
	bsr	alloc_far
	move.l	d6,F_Q(a0)
	bsr	alloc_les
	move.l	-7(a1),d6
	bmi.s	.room			; used
	move.l	-3(a1),d7
	move.w	d6,d3			; BX = its size word, CX its top bits
	swap	d6
	move.w	d6,d1
	swap	d6
	andi.w	#$f,d1
	and.l	#$fffff,d6
	add.l	d6,d7
	cmp.l	D_START(a3),d7
	bne.s	.room			; not ending at the table's start
	move.w	F_QOFF(a0),d3		; +163F4
	moveq	#8,d7
	cmp.l	d7,d6
	bls.s	.room
	subq.l	#8,-7(a1)		; +16411: 8 bytes for one more spare
	addq.w	#1,D_SPARE(a3)
.room:	bsr	.top			; +16422
	cmp.l	D_START(a3),d6
	bge	.next
	subq.l	#8,D_START(a3)		; +16454: the table grows down
	move.l	D_START(a3),d2		; K
	move.l	F_L(a0),d0		; L (E no longer read)
	cmp.l	d0,d2
	bge.s	.kdone
	move.l	d2,d7
	bsr	alloc_far		; a1: K's descriptor
.kloop:	move.l	-11(a1),-3(a1)		; +1646D: K's descriptor := K + 8's
	move.l	-15(a1),-7(a1)
	subq.l	#8,a1
	addq.l	#8,d2
	cmp.l	d0,d2
	blt.s	.kloop
	move.l	d2,d7			; the last step's Q, ES and BX
	subq.l	#8,d7
	bsr	alloc_far
	move.l	d6,F_Q(a0)
	bsr	alloc_les
.kdone:	move.l	d2,F_K(a0)
	subq.l	#8,F_L(a0)		; +164BA
	move.l	F_L(a0),d7
	bsr	alloc_far
	move.l	d6,F_P(a0)
	bsr	alloc_les
	move.l	F_REQ(a0),d2
	move.l	d2,d7
	add.l	F_F(a0),d7
	move.l	d7,-7(a1)
	add.l	d2,-11(a1)
	sub.l	d2,-15(a1)
	move.l	-3(a1),F_R(a0)
	bra.s	.end

; d6.l := E - (spares << 3, a signed word); CX its low word, BX its high
.top:	move.w	D_SPARE(a3),d7
	lsl.w	#3,d7
	ext.l	d7
	move.l	d0,d6
	sub.l	d7,d6
	move.w	d6,d1
	move.l	d6,d7
	swap	d7
	move.w	d7,d3
	rts

.end:	move.l	F_R(a0),d7		; +16558
	beq.s	.conv
	move.w	a4,d6
	andi.w	#3,d6
	cmpi.w	#1,d6
	bne.s	.para
	addq.l	#1,d7
	andi.w	#$fffe,d7
	bra.s	.round
.para:	cmpi.w	#2,d6
	bne.s	.conv
	moveq	#15,d6
	add.l	d6,d7
	andi.w	#$fff0,d7
.round:	move.l	d7,F_R(a0)
.conv:	move.l	(sp)+,d0
	move.l	(sp)+,d2
	move.w	(sp)+,F_RET(a0)
	move.l	d7,F_ARG(a0)		; +1659F: PUSH R's words, CALL FAR, PUSH BP
	move.w	#RET_IP,F_RET+2(a0)
	move.w	d5,d6
	eori.w	#$7fff,d6
	move.w	d6,F_BP(a0)
	bsr	alloc_far
	move.w	d6,d0			; AX the offset
	swap	d6
	move.w	d6,d2			; DX the segment
	move.b	d7,d3			; BL = DL of the argument
	tst.w	d0			; AND AX, 0Fh
	move.w	ccr,G_FL(a6)
	move.b	d0,G_PF(a6)
	movea.w	F_SI(a0),a4		; POP SI
	move.w	d5,d6
	eori.w	#$7fff,d6
	addq.w	#2,d6
	eori.w	#$7fff,d6
	move.w	d6,d4			; LEAVE: SP = BP + 2 ...
	move.w	-1(a0),d5
	eori.w	#$7fff,d5		; ... BP = [BP]
	moveq	#0,d6
	move.w	G_ES(a6),d6
	lsl.l	#4,d6
	lea	-$7fff(a6),a1
	suba.l	d6,a1
	moveq	#1,d7
	rts
