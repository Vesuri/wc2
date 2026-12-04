; Native compute row (annotations/hle.csv kind compute; docs/native-compute.md, the
; contract from Secret Weapons of Luftwaffe through X-Wing), on the generated
; state-block equates. Owner authorization 2026-12-02 (open-work 37).
;
; rt_hle_stm_image_draw: SUPERTM.DRV's run-length image drawer (0000:71BE,
; SUPERTM.DRV+071CA; the intro's starfield, space station and emperor), from its
; CLD (+071D0, after PUSH BP, SI, DI, DS) to its RETF (+072D9). The arguments,
; the image format, the two paths and the records are TM.DRV's image drawer's
; (compute_image.s, its contract), instruction for instruction from the image's
; LDS on, with other CS variables: x and y at CS:06C6h, the descriptor's copy at
; CS:06CAh (the destination, the row table, the clip window), the cut at
; CS:06D6h, the scratch buffer CS:0582h to CS:06C6h. It has no memory callback
; and no index bound: the image's far pointer is [bp+0Ch] itself (LDS), and
; [bp+0Ch] is not written. Its loop heads lie where TM.DRV's do, 6300h later
; (+07272, +072A5, +072DD, +073B3, +073DE, +073FF: the resumes 2, 3, 5-8).
; Declined (d7 = 0) as TM.DRV's, without the callback's case and with SP BP - 6;
; the bytes it declines to meet: the stack words (BP - 14 to BP + 12h) and
; CS:0000-06D7h. The body: image_draw.i.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_stm_image_draw
	xref	rt_ems_ds
	xref	rt_vram_mark

RESOLVER equ	0			; the image's far pointer at [bp+0Ch] (LDS)
SP_ROW	equ	6			; SP = BP - 6: PUSH SI, DI, DS
CS_X	equ	$6c6			; x, then y
CS_DESC	equ	$6ca			; the descriptor's copy (destination, row table, clip)
CS_CUT	equ	$6d6			; a cut record's right cut
BUF	equ	$582			; the scratch buffer CS:0582h ...
BUFEND	equ	$6c6			; ... to CS:06C6h, x (the descriptor's copy after it)
CS_END	equ	$6d8			; CS:0000-06D7h

rt_hle_stm_image_draw:
	include	"image_draw.i"
