"""Acceptance checks of designs/cv32e40p/ndf/50-verification/acceptance.md.

VER-PIN-001, VER-ELAB-001, VER-PORT-001 and VER-BENCH-001 run on every test run,
with any Verilator 5 on PATH. VER-HELLO-001 and VER-IRQ-001 run the suite's own
programs with its pinned simulator when PULP_SUITE_TESTBENCH=1. Every expected
value is read out of its clause."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SUITE = REPO / "hdl" / "scripts" / "pulp-suite.sh"
NDF = REPO / "designs" / "cv32e40p" / "ndf"
TOP = "cv32e40p_core"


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
    p = subprocess.run(["bash", str(SUITE), "check", "cv32e40p"], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr


@pytest.fixture(scope="module")
def core(pkg, tmp_path_factory) -> dict:
    return index(elaborate(pkg / "variants" / "default", ["-f", "filelist.f"], TOP,
                           tmp_path_factory.mktemp("elab")))


def test_ver_elab_001_configuration_and_derived_values(core):
    top = gparams(core, TOP)
    assert top == table("PRM-CFG-001")
    everywhere: dict[str, set] = {}
    for v in core.values():
        if v.get("type") == "VAR" and const(v) is not None:
            everywhere.setdefault(v["name"], set()).add(const(v))
    for name, value in table("PRM-DER-001").items():
        assert everywhere.get(name) == {value}, (name, everywhere.get(name), value)


def test_ver_port_001_ports_and_modules(core):
    top = module(core, TOP)
    ports = {v["name"]: v for v in top["stmtsp"]
             if v.get("type") == "VAR" and v.get("direction") in ("INPUT", "OUTPUT")}
    want = table("IO-PORT-001")
    assert set(ports) == set(want)
    for name, v in ports.items():
        assert v["direction"] == ("INPUT" if name.endswith(("_i", "_ni")) else "OUTPUT"), name
        assert width(core, v["dtypep"]) == want[name], name
    mem = [w for r in normative("MEM-PORT-001") for w in r.split()[1 if r[0] != " " else 0:]]
    assert mem and set(mem) <= set(ports), set(mem) - set(ports)
    mods = {m["origName"] for m in core.values()
            if m.get("type") == "MODULE" and not m["origName"].startswith("@")}
    assert mods == {r.split()[0] for r in normative("ARCH-TOP-001")}, mods


def rtl_files(filelist: Path) -> list[str]:
    return [l.strip() for l in filelist.read_text().splitlines()
            if l.strip().endswith(".sv") and "/example_tb/" not in l]


def test_ver_bench_001_the_bench_builds_the_same_core(core, pkg, tmp_path):
    variant = pkg / "variants" / "default"
    by = index(elaborate(variant, ["-f", "verilator/tb_top/filelist.f"], "tb_top", tmp_path))
    assert gparams(by, TOP) == gparams(core, TOP)
    built = rtl_files(variant / "filelist.f")
    simulated = rtl_files(variant / "verilator" / "tb_top" / "filelist.f")
    assert built and set(built) <= set(simulated), set(built) - set(simulated)
    assert "../../main/bhv/cv32e40p_sim_clock_gate.sv" in built


@pytest.fixture(scope="module")
def suite_run(pkg) -> dict[str, str]:
    if os.environ.get("PULP_SUITE_TESTBENCH") != "1":
        pytest.skip("the suite's testbenches run with PULP_SUITE_TESTBENCH=1")
    p = subprocess.run(["bash", str(SUITE), "testbench", "cv32e40p"], capture_output=True,
                       text=True, timeout=3600)
    rows = dict(l.split("\t") for l in p.stdout.splitlines() if "\t" in l)
    assert rows, p.stderr[-2000:]
    return rows


def test_ver_hello_001(suite_run):
    assert suite_run.get("hello_world") == "pass"


def test_ver_irq_001(suite_run):
    assert suite_run.get("interrupt") == "pass"


# --- VER-ISA-001: Ibex's compliance programs on this core ---------------------

HARNESS = HERE / "compliance" / "cv32e40p_compliance_tb.sv"


@pytest.fixture(scope="module")
def compliance_sim(pkg, tmp_path_factory) -> Path:
    """The harness compiled: the core's synthesis RTL, Ibex's bus.sv and
    riscv_testutil.sv from the same package, and cv32e40p_compliance_tb.sv."""
    v = shutil.which("verilator")
    if not v:
        pytest.skip("no verilator on PATH")
    work = tmp_path_factory.mktemp("compliance")
    variant = pkg / "variants" / "default"
    ibex = pkg.parent / "ibex" / "main"
    lines = []
    for l in (variant / "filelist.f").read_text().splitlines():
        l = l.strip()
        if not l or "SYNTHESIS" in l or "TARGET_TECH" in l:
            continue
        if l.startswith("+incdir+"):
            l = "+incdir+" + str((variant / l[len("+incdir+"):]).resolve())
        elif not l.startswith("+"):
            l = str((variant / l).resolve())
        lines.append(l)
    lines += [f"+incdir+{ibex}/vendor/lowrisc_ip/ip/prim/rtl",
              f"+incdir+{ibex}/vendor/lowrisc_ip/dv/sv/dv_utils",
              str(ibex / "shared" / "rtl" / "bus.sv"),
              str(ibex / "dv" / "riscv_compliance" / "rtl" / "riscv_testutil.sv"),
              str(HARNESS)]
    (work / "files.f").write_text("\n".join(lines) + "\n")
    p = subprocess.run([v, "--binary", "--timing", "--timescale", "1ns/1ps", "-Wno-fatal",
                        "-Wno-lint", "-Wno-style", "-f", str(work / "files.f"), "--top-module",
                        "cv32e40p_compliance_tb", "--Mdir", str(work / "obj"), "-j", "8"],
                       capture_output=True, text=True, timeout=1800)
    assert p.returncode == 0, p.stderr[-2000:]
    return work / "obj" / "Vcv32e40p_compliance_tb"


def run_program(sim: Path, data: Path, name: str, reference: Path | None = None) -> str:
    p = subprocess.run([str(sim), f"+firmware={data / name / 'firmware.txt'}",
                        f"+SIGNATURE_REFERENCE={reference or data / name / 'reference.txt'}"],
                       capture_output=True, text=True, timeout=600)
    return p.stdout + p.stderr


def test_ver_isa_001_compliance_programs(pkg, compliance_sim):
    data = pkg.parent / "ibex" / "data" / "ibex_riscv_compliance_tb"
    listed = (data / "testcases.txt").read_text().split()
    clause = " ".join(normative("VER-ISA-001"))
    assert f"{len(listed)} programs" in clause, len(listed)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        outs = dict(zip(listed, ex.map(lambda t: run_program(compliance_sim, data, t), listed)))
    failed = {t: next((l for l in o.splitlines() if "Fatal" in l or "TIMEOUT" in l), o[-200:])
              for t, o in outs.items() if not re.search(r"^TEST PASSED$", o, re.M)}
    assert not failed, failed


def test_ver_isa_001_the_harness_can_fail(pkg, compliance_sim, tmp_path):
    """The control: one program against another program's reference must fail,
    or a passing run above means nothing."""
    data = pkg.parent / "ibex" / "data" / "ibex_riscv_compliance_tb"
    out = run_program(compliance_sim, data, "rv32i_I-ADD-01", data / "rv32i_I-SUB-01" / "reference.txt")
    assert "Signature mismatch" in out and not re.search(r"^TEST PASSED$", out, re.M)
