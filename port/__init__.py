"""Wing Commander 2's facts for the shared x86 translator (translator/port.py).

The tables are in annotations/ (modules.csv, irq-handlers.csv, irq-ports.csv and the older
ones); the image model is tools/wc2_model.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import wc2_model as MODEL  # noqa: E402

# The generator name in the G1 header.
VERSION = "wc2-gen 3 (ir, 68020)"

OPTIONS = {
    "cpu": "8086+186",      # the 80186 forms the drivers use (docs/external-surface.md)
    "overlays": "stubs",    # Borland VROOMM (docs/vroomm.md)
    "interrupts": "async",  # the footprint proof (docs/irq-plan.md)
    "drivers": True,        # TM.DRV, SUPERTM.DRV and STRAX.DRV at their measured segments
    "ems": "es-guard",     # ES accesses guarded, DS guarded in listed code (annotations/ems-ds.csv)
}

# The ignored inputs `make gen` reads: the pinned install (the model's REF) and the
# reference runs (its RUNS).
GEN_INPUTS = ("ref/WING2", "tmp/pc-runs")

LOADSEG = 0x0824

# The reference BIOS's handlers (linear): the INT 08h chain (F000:FEA5) and the keyboard
# hook's INT 15h (F000:CBA0).
BIOS_ENTRY = 0xFFEA5
BIOS_INT15 = 0xFCBA0

# The graphics drivers write video memory; the root does not.
VRAM_MODULES = ("TM.DRV", "SUPERTM.DRV")

# INT 15h's handler is the keyboard intercept the BIOS INT 09h handler calls for each scan
# code: AH = 4Fh, AL the scan code, CF set at entry.
IRQ_ENTRY = {("WC2.EXE", 0x0FD93): ({"ax": ("p", ("r", 0, 0xFF), ("c", 0x4F))}, {"CF": ("c", 1)})}

GUEST_VECTORS = frozenset({0x00, 0x08, 0x0F, 0x15, 0x23, 0x24, 0x3F})

SYNC_SYMBOL = "WC2_SYNC"

# The transitional variants where this port's translator differs (translator/port.py
# VARIANT_DEFAULTS).
VARIANTS = {
    "smc_form_switch": True,        # the start-up ja/jb region as a switch over its forms
    "smc_operand_cs_load": True,    # the start-up mov ah,imm8 operand as a CS load
    "vga_xrefs": False,
    "far_branches": True,
    "code_sections": False,
    "audit_copies_apart": True,
    "sync_sizes": True,
    "outline_unfused": True,
    "lower_rep_short": True,
    "irq_ctx_limit": 8,
    "irq_joined_consts": False,
    "irq_kept_facts": False,
    "irq_narrow": False,
    "irq_if_kept_pairs": True,      # a flags.csv pair's POPF restoring the IF it found: no sync point
}
