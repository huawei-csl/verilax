"""Build and run MemPool RTL simulations: Verilator for the cluster, the
RISC-V GNU toolchain for the test programs under sw/.

A configuration is the four counts of ARCH-HIER-001 at reduced size; the
design point (4 groups x 16 tiles x 4 cores) is elaborated, not simulated
here. Every artifact lands in designs/mempool/build/sim/<config>/.

    python designs/mempool/tests/mempool_sim.py --cfg g4t2c2 hello isa
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hdl" / "scripts"))
import rtlsim  # noqa: E402  the shared RTL-simulator builder (TODO #131c)

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent
RTL = DESIGN / "hw" / "rtl"
SW = HERE / "sw"
APPS_DIR = DESIGN / "sw" / "apps"         # the applications, with the OpenMP runtime (D-0029)
OMP_DIR = DESIGN / "sw" / "omp"
HALIDE_DIR = DESIGN / "sw" / "halide"     # the Halide pipeline's generated C and its runtime
APPS = ("omptest", "raytrace", "bfs", "histeq")


def newlib_cxx_includes() -> list[str]:
    """The GNU RISC-V toolchain's C++ and newlib header directories, for Clang
    compiling Halide's C++ output (D-0029); not GCC's own compiler headers."""
    p = subprocess.run([f"{CROSS}g++", "-march=rv32ima_zicsr", "-mabi=ilp32", "-xc++", "-E", "-v", "-"],
                       input="", text=True, capture_output=True)
    lines = p.stderr.split("#include <...> search starts here:")[1].split("End of search list")[0]
    dirs = [d.strip() for d in lines.splitlines() if d.strip()]
    return [d for d in dirs if "/include/c++/" in d or d.rstrip("/").endswith("riscv-none-elf/include")]
KERNELS_DIR = DESIGN / "sw" / "kernels"   # the paper's five kernels, built with Clang (D-0018)
KERNELS = ("matmul", "conv2d", "dct", "axpy", "dotp",
           "matmul_db", "conv2d_db", "dct_db", "axpy_db", "dotp_db")   # RT-DBUF-001
BUILD = DESIGN / "build" / "sim"
CROSS = os.environ.get("RISCV_PREFIX", "riscv-none-elf-")
PROGRAMS = ("hello", "spm", "isa", "latency", "matmul", "contend", "sys", "roc", "dma", "lock", "counters")
GROUP_ONLY = ("roc", "dma")
# Programs that read state synthesis does not build: `counters` checks the
# class counters mhpmcounter3..8, which mp_core keeps under `ifndef SYNTHESIS`
# (D-0035), so a gate netlist reads them as zero. RTL only.
RTL_ONLY = ("counters",)
# Runs that hang on the RTL as it stands, by (program, configuration); the
# tests mark them xfail without running them. Empty since TODO #141i's fix:
# every run that hung on the tile crossbar's starved external ports passes.
KNOWN_HANGS: set[tuple[str, str]] = set()


def known_hang(prog: str, cfg: "Config") -> str | None:
    if (prog, cfg.name) in KNOWN_HANGS:
        return f"{prog} hangs on {cfg.name}: TODO #141i"
    return None        # need mp_group: the tile alone has no RO cache or DMA

BANKS_PER_TILE = 16          # PRM-BANKS-001, unchanged in every test configuration
BANK_WORDS = 256             # PRM-BANKSZ-001
SEQ_BITS = 6                 # PRM-SEQ-001 (D-0012)


@dataclass(frozen=True)
class Config:
    groups: int
    tiles: int               # per group
    cores: int               # per tile
    tile_only: bool = False  # one mp_tile in the design point's map (mp_tile_world.sv)

    @property
    def name(self) -> str:
        return "tile" if self.tile_only else f"g{self.groups}t{self.tiles}c{self.cores}"

    @property
    def num_cores(self) -> int:
        return self.cores if self.tile_only else self.groups * self.tiles * self.cores

    @property
    def num_tiles(self) -> int:
        return self.groups * self.tiles

    @classmethod
    def parse(cls, s: str) -> "Config":
        if s == "tile":
            return cls(4, 16, 4, tile_only=True)
        g, rest = s[1:].split("t")
        t, c = rest.split("c")
        return cls(int(g), int(t), int(c))


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, text=True, capture_output=True, **kw)
    if p.returncode:
        raise RuntimeError(f"{cmd[0]} failed ({p.returncode}):\n{p.stdout[-3000:]}\n{p.stderr[-6000:]}")
    return p


def sources() -> list[Path]:
    lines = (RTL / "mempool.f").read_text().splitlines()
    rtl = [RTL / l.strip() for l in lines if l.strip() and not l.strip().startswith("//")]
    return rtl + [HERE / "tb" / "mp_tile_world.sv", HERE / "tb" / "mempool_tb.sv"]


def gate_tile_netlist(netlist: Path, out: Path) -> Path:
    """The routed tile's netlist with its module renamed `mp_tile_gate`, so it
    sits beside the RTL `mp_tile` in one model (D-0041). Rewritten only when
    the netlist changes, so the model's stamp follows the netlist's content."""
    text = netlist.read_text()
    renamed, n = re.subn(r"^module mp_tile\b", "module mp_tile_gate", text, count=1, flags=re.M)
    if n != 1:
        raise RuntimeError(f"{netlist}: no `module mp_tile` to rename")
    if re.search(r"^module (?!mp_tile_gate\b)", renamed, flags=re.M):
        raise RuntimeError(f"{netlist}: more than one module; the renaming covers only the top")
    dst = out / "mp_tile_gate.v"
    out.mkdir(parents=True, exist_ok=True)
    if not dst.is_file() or dst.read_text() != renamed:
        dst.write_text(renamed)
    return dst


# The instantiations on the path from the testbench to the gate tile. Verilator
# traces nothing under an instance whose own statement has tracing off, so these
# lines stay on; they declare no signals of their own (D-0041).
_GATE_PATH = {"mempool_tb.sv": r"^\s*mempool_cluster #\(", "mempool_cluster.sv": r"^\s*mp_group #\(",
              "mp_group.sv": r"^\s*mp_tile_gate i_tile \("}


def _tracing_off(f: Path) -> str:
    """`tracing_off` for every line of `f` but the gate path's instantiation in it."""
    pat = _GATE_PATH.get(f.name)
    if pat is None:
        return f'tracing_off -file "{f}"\n'
    lines = f.read_text().splitlines()
    start = next(i for i, l in enumerate(lines, 1) if re.search(pat, l))
    end = next(i for i, l in enumerate(lines, 1) if i > start and re.match(r"^\s*\);", l))
    return (f'tracing_off -file "{f}" -lines 1-{start - 1}\n'
            f'tracing_off -file "{f}" -lines {end + 1}-{len(lines) + 1}\n')


