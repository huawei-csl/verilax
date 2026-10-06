#!/usr/bin/env python3
"""The XiangShan source set for ORFS's slang front-end, with its memories as macros.

    designs/xiangshan/hw/syn/gen_sources.py <rtl-dir> <work-dir>

Reads the elaboration in <rtl-dir> (designs/xiangshan/hw/elaborate.sh's output)
and writes, under <work-dir>:

    xstop.sv           every elaborated file concatenated, except each memory
                       that becomes a macro, whose module is replaced by
                       macros/array_<D>x<W>.sv
    xstop.files.f      VERILOG_FILES: the one path above
    xstop.defines.f    VERILOG_DEFINES (empty; ORFS defines SYNTHESIS itself)
    xstop.incdirs.f    VERILOG_INCLUDE_DIRS
    srams.cfg          the FakeRAM2.0 config, one entry per macro geometry
    macros/            the replacement modules and fakeram_bb.sv
    memories.tsv       the inventory: every memory, its instances, its verdict

THE INVENTORY IS DERIVED, NOT WRITTEN DOWN. firtool emits every SRAM the Chisel
asks for as an `array_<depth>x<width>` module (ports RW0_* for one read-write
port, R0_*/W0_* for a read and a write port). The list of those modules, their
ports and their instance counts is read here from the Verilog on every run, so
a pin move that changes a cache geometry changes the macro set rather than
leaving a stale table behind.

WHICH MEMORIES BECOME MACROS (TODO #120e, D-0008). A memory is a macro when
depth >= MIN_DEPTH and depth*width >= MIN_BITS; the rest stay as flops, the
way cva6-ara's smallest macro is 64x46. The thresholds are the decision; the
list follows from them.

HOW EACH ONE IS BOUND. FakeRAM2.0 emits single-port (1RW) macros with clk,
ce_in, we_in, addr_in, wd_in, w_mask_in, rd_out, generated here with a BIT mask
(hdl/scripts/gen-srams.sh, SRAM_MASK_GRANULE=1) because XiangShan's mask
granules are arbitrary -- 43 bits, 1 bit, 64 bits -- and a byte mask cannot
represent them. Each RW0 memory maps exactly: its mask bit k is fanned out to
the width/mask_width stored bits it covers. A memory with no mask writes the
whole word.

A 1R1W memory has no exact 1RW image. The four 16384x512 LLC data banks are
the only ones at this pin; each becomes one 1RW macro whose address is the
write address when W0_en and the read address otherwise. That is physically the
same macro and functionally NOT the same memory: a cycle that both reads and
writes loses the read. memories.tsv says so per memory, and D-0008 records it.
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

MIN_DEPTH = 64
MIN_BITS = 2048

# D-0010 (a scope choice, flagged for the user): owners whose large
# combinational-read storage is stubbed rather than synthesised as flops.
STUB_OWNERS = ("AXI4UserYanker", "DiffRatStateBuffer")

MEMORY = re.compile(r"^\s*reg\s*\[(\d+):0\]\s*Memory\[0:(\d+)\];", re.M)
PORT = re.compile(r"^\s*(input|output)\s*(?:\[(\d+):0\])?\s*(\w+)\s*,?\s*$", re.M)


def modules(rtl: Path, files: list[str]) -> dict[str, tuple[str, str]]:
    """module name -> (file, body)"""
    out: dict[str, tuple[str, str]] = {}
    for f in files:
        text = (rtl / f).read_text(errors="replace")
        for m in re.finditer(r"^module\s+(\w+)(.*?)^endmodule", text, re.M | re.S):
            out[m.group(1)] = (f, m.group(2))
    return out


def instance_counts(mods: dict[str, tuple[str, str]], top: str) -> collections.Counter:
    inst: dict[str, collections.Counter] = {}
    pat = re.compile(r"^\s*(\w+)\s+(?:#\(.*?\)\s*)?(\w+)\s*\(", re.M | re.S)
    for name, (_, body) in mods.items():
        c: collections.Counter = collections.Counter()
        for m in pat.finditer(body):
            if m.group(1) in mods:
                c[m.group(1)] += 1
        inst[name] = c
    count: collections.Counter = collections.Counter()

    def walk(n: str, k: int) -> None:
        count[n] += k
        for child, v in inst[n].items():
            walk(child, k * v)

    walk(top, 1)
    parents: dict[str, set[str]] = collections.defaultdict(set)
    for name, c in inst.items():
        if count[name]:
            for child in c:
                parents[child].add(name)
    instance_counts.parents = parents  # type: ignore[attr-defined]
    return count


def ancestors(name: str, parents: dict[str, set[str]]) -> set[str]:
    seen: set[str] = set()
    todo = [name]
    while todo:
        for p in parents.get(todo.pop(), ()):
            if p not in seen:
                seen.add(p)
                todo.append(p)
    return seen


def only_under(name: str, owners: tuple[str, ...]) -> bool:
    """True when no path from XSTop reaches `name` without passing an owner."""
    parents = instance_counts.parents  # type: ignore[attr-defined]
    todo, seen = [name], set()
    while todo:
        n = todo.pop()
        for q in parents.get(n, ()):
            if q.startswith(owners) or q in seen:
                continue
            if q == "XSTop":
                return False
            seen.add(q)
            todo.append(q)
    return bool(parents.get(name))


def stub(name: str, p: dict[str, tuple[str, int]]) -> str:
    """The memory's module with its storage gone: outputs tied to zero."""
    decl = ",\n".join(f"  {d} {'[%d:0] ' % (w - 1) if w > 1 else ''}{n}" for n, (d, w) in p.items())
    outs = [n for n, (d, _) in p.items() if d == "output"]
    body = "\n".join(f"  assign {o} = '0;" for o in outs)
    return (f"// {name} STUBBED by gen_sources.py (D-0010, awaiting the user's confirmation).\n"
            f"// Debug/side-band storage outside the core's function; no storage, outputs 0.\n"
            f"module {name}(\n{decl}\n);\n{body}\nendmodule\n")


