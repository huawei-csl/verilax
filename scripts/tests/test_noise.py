"""The measured noise floor (docs/ndf-harness HAR-NOISE-*), and what reads it.

A noise sample is the same logic with every non-port name permuted. Pinned here:
the seeded synth script renames AND re-sorts (renaming alone mapped eight seeds
to one netlist), it writes beside the design's own run and never over it, and the
P&R sample is permuted after `proc` and handed to ORFS as its source. Then the
floor's arithmetic — the spread, never below the printed resolution — and its
round trip through `noise.yaml`; `compare` and `ab` saying "within noise" for a
delta inside it; and the status board's row, which says `unmeasured` rather
than leaving a figure looking exact.
"""
from __future__ import annotations

import importlib.util
import re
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


def test_the_pnr_sample_permutes_after_proc_and_hands_orfs_the_result() -> None:
    src = PNR_SH.read_text()
    # One yosys call: elaborate, permute after proc, re-sort, write; ORFS reads that.
    m = re.search(r'"\$\{SCRAMBLE_LIBS\}read_verilog -sv \$\{BUILD\}/\$\{TOP\}\.v; hierarchy -top \$\{TOP\} -check; '
                  r'proc; \\\n'
                  r'memory_collect; rename -scramble-name -seed \$\{SCRAMBLE_SEED\} w:\* c:\* a:port_id %d; '
                  r'sort; \\\n'
                  r'write_verilog -noattr \$\{SCRAMBLE_V\}"', src)
    assert m, "pnr.sh's permuted-netlist yosys call moved or changed"
    # A design with memory macros (h264): each is a black box from its liberty
    # view, as synth.sh reads it; and an inferred memory is collected into a cell,
    # or write_verilog skips the module that holds it.
    assert 'SCRAMBLE_LIBS="${SCRAMBLE_LIBS}read_liberty -lib ${l}; "' in src
    assert '"${BUILD}/${TOP}.macros"' in src
    assert 'make_args+=(VERILOG_FILES="${SCRAMBLE_V}")' in src
    assert 'VARIANT_TAGS+=("noise-s' in src
    # ORFS's canonicalize hook runs before proc, where a permutation was measured
    # to reach nothing (two seeds, byte-identical netlists): the pyCircuit path
    # must not use it. Only the slang path does, with its own `proc` first (below).
    assert src.count("SYNTH_CANONICALIZE_TCL=") == 1
    assert 'make_args+=(SYNTH_CANONICALIZE_TCL="${SCRAMBLE_TCL}")' in src


def test_a_slang_designs_sample_is_permuted_inside_orfss_own_read() -> None:
    """The PULP four (#245): no emitted netlist, so the hook permutes slang's read."""
    src = PNR_SH.read_text()
    m = re.search(r'printf \'%s\\n\' \\\n(.*?)> "\$\{SCRAMBLE_TCL\}"', src, re.S)
    assert m, "pnr.sh's canonicalize hook for a slang design moved or changed"
    cmds = re.findall(r'"(yosys [^"]*)"', m.group(1))
    assert cmds[0] == "yosys proc", "the permutation must come after proc"
    i = next(k for k, c in enumerate(cmds) if "-scramble-name" in c)
    assert "-seed ${SCRAMBLE_SEED}" in cmds[i] and "a:port_id %d" in cmds[i]
    assert cmds[i + 1] == "yosys sort", "the sort is the half that perturbs"
    # Public names stay public: marked before, re-named public after, mark removed.
    assert "setattr -set vlx_noise_pub" in cmds[i - 1]
    assert "rename -enumerate" in cmds[i + 2] and "a:vlx_noise_pub" in cmds[i + 2]
    assert cmds[-1] == "yosys sort"
    # Only for a design that reads its SystemVerilog through slang, and never over
    # a hook the design's own config.mk already sets.
    assert "SYNTH_HDL_FRONTEND" in src and "already sets one" in src


def test_a_slang_designs_synth_sample_is_orfss_and_recorded_where_noise_reads() -> None:
    src = SYNTH_SH.read_text()
    assert '--to synth-report \\\n        --scramble-seed "${SCRAMBLE_SEED}"' in src
    assert 'SDIR="${OUT_DIR}/noise/synth/s${SCRAMBLE_SEED}"' in src
    for key in ("cells", "area_um2", "arrival_ns"):
        assert f"printf '{key}\\t%s\\n'" in src, key
    # The unseeded synth stage is still exactly ORFS's, unchanged.
    assert ('[ -z "${SCRAMBLE_SEED}" ] && exec bash "${REPO_DIR}/hdl/scripts/pnr.sh" '
            '--design "${DESIGN}" --to synth') in src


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
            f"design_area_um2\t861\nsetup_slack_ns\t0.00{seed}\nfmax_mhz\t{fmax}\n")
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


