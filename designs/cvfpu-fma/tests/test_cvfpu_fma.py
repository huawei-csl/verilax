"""Acceptance checks of designs/cvfpu-fma/ndf/50-verification/acceptance.md.

VER-PIN-001, VER-ELAB-001, VER-PORT-001, VER-ARITH-001 and VER-HS-001 run on every
test run. VER-TB-001, the suite's UVM regression with its pinned simulator, runs
when PULP_SUITE_TESTBENCH=1. Every expected value is read out of its clause's
normative block or computed by fp32_fma_ref.py; nothing is copied from the
sources."""

from __future__ import annotations

import itertools
import json
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SUITE = REPO / "hdl" / "scripts" / "pulp-suite.sh"
NDF = REPO / "designs" / "cvfpu-fma" / "ndf"
TOP = "cvfpu_fp32_fma_synth"

sys.path.insert(0, str(HERE))
import fp32_fma_ref as ref  # noqa: E402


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


def verilator() -> str:
    v = shutil.which("verilator")
    if not v:
        pytest.skip("no verilator on PATH")
    return v


def test_ver_pin_001_the_package_is_the_pinned_one(pkg):
    p = subprocess.run(["bash", str(SUITE), "check", "cvfpu-fma"], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr


@pytest.fixture(scope="module")
def tree(pkg, tmp_path_factory) -> dict:
    """Verilator's JSON tree of the elaborated wrapper."""
    mdir = tmp_path_factory.mktemp("elab")
    p = subprocess.run([verilator(), "--json-only", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                        "-f", "filelist.f", "--top-module", TOP, "--Mdir", str(mdir)],
                       cwd=pkg / "variants" / "fp32_fma", capture_output=True, text=True,
                       timeout=600)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads((mdir / f"V{TOP}.tree.json").read_text())


def nodes(n, kind):
    if isinstance(n, dict):
        if n.get("type") == kind:
            yield n
        for v in n.values():
            yield from nodes(v, kind)
    elif isinstance(n, list):
        for v in n:
            yield from nodes(v, kind)


def test_ver_elab_001_parameters_match_the_elaboration(tree):
    found: dict[str, set[int]] = {}
    for var in nodes(tree, "VAR"):
        for c in var.get("valuep") or []:
            if isinstance(c, dict) and c.get("type") == "CONST":
                v = re.fullmatch(r"\d+'s?h([0-9a-f]+)", c["name"])
                if v:
                    found.setdefault(var["name"], set()).add(int(v.group(1), 16))
    rows = [l.split() for l in normative("PRM-CFG-001") + normative("PRM-DER-001")]
    assert len(rows) == 18
    for name, value, *_ in rows:
        assert name in found, f"{name} is not a parameter of the elaborated design"
        assert int(value) in found[name], (name, value, found[name])


def test_ver_port_001_ports_and_modules(tree):
    top = next(m for m in nodes(tree, "MODULE") if m["name"] == TOP)
    ports = {}
    for var in top.get("stmtsp") or []:
        if var.get("type") == "VAR" and var.get("direction") in ("INPUT", "OUTPUT"):
            ports[var["name"]] = var["direction"]
    want = {r.split()[0]: int(r.split()[1]) for r in normative("IO-PORT-001")}
    assert set(ports) == set(want)
    for name, d in ports.items():
        assert d == ("INPUT" if name.endswith(("_i", "_ni")) else "OUTPUT"), name
    by_addr = {}

    def index(n):
        if isinstance(n, dict):
            if "addr" in n:
                by_addr[n["addr"]] = n
            for v in n.values():
                index(v)
        elif isinstance(n, list):
            for v in n:
                index(v)

    index(tree)

    def width(addr: str) -> int:
        d = by_addr[addr]
        if d["type"] == "BASICDTYPE":
            if not d.get("range"):
                return 1
            hi, lo = (int(x) for x in d["range"].split(":"))
            return abs(hi - lo) + 1
        if d["type"] == "PACKARRAYDTYPE":
            hi, lo = (int(x) for x in re.findall(r"\d+", d["declRange"]))
            return (abs(hi - lo) + 1) * width(d["refDTypep"])
        raise AssertionError(f"unexpected port type {d['type']}")

    for var in top["stmtsp"]:
        if var.get("type") == "VAR" and var["name"] in want:
            assert width(var["dtypep"]) == want[var["name"]], var["name"]
    mods = {m["origName"] for m in nodes(tree, "MODULE") if not m["origName"].startswith("@")}
    assert mods == {r.split()[0] for r in normative("ARCH-TOP-001")}, mods


# --- VER-ARITH-001 / VER-HS-001 ---------------------------------------------

SPECIAL = [0x00000000, 0x80000000, 0x7F800000, 0xFF800000, 0x7FC00000, 0x7FA00000,
           0x00000001, 0x807FFFFF, 0x00800000, 0x3F800000, 0xBF800000, 0x7F7FFFFF]
OPS = [(ref.FMADD, 0), (ref.FMADD, 1), (ref.FNMSUB, 0), (ref.FNMSUB, 1),
       (ref.ADD, 0), (ref.ADD, 1), (ref.MUL, 0)]
# One vector of FLAG-UF-001's class: the result rounds up to -2^-126 under RDN.
UF_CLASS = (0x0355DE48, 0x0E816E09, 0x807FFFFF, 7, ref.RDN, ref.FNMSUB, 0, 0)


def vectors() -> list[tuple]:
    rng = random.Random(20261209)
    out = []
    for rnd in range(6):
        for op, mod in OPS:
            for a, b, c in itertools.product(SPECIAL[::2], SPECIAL[1::2], SPECIAL[::3]):
                out.append((a, b, c, 7, rnd, op, mod, rng.getrandbits(6)))
    out.append(UF_CLASS)

    def word():
        k = rng.random()
        s = rng.getrandbits(1) << 31
        if k < 0.15:
            return rng.choice(SPECIAL)
        if k < 0.35:
            return s | (rng.randrange(0, 30) << 23) | rng.getrandbits(23)
        if k < 0.5:
            return s | (rng.randrange(225, 255) << 23) | rng.getrandbits(23)
        if k < 0.7:
            return s | (rng.randrange(100, 155) << 23) | rng.getrandbits(23)
        return rng.getrandbits(32)

    for _ in range(50000):
        a, b = word(), word()
        op, mod = rng.choice(OPS)
        rnd = rng.randrange(6)
        c = word()
        if rng.random() < 0.2:  # an addend that nearly cancels the product
            p, _ = ref.fma32(a, b, 0, ref.RNE, ref.MUL, 0)
            if (p & 0x7F800000) != 0x7F800000:
                c = ((p ^ 0x80000000) + rng.randrange(-3, 4)) & 0xFFFFFFFF
        boxed = 7 if rng.random() < 0.95 else rng.randrange(8)
        out.append((a, b, c, boxed, rnd, op, mod, rng.getrandbits(6)))
    return out


@pytest.fixture(scope="module")
def simulated(pkg, tmp_path_factory):
    work = tmp_path_factory.mktemp("vec")
    p = subprocess.run([verilator(), "--binary", "--timing", "-Wno-fatal", "-Wno-lint",
                        "-Wno-style", "-f", "filelist.f", str(HERE / "fma_vec_tb.sv"),
                        "--top-module", "fma_vec_tb", "--Mdir", str(work / "obj"), "-j", "4"],
                       cwd=pkg / "variants" / "fp32_fma", capture_output=True, text=True,
                       timeout=900)
    assert p.returncode == 0, p.stderr[-2000:]
    vecs = vectors()
    (work / "in.txt").write_text("".join("%08x %08x %08x %x %x %x %x %x\n" % v for v in vecs))
    subprocess.run([str(work / "obj" / "Vfma_vec_tb"), f"+in={work / 'in.txt'}",
                    f"+out={work / 'out.txt'}"], check=True, capture_output=True, timeout=600)
    rows = (work / "out.txt").read_text().splitlines()
    assert len(rows) == len(vecs)
    return list(zip(vecs, (r.split() for r in rows)))


def uf_class(v, want) -> bool:
    """FLAG-UF-001's class, from the reference's side: the result is ±2^-126 and
    IEEE raises UF and NX."""
    return (want[0] & 0x7FFFFFFF) == 0x00800000 and want[1] == ref.UF | ref.NX


def test_ver_arith_001_results_and_flags_match_the_exact_reference(simulated):
    rows = normative("FLAG-UF-001")
    assert any(r.split()[:2] == ["this", "unit"] and r.split()[2:] == ["NX"] for r in rows)
    seen_class, bad = 0, []
    for v, out in simulated:
        got = (int(out[0], 16), int(out[1], 16))
        want = ref.fma32(v[0], v[1], v[2], v[4], v[5], v[6], v[3])
        if uf_class(v, want):
            seen_class += 1
            if got == (want[0], ref.NX):
                continue
        if got != want:
            bad.append((["%x" % x for x in v], "got %08x/%02x" % got, "want %08x/%02x" % want))
    assert not bad, f"{len(bad)} vectors differ, first: {bad[:5]}"
    assert seen_class >= 1, "no vector of FLAG-UF-001's class ran"


def test_ver_hs_001_handshake_passes_through(simulated):
    want_rows = {r.split()[0]: r.split()[1] for r in normative("HS-PASS-001")}
    cols = ["extension_bit_o", "tag_o", "mask_o", "aux_o", "out_valid_o", "in_ready_o", "busy_o"]
    assert set(cols) == set(want_rows)
    for v, out in simulated:
        hs = v[7]
        inputs = {"tag_i": hs >> 5 & 1, "mask_i": hs >> 4 & 1, "aux_i": hs >> 3 & 1,
                  "in_valid_i": hs >> 2 & 1, "out_ready_i": hs >> 1 & 1, "1": 1}
        got = dict(zip(cols, (int(x) for x in out[2:])))
        for o in cols:
            assert got[o] == inputs[want_rows[o]], (o, v, got)


def test_ver_tb_001_the_suites_uvm_regression(pkg):
    if os.environ.get("PULP_SUITE_TESTBENCH") != "1":
        pytest.skip("the suite's testbenches run with PULP_SUITE_TESTBENCH=1")
    p = subprocess.run(["bash", str(SUITE), "testbench", "cvfpu-fma"], capture_output=True,
                       text=True, timeout=10800)
    rows = dict(l.split("\t") for l in p.stdout.splitlines() if "\t" in l)
    listed = (pkg / "data" / "cvfpu_tb" / "testcases.txt").read_text().split()
    assert len(listed) == 300
    assert {t: rows.get(t) for t in listed} == {t: "pass" for t in listed}
