"""The measured noise floor (docs/ndf-harness HAR-NOISE-*), and what reads it.

A noise sample is the same logic with every non-port name permuted. Pinned here:
the seeded synth script renames AND re-sorts (renaming alone mapped eight seeds
to one netlist), it writes beside the design's own run and never over it, and the
ORFS hook the P&R sample rides on still exists at the pinned ORFS. Then the
floor's arithmetic — the spread, never below the printed resolution — and its
round trip through `noise.yaml`; `compare` and `ab` saying "within noise" for a
delta inside it; and the status board's row, which says `unmeasured` rather
than leaving a figure looking exact.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SYNTH_SH = REPO_ROOT / "hdl" / "scripts" / "synth.sh"
PNR_SH = REPO_ROOT / "hdl" / "scripts" / "pnr.sh"


def _load(name: str, file: str):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / file)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


NZ = _load("noise_under_test", "noise.py")


# ---------------------------------------------------------------- the samples

def _keep_script(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess:
    """synth.sh --keep-script over a stand-in build root: the .ys, no yosys run."""
    (tmp_path / "fir6_top.v").write_text("module fir6_top(input clk); endmodule\n")
    (tmp_path / "fir6_top.f").write_text(f"{tmp_path / 'fir6_top.v'}\n")
    return subprocess.run(["bash", str(SYNTH_SH), "--design", "fir10ghz", "--out-dir",
                           str(tmp_path), "--keep-script", *extra],
                          capture_output=True, text=True, cwd=REPO_ROOT)


def test_a_seeded_synth_renames_then_sorts_in_its_own_directory(tmp_path: Path) -> None:
    r = _keep_script(tmp_path, "--scramble-seed", "3")
    if "no ASAP7 platform" in r.stderr:
        pytest.skip("no ORFS platform on this host")
    assert r.returncode == 0, r.stdout + r.stderr
    ys = tmp_path / "noise" / "synth" / "s3" / "synth.ys"
    assert ys.is_file(), "a seeded run must write under noise/synth/s<seed>/"
    assert not (tmp_path / "synth" / "synth.ys").exists(), "a seeded run wrote over synth/"
    lines = [ln for ln in ys.read_text().splitlines() if ln and not ln.startswith("#")]
    i = lines.index("rename -scramble-name -seed 3 w:* c:* a:port_id %d")
    # The sort is the half that perturbs: without it every seed mapped identically.
    assert lines[i + 1] == "sort"
    # After the gate's CHECK (its evidence is the unrenamed netlist), before any opt.
    assert lines.index("check") < i < lines.index("opt; memory; opt")


def test_an_unseeded_synth_is_unchanged(tmp_path: Path) -> None:
    r = _keep_script(tmp_path)
    if "no ASAP7 platform" in r.stderr:
        pytest.skip("no ORFS platform on this host")
    assert r.returncode == 0, r.stdout + r.stderr
    text = (tmp_path / "synth" / "synth.ys").read_text()
    assert "scramble" not in text and "\nsort\n" not in text


@pytest.mark.parametrize("seed", ["0", "-1", "x"])
def test_a_seed_yosys_would_refuse_is_refused_first(tmp_path: Path, seed: str) -> None:
    r = _keep_script(tmp_path, "--scramble-seed", seed)
    assert r.returncode != 0 and "positive integer" in r.stderr


def test_the_pnr_sample_rides_on_an_orfs_hook_that_exists() -> None:
    src = PNR_SH.read_text()
    assert "yosys rename -scramble-name -seed" in src and "yosys sort" in src
    assert "SYNTH_CANONICALIZE_TCL=" in src and 'VARIANT_TAGS+=("noise-s' in src
    orfs = Path(os.environ.get("ORFS_DIR", REPO_ROOT / "toolchains" / "openroad"))
    hook = orfs / "flow" / "scripts" / "synth_canonicalize.tcl"
    if not hook.is_file():
        main_checkout = Path(subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, text=True, cwd=REPO_ROOT).stdout.strip()).parent
        hook = main_checkout / "toolchains" / "openroad" / "flow" / "scripts" / "synth_canonicalize.tcl"
    if not hook.is_file():
        pytest.skip("no ORFS checkout on this host")
    text = hook.read_text()
    # Without the hook the variant would run unscrambled and report a floor of zero.
    assert "source_env_var_if_exists SYNTH_CANONICALIZE_TCL" in text
    assert text.index("hierarchy -check") < text.index("SYNTH_CANONICALIZE_TCL")


# ---------------------------------------------------------------- the floor

def test_the_floor_is_the_spread() -> None:
    f = NZ.floor_of("area_um2", ["1536.148800", "1536.105060", "1536.177960"])
    assert f.floor == pytest.approx(0.0729)
    assert f.median == pytest.approx(1536.1488)
    assert f.floor_pct == pytest.approx(100 * 0.0729 / 1536.1488)


def test_the_floor_is_never_below_the_printed_resolution() -> None:
    f = NZ.floor_of("arrival_ns", ["0.1525"] * 8)
    assert f.spread == 0 and f.floor == pytest.approx(0.0001)


def test_a_slack_floor_has_no_percentage() -> None:
    assert NZ.floor_of("setup_slack_ns", ["0.001", "-0.004"]).floor_pct is None


def _fake_build(tmp_path: Path) -> Path:
    for seed, area, arr in ((1, "10.50", "0.1200"), (2, "10.70", "0.1250"), (4, "10.60", "0.1230")):
        d = tmp_path / "noise" / "synth" / f"s{seed}"
        d.mkdir(parents=True)
        (d / "area.txt").write_text(
            "# top mapped to ASAP7 TT/SLVT by hdl/scripts/synth.sh\n"
            "# yosys: Yosys 0.63 (git sha1 d3e297fcd, g++ 13) [the-openroad-project/yosys]\n"
            f"scramble_seed\t{seed}\ncells\t100\narea_um2\t{area}\narrival_ns\t{arr}\n"
            "#\n# per-module area before the flatten, largest first\n\\sub\t5.0\n")
    (tmp_path / "pnr").mkdir()
    for seed, fmax in ((1, "8917.12"), (2, "8800.00")):
        (tmp_path / "pnr" / f"pnr-noise-s{seed}.txt").write_text(
            f"openroad\tv2.0-1\ndesign_area_um2\t861\nsetup_slack_ns\t0.00{seed}\nfmax_mhz\t{fmax}\n")
    (tmp_path / "pnr" / "pnr-clk100ps.txt").write_text("fmax_mhz\t1\n")   # not a sample
    return tmp_path


def test_samples_are_the_seeded_records_and_nothing_else(tmp_path: Path) -> None:
    b = _fake_build(tmp_path)
    assert [s.seed for s in NZ.read_samples(b, "synth")] == [1, 2, 4]
    assert [s.seed for s in NZ.read_samples(b, "pnr")] == [1, 2]
    assert [s.seed for s in NZ.read_samples(b, "synth", seeds=[2, 4])] == [2, 4]
    # The per-module table's rows are not facts.
    assert "\\sub" not in NZ.read_samples(b, "synth")[0].values


def test_noise_yaml_round_trips_and_describes(tmp_path: Path) -> None:
    b = _fake_build(tmp_path)
    data = {"design": "x",
            "synth": NZ.build_section("synth", NZ.read_samples(b, "synth"), "0123abcd", "2026-12-09"),
            "pnr": NZ.build_section("pnr", NZ.read_samples(b, "pnr"), "0123abcd", "2026-12-09")}
    text = NZ.HEADER.format(design="x") + "\n".join(NZ.dump_yaml(data)) + "\n"
    back = NZ.load_yaml(text)
    assert back["synth"]["seeds"] == [1, 2, 4]
    assert back["synth"]["area_um2"]["floor"] == pytest.approx(0.2)
    assert back["synth"]["tool"] == "Yosys 0.63 (d3e297fcd)"
    assert back["pnr"]["fmax_mhz"]["floor"] == pytest.approx(117.12)
    # 861 twice: no move, so the floor is one printed unit and says so.
    assert back["pnr"]["design_area_um2"]["floor"] == 1
    assert "no move" in back["pnr"]["design_area_um2"]["note"]
    line = NZ.describe(back, "synth")
    assert "area_um2 ±0.2 µm²" in line and "3 name permutations" in line and "`0123abcd`" in line
    assert NZ.describe(back, "power") == "" and NZ.describe({}, "synth") == ""


def test_within_noise_is_at_most_the_floor() -> None:
    noise = {"pnr": {"fmax_mhz": {"floor": 50.0}}}
    assert NZ.within(noise, "pnr", "fmax_mhz", 8900, 8950) is True
    assert NZ.within(noise, "pnr", "fmax_mhz", 8900, 8951) is False
    assert NZ.within(noise, "pnr", "area_um2", 1, 2) is None      # no floor: no claim


def test_ab_separates_only_beyond_the_noise() -> None:
    a = ["10.0", "10.2", "10.1"]
    assert NZ.ab_verdict("synth", "area_um2", a, ["10.1", "10.15", "10.05"]) == "within noise"
    assert NZ.ab_verdict("synth", "area_um2", a, ["9.0", "9.1", "9.05"]) == "B better"
    assert NZ.ab_verdict("synth", "area_um2", a, ["11.0", "11.1", "11.05"]) == "B worse"


def test_compare_says_within_noise_or_no_claim(capsys) -> None:
    # fir10ghz may or may not have a floor in this checkout; both answers are pinned.
    rc = NZ.main(["compare", "--design", "fir10ghz", "--stage", "pnr", "--metric",
                  "fmax_mhz", "8917.12", "8917.12"])
    out = capsys.readouterr().out
    if rc == 3:
        assert "no measured floor" in out and "neither noise nor a gain" in out
    else:
        assert rc == 0 and "within noise" in out


def test_a_malformed_noise_yaml_is_an_error_not_a_floor() -> None:
    with pytest.raises(ValueError):
        NZ.load_yaml("design fir\n")


# ---------------------------------------------------------------- the board

def test_the_board_shows_the_floor_or_says_unmeasured() -> None:
    FR = _load("flow_report_noise", "flow_report.py")
    noise = {"synth": {"measured": "2026-12-09", "commit": "0123abcd", "seeds": [1, 2],
                       "area_um2": {"floor": 0.07, "floor_pct": "0.005"}}}
    row = FR.noise_row(noise, "synth", "x")
    assert row.startswith("| **Noise floor** |") and "±0.07 µm² (0.005 %)" in row
    assert "within noise" in row
    row = FR.noise_row({}, "pnr", "x")
    assert "unmeasured" in row and "scripts/noise.py measure --design x --stage pnr" in row


def test_every_recorded_noise_yaml_parses_and_names_a_commit() -> None:
    for p in sorted(REPO_ROOT.glob("designs/*/noise.yaml")):
        data = NZ.load_yaml(p.read_text(encoding="utf-8"))
        assert data.get("design") == p.parent.name, p
        for stage in ("synth", "pnr"):
            if stage in data:
                sec = data[stage]
                assert len(sec["seeds"]) >= 2, f"{p}: a floor needs two seeds"
                assert str(sec["commit"]), f"{p}: {stage} names no commit"
                assert any(isinstance(v, dict) and "floor" in v for v in sec.values()), p
