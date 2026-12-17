"""Synthesis and place-and-route run at TT; FF is a hold corner and nothing else.

The vendored asap7 platform sets `CORNER ?= BC`, and BC is the FF liberty. A
design config that says nothing about the corner therefore maps, places, sizes
and repairs setup against the FAST library, and every setup figure it reports
is optimistic. `fir` shipped a +15 ps closure that way which is −63 ps at TT
(its D-0012), and two other designs had inherited the same default before
anyone looked.

Two things are pinned here so a new design cannot make the same mistake by
omission:

  * every `designs/*/pnr/config.mk` states `export CORNER = TC`, and any
    `CORNERS` list it declares includes `tc` — caught before a run, by reading
    the file;
  * `hdl/scripts/pnr.sh` refuses a run whose resolved CORNER is not TC, or whose
    setup-bounding corner is FF — caught at run time, for a config this test
    cannot see.

The shell half is lifted verbatim out of `pnr.sh` and executed, as
`test_pnr_gate.py` does, so a moved anchor fails loudly rather than passing
against nothing.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _design_module():
    """`scripts/design.py`, whose `tracked_paths` is the one list of design files."""
    if "design_manifest" not in sys.modules:
        spec = importlib.util.spec_from_file_location("design_manifest",
                                                      REPO_ROOT / "scripts" / "design.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return sys.modules["design_manifest"]


PNR_SH = REPO_ROOT / "hdl" / "scripts" / "pnr.sh"
CONFIGS = _design_module().tracked_paths(REPO_ROOT, "pnr/config.mk")


def _var(text: str, name: str) -> str | None:
    """The last `export NAME = value` (any assignment operator) in a config."""
    hits = re.findall(rf"^\s*export\s+{name}\s*[:?]?=\s*(.*?)\s*$", text, re.M)
    return hits[-1] if hits else None


def test_there_are_configs_to_check() -> None:
    assert CONFIGS, "no designs/*/pnr/config.mk found — the glob is wrong"


@pytest.mark.parametrize("config", CONFIGS,
                         ids=[c.parent.parent.name[:3] for c in CONFIGS])
def test_config_sets_the_typical_corner(config: Path) -> None:
    text = config.read_text()
    corner = _var(text, "CORNER")
    assert corner == "TC", (
        f"{config.relative_to(REPO_ROOT)} has "
        f"{'no `export CORNER`' if corner is None else f'CORNER = {corner}'}; "
        "it must be `export CORNER = TC` or the platform's BC (FF) default wins")
    corners = _var(text, "CORNERS")
    if corners is not None:
        tags = corners.lower().split()
        assert "tc" in tags, f"CORNERS = {corners} has no tc — setup would be read at FF"
        for tag in tags:
            assert _var(text, f"{tag.upper()}_LIB_FILES"), (
                f"CORNERS names {tag} but {tag.upper()}_LIB_FILES is not set, "
                "so read_liberty.tcl would read nothing for it")


def _lift(src: str, start: str, end: str) -> str:
    i = src.index(start)
    j = src.index(end, i)
    return src[i:j]


SRC = PNR_SH.read_text()
CORNER_LIB = _lift(SRC, "corner_lib() {", "\nCORNER_Q=")
CLASSIFY = _lift(SRC, 'SETUP_CORNER="" HOLD_CORNER=""', '\nstep "design ')


def _run(corner: str, corners: str) -> subprocess.CompletedProcess[str]:
    script = "\n".join([
        'die()  { printf "DIE %s\\n" "$*"; exit 1; }',
        'warn() { :; }',
        'step() { :; }',
        'REPO_DIR=/r CONFIG=/r/designs/x/pnr/config.mk',
        f'CORNER_EFF={corner!r} CORNER_V=0.7 CORNERS_EFF={corners!r}',
        CORNER_LIB,
        CLASSIFY,
        'echo PASS',
    ])
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True)


def test_the_refusal_block_is_present() -> None:
    assert "must" in CLASSIFY and "die " in CLASSIFY, \
        "pnr.sh's corner refusal is gone; the lift found only the report"


@pytest.mark.parametrize("corner,corners", [
    ("TC", "tc bc"),     # fir's shape: setup at TT, hold at FF
    ("TC", ""),          # cva6-ara's: one corner, its macros have only a TT view
    ("TC", "wc bc"),     # a stricter setup view is allowed
])
def test_typical_mapping_runs(corner: str, corners: str) -> None:
    r = _run(corner, corners)
    assert r.returncode == 0 and "PASS" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("corner,corners", [
    ("BC", ""),          # the platform default a silent config inherits
    ("BC", "tc bc"),     # right corners, but ORFS's yosys still maps at FF
    ("TC", "bc"),        # maps at TT, but setup is read at FF
    ("WC", ""),          # not typical either
])
def test_non_typical_is_refused(corner: str, corners: str) -> None:
    r = _run(corner, corners)
    assert r.returncode != 0 and "DIE" in r.stdout, r.stdout + r.stderr


# ── TT decides setup; the slow corner is reported beside it ───────────────
# Every config keeps `CORNERS = tc bc` -- TT is what OpenSTA's max analysis and
# repair_timing read setup at, so TT decides closure -- and lists ASAP7's slow
# corner (`wc`, the SS liberty) in REPORT_CORNERS, which pnr.sh adds to the
# per-corner STA of the finished layout only. Those listed here cannot yet: each
# reads hard macros whose timing views exist at TT and FF only, and a corner
# with no view of a macro would time its paths against nothing. A design leaves
# this list when its SS views exist.
NO_SLOW_VIEW_YET = {
    "cva6-ara": "SRAM macro views at TT (and a derated FF) only",
    "h264": "line-buffer macro views at TT (and a derated FF) only",
    "mempool": "SRAM and hardened-block views at TT and FF only",
    "mempool-pulp": "SRAM and hardened-block views at TT and FF only",
    "xiangshan": "SRAM and hardened-block views at TT and FF only",
}


@pytest.mark.parametrize("config", CONFIGS,
                         ids=[c.parent.parent.name[:3] for c in CONFIGS])
def test_config_reports_the_slow_corner_and_optimises_at_tt(config: Path) -> None:
    design = config.relative_to(REPO_ROOT).parts[1]
    text = config.read_text()
    corners = (_var(text, "CORNERS") or "").lower().split()
    reported = (_var(text, "REPORT_CORNERS") or "").lower().split()
    assert "wc" not in corners, (
        f"{config.relative_to(REPO_ROOT)}: CORNERS = {' '.join(corners)} optimises against "
        "the slow corner; TT decides setup, and SS belongs in REPORT_CORNERS")
    if design in NO_SLOW_VIEW_YET:
        assert "wc" not in reported, (
            f"{design} now reports wc: take it off NO_SLOW_VIEW_YET")
        return
    assert "wc" in reported, (
        f"{config.relative_to(REPO_ROOT)}: REPORT_CORNERS = {' '.join(reported) or '(none)'} "
        "has no wc, so the slow corner's slack is never reported")
    assert _var(text, "WC_LIB_FILES"), (
        f"{config.relative_to(REPO_ROOT)}: reports wc but names no WC_LIB_FILES")


def test_the_slow_corner_bounds_setup_and_the_fast_one_hold() -> None:
    script = "\n".join([
        'die()  { printf "DIE %s\\n" "$*"; exit 1; }', 'warn() { :; }', 'step() { :; }',
        'REPO_DIR=/r CONFIG=/r/designs/x/pnr/config.mk',
        "CORNER_EFF=TC CORNER_V=0.7 CORNERS_EFF='tc bc wc'",
        CORNER_LIB, CLASSIFY, 'echo "SETUP=${SETUP_CORNER} HOLD=${HOLD_CORNER}"'])
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert "SETUP=SS HOLD=FF" in r.stdout, r.stdout + r.stderr
