; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md) on the
; generated state-block equates. Owner authorization 2026-12-04 (open-work 40), the
; keyboard state's read in the row 2026-12-06 (design.md D25).
;
; rt_hle_key_scan: the game's key reader (WC2.EXE+10100, 1010:0000, compiled C), its
; scan over every scan code from XOR SI, SI (+10213) to the code after it (+10359):
; for SI from 0 to FFh, when DGROUP's word [D174h] is not 0, strchr(DS:A346h, SI)
; (WC2.EXE+56EF0, 56EF:0000, reached by the far call 1967:0020 at +10224 through the
; stub's far jump; Pascal, RETF 6) passes over the scan codes in that string (a 0
; finds the string's end: SI 0 is passed over); for any other code AL = the code's
; state DS:[SI+D184h] (the keyboard handler's table, admitted in the row by D25),
; [bp-6] = AL, and a code whose state is 0 is done. A code whose state is not 0
; continues at the endpoint +10240 in generated code and comes back at the re-entry
; +1034F (INC SI).
;
; Here: the codes strchr finds as a 256-bit set built once an entry from the string,
; so a code costs a bit test and, when not passed over, its state's read; the stack
; words, [bp-6], the registers and the flags written once at the exit as the original
; leaves them: the last strchr call's eight stack words (DS, A346h, SI, the CS:IP 0129h
; of the call's return, BP, DI, the FLAGS word its PUSHF stores: the CMP of [D174h]
; with 0, IF, DF, bits 12-15); DX (strchr's result's segment, DS, or 0), AX (AL the
; last state read, AH 0 after a call that found nothing; at the end after a call that
; found FFh the OR AX, DX of its offset and DS), ES (DS) after a call; [bp-6] the last
; state read; the flags of the CMP [bp-6], 0 at +10240 or of the CMP SI, 100h at
; +10359. d7 out: 2 +10240, 3 +10359 (1 is the call +10224, never taken: strchr is
; computed here).
;
; Declined (d7 = 0) before any write: TF set; SS or DS at D001h or above; SP not
; BP - 0Ah (a word left pushed), below 10h (the call's words would wrap) or above
; FFF0h; at the re-entry SI at 100h or above; [bp-6] or the call's words (SS:SP - 10h
; to SP) meeting the key table DS:D184h-D283h; with [D174h] not 0 also the stub's entry
; not the far jump to its overlay (EA 0000 and the stub's word 10h, as the generated
; stub cell reads it; else the generated code takes the overlay trap), no 0 in the
; string before its segment's end, or [bp-6] or the call's words meeting [D174h], the
; string or the stub.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh, a4/a5 SI/DI,
; a1/a2/a3 ES/SS/DS bases (a6 - 7FFFh - segment * 16), a6 TOP (guest byte L at
; TOP - L); d6.l = CS at entry; d7 the entry (0 +10213, 1 +1034F); d6, d7, a0 scratch.
; The byte at DS:X is $7fff-X(a3), the word -1 lower; the byte at SS:SP + k is
; 0(a2, d4 - k), the word -1 lower.

	include	"equates.i"

	xdef	rt_hle_key_scan

STUBSEG	equ	$1967+LOADSEG		; strchr's overlay stub
RET_IP	equ	$0129			; the IP after the call 1967:0020 (+10229)
GATE	equ	$d174			; DGROUP: the word that enables the pass-over
KEYS	equ	$d184			; DGROUP: the key table, a byte a scan code
SKIP	equ	$a346			; the string of the codes passed over
SET	equ	0			; the native frame: the codes strchr finds (32 bytes)
S_D1	equ	32			; the saved registers
S_D3	equ	36
S_CS	equ	40
S_A1	equ	44
S_A4	equ	48

key_decline:
	lea	S_D1(sp),sp
	movem.l	(sp)+,d1/d3/d6/a1/a4
	moveq	#0,d7
	rts

; carry set when [d6, d7) meets [a0, a4) (linear, ends exclusive)
key_meet:
	cmp.l	a4,d6
	bcc.s	.no
	cmp.l	a0,d7
	bls.s	.no
	ori.b	#1,ccr
	rts
.no:	andi.b	#$fe,ccr
	rts

; carry set when [d6, d7) meets the call's words [a1 - 10h, a1) or [bp-6] at a1 + 4
; (a1 SS:SP, linear); a0 a4 clobbered
key_meets:
	lea	-16(a1),a0
	movea.l	a1,a4
	bsr.s	key_meet
	bcs.s	.x
	lea	4(a1),a0
	lea	5(a1),a4
	bsr.s	key_meet
.x:	rts

; d6.l := DS's base, linear
key_ds:
	moveq	#0,d6
	move.w	G_DS(a6),d6
	lsl.l	#4,d6
	rts

rt_hle_key_scan:
	movem.l	d1/d3/d6/a1/a4,-(sp)
	lea	-S_D1(sp),sp
	move.l	d7,d3			; the entry
	tst.b	G_TF(a6)
	bne	key_decline
	cmpi.w	#$d001,G_SS(a6)
	bcc	key_decline
	cmpi.w	#$d001,G_DS(a6)
	bcc	key_decline
	move.w	d4,d6
	eori.w	#$7fff,d6		; SP
	cmpi.w	#$10,d6
	bcs	key_decline
	cmpi.w	#$fff0,d6
	bhi	key_decline
	move.w	d5,d7
	eori.w	#$7fff,d7		; BP
	sub.w	d6,d7
	cmpi.w	#$a,d7
	bne	key_decline
	moveq	#0,d1			; XOR SI, SI
	tst.l	d3
	beq.s	.si
	move.w	a4,d1
	cmpi.w	#$100,d1
	bcc	key_decline
	addq.w	#1,d1			; INC SI
.si:	and.l	#$ffff,d6
	moveq	#0,d7
	move.w	G_SS(a6),d7
	lsl.l	#4,d7
	add.l	d7,d6
	movea.l	d6,a1			; SS:SP, linear
	bsr	key_ds
	add.l	#KEYS,d6
	move.l	d6,d7
	add.l	#$100,d7
	bsr	key_meets		; the key table
	bcs	key_decline
	move.w	$7ffe-GATE(a3),d3	; [D174h]
	beq	.scan			; no strchr call
	lea	-STUBSEG*16(a6),a0	; the stub: its byte k at -k(a0)
	cmpi.b	#$ea,-$20(a0)
	bne	key_decline
	tst.b	-$21(a0)
	bne	key_decline
	tst.b	-$22(a0)
	bne	key_decline
	move.w	-$24(a0),d7
	cmp.w	-$11(a0),d7
	bne	key_decline
	bsr	key_ds
	add.l	#GATE,d6
	moveq	#2,d7
	add.l	d6,d7
	bsr	key_meets		; [D174h]
	bcs	key_decline
	move.l	#STUBSEG*16+$10,d6
	move.l	#STUBSEG*16+$25,d7
	bsr	key_meets		; the stub's word 10h and entry
	bcs	key_decline
	moveq	#7,d7
	movea.l	sp,a0
.clr:	clr.l	(a0)+
	dbf	d7,.clr
	bset	#0,SET(sp)		; 0: the string's end
	lea	$7fff-SKIP+1(a3),a0	; the string: its byte k at -k-1(a0)
	lea	-$8000(a3),a4		; DS:FFFFh's byte
	moveq	#0,d6
.str:	cmpa.l	a4,a0
	bls	key_decline		; no 0 before the segment's end
	move.b	-(a0),d7
	beq.s	.end0
	move.b	d7,d6
	lsr.b	#3,d6
	bset	d7,SET(sp,d6.w)		; a code strchr finds
	bra.s	.str
.end0:	move.l	a3,d7
	add.l	#$7fff-SKIP+1,d7
	sub.l	a0,d7			; its bytes with the 0
	bsr	key_ds
	add.l	#SKIP,d6
	add.l	d6,d7
	bsr	key_meets		; the string
	bcs	key_decline
	; no decline after this point
.scan:	movea.w	d1,a1			; the first SI
	lea	$7fff-KEYS+1(a3),a0
	suba.l	d1,a0			; the key table: SI's state at -(a0)
	moveq	#0,d7			; no state read yet
.loop:	cmpi.w	#$100,d1		; CMP SI, 100h; JGE
	bge.s	.end
	tst.w	d3
	beq.s	.key
	move.w	d1,d6
	lsr.w	#3,d6
	btst	d1,SET(sp,d6.w)
	beq.s	.key
	subq.l	#1,a0			; strchr finds it: passed over
	addq.w	#1,d1			; INC SI
	bra.s	.loop
.key:	moveq	#1,d7
	move.b	-(a0),d0		; MOV AL, [SI+D184h]
	bne.s	.down
	addq.w	#1,d1			; INC SI
	bra.s	.loop

.down:	move.b	d0,-4(a2,d4.w)		; [bp-6] = AL
	moveq	#0,d6
	tst.b	d0
	bpl.s	.ds
	moveq	#8,d6			; SF
.ds:	move.w	d6,G_FL(a6)		; CMP [bp-6], 0
	move.b	d0,G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#2,d7			; +10240
	tst.w	d3
	beq	.out			; no strchr call
	and.w	#$ff,d0			; AH 0: strchr found nothing
	clr.w	d2			; DX 0
	move.w	d1,d6			; the last call's SI
	bra	.calls

.end:	move.w	#4,G_FL(a6)		; CMP SI, 100h at 100h: ZF
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	tst.w	d7
	beq.s	.e0
	clr.b	-4(a2,d4.w)		; [bp-6]: the last state read, 0
.e0:	moveq	#3,d7			; +10359
	move.w	a1,d6
	cmpi.w	#$100,d6
	bcc	.out			; no code scanned
	tst.w	d3
	beq	.out			; no strchr call: AL the last state, 0
	btst	#7,SET+31(sp)
	beq.s	.nf
	lea	$7fff-SKIP+1(a3),a0	; strchr found FFh: DX:AX its place
	move.w	#SKIP-1,d0
.f:	addq.w	#1,d0
	cmpi.b	#$ff,-(a0)
	bne.s	.f
	move.w	G_DS(a6),d2		; MOV DX, ES
	or.w	d2,d0			; OR AX, DX
	bra.s	.ff
.nf:	clr.w	d0			; AL the state 0, AH 0
	clr.w	d2
.ff:	move.w	#$ff,d6			; the last call's SI
.calls:	; the last call's words: PUSH DS, A346h, SI; CALLF's CS, IP; PUSH BP, DI; PUSHF
	lea	-1(a2,d4.w),a0		; the word at SS:SP - k is k(a0)
	move.w	G_DS(a6),2(a0)
	move.w	#SKIP,4(a0)
	move.w	d6,6(a0)
	move.w	S_CS+2(sp),8(a0)
	move.w	#RET_IP,10(a0)
	move.w	d5,d6
	eori.w	#$7fff,d6
	move.w	d6,12(a0)		; BP
	move.w	a5,14(a0)		; DI
	bsr.s	key_flags
	move.w	d6,16(a0)		; PUSHF
	move.w	G_DS(a6),G_ES(a6)	; LES DI: ES the string's segment
	movea.l	a3,a1
	bra.s	.fin
.out:	movea.l	S_A1(sp),a1
.fin:	movea.w	d1,a4			; SI
	move.l	S_D1(sp),d1
	move.l	S_D3(sp),d3
	lea	S_A4+4(sp),sp
	rts

; d6.w := the FLAGS word strchr's PUSHF stores: the CMP of [D174h] (not 0) with 0
; (CF OF ZF AF 0, SF its sign, PF its low byte's parity), bit 1, IF, DF (TF is 0),
; bits 12-15 from G_FX
key_flags:
	move.l	d7,-(sp)
	move.w	$7ffe-GATE(a3),d7
	moveq	#2,d6
	tst.w	d7
	bpl.s	.1
	or.w	#$80,d6			; SF
.1:	move.l	d1,-(sp)
	move.b	d7,d1
	lsr.b	#4,d1
	eor.b	d1,d7
	move.b	d7,d1
	lsr.b	#2,d1
	eor.b	d1,d7
	move.b	d7,d1
	lsr.b	#1,d1
	eor.b	d1,d7			; bit 0: odd parity
	move.l	(sp)+,d1
	btst	#0,d7
	bne.s	.2
	or.w	#$04,d6			; PF
.2:	tst.b	G_IF(a6)
	beq.s	.3
	or.w	#$200,d6
.3:	tst.b	G_DF(a6)
	beq.s	.4
	or.w	#$400,d6
.4:	or.w	G_FX(a6),d6
	move.l	(sp)+,d7
	rts