def ports(body: str) -> dict[str, tuple[str, int]]:
    head = body[: body.index(");")]
    return {m.group(3): (m.group(1), int(m.group(2)) + 1 if m.group(2) else 1)
            for m in PORT.finditer(head)}


def wrapper(name: str, depth: int, width: int, p: dict[str, tuple[str, int]]) -> str:
    macro = f"fakeram7_{depth}x{width}"
    aw = max(1, (depth - 1).bit_length())
    decl = ",\n".join(f"  {d} {'[%d:0] ' % (w - 1) if w > 1 else ''}{n}" for n, (d, w) in p.items())
    lines = [f"// {name} as the ASAP7 macro {macro} -- generated by gen_sources.py (TODO #120e).",
             "// Replaces firtool's behavioural array of the same name and ports.",
             f"module {name}(\n{decl}\n);"]
    if "RW0_addr" in p:
        if "RW0_wmask" in p:
            mw = p["RW0_wmask"][1]
            assert width % mw == 0, f"{name}: mask {mw} does not divide {width}"
            g = width // mw
            lines.append(f"  wire [{width - 1}:0] bitmask;")
            lines.append("  genvar i;")
            lines.append(f"  generate for (i = 0; i < {width}; i = i + 1) begin : g_mask")
            lines.append(f"    assign bitmask[i] = RW0_wmask[i / {g}];")
            lines.append("  end endgenerate")
        else:
            lines.append(f"  wire [{width - 1}:0] bitmask = {{{width}{{1'b1}}}};")
        lines.append(f"  {macro} mem (\n    .clk(RW0_clk), .ce_in(RW0_en), .we_in(RW0_en & RW0_wmode),\n"
                     f"    .addr_in(RW0_addr), .wd_in(RW0_wdata), .w_mask_in(bitmask), .rd_out(RW0_rdata));")
    else:
        assert {"R0_addr", "W0_addr"} <= set(p), f"{name}: neither RW0 nor R0/W0 ports"
        assert "W0_mask" not in p, f"{name}: a masked 1R1W memory is not handled"
        lines.append("  // 1R1W onto 1RW: the write wins the cycle; a read in the same cycle is lost.")
        lines.append(f"  wire [{aw - 1}:0] addr = W0_en ? W0_addr : R0_addr;")
        lines.append(f"  {macro} mem (\n    .clk(W0_clk), .ce_in(R0_en | W0_en), .we_in(W0_en),\n"
                     f"    .addr_in(addr), .wd_in(W0_data), .w_mask_in({{{width}{{1'b1}}}}), .rd_out(R0_data));")
    lines.append("endmodule\n")
    return "\n".join(lines)


