; The present's compare (D19, video.c present): a marked row's 32-pixel blocks
; against the history of the pixels last passed on, the changed blocks copied
; into it, as a mask of the row's blocks (bit k: x 32k).
;
; uint16_t rt_changed_blocks(const uint32_t *s, uint32_t *h, int k_hi, int k_lo)
; s: the span's first long (guest memory is reversed: the row's last four
; pixels); h: the history's long at the same place (the history is kept in
; guest memory's order, so both run upward); the blocks k_hi down to k_lo.
; A block compares by CMPM.L until a long differs, then copies the block's
; rest. gcc's ABI: arguments on the stack, d0 the result, d0-d1/a0-a1 scratch.

	xdef	rt_changed_blocks

	section	.text,code

rt_changed_blocks:
	movem.l	d2/a2,-(sp)
	movea.l	12(sp),a0		; s
	movea.l	16(sp),a1		; h
	move.l	20(sp),d1		; k
	move.l	24(sp),d2		; k_lo
	moveq	#0,d0
	cmp.l	d2,d1
	blt	.out
.blk:	lea	32(a0),a2		; the block's end
	rept	8
	cmpm.l	(a0)+,(a1)+
	bne	.d
	endr
.next:	subq.l	#1,d1
	cmp.l	d2,d1
	bge	.blk
.out:	movem.l	(sp)+,d2/a2
	rts
.d:	move.l	-4(a0),-4(a1)		; the differing long, then the block's rest
	bset	d1,d0
	cmpa.l	a2,a0
	beq	.next
.c:	move.l	(a0)+,(a1)+
	cmpa.l	a2,a0
	bne	.c
	bra	.next
