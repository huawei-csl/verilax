"""Acceptance checks of designs/serial-link/ndf/50-verification/acceptance.md.

VER-PIN-001, VER-ELAB-001, VER-REG-001, VER-PORT-001 and VER-STRUCT-001 run on
every test run. VER-TB-001, the suite's testbench under its pinned simulator,
runs when PULP_SUITE_TESTBENCH=1. Every expected value is read out of its
clause's normative block."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SUITE = REPO / "hdl" / "scripts" / "pulp-suite.sh"

NDF = REPO / "designs" / "serial-link" / "ndf"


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


def test_ver_pin_001_the_package_is_the_pinned_one(pkg):
    p = subprocess.run(["bash", str(SUITE), "check", "serial-link"], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr


@pytest.fixture(scope="module")
def elaborated(pkg, tmp_path_factory) -> dict:
    """Every parameter of the elaborated design, by name, from Verilator's JSON tree."""
    verilator = shutil.which("verilator")
    if not verilator:
        pytest.skip("no verilator on PATH")
    mdir = tmp_path_factory.mktemp("elab")
    variant = pkg / "variants" / "default"
    p = subprocess.run([verilator, "--json-only", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                        "-Wno-MULTIDRIVEN", "-f", "filelist.f", "--top-module", "serial_link_synth",
                        "--Mdir", str(mdir)], cwd=variant, capture_output=True, text=True,
                       timeout=600)
    assert p.returncode == 0, p.stderr[-2000:]
    tree = json.loads((mdir / "Vserial_link_synth.tree.json").read_text())
    found: dict[str, set[int]] = {}

    def walk(n):
        if isinstance(n, dict):
            if n.get("type") == "VAR":
                for c in n.get("valuep") or []:
                    if isinstance(c, dict) and c.get("type") == "CONST":
                        v = re.fullmatch(r"\d+'s?h([0-9a-f]+)", c["name"])
                        if v:
                            found.setdefault(n["name"], set()).add(int(v.group(1), 16))
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(tree)
    found["__mdir__"] = str(mdir)
    return found


def test_ver_elab_001_derived_values_match_the_elaboration(elaborated):
    rows = [l.split() for l in normative("PRM-DER-001")]
    assert len(rows) == 9
    for name, value, *_ in rows:
        assert name in elaborated, f"{name} is not a parameter of the elaborated design"
        assert int(value) in elaborated[name], (name, value, elaborated[name])


def test_ver_elab_001_configuration_matches_the_elaboration(elaborated):
    for name, value in (l.split()[:2] for l in normative("PRM-CFG-001")
                        if re.match(r"[A-Z]\w+\s+\d+$", l.strip())):
        assert int(value) in elaborated.get(name, set()), (name, value, elaborated.get(name))


def test_ver_reg_001_offsets_and_reset_values(pkg):
    src = (pkg / "main" / "src" / "regs" / "slink_reg.sv").read_text()
    decoded = {int(h, 16) for h in re.findall(r"cpuif_addr == 12'h([0-9a-f]+)", src)}
    resets: dict[str, dict[str, int]] = {}
    for reg, field, val in re.findall(
            r"field_storage\.(\w+)(?:\[i0\])?\.(\w+)\.value <= \d+'h([0-9a-f]+);", src):
        resets.setdefault(reg, {})[field] = int(val, 16)
    rows = normative("REG-MAP-001")[1:]
    assert len(rows) == 20
    for row in rows:
        off, reg, access, *fields = row.split()
        assert int(off, 16) in decoded, f"{off} {reg} is not decoded"
        for f in fields:
            m = re.fullmatch(r"(\w*)\[[\d:]+\]=(\d+)", f.rstrip(","))
            if not m:
                continue
            name, value = m.group(1), int(m.group(2))
            stored = resets.get(reg.split("[")[0], {})
            if name:
                assert stored.get(name) == value, (reg, name, value, stored)
            else:
                assert list(stored.values()) == [value], (reg, value, stored)


@pytest.fixture(scope="module")
def modules(elaborated, pkg, tmp_path_factory) -> dict[str, dict]:
    """The elaborated modules by original name, from the same JSON tree."""
    tree = json.loads(next(Path(elaborated["__mdir__"]).glob("*.tree.json")).read_text())
    found: dict[str, dict] = {}

    def walk(n):
        if isinstance(n, dict):
            if n.get("type") == "MODULE":
                found[n.get("origName") or n.get("name")] = n
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(tree)
    return found


def test_ver_port_001_ports_and_directions(modules):
    top = modules["serial_link_synth"]
    ports = {v["name"]: v["direction"] for v in top["stmtsp"]
             if v.get("type") == "VAR" and v.get("direction") in ("INPUT", "OUTPUT")}
    named = set(re.findall(r"\b[a-z_]+_(?:i|o|ni|no)\b", "\n".join(normative("IO-PORT-001"))))
    assert named == set(ports), (named ^ set(ports))
    for name, direction in ports.items():
        assert direction == ("INPUT" if re.search(r"_n?i$", name) else "OUTPUT"), name


def test_ver_struct_001_layers_present_and_absent(modules):
    for row in normative("ARCH-LAYER-001"):
        module = re.search(r"\bslink_\w+", row).group(0)
        if "absent" in row:
            assert module not in modules, module
        else:
            assert module in modules, module


def test_ver_tb_001_two_links_back_to_back(pkg):
    """The suite's 16 one-channel cases under its pinned Verilator and Z3. The
    cases with reads spend about half an hour each in the solver, so this runs
    only with PULP_SUITE_TESTBENCH=1."""
    if os.environ.get("PULP_SUITE_TESTBENCH") != "1":
        pytest.skip("the suite's testbenches run with PULP_SUITE_TESTBENCH=1")
    p = subprocess.run(["bash", str(SUITE), "testbench", "serial-link"], capture_output=True,
                       text=True, timeout=4 * 3600)
    rows = dict(l.split("\t") for l in p.stdout.splitlines() if "\t" in l)
    listed = (pkg / "data" / "tb_axi_slink" / "testcases.txt").read_text().split()
    assert len(listed) == 16
    assert {t: rows.get(t) for t in listed} == {t: "pass" for t in listed}