def model(cfg: Config | None = None, jobs: int = 8, netlist: Path | None = None,
          cells: list[Path] = (), tag: str = "", params: tuple[str, ...] = (),
          gate_tile: int | None = None, half_period: int = 1) -> rtlsim.Model:
    """The Verilator model of one configuration, as `hdl/scripts/rtlsim.py`
    builds it (TODO #131c). With no configuration, `tile`: the one the flow
    hardens, and so the one `rtlsim` and `coverage` are about.

    With `netlist` (tile_only only), the tile's RTL is replaced by that gate
    netlist, read with the ASAP7 cell models `cells` and the SRAM macro models.
    `params` are further testbench parameters, `Name=value` (a design-space
    point, e.g. `NumDmaBackends=16`); give such a model its own `tag`.

    With `gate_tile` (a cluster configuration, the design point's for the
    netlist to fit), that global tile is `netlist` and every other tile RTL
    (D-0041, TODO #141q). Only the netlist, its cells and its macros are traced
    (a generated `tracing.vlt` turns tracing off in every other file), every
    name included (`--trace-underscore`), at 1 ps per time unit, with the
    clock's half period `half_period` units: the trace `hdl/scripts/power.sh`
    annotates. The window is the testbench's +act (mempool_tb.sv).
    """
    cfg = cfg or Config.parse("tile")
    out = BUILD / (cfg.name + (f"-{tag}" if tag else ""))
    trace_depth = 3 if cfg.tile_only else 2     # instances only: tb, world, tile
    if gate_tile is not None:
        assert not cfg.tile_only and netlist is not None, "a gate tile is one tile of a cluster"
        assert 0 < gate_tile < cfg.num_tiles, "tile 0 marks the window (mempool_tb.sv)"
        rtl = sources()
        vlt = out / "tracing.vlt"
        out.mkdir(parents=True, exist_ok=True)
        vlt_text = "`verilator_config\n" + "".join(_tracing_off(f) for f in rtl)
        if not vlt.is_file() or vlt.read_text() != vlt_text:
            vlt.write_text(vlt_text)
        macros = sorted((DESIGN / "pnr" / "verilog").glob("fakeram7_*.v"))
        srcs = [*rtl, *cells, *macros, gate_tile_netlist(netlist, out), vlt]
        defs = ["-DMP_BEHAV_SRAM", f"-DMP_GATE_TILE={gate_tile}", "--x-assign", "0", "--x-initial", "0",
                "-Wno-MULTIDRIVEN", "-Wno-PINMISSING", "-Wno-SPECIFYIGN",
                "--trace-underscore", "--timescale", "1ps/1ps"]
        params = (*params, f"HalfPeriod={half_period}")
        trace_depth = 0
    elif netlist is None:
        srcs = sources()
        defs = ["-DMP_BEHAV_SRAM"]
    else:
        assert cfg.tile_only, "a gate netlist is a tile"
        macros = sorted((DESIGN / "pnr" / "verilog").glob("fakeram7_*.v"))
        srcs = [RTL / "mempool_pkg.sv", *cells, *macros, netlist,
                HERE / "tb" / "mp_tile_world.sv", HERE / "tb" / "mempool_tb.sv"]
        defs = ["-DMP_TB_NO_CLUSTER", "--x-assign", "0", "--x-initial", "0", "-Wno-MULTIDRIVEN", "-Wno-PINMISSING",
                "-Wno-SPECIFYIGN"]
    gate = netlist is not None
    return rtlsim.Model(
        top="mempool_tb", sources=tuple(srcs), out=out, exe="Vmempool_tb", binary=True,
        args=("-O1" if gate else "-O3", "-Wno-fatal", "-Wno-lint", "-Wno-style",
              "-Wno-UNOPTFLAT", *defs,
              f"-GNumGroups={cfg.groups}", f"-GNumTilesPerGroup={cfg.tiles}",
              f"-GNumCoresPerTile={cfg.cores}", f"-GSeqBits={SEQ_BITS}",
              f"-GTileOnly={int(cfg.tile_only)}", *(f"-G{x}" for x in params)),
        # The interface is the tile's: the module the flow hardens, inside the
        # behavioural world that answers its remote ports (mp_tile_world.sv).
        dut="mp_tile" if cfg.tile_only else "mempool_cluster",
        # A --binary model's VCD is rooted at the testbench, with no `TOP`.
        scope=("mempool_tb.g_tile.world.i_tile" if cfg.tile_only
               else "mempool_tb.g_cluster.dut"),
        # Verilator honours neither the scope nor the depth of the testbench's
        # $dumpvars, so the trace is cut at build time instead: the DUT's own
        # scope and nothing under it (a whole tile is 3700 signals, 4 MB per
        # 720 cycles).
        trace_depth=trace_depth,
        opt="", jobs=jobs,
    )


