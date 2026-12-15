#!/usr/bin/env python3
"""Derive an ASAP7 tech LEF that tells the router four rules KLayout checks.

    asap7-drc-lef.py <platform tech lef> <output lef>

ORFS's asap7 tech LEF (platforms/asap7/lef/asap7_tech_1x_201209.lef) leaves out
rules that the platform's own signoff deck (platforms/asap7/drc/asap7.lydrc)
enforces. TritonRoute routes to the LEF, reports 0 violations, and KLayout then
finds them in the GDS. On fir's 250 ps layout (2026-12-14) the 10 violations in
the design's own cells were two such families, and fixing them exposed a third:

  deck rule   what the deck asks                            what the LEF lacked
  ---------   -------------------------------------------   ------------------------
  V1.S.4      27 nm corner to corner between two V1, one     V1 had SPACING 0.018 only,
              with a 5 nm M2 end-cap and one without         so diagonal neighbours on
              (V1.S.3 asks 30 nm when neither has one)       the 36 nm grid (25.5 nm
                                                             apart) were legal
  M1.S.2      25 nm between two short (<= 36 nm) M1 edges,   nothing: a VIA12 dropped
              a notch inside one polygon included            at an output pin's edge
                                                             (AND3x1/OR3x1 Y) left a
                                                             9 nm step and a 20 nm notch
  M4.S.5,     44 nm parallel run between two wires on        nothing: a min-area patch
  M5.S.5      adjacent tracks (24 nm apart)                  overlapped a neighbour's
                                                             wire end by 1 nm

What is added, in rules TritonRoute's checker (drt/src/gc) evaluates:

  V1   LEF58_CUTCLASS + LEF58_SPACINGTABLE with PRL 0: two cuts that do not
       overlap in projection need 27 nm edge to edge (euclidean), two that do
       keep 18 nm. Same-net cuts get the same table (SAMENET), as the deck does
       not look at nets. Conservative against V1.S.2, which allows 23 nm when
       both cuts have an end-cap: the router never sees end-caps.
  M1   LEF58_MINSTEP 0.012 MINADJACENTLENGTH 0.021: a route edge under 12 nm
       beside an edge under 21 nm. That is the via-at-pin-edge shape above, and
       the router's pin access then picks another access point. A proxy, not the
       deck's rule: TritonRoute does not check notches (DRT-0142). It was 0.010
       for fir's 9 nm step; aes's 660 ps layout (2026-12-15) then showed the
       same shape with an 11 nm step, 54 times: the VIA12's M1 patch 11 nm off
       the pin bar of AO31x2 A1/A2, AOI211x1 Y and OR2x6 B, an 18 nm notch
       against 25 (M1.S.2, M1.S.6, M1.S.4-5). At 0.012 both designs route with
       none in their own cells.
  M4,  a PARALLELRUNLENGTH column at 0.043: spacing 0.048 (one pitch) when the
  M5   run is under 44 nm, 0.024 from 44 nm. TritonRoute takes the column below
       the run length, so the 0.048 also applies to wires that do not overlap
       at all (a corner) and to two line ends on one track, both stricter than
       the deck. M6 and M7 need nothing: their 32 nm spacing is above the deck's
       25 nm window.

The output is written only when its content changes, so its mtime stays put
across the many make invocations that evaluate it. A design opts in from its
pnr/config.mk (designs/fir/pnr/config.mk shows how); the vendored file is never
edited. This script is not a flow input in harness.yaml (no script is), so a
change here does not stale `pnr`: re-run every design that opts in.
"""

import sys
from pathlib import Path

V1_ADD = (
    ' PROPERTY LEF58_CUTCLASS "CUTCLASS V1C WIDTH 0.018 ;" ;\n'
    ' PROPERTY LEF58_SPACINGTABLE "SPACINGTABLE PRL 0.0 CUTCLASS V1C V1C 0.027 0.018 ;'
    ' SPACINGTABLE SAMENET PRL 0.0 CUTCLASS V1C V1C 0.027 0.018 ;" ;\n'
)
M1_ADD = ' PROPERTY LEF58_MINSTEP "MINSTEP 0.012 MINADJACENTLENGTH 0.021 ;" ;\n'
PRL_OLD = (
    "  SPACINGTABLE\n"
    " PARALLELRUNLENGTH 0.0\n"
    " WIDTH 0.0 0.024\n"
    " WIDTH 0.025 0.072 ;"
)
PRL_NEW = (
    "  SPACINGTABLE\n"
    " PARALLELRUNLENGTH 0.0 0.043\n"
    " WIDTH 0.0 0.048 0.024\n"
    " WIDTH 0.025 0.072 0.072 ;"
)


def layer_span(text: str, name: str) -> tuple[int, int]:
    """Start and end offsets of `LAYER name` ... `END name`, exactly once."""
    head, tail = f"\nLAYER {name}\n", f"\nEND {name}\n"
    if text.count(head) != 1:
        raise SystemExit(f"asap7-drc-lef: LAYER {name} found {text.count(head)} times")
    start = text.index(head)
    end = text.index(tail, start) + len(tail)
    return start, end


def edit_layer(text: str, name: str, edit) -> str:
    start, end = layer_span(text, name)
    block = text[start:end]
    new = edit(block)
    if new == block:
        raise SystemExit(f"asap7-drc-lef: LAYER {name} unchanged — the vendored LEF moved")
    return text[:start] + new + text[end:]


def before_end(add: str, name: str):
    def edit(block: str) -> str:
        tail = f"END {name}\n"
        return block[: block.rindex(tail)] + add + tail

    return edit


def swap_prl(block: str) -> str:
    if block.count(PRL_OLD) != 1:
        raise SystemExit("asap7-drc-lef: the M4/M5 spacing table is not the one this script expects")
    return block.replace(PRL_OLD, PRL_NEW)


def derive(text: str) -> str:
    if "LEF58_MINSTEP" in text or "CUTCLASS V1C" in text:
        raise SystemExit("asap7-drc-lef: the input already carries these rules")
    text = edit_layer(text, "M1", before_end(M1_ADD, "M1"))
    text = edit_layer(text, "V1", before_end(V1_ADD, "V1"))
    text = edit_layer(text, "M4", swap_prl)
    text = edit_layer(text, "M5", swap_prl)
    note = (
        "# DERIVED by verilax hdl/scripts/asap7-drc-lef.py from the file named below;\n"
        "# rules added for M1, V1, M4 and M5 (the script's docstring says which and why).\n"
        "# Source: platforms/asap7/lef/asap7_tech_1x_201209.lef of OpenROAD-flow-scripts.\n"
    )
    return note + text


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    src, out = Path(argv[1]), Path(argv[2])
    new = derive(src.read_text())
    if not out.exists() or out.read_text() != new:
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_text(new)
        tmp.replace(out)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
