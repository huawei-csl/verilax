"""The status report's technology and tool records, from the writer to the page.

Three stage scripts state the technology they mapped, timed or powered against
(`hdl/scripts/tech-keys.sh`), and the flow records every tool a stage runs as
the stage scripts resolve it (`hdl/scripts/tool-versions.sh`). The report reads
both: a technology line in the header, the BLUF and section 2, a per-row source
with corner and Vt, a flag when the legs used different libraries, and one tool
table in place of the PATH-probed rows that once said Yosys 0.51 over a 0.63 run.

Every fixture here is invented; none is copied from a run.
"""
from __future__ import annotations

import gzip
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOW_REPORT = REPO_ROOT / "scripts" / "flow_report.py"
TECH_KEYS = REPO_ROOT / "hdl" / "scripts" / "tech-keys.sh"
TOOL_VERSIONS = REPO_ROOT / "hdl" / "scripts" / "tool-versions.sh"


def _fr():
    spec = importlib.util.spec_from_file_location("flow_report_under_test", FLOW_REPORT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


FR = _fr()

LIBERTY = """library (asap7sc7p5t_SEQ_SLVT_TT_nldm_220123) {
  nom_process : 1;
  nom_temperature : 25;
  nom_voltage : 0.7;
  operating_conditions (PVT_0P7V_25C) {
  }
  default_operating_conditions : PVT_0P7V_25C;
}
"""


# ---------------------------------------------------------------- tech-keys.sh

def _bash(script: str) -> str:
    r = subprocess.run(["bash", "-c", f". {TECH_KEYS}; {script}"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_liberty_conditions_are_read_from_the_library(tmp_path):
    lib = tmp_path / "a.lib"
    lib.write_text(LIBERTY)
    gz = tmp_path / "b.lib.gz"
    gz.write_bytes(gzip.compress(LIBERTY.replace("0.7;", "0.77;").replace("25;", "0;").encode()))
    assert _bash(f"liberty_pvt {lib}").split() == ["0.7", "25", "PVT_0P7V_25C"]
    # A .lib.gz is read as well, and named either way.
    assert _bash(f"liberty_pvt {gz}").split()[:2] == ["0.77", "0"]
    assert _bash(f"liberty_pvt {tmp_path / 'b.lib'}").split()[:2] == ["0.77", "0"]
    assert _bash(f"liberty_pvt {tmp_path / 'absent.lib'}").split() == ["?", "?", "?"]


def test_tech_keys_are_the_rows_the_report_reads(tmp_path):
    lib = tmp_path / "asap7sc7p5t_SEQ_SLVT_TT_nldm_220123.lib"
    lib.write_text(LIBERTY)
    rows = dict(l.split("\t", 1) for l in _bash(f"tech_keys SLVT TT TC {lib}").splitlines())
    assert rows == {"platform": "asap7", "cell_library": "asap7sc7p5t", "cell_tracks": "7.5",
                    "vt": "SLVT", "corner": "TT", "orfs_corner": "TC", "voltage_v": "0.7",
                    "temperature_c": "25", "operating_conditions": "PVT_0P7V_25C",
                    "liberty": lib.name}
    t = FR.tech_of(rows)
    assert FR.tech_short(t) == "ASAP7 · asap7sc7p5t 7.5T · SLVT · TT 0.70 V 25 °C"
    assert FR.corner_said("TT", "0.7", "25") == "TT (ORFS TC) 0.70 V 25 °C"


def _asap7_platform(tmp_path: Path, temps: dict[str, str]) -> Path:
    """An invented asap7 platform dir: one RVT liberty per corner, at `temps`."""
    lib = tmp_path / "asap7" / "lib" / "NLDM"
    lib.mkdir(parents=True)
    for corner, t in temps.items():
        text = LIBERTY.replace("nom_temperature : 25;", f"nom_temperature : {t};")
        (lib / f"asap7sc7p5t_SIMPLE_RVT_{corner}_nldm_211120.lib.gz").write_bytes(
            gzip.compress(text.encode()))
    return tmp_path / "asap7"


def test_orfs_gets_the_liberty_temperature_of_each_corner(tmp_path):
    plat = _asap7_platform(tmp_path, {"TT": "25", "FF": "0", "SS": "100"})
    assert _bash(f"orfs_temperature_args {plat}").splitlines() == [
        "TC_TEMPERATURE=25C", "BC_TEMPERATURE=0C", "WC_TEMPERATURE=100C"]
    # A corner with no readable liberty is left to ORFS, never guessed.
    plat2 = _asap7_platform(tmp_path / "two", {"TT": "25.000"})
    assert _bash(f"orfs_temperature_args {plat2}").splitlines() == ["TC_TEMPERATURE=25C"]
    assert _bash(f"orfs_temperature_args {tmp_path / 'none'}") == ""


def test_pnr_and_signoff_hand_orfs_the_liberty_temperatures():
    pnr = (REPO_ROOT / "hdl" / "scripts" / "pnr.sh").read_text()
    # The build's command line and the query pnr.txt's orfs_temperature comes from.
    assert 'orfs_temperature_args "${ORFS}/platforms/asap7"' in pnr
    args = pnr[pnr.index("make_args=(\n"):pnr.index("\n)\n", pnr.index("make_args=(\n"))]
    assert "ORFS_TEMP_ARGS" in args
    query = pnr[pnr.index("CORNER_Q=$(make "):pnr.index("print-corner -s")]
    assert "ORFS_TEMP_ARGS" in query
    signoff = (REPO_ROOT / "hdl" / "scripts" / "signoff.sh").read_text()
    assert 'orfs_temperature_args "${ORFS}/platforms/asap7"' in signoff


def _orfs_flow() -> Path | None:
    r = subprocess.run(["bash", "-c", f'. {REPO_ROOT}/hdl/scripts/toolchains.sh >/dev/null 2>&1; '
                        'printf %s "${ORFS_DIR:-}"'], capture_output=True, text=True,
                       cwd=REPO_ROOT)
    p = Path(r.stdout.strip()) if r.stdout.strip() else None
    return p if p and (p / "platforms" / "asap7" / "config.mk").is_file() else None


def test_the_override_reaches_orfs_resolved_temperature(tmp_path):
    """Against the real ORFS platform: TEMPERATURE derives from the overridden
    per-corner figure, for the corner a design maps at."""
    orfs = _orfs_flow()
    if orfs is None:
        pytest.skip("no ORFS checkout with an asap7 platform on this host")
    cfg = REPO_ROOT / "designs" / "fir" / "pnr" / "config.mk"
    args = _bash(f"orfs_temperature_args {orfs / 'platforms' / 'asap7'}").split()
    assert "TC_TEMPERATURE=25C" in args
    r = subprocess.run(
        ["make", "-C", str(orfs), f"DESIGN_CONFIG={cfg}", f"WORK_HOME={tmp_path}", *args,
         "--eval=print-t: ; @echo \"$(CORNER)|$(TEMPERATURE)|$(BC_TEMPERATURE)\"",
         "print-t", "-s"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    assert r.stdout.strip().splitlines()[-1] == "TC|25C|0C"


@pytest.mark.parametrize("script", ["synth.sh", "pnr.sh", "power.sh"])
def test_every_leg_writes_its_technology_through_the_one_helper(script):
    src = (REPO_ROOT / "hdl" / "scripts" / script).read_text()
    assert '. "${HERE}/tech-keys.sh"' in src
    assert "tech_keys " in src


# ---------------------------------------------------------------- tech_of on old records

def test_an_old_synth_record_still_names_its_corner_and_vt():
    t = FR.tech_of({"cells": "12"}, ["fir6_top mapped to ASAP7 TT/SLVT by hdl/scripts/synth.sh"])
    assert (t["corner"], t["vt"], t["platform"]) == ("TT", "SLVT", "asap7")
    assert "voltage_v" not in t


def test_an_old_pnr_record_says_its_vt_was_not_recorded():
    t = FR.tech_of({"corner": "TT", "hold_corner": "FF"})
    assert FR.tech_tag(t) == "TT/Vt not recorded"
    assert "hold at FF (ORFS BC)" in FR.library_row(t)
    # An ORFS-spelt corner is the same corner.
    assert FR.tech_of({"corner": "TC", "vt": "RVT"})["corner"] == "TT"


def test_a_mismatch_between_the_legs_is_flagged_and_an_unknown_is_not():
    same = {"synth": {"corner": "TT", "vt": "SLVT"}, "pnr": {"corner": "TT", "vt": "SLVT"}}
    assert FR.tech_mismatch(same) == ""
    unknown = {"synth": {"corner": "TT", "vt": "SLVT"}, "pnr": {"corner": "TT"}}
    assert FR.tech_mismatch(unknown) == ""
    differ = {"synth": {"corner": "TT", "vt": "RVT"}, "pnr": {"corner": "TT", "vt": "SLVT"}}
    said = FR.tech_mismatch(differ)
    assert "did not use the same library" in said and "the Vt differ" in said


def test_the_fmax_note_fires_on_a_large_gap_only():
    assert FR.fmax_note({"fmax_mhz": "1000"}, {"fmax_mhz": "1200"}) == ""
    said = FR.fmax_note({"fmax_mhz": "1000", "timing_limited_by": "fanout",
                         "critical_hop_share": "70%", "critical_hop_fanout": "400"},
                        {"fmax_mhz": "4000"})
    assert "differ 4.0×" in said and "inserts no buffers" in said and "400 loads" in said


# ---------------------------------------------------------------- tool-versions.sh

def _tools(env_extra: dict | None = None) -> list[dict]:
    env = dict(os.environ, **(env_extra or {}))
    r = subprocess.run(["bash", str(TOOL_VERSIONS)], capture_output=True, text=True,
                       env=env, cwd=REPO_ROOT, timeout=300)
    assert r.returncode == 0, r.stderr
    rows = [l.split("\t") for l in r.stdout.splitlines()]
    assert rows and all(len(x) == 6 for x in rows), r.stdout
    return [dict(zip(FR.TOOL_COLS, x)) for x in rows]


def test_an_absent_tool_is_a_row_not_an_error():
    rows = {t["tool"]: t for t in _tools({"SV2V": "/nonexistent/sv2v"})}
    assert rows["sv2v"]["version"] == "not found"
    for must in ("Python", "Verilator", "OpenROAD", "OpenSTA", "KLayout", "ORFS",
                 "ASAP7 PDK", "pandoc"):
        assert must in rows, must
    assert any(t.startswith("Yosys") for t in rows)


def test_the_stage_lists_cover_what_harness_yaml_says_each_stage_needs():
    """harness.yaml's `needs:` is the check flow.sh makes before a stage; the
    tool table must not say a tool serves fewer stages than that."""
    rows = _tools()
    used = {}
    for t in rows:
        name = t["tool"].split(" (")[0].lower()
        used.setdefault(name, set()).update(t["stages"].split())
    stages = yaml.safe_load((REPO_ROOT / "harness.yaml").read_text())["stages"]
    for stage, body in stages.items():
        for tool in (body or {}).get("needs") or {}:
            assert stage in used.get(tool.lower(), set()), (tool, stage)


def test_two_yosys_binaries_are_two_rows(tmp_path):
    fake = tmp_path / "bin"
    fake.mkdir()
    for name, ver in (("yosys", "Yosys 0.40 (git sha1 abc, cc)"),):
        f = fake / name
        f.write_text(f"#!/bin/sh\necho '{ver}'\n")
        f.chmod(0o755)
    other = tmp_path / "exe" / "yosys"
    other.parent.mkdir()
    other.write_text("#!/bin/sh\necho 'Yosys 0.99 (git sha1 def, cc)'\n")
    other.chmod(0o755)
    # local.env, where a host has one, sets YOSYS_EXE itself; run against a
    # copy of the script beside no local.env so this test's value is the one used.
    scripts = tmp_path / "hdl" / "scripts"
    scripts.mkdir(parents=True)
    for f in ("tool-versions.sh", "toolchains.sh", "klayout-capped.sh"):
        (scripts / f).write_text((REPO_ROOT / "hdl" / "scripts" / f).read_text())
        (scripts / f).chmod(0o755)
    env = dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}", YOSYS_EXE=str(other),
               REPO_DIR=str(tmp_path))
    r = subprocess.run(["bash", str(scripts / "tool-versions.sh")], capture_output=True,
                       text=True, env=env, timeout=300)
    assert r.returncode == 0, r.stderr
    rows = {l.split("\t")[0]: l.split("\t") for l in r.stdout.splitlines()}
    assert rows["Yosys (on PATH)"][1] == "Yosys 0.40"
    assert rows["Yosys (YOSYS_EXE)"][1] == "Yosys 0.99"
    assert "synth" in rows["Yosys (YOSYS_EXE)"][5].split()
    assert "synth" not in rows["Yosys (on PATH)"][5].split()


# ---------------------------------------------------------------- the rendered report

TOOLS_TSV = "\n".join("\t".join(r) for r in [
    ("pyCircuit", "pyCircuit 6 @ 1111aaaa", "/x/toolchains/pycircuit6", "1111aaaa", "1111aaaa",
     "deps impl-gate rtl"),
    ("Yosys (on PATH)", "Yosys 0.40", "/usr/bin/yosys", "-", "-", "impl-gate rtl"),
    ("Yosys (YOSYS_EXE)", "Yosys 0.99", "/opt/yosys/bin/yosys", "-", "-", "synth lec pnr signoff"),
    ("OpenROAD", "not found", "openroad", "-", "-", "pnr signoff power"),
    ("cmake", "cmake 3", "/usr/bin/cmake", "-", "-", "esl model"),
    ("ASAP7 PDK", "ASAP7, asap7sc7p5t 7.5-track, platform last changed 2222bbbb 2026-01-02",
     "/x/toolchains/openroad/flow/platforms/asap7", "3333cccc", "4444dddd",
     "synth pnr power"),
]) + "\n"

TECH = ("platform\tasap7\ncell_library\tasap7sc7p5t\ncell_tracks\t7.5\nvt\t{vt}\ncorner\tTT\n"
        "orfs_corner\tTC\nvoltage_v\t0.7\ntemperature_c\t25\n")


def _render(tmp_path: Path, tools: bool = True, pnr_vt: str = "SLVT",
            orfs_temp: str = "0C", meta_extra: str = "") -> str:
    build = tmp_path / "build"
    (build / "synth").mkdir(parents=True)
    (build / "pnr").mkdir()
    (build / "synth" / "area.txt").write_text(
        "# top mapped to ASAP7 TT/SLVT by hdl/scripts/synth.sh\n#\ncells\t100\n"
        "area_um2\t10.0\n" + TECH.format(vt="SLVT")
        + "clock_period_ps\t250\nwns_ns\t-0.5\nfmax_mhz\t1333.3\n")
    (build / "pnr" / "pnr.txt").write_text(
        "# top placed and routed on ASAP7\n#\n" + TECH.format(vt=pnr_vt)
        + "hold_corner\tFF\nhold_voltage_v\t0.77\nhold_temperature_c\t0\n"
        f"orfs_temperature\t{orfs_temp}\nclock_period_ps\t250\nsetup_slack_ns\t0.010\n"
        "fmax_mhz\t4166.7\ndesign_area_um2\t9\n")
    run = tmp_path / "run"
    run.mkdir()
    (run / "meta.tsv").write_text(
        "name\tstatus_x\ndesign\tfir\ndesign_build\tbuild\n"
        f"repo\t{tmp_path}\nstages_selected\tdeps synth pnr\n"
        "yosys\tYosys 0.40\npython\tPython 3\n" + meta_extra)
    (run / "run.tsv").write_text("deps\tok\t0\nsynth\tok\t1\npnr\tok\t2\n")
    if tools:
        (run / "tools.tsv").write_text(TOOLS_TSV)
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, str(FLOW_REPORT), "--run-dir", str(run),
                        "--out-dir", str(out), "--no-html"],
                       capture_output=True, text=True, cwd=REPO_ROOT)
    assert r.returncode == 0, r.stderr
    return (out / "status.md").read_text()


def test_the_technology_leads_the_report(tmp_path):
    md = _render(tmp_path)
    short = "ASAP7 · asap7sc7p5t 7.5T · SLVT · TT 0.70 V 25 °C"
    head = md.split("::: bluf")[0]
    assert f'"Technology: {short}"' in head
    assert md.split("::: bluf")[1].lstrip().splitlines()[0].endswith(f"**Technology:** {short}.")
    sec2 = md.split("# Area, timing, latency and power")[1].split("\n# ")[0]
    line = next(l for l in sec2.splitlines() if l.startswith("**Technology.**"))
    for part in ("ORFS `3333cccc`", "last changed `2222bbbb`", "asap7sc7p5t, 7.5-track",
                 "Vt SLVT", "setup corner TT (ORFS TC) 0.70 V 25 °C",
                 "hold also analysed at FF (ORFS BC) 0.77 V 0 °C", "clock target 250 ps"):
        assert part in line, part
    # ORFS's own temperature for TC disagrees with the liberty -- a record from
    # before pnr.sh passed the liberty's -- and the line says so.
    assert "assigned this corner 0C" in line and "no figure moves" in line
    # Every group carries its source, its corner/Vt and its date.
    assert "`pnr` · " in sec2 and "TT/SLVT" in sec2 and "`synth` · " in sec2
    assert "**The two fmax figures differ" in sec2
    assert "did not use the same library" not in sec2


def test_a_vt_mismatch_between_synth_and_pnr_is_flagged(tmp_path):
    sec2 = _render(tmp_path, pnr_vt="RVT").split("# Area, timing, latency and power")[1]
    assert "did not use the same library" in sec2
    assert "`synth` TT/SLVT" in sec2 and "`pnr` TT/RVT" in sec2


def test_one_tool_table_replaces_the_path_probed_rows(tmp_path):
    md = _render(tmp_path)
    prov = md.split("# Provenance of the latest run")[1].split("\n# ")[0]
    assert "| yosys |" not in prov and "| Python |" not in prov
    tools = prov.split("## Tools")[1]
    assert "| Yosys (YOSYS_EXE) | Yosys 0.99 |" in tools
    assert "**not found**" in tools
    # ORFS at a commit that is not its pin, said in the Pin column.
    assert "**`4444dddd` — this run used `3333cccc`**" in tools
    assert "`1111aaaa` ✓" in tools
    # esl/model are not on this board, so cmake serves nothing here.
    assert "| cmake |" not in tools
    # deps points at the table instead of quoting its log, and its row counts tools.
    assert "are the table under **Tools**" in md
    assert "6 tools recorded, 1 not found (OpenROAD)" in md


def test_an_old_run_keeps_its_rows_and_says_which_yosys(tmp_path):
    md = _render(tmp_path, tools=False)
    prov = md.split("# Provenance of the latest run")[1].split("\n# ")[0]
    assert "## Tools" not in prov
    assert "| yosys on PATH — synth, lec and pnr run YOSYS_EXE" in prov


def test_a_current_run_raises_no_temperature_flag(tmp_path):
    """Once ORFS is handed the liberty's temperature, its figure and the
    liberty's agree, and the technology line says nothing about it."""
    md = _render(tmp_path, orfs_temp="25C")
    sec2 = md.split("# Area, timing, latency and power")[1].split("\n# ")[0]
    line = next(l for l in sec2.splitlines() if l.startswith("**Technology.**"))
    assert "assigned this corner" not in line


# ---------------------------------------------------------------- meta.tsv's two Yosys keys

def _yosys_flow(tmp_path: Path, tools_tsv: str | None) -> str:
    """Run flow.sh's own `meta yosys_flow` statement against a tools.tsv."""
    src = (REPO_ROOT / "scripts" / "flow.sh").read_text()
    i = src.index("meta yosys_flow ")
    end = "no tools.tsv')\"\n"
    stmt = src[i:src.index(end, i) + len(end)]
    if tools_tsv is not None:
        (tmp_path / "tools.tsv").write_text(tools_tsv)
    r = subprocess.run(["bash", "-c", 'meta() { printf "%s\\t%s\\n" "$1" "$2"; }\n' + stmt],
                       capture_output=True, text=True, env={"RUN_DIR": str(tmp_path),
                                                            "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr
    key, val = r.stdout.rstrip("\n").split("\t")
    assert key == "yosys_flow"
    return val


def test_meta_records_the_yosys_the_measuring_stages_run(tmp_path):
    assert _yosys_flow(tmp_path, TOOLS_TSV) == "Yosys 0.99 (/opt/yosys/bin/yosys)"
    # One binary on PATH and in YOSYS_EXE is one `Yosys` row, and that is the one.
    one = "Yosys\tYosys 0.63\t/opt/y/yosys\t-\t-\timpl-gate rtl synth lec pnr signoff\n"
    same = tmp_path / "same"
    same.mkdir()
    assert _yosys_flow(same, one) == "Yosys 0.63 (/opt/y/yosys)"
    empty = tmp_path / "e"
    empty.mkdir()
    assert _yosys_flow(empty, None).startswith("not recorded")


def test_an_old_run_with_both_yosys_keys_shows_both(tmp_path):
    md = _render(tmp_path, tools=False,
                 meta_extra="yosys_flow\tYosys 0.99 (/opt/yosys/bin/yosys)\n")
    prov = md.split("# Provenance of the latest run")[1].split("\n# ")[0]
    assert "| yosys on PATH (impl-gate, rtl) | `Yosys 0.40` |" in prov
    assert "| yosys of synth, lec, pnr, signoff (YOSYS_EXE) | `Yosys 0.99 (/opt/yosys/bin/yosys)` |" in prov
    assert "which this run did not record" not in prov


def _vt_source(orfs: Path, cfg: Path, work: Path, env: dict | None = None) -> str:
    r = subprocess.run(
        ["bash", "-c", f'. {TECH_KEYS}; orfs_vt_source "$1" "$2" "$3" "$4"', "_",
         str(orfs), str(cfg), str(work), str(REPO_ROOT)],
        capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_vt_from_names_the_file_that_set_it_not_orfs_default(tmp_path):
    """ORFS fills ASAP7_USE_VT from its own default, so the resolved value is
    never empty; `vt_from` once said "ASAP7_USE_VT in <config.mk>" for a config
    that named no flavour at all. It now reads make's database for the file."""
    orfs = _orfs_flow()
    if orfs is None:
        pytest.skip("no ORFS checkout with an asap7 platform on this host")
    fir = REPO_ROOT / "designs" / "fir" / "pnr" / "config.mk"
    assert _vt_source(orfs, fir, tmp_path / "w1") == "ASAP7_USE_VT in designs/fir/pnr/config.mk"

    silent = tmp_path / "silent" / "config.mk"
    silent.parent.mkdir()
    silent.write_text("".join(l for l in fir.read_text().splitlines(keepends=True)
                              if "ASAP7_USE_VT" not in l)
                      .replace("$(dir $(DESIGN_CONFIG))", str(fir.parent) + "/"))
    assert _vt_source(orfs, silent, tmp_path / "w2").startswith(
        "platform default (ASAP7_USE_VT unset in ")

    # A block config that includes its parent's (xiangshan's XSTop does): the
    # row names the file the assignment is in, not the one handed to make.
    child = tmp_path / "silent" / "child" / "config.mk"
    child.parent.mkdir()
    parent = tmp_path / "silent" / "parent.mk"
    parent.write_text(silent.read_text() + "export ASAP7_USE_VT = LVT\n")
    child.write_text(f"include {parent}\n")
    assert _vt_source(orfs, child, tmp_path / "w3") == f"ASAP7_USE_VT in {parent}"

    env = dict(os.environ, ASAP7_USE_VT="SLVT")
    assert _vt_source(orfs, silent, tmp_path / "w4", env) == "ASAP7_USE_VT from the environment"