def build_sim(cfg: Config, jobs: int = 8, netlist: Path | None = None,
              cells: list[Path] = (), tag: str = "", params: tuple[str, ...] = (),
              gate_tile: int | None = None, half_period: int = 1) -> Path:
    """The Verilator binary for one configuration, rebuilt when what it is
    built from changes (`rtlsim.stamp`, by content — no longer by mtime)."""
    return rtlsim.build(model(cfg, jobs, netlist, cells, tag, params, gate_tile, half_period))


def asap7_cells() -> list[Path]:
    """ASAP7's RVT behavioural cell models, the set hdl/scripts/asap7-cells.sh names."""
    root = Path(os.environ.get("ORFS_DIR", DESIGN.parents[1] / "toolchains" / "openroad" / "flow"))
    if not (root / "platforms").exists():
        # a worktree has no submodules: use the main checkout's, as toolchains.sh does
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                cwd=DESIGN, text=True, capture_output=True).stdout.strip()
        root = Path(common).parent / "toolchains" / "openroad" / "flow"
    cells = root / "platforms" / "asap7" / "verilog" / "stdcell"
    return [cells / f for f in ("asap7sc7p5t_AO_RVT_TT_201020.v", "asap7sc7p5t_INVBUF_RVT_TT_201020.v",
                                "asap7sc7p5t_OA_RVT_TT_201020.v", "asap7sc7p5t_SIMPLE_RVT_TT_201020.v",
                                "dff.v", "empty.v")] + [HERE / "tb" / "asap7_dffasr.v"]


