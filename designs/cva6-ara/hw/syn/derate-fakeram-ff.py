#!/usr/bin/env python3
"""derate-fakeram-ff.py — derive the FF (fast) liberty view of every fakeram macro (TODO #113e).

The 34 SRAM macros have one timing view each, pnr/lib/fakeram7_*.lib, at TT
(tt_1.0_25.0, 0.7 V). FakeRAM2.0 does not characterise anything. Its tables are
constants, the same number in every cell, so there is no FF view to generate, only one
to derive. Hold is read at FF (the user's call, 2026-10-05, recorded under TODO #113),
so `CORNERS = tc bc` needs a `bc` view of each macro. This script writes it to
pnr/lib_ff/, outside the pnr/lib/*.lib wildcard that ADDITIONAL_LIBS and yosys read.

The derivation (the user's choice of three, 2026-10-05):

  * clk->q (cell_rise/cell_fall), output transition and setup constraints are scaled by
    FF_OVER_TT. That number is ASAP7's own: its RVT FF/TT ratio is 0.725-0.749 for
    BUFx2 cell_rise and 0.713-0.720 for DFFHQNx1 clk->q, over the first three table
    points (asap7sc7p5t_{INVBUF,SEQ}_RVT_{TT,FF}_nldm). 0.72 takes the faster end.
  * hold constraints stay at TT's value. Standard-cell hold does not scale by a ratio
    (DFFHQNx1 goes from -2.1 to +0.3 ps). Keeping 50 ps, with a faster clk->q, is
    pessimistic for hold on both sides of the macro, which is the side to err on for a
    view nobody measured.
  * power, capacitance, min_period and everything else are copied unchanged.

The library is renamed <name>_ff and its operating condition says FF (0.77 V, 0 C,
the PVT of ASAP7's FF liberty), so the two views of one macro never collide in a
multi-corner STA.

Usage: hw/syn/derate-fakeram-ff.py            # pnr/lib/*.lib -> pnr/lib_ff/*.lib
       hw/syn/derate-fakeram-ff.py --check    # exit 1 if pnr/lib_ff/ is not what this writes
       hw/syn/derate-fakeram-ff.py --pnr designs/h264/pnr [--check]
                                              # another design's fakeram views, the same derivation
"""
import pathlib
import re
import sys

FF_OVER_TT = 0.72
SCALED_TABLES = ("cell_rise", "cell_fall", "rise_transition", "fall_transition")
CONSTRAINT_TABLES = ("rise_constraint", "fall_constraint")

HERE = pathlib.Path(__file__).resolve().parent
PNR = HERE.parent.parent / "pnr"
SRC, DST = PNR / "lib", PNR / "lib_ff"

NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def scale_numbers(line):
    """Scale every number inside the quoted strings of a `values` line."""
    def in_quotes(m):
        return '"' + NUMBER.sub(lambda n: f"{float(n.group()) * FF_OVER_TT:.4f}",
                                m.group(1)) + '"'
    return re.sub(r'"([^"]*)"', in_quotes, line)


def derate(text, name, by="hw/syn/derate-fakeram-ff.py"):
    out = []
    timing_type = None   # of the timing() group the line is in
    table = None         # the table group the line is in
    in_values = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("timing()"):
            timing_type = None
        m = re.match(r"timing_type\s*:\s*(\w+)", s)
        if m:
            timing_type = m.group(1)
        m = re.match(r"(\w+)\s*\(", s)
        if m and m.group(1) in SCALED_TABLES + CONSTRAINT_TABLES:
            table = m.group(1)
        scale = (table in SCALED_TABLES
                 or (table in CONSTRAINT_TABLES and timing_type == "setup_rising"))
        if s.startswith("values"):
            in_values = True
        if in_values and scale:
            line = scale_numbers(line)
        if in_values and ")" in s and not s.endswith("\\"):
            in_values = False
            table = None
        out.append(line)
    text = "\n".join(out) + "\n"

    text = text.replace(f"library({name})", f"library({name}_ff)", 1)
    text = re.sub(r"nom_temperature : [\d.]+;", "nom_temperature : 0.000;", text)
    text = re.sub(r"nom_voltage : [\d.]+;", "nom_voltage : 0.77;", text)
    text = text.replace("tt_1.0_25.0", "ff_1.0_0.0")
    text = re.sub(r"(operating_conditions\(ff_1\.0_0\.0\) \{.*?temperature : )[\d.]+;"
                  r"(.*?voltage : )[\d.]+;",
                  r"\g<1>0.000;\g<2>0.77;", text, flags=re.S)
    header = (f"/* FF view DERIVED from pnr/lib/{name}.lib by {by}:\n"
              f"   clk->q, output transition and setup x{FF_OVER_TT}, hold unchanged.\n"
              f"   Not characterised. Do not edit; re-run the script. */\n")
    return header + text


def main():
    args = sys.argv[1:]
    check = "--check" in args
    src_dir, dst_dir, by = SRC, DST, "hw/syn/derate-fakeram-ff.py"
    if "--pnr" in args:
        repo = HERE.parents[3]
        pnr = (pathlib.Path.cwd() / args[args.index("--pnr") + 1]).resolve()
        src_dir, dst_dir = pnr / "lib", pnr / "lib_ff"
        by = (f"{HERE.relative_to(repo) / pathlib.Path(__file__).name} "
              f"--pnr {pnr.relative_to(repo)}")
    dst_dir.mkdir(exist_ok=True)
    stale = []
    for src in sorted(src_dir.glob("fakeram7_*.lib")):
        want = derate(src.read_text(), src.stem, by)
        dst = dst_dir / src.name
        if check:
            if not dst.exists() or dst.read_text() != want:
                stale.append(dst.name)
        else:
            dst.write_text(want)
            print(f"derate-fakeram-ff: {src.name} -> lib_ff/{dst.name}")
    if stale:
        print("derate-fakeram-ff: stale or missing:", " ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
