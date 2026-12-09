"""Acceptance checks of designs/ibex/ndf/50-verification/acceptance.md.

VER-PIN-001, VER-ELAB-001, VER-PORT-001 and VER-BENCH-001 run on every test run,
with any Verilator 5 on PATH. VER-COMP-001, VER-SYS-001 and VER-COSIM-001 run the
suite's own testbenches with its pinned simulator, a few minutes' work, when
PULP_SUITE_TESTBENCH=1. Every expected value is read out of its clause."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SUITE = REPO / "hdl" / "scripts" / "pulp-suite.sh"
NDF = REPO / "designs" / "ibex" / "ndf"
TOP = "ibex_minimal_synth"
MUBI = "../../main/vendor/lowrisc_ip/ip/prim/rtl/prim_mubi_pkg.sv"  # D-0003


def normative(clause: str) -> list[str]:
    """The lines of the first `text ndf:normative` block after `{#clause}`."""
    for md in NDF.rglob("*.md"):
        text = md.read_text()
        at = text.find("{#" + clause + "}")
        if at < 0:
            continue
        m = re.search(r"```text ndf:normative\n(.*?)\n```", text[at:], re.S)
        assert m, f"{clause} has no normative block"
        return [l for l in m.group(1).splitlines() if l.strip()]
    raise AssertionError(f"no clause {clause}")


def table(clause: str) -> dict[str, int]:
    return {r.split()[0]: int(r.split()[1]) for r in normative(clause)}


def elaborate(cwd: Path, args: list[str], top: str, mdir: Path) -> dict:
    v = shutil.which("verilator")
    if not v:
        pytest.skip("no verilator on PATH")
    p = subprocess.run([v, "--json-only", "-Wno-fatal", "-Wno-lint", "-Wno-style", *args,
                        "--top-module", top, "--Mdir", str(mdir)],
                       cwd=cwd, capture_output=True, text=True, timeout=900)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads((mdir / f"V{top}.tree.json").read_text())


def index(tree) -> dict[str, dict]:
    by = {}

    def walk(n):
        if isinstance(n, dict):
            if "addr" in n:
                by[n["addr"]] = n
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(tree)
    return by


def const(var) -> int | None:
    for c in var.get("valuep") or []:
        if isinstance(c, dict) and c.get("type") == "CONST":
            m = re.fullmatch(r"\d+'s?h([0-9a-f]+)", c["name"])
            if m:
                return int(m.group(1), 16)
    return None


def module(by, name) -> dict:
    found = [n for n in by.values() if n.get("type") == "MODULE" and n.get("origName") == name]
    assert len(found) == 1, (name, len(found))
    return found[0]


def gparams(by, name) -> dict[str, int | None]:
    return {v["name"]: const(v) for v in module(by, name).get("stmtsp") or []
            if v.get("type") == "VAR" and v.get("isGParam")}


def width(by, addr: str) -> int:
    d = by[addr]
    t = d["type"]
    if t == "BASICDTYPE":
        if not d.get("range"):
            return 1
        hi, lo = (int(x) for x in d["range"].split(":"))
        return abs(hi - lo) + 1
    if t == "PACKARRAYDTYPE":
        hi, lo = (int(x) for x in re.findall(r"-?\d+", d["declRange"]))
        return (abs(hi - lo) + 1) * width(by, d["refDTypep"])
    if t in ("REFDTYPE", "ENUMDTYPE"):
        ref = d.get("refDTypep")
        return width(by, ref if ref and ref != "UNLINKED" else d["dtypep"])
    if t == "STRUCTDTYPE":
        return sum(width(by, m["dtypep"]) for m in d["membersp"])
    raise AssertionError(f"unexpected type {t}")


def resolve(by, addr: str) -> dict:
    d = by[addr]
    while d["type"] in ("REFDTYPE",):
        d = by[d["refDTypep"]]
    return d


def test_ver_pin_001_the_package_is_the_pinned_one(pkg):
    p = subprocess.run(["bash", str(SUITE), "check", "ibex"], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr


@pytest.fixture(scope="module")
def wrapper(pkg, tmp_path_factory) -> dict:
    tree = elaborate(pkg / "variants" / "minimal", ["-f", "filelist.f", MUBI], TOP,
                     tmp_path_factory.mktemp("elab"))
    return index(tree)


def test_ver_elab_001_configuration_and_derived_values(wrapper):
    top = gparams(wrapper, "ibex_top")
    for name, value in table("PRM-CFG-001").items():
        assert top.get(name) == value, (name, top.get(name), value)
    everywhere: dict[str, set] = {}
    for v in wrapper.values():
        if v.get("type") == "VAR" and const(v) is not None:
            everywhere.setdefault(v["name"], set()).add(const(v))
    for name, value in table("PRM-DER-001").items():
        assert everywhere.get(name) == {value}, (name, everywhere.get(name), value)


def test_ver_port_001_ports_structs_and_modules(wrapper):
    top = module(wrapper, TOP)
    ports = {v["name"]: v for v in top["stmtsp"]
             if v.get("type") == "VAR" and v.get("direction") in ("INPUT", "OUTPUT")}
    want = table("IO-PORT-001")
    assert set(ports) == set(want)
    for name, v in ports.items():
        assert v["direction"] == ("INPUT" if name.endswith(("_i", "_ni")) else "OUTPUT"), name
        assert width(wrapper, v["dtypep"]) == want[name], name
    blocks, current = {}, None
    for row in normative("MEM-PORT-001"):
        words = row.split()
        if words[0] in ("inputs_i", "outputs_o"):
            current, words = words[0], words[1:]
        blocks.setdefault(current, []).extend(words)
    for port, fields in blocks.items():
        struct = resolve(wrapper, ports[port]["dtypep"])
        assert [m["name"] for m in struct["membersp"]] == fields, port
    mods = {m["origName"] for m in wrapper.values()
            if m.get("type") == "MODULE" and not m["origName"].startswith("@")}
    assert mods == {r.split()[0] for r in normative("ARCH-TOP-001")}, mods


BENCHES = [("ibex_riscv_compliance_tb", "ibex_riscv_compliance"),
           ("ibex_simple_system_tb", "ibex_simple_system")]


@pytest.mark.parametrize("bench,top", BENCHES)
def test_ver_bench_001_benches_build_the_same_core(wrapper, pkg, tmp_path, bench, top):
    variant = pkg / "variants" / "minimal"
    args = [a for a in (variant / "verilator" / bench / "verilator.args").read_text().split()
            if a.startswith("-G")]
    by = index(elaborate(variant, [*args, "-f", f"verilator/{bench}/filelist.f"], top, tmp_path))
    built, simulated = gparams(wrapper, "ibex_top"), gparams(by, "ibex_top")
    assert set(built) == set(simulated)
    differ = {k for k in built if built[k] != simulated[k]}
    dbg = table("PRM-DBG-001")
    assert differ <= set(dbg), differ - set(dbg)
    assert {k: built[k] for k in dbg} == dbg


@pytest.fixture(scope="module")
def suite_run(pkg) -> dict[str, str]:
    if os.environ.get("PULP_SUITE_TESTBENCH") != "1":
        pytest.skip("the suite's testbenches run with PULP_SUITE_TESTBENCH=1")
    p = subprocess.run(["bash", str(SUITE), "testbench", "ibex"], capture_output=True, text=True,
                       timeout=7200)
    rows = dict(l.split("\t") for l in p.stdout.splitlines() if "\t" in l)
    assert rows, p.stderr[-2000:]
    return rows


def test_ver_comp_001_compliance_programs(pkg, suite_run):
    listed = (pkg / "data" / "ibex_riscv_compliance_tb" / "testcases.txt").read_text().split()
    clause = " ".join(open(f).read() for f in NDF.rglob("acceptance.md"))
    counts = Counter(t.split("_")[0] for t in listed)
    for prefix, n in counts.items():
        assert f"{n} `{prefix}`" in clause, (prefix, n)
    assert len(listed) == 84
    excluded = {r.split()[0] for r in normative("ISA-EXCL-001") if r.startswith("rv32")}
    assert len(excluded) == 4 and not excluded & set(listed)
    assert {t: suite_run.get(t) for t in listed} == {t: "pass" for t in listed}


def test_ver_sys_001_and_cosim_001(suite_run):
    assert suite_run.get("ibex_simple_system_tb") == "pass"
    assert suite_run.get("coremark") == "pass"


# --- VER-IRQ-001: fetch enable and interrupts, on a bench of this repository's --

IRQ_DIR = HERE / "irq"


def assemble(src: Path, work: Path) -> Path:
    """irq_test.S to a word vmem, with clang's integrated assembler; no linker,
    so the program is one section at 0x0 with every branch resolved in it."""
    clang, objcopy = shutil.which("clang-18") or shutil.which("clang"), \
        shutil.which("llvm-objcopy-18") or shutil.which("llvm-objcopy")
    if not clang or not objcopy:
        pytest.skip("no clang/llvm-objcopy to assemble the RISC-V program")
    obj, binf, vmem = work / "irq.o", work / "irq.bin", work / "irq.vmem"
    subprocess.run([clang, "--target=riscv32", "-march=rv32im_zicsr", "-mno-relax", "-c",
                    str(src), "-o", str(obj)], check=True, capture_output=True)
    subprocess.run([objcopy, "-O", "binary", "-j", ".text", str(obj), str(binf)], check=True)
    data = binf.read_bytes()
    data += b"\0" * (-len(data) % 4)
    words = [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)]
    vmem.write_text("@0\n" + "\n".join(f"{w:08x}" for w in words) + "\n")
    return vmem


@pytest.fixture(scope="module")
def irq_run(pkg, tmp_path_factory) -> list[str]:
    v = shutil.which("verilator")
    if not v:
        pytest.skip("no verilator on PATH")
    work = tmp_path_factory.mktemp("irq")
    vmem = assemble(IRQ_DIR / "irq_test.S", work)
    p = subprocess.run([v, "--binary", "--timing", "--timescale", "1ns/1ps", "-Wno-fatal",
                        "-Wno-lint", "-Wno-style", "-f", "filelist.f", MUBI,
                        str(IRQ_DIR / "ibex_irq_tb.sv"), "--top-module", "ibex_irq_tb",
                        "--Mdir", str(work / "obj"), "-j", "8"],
                       cwd=pkg / "variants" / "minimal", capture_output=True, text=True,
                       timeout=1800)
    assert p.returncode == 0, p.stderr[-2000:]
    r = subprocess.run([str(work / "obj" / "Vibex_irq_tb"), f"+firmware={vmem}"],
                       capture_output=True, text=True, timeout=600)
    lines = r.stdout.splitlines()
    assert "DONE" in lines, r.stdout[-2000:] + r.stderr[-2000:]
    return lines


def test_ver_irq_001_each_interrupt_is_taken_as_irq_map_001_says(irq_run):
    seen = {m.group(1): (int(m.group(2), 16), int(m.group(3), 16)) for m in
            (re.match(r"IRQ (\w+) mcause=([0-9a-f]+) mip=([0-9a-f]+)$", l) for l in irq_run) if m}
    rows = {r.split()[0]: r.split()[1] for r in normative("IRQ-MAP-001")}
    expect = {"software": rows["irq_software_i"], "timer": rows["irq_timer_i"],
              "external": rows["irq_external_i"]}
    for name, where in expect.items():
        bit = int(re.fullmatch(r"mip\[(\d+)\]", where).group(1))
        assert seen[name] == ((1 << 31) | bit, 1 << bit), (name, seen.get(name))
    lo, hi = (int(x) for x in re.fullmatch(r"mip\[(\d+):(\d+)\]", rows["irq_fast_i"]).groups()[::-1])
    assert hi - lo + 1 == 15
    for i in range(15):
        assert seen[f"fast{i}"] == ((1 << 31) | (lo + i), 1 << (lo + i)), (i, seen.get(f"fast{i}"))
    # irq_nm_i: no mip bit; Ibex reports it as interrupt cause 31.
    assert seen["nm"] == ((1 << 31) | 31, 0), seen.get("nm")


def test_ver_irq_001_no_fetch_while_fetch_enable_is_off(irq_run):
    def value(key, field):
        line = next(l for l in irq_run if l.startswith(key))
        return int(re.search(rf"{field}=(\d+)", line).group(1))
    assert value("FETCH_OFF_RESET", "instr_requests") == 0
    assert value("FETCH_OFF_RUN", "instr_requests") == 0
    assert value("FETCH_OFF_RUN", "data_requests") == 0
    # The control: the same loop does run when fetch enable is on.
    assert value("RESUMED", "count_stores") > 0