def build_program(name: str, cfg: Config, extra_defines: dict | None = None,
                  kernel: bool = False, app: bool = False) -> Path:
    """The test program, or with kernel=True one of sw/kernels/, as $readmemh words
    for the L2 at 0x8000_0000."""
    out = BUILD / cfg.name / ("kernels" if kernel else "apps" if app else "sw")
    out.mkdir(parents=True, exist_ok=True)
    tile_bits = (cfg.groups * cfg.tiles - 1).bit_length()
    seq_bytes = 1 << (SEQ_BITS + (BANKS_PER_TILE - 1).bit_length() + 2)
    spm_bytes = cfg.num_tiles * BANKS_PER_TILE * BANK_WORDS * 4
    defs = {
        "NUM_CORES": cfg.num_cores, "CORES_PER_TILE": cfg.cores,
        "NUM_TILES": cfg.num_tiles, "TILES_PER_GROUP": cfg.tiles,
        "TILE_BITS": tile_bits, "BANK_BITS": (BANKS_PER_TILE - 1).bit_length(),
        "SEQ_BITS": SEQ_BITS, "SEQ_BYTES": seq_bytes,
        **(extra_defines or {}),
    }
    shared = cfg.num_tiles * seq_bytes
    out.mkdir(parents=True, exist_ok=True)
    elf, hexf = out / f"{name}.elf", out / f"{name}.hex"
    dflags = [f"-D{k}={v}" for k, v in defs.items()]
    link = ["-Wl,--defsym=SPM_SHARED=" + str(shared), f"-Wl,--defsym=SPM_SHARED_LEN={spm_bytes - shared}"]
    if app:
        # an application: Clang -O3 -fopenmp, the OpenMP runtime beside it
        cflags = ["--target=riscv32-unknown-elf", "-march=rv32ima_zicsr", "-mabi=ilp32", "-O3",
                  "-ffreestanding", "-fno-builtin", "-fopenmp", "-I", str(SW), "-I", str(OMP_DIR),
                  "-I", str(APPS_DIR), *dflags]
        srcs = [SW / "crt0.S", OMP_DIR / "omp.c", APPS_DIR / f"{name}.c"]
        if name == "histeq":                # Halide: its runtime here, its pipeline as C++
            cflags += ["-I", str(HALIDE_DIR)]
            srcs.append(HALIDE_DIR / "halide_rt.c")
        objs = []
        for src in srcs:
            obj = out / f"{name}.{src.stem}.o"
            _run(["clang", *cflags, "-c", str(src), "-o", str(obj)])
            objs.append(str(obj))
        if name == "histeq":
            obj = out / f"{name}.pipeline.o"
            isys = [a for d in newlib_cxx_includes() for a in ("-isystem", d)]
            _run(["clang++", "-x", "c++", "-std=c++17", "--target=riscv32-unknown-elf", "-march=rv32ima_zicsr",
                  "-mabi=ilp32", "-O3", "-fno-exceptions", "-fno-rtti", "-nostdinc++", *isys,
                  "-c", str(HALIDE_DIR / "histeq_pipeline.c"), "-o", str(obj)])
            objs.append(str(obj))
        _run([f"{CROSS}gcc", "-march=rv32ima_zicsr", "-mabi=ilp32", "-nostdlib", "-static", *link,
              "-T", str(SW / "link.ld"), *objs, "-lgcc", "-o", str(elf)])
    elif kernel:
        # a kernel: Clang -O3 compiles (D-0018 item 1), the GNU linker links
        cflags = ["--target=riscv32-unknown-elf", "-march=rv32ima_zicsr", "-mabi=ilp32", "-O3",
                  "-ffreestanding", "-fno-builtin", "-I", str(SW), "-I", str(KERNELS_DIR), *dflags]
        objs = []
        for src in (SW / "crt0.S", KERNELS_DIR / f"{name}.c"):
            obj = out / f"{name}.{src.stem}.o"
            _run(["clang", *cflags, "-c", str(src), "-o", str(obj)])
            objs.append(str(obj))
        _run([f"{CROSS}gcc", "-march=rv32ima_zicsr", "-mabi=ilp32", "-nostdlib", "-static", *link,
              "-T", str(KERNELS_DIR / "link.ld"), *objs, "-o", str(elf)])
    else:
        flags = ["-march=rv32ima_zicsr", "-mabi=ilp32", "-O2", "-nostdlib", "-ffreestanding",
                 "-fno-builtin", "-static", "-I", str(SW), *dflags]
        _run([f"{CROSS}gcc", *flags, *link, "-T", str(SW / "link.ld"),
              str(SW / "crt0.S"), str(SW / f"{name}.c"), "-o", str(elf)])
    binf = out / f"{name}.bin"
    _run([f"{CROSS}objcopy", "-O", "binary", "--only-section=.text", "--only-section=.rodata",
          "--only-section=.data", str(elf), str(binf)])
    data = binf.read_bytes()
    data += b"\0" * (-len(data) % 4)
    hexf.write_text("\n".join(f"{int.from_bytes(data[i:i+4], 'little'):08x}"
                              for i in range(0, len(data), 4)) + "\n")
    return hexf


