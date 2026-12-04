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

RESOLVER equ	1			; DX:AX from the memory callback CS:[2Eh]
SP_ROW	equ	10			; SP = BP - 10: the callback's two argument words
CS_X	equ	$1a4			; x, then y
CS_DESC	equ	$1a8			; the descriptor's copy (destination, row table, clip)
CS_CUT	equ	$1b4			; a cut record's right cut
BUF	equ	$34			; the scratch buffer CS:0034h ...
BUFEND	equ	$1a4			; ... to CS:01A4h, x (the descriptor's copy after it)
CS_END	equ	$1b6			; CS:0000-01B5h

rt_hle_image_draw:
	include	"image_draw.i"