def blackbox(depth: int, width: int) -> str:
    aw = max(1, (depth - 1).bit_length())
    return (f"(* blackbox *) module fakeram7_{depth}x{width} (\n"
            f"  output [{width - 1}:0] rd_out, input [{aw - 1}:0] addr_in,\n"
            f"  input we_in, input [{width - 1}:0] wd_in, input clk, input ce_in,\n"
            f"  input [{width - 1}:0] w_mask_in);\nendmodule\n")


def main(rtl: Path, work: Path) -> int:
    files = (rtl / "filelist.f").read_text().split()
    mods = modules(rtl, files)
    count = instance_counts(mods, "XSTop")
    macros_dir = work / "macros"
    macros_dir.mkdir(parents=True, exist_ok=True)
    replaced: set[str] = set()
    rows = []
    cfg = []
    bbs = []
    for name in sorted(mods):
        body = mods[name][1]
        mem = MEMORY.search(body)
        if not mem:
            continue
        width, depth = int(mem.group(1)) + 1, int(mem.group(2)) + 1
        p = ports(body)
        kind = "1rw" if "RW0_addr" in p else "1r1w"
        mask = p.get("RW0_wmask", ("", 0))[1]
        # A memory whose read is combinational (`assign R0_data = Memory[R0_addr]`,
        # a Chisel `Mem`) has no synchronous-SRAM image at all: a macro would add
        # a cycle of read latency. It stays flops whatever its size.
        sync = bool(re.search(r"Memory\[_\w+_d0\]", body))
        size_ok = depth >= MIN_DEPTH and depth * width >= MIN_BITS
        macro = sync and size_ok and name.startswith("array_")
        # D-0010: a large combinational-read memory has no SRAM image, and the
        # ones at this pin are all side-band -- AXI4UserYanker echo queues (one
        # 65540 deep) and the difftest rename-state buffer that AlwaysBasicDiff
        # leaves in. Stub one ONLY if every instance of it sits under one of
        # those owners; anything else stays flops and says so.
        side = size_ok and not sync and only_under(name, STUB_OWNERS)
        if side:
            verdict, fn = "stub", "stubbed: side-band storage (D-0010)"
        elif macro:
            verdict = "macro"
            fn = "exact" if kind == "1rw" else "write-wins (a same-cycle read is lost)"
        elif size_ok and not sync:
            verdict, fn = "flops", "flops: combinational read"
        else:
            verdict, fn = "flops", "flops: below the macro threshold"
        rows.append((name, depth, width, kind, mask, count[name], depth * width * count[name],
                     verdict, fn))
        if verdict == "stub":
            (macros_dir / f"{name}.sv").write_text(stub(name, p))
            replaced.add(mods[name][0])
            continue
        if not macro:
            continue
        (macros_dir / f"{name}.sv").write_text(wrapper(name, depth, width, p))
        replaced.add(mods[name][0])
        bbs.append(blackbox(depth, width))
        cfg.append({"name": f"fakeram7_{depth}x{width}", "width": width, "depth": depth, "banks": 1})

    (macros_dir / "fakeram_bb.sv").write_text(
        "// Blackboxes for the fakeram7 macros gen_sources.py binds (TODO #120e).\n"
        "/* verilator lint_off DECLFILENAME */\n" + "\n".join(bbs))
    # Column-mux every macro toward square (gen-srams.sh PATCHES (a)), as
    # cva6-ara's srams.cfg does by hand for its two deep arrays. Unmuxed, a
    # 2048x7 array is a 0.95 x 532 um sliver nothing can route to. The generator's
    # bitcell is 0.134 um per stored bit across and 0.2625 um per row down
    # (measured off its unmuxed 128x17 view: 2.28 x 33.6 um), so square is
    # cmux = sqrt(depth * 0.2625 / (width * 0.134)), rounded to a power of two
    # and kept at 16 rows or more.
    for e in cfg:
        ideal = (e["depth"] * 0.2625 / (e["width"] * 0.134)) ** 0.5
        cmux = 1
        while cmux * 2 <= ideal * 1.414 and e["depth"] // (cmux * 2) >= 16 and cmux < 32:
            cmux *= 2
        e["column_mux_factor"] = cmux
    process = json.loads(PROCESS)
    process["srams"] = cfg
    (work / "srams.cfg").write_text(json.dumps(process, indent=2) + "\n")

    keep = [str(rtl / f) for f in files if f not in replaced]
    extra = [str(macros_dir / "fakeram_bb.sv")] + sorted(
        str(macros_dir / f"{r[0]}.sv") for r in rows if r[7] in ("macro", "stub"))
    # ONE file, not 1,806. ORFS exports VERILOG_FILES through the environment, and
    # Linux caps a single environment string at 128 KiB (MAX_ARG_STRLEN): 1,806
    # absolute paths are ~235 KiB, and make died with "Argument list too long"
    # before yosys started. The concatenation is exactly what firtool writes
    # without --split-verilog; each file's macro guards are idempotent.
    merged = work / "xstop.sv"
    with merged.open("w") as out:
        for f in extra + keep:
            out.write(f"// ---- {Path(f).name}\n")
            out.write(Path(f).read_text(errors="replace"))
            out.write("\n")
    (work / "xstop.files.f").write_text(str(merged) + "\n")
    (work / "xstop.defines.f").write_text("")
    (work / "xstop.incdirs.f").write_text(str(rtl) + "\n")
    with (work / "memories.tsv").open("w") as fh:
        fh.write("module\tdepth\twidth\tports\tmask_bits\tinstances\ttotal_bits\tverdict\tfunction\n")
        for r in rows:
            fh.write("\t".join(map(str, r)) + "\n")
    nm = sum(r[5] for r in rows if r[7] == "macro")
    nf = sum(r[5] for r in rows if r[7] == "flops")
    fb = sum(r[6] for r in rows if r[7] == "flops")
    sb = sum(r[6] for r in rows if r[7] == "stub")
    print(f"gen_sources: {sum(r[5] for r in rows if r[7] == 'stub')} memory instances stubbed ({sb} bits, D-0010)")
    print(f"gen_sources: {len(cfg)} macro geometries, {nm} macro instances; "
          f"{nf} memory instances stay flops ({fb} bits); {len(keep) + len(extra)} files")
    return 0


# The process block of cva6-ara's pnr/srams.cfg: ORFS's own asap7 fakeram grid,
# plus the x-only pin depth that fixed DRT-0206 there (gen-srams.sh PATCHES (c)).
PROCESS = """{
  "tech_nm": 7, "voltage": 0.7, "metal_prefix": "M", "metal_layer": "M4",
  "pin_width_nm": 24, "pin_depth_nm": 72, "pin_pitch_nm": 48,
  "metal_track_pitch_nm": 48, "manufacturing_grid_nm": 1,
  "contacted_poly_pitch_nm": 54, "column_mux_factor": 1, "fin_pitch_nm": 27,
  "snap_width_nm": 190, "snap_height_nm": 1400
}"""

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__.split("\n\n")[1])
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