def run(exe: Path, hexf: Path, max_cycles: int = 2_000_000, timeout: int = 600, extra=()):
    p = subprocess.run([str(exe), f"+l2={hexf}", f"+max_cycles={max_cycles}", *extra],
                       text=True, capture_output=True, timeout=timeout, cwd=exe.parent)
    return p.returncode, p.stdout + p.stderr


def coverage_dumps(out: Path) -> list[Path]:
    """The `coverage` stage's stimulus (TODO #131d): every test program the
    `tile` configuration can run (not `GROUP_ONLY`'s, which need a group's
    read-only cache and DMA), each as a VCD (`+vcd=`) of the testbench, of
    which `hdl/scripts/port_coverage.py` reads the tile's ports."""
    cfg = Config.parse("tile")
    exe = build_sim(cfg)
    vcds = []
    for prog in PROGRAMS:
        if prog in GROUP_ONLY and cfg.tile_only:
            continue
        vcd = out / f"{prog}.vcd"
        rc, log = run(exe, build_program(prog, cfg), extra=(f"+vcd={vcd}",))
        if rc != 0 or "EOC 0" not in log:
            raise RuntimeError(f"{prog} on {cfg.name} did not end with EOC 0 (exit {rc}):\n{log[-2000:]}")
        vcds.append(vcd)
    return vcds


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cfg", default="g4t2c2")
    ap.add_argument("--kernels", action="store_true", help="the programs are sw/kernels/'s")
    ap.add_argument("--apps", action="store_true", help="the programs are sw/apps/'s")
    ap.add_argument("programs", nargs="*", default=list(PROGRAMS))
    a = ap.parse_args(argv)
    cfg = Config.parse(a.cfg)
    exe = build_sim(cfg)
    rc_all = 0
    for prog in a.programs:
        rc, out = run(exe, build_program(prog, cfg, kernel=a.kernels, app=a.apps), max_cycles=20_000_000)
        print(f"== {prog} ({cfg.name}): exit {rc}\n{out}")
        rc_all |= rc != 0
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