def test_a_pnr_floor_records_the_corner_its_slack_was_read_at(tmp_path: Path) -> None:
    b = _fake_build(tmp_path)
    for s in (1, 2):
        rec = b / "pnr" / f"pnr-noise-s{s}.txt"
        rec.write_text(rec.read_text() + "corner\tTT\ndeciding_corner\tTT\n")
    sec = NZ.build_section("pnr", NZ.read_samples(b, "pnr"), "0123abcd", "2026-12-15")
    assert sec["corner"] == "TT"
    # Samples that disagree name no corner rather than one of them.
    rec = b / "pnr" / "pnr-noise-s2.txt"
    rec.write_text(rec.read_text().replace("deciding_corner\tTT", "deciding_corner\tSS"))
    assert "corner" not in NZ.build_section("pnr", NZ.read_samples(b, "pnr"), "0123abcd", "x")


def test_samples_at_an_exploratory_clock_are_their_own(tmp_path: Path) -> None:
    """W2-P6: h264 closes only at 3.6 ns, an exploratory clock, so its floor is
    sampled there: pnr.sh names those runs `clk3600ps_noise-s<n>`. They are
    read only when that clock is asked for, and the floor says the period."""
    b = _fake_build(tmp_path)
    for seed in (1, 3):
        (b / "pnr" / f"pnr-clk3600ps_noise-s{seed}.txt").write_text(
            f"clock_period_ps\t3600\nsetup_slack_ns\t0.03{seed}\n")
    assert NZ.clock_tag("3.6") == "clk3600ps_" and NZ.clock_tag(None) == ""
    assert [s.seed for s in NZ.read_samples(b, "pnr")] == [1, 2]
    at = NZ.read_samples(b, "pnr", clock=NZ.clock_tag("3.6"))
    assert [s.seed for s in at] == [1, 3]
    assert NZ.build_section("pnr", at, "0123abcd", "x")["clock_ps"] == "3600"
    with pytest.raises(SystemExit):
        NZ.clock_tag("0")


@pytest.mark.parametrize("slack,corner,verdict", [
    ("-0.002", "TT", NZ.VIOLATED),
    ("0.000", "TT", NZ.INSIDE),
    ("0.005", "TT", NZ.INSIDE),         # at the floor is within it
    ("0.006", "TT", NZ.CLOSES),
    ("0.001", "SS", NZ.UNMEASURED),     # the floor is TT's
])
def test_closure_is_judged_against_the_floor_at_its_own_corner(slack, corner, verdict) -> None:
    noise = {"pnr": {"corner": "TT", "commit": "0123abcd", "measured": "2026-12-15",
                     "seeds": [1, 2], "setup_slack_ns": {"floor": 0.005}}}
    c = NZ.closure({"setup_slack_ns": slack, "deciding_corner": corner}, noise)
    assert c.verdict == verdict, c.said
    assert NZ.closure({"setup_slack_ns": slack, "corner": corner}, {}).verdict in (
        NZ.VIOLATED, NZ.UNMEASURED)
    assert NZ.closure({}, noise).verdict == ""


def test_the_slow_corners_slack_has_its_own_floor(tmp_path: Path) -> None:
    """SS's slack is reported beside TT's and moves on its own when the names
    move, so it is a metric with its own floor, not TT's floor reused."""
    b = _fake_build(tmp_path)
    for s, ss in ((1, "-0.041"), (2, "-0.050")):
        rec = b / "pnr" / f"pnr-noise-s{s}.txt"
        rec.write_text(rec.read_text() + f"setup_slack_ns_ss\t{ss}\n")
    sec = NZ.build_section("pnr", NZ.read_samples(b, "pnr"), "0123abcd", "2026-12-15")
    assert sec["setup_slack_ns_ss"]["floor"] == "0.009"
    assert "floor_pct" not in sec["setup_slack_ns_ss"]
    # It judges nothing: a TT closure is the same with or without it.
    noise = {"pnr": {"corner": "TT", "setup_slack_ns": {"floor": 0.005},
                     "setup_slack_ns_ss": {"floor": 0.009}}}
    c = NZ.closure({"setup_slack_ns": "0.012", "deciding_corner": "TT",
                    "setup_slack_ns_ss": "-0.033"}, noise)
    assert c.verdict == NZ.CLOSES and c.floor_ns == 0.005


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
    for p in _load("design_manifest", "design.py").tracked_paths(REPO_ROOT, "noise.yaml"):
        data = NZ.load_yaml(p.read_text(encoding="utf-8"))
        assert data.get("design") == p.parent.name, p
        for stage in ("synth", "pnr"):
            if stage in data:
                sec = data[stage]
                assert len(sec["seeds"]) >= 2, f"{p}: a floor needs two seeds"
                assert str(sec["commit"]), f"{p}: {stage} names no commit"
                assert any(isinstance(v, dict) and "floor" in v for v in sec.values()), p


def test_a_kept_section_is_written_back_as_it_was_read() -> None:
    """`record` keeps a stage it did not re-measure by reading it back with
    load_yaml, which strips quotes; dumping it must not drop them."""
    text = 'synth:\n  tool: "Yosys 0.63 (d3e297fcd)"\n  measured: 2026-12-09\n'
    assert "\n".join(NZ.dump_yaml(NZ.load_yaml(text))) + "\n" == text
