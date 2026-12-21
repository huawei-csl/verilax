"""What `synth` says about speed, on both sides of `area.txt` (TODO #94).

`synth.sh` maps with one abc pass, sets no `max_fanout` and no `max_capacitance`,
and buffers nothing afterwards. A broadcast net in that netlist is therefore one
cell driving its whole cone, OpenSTA charges the cone to a single hop, and the
WNS that comes back can be a statement about FANOUT rather than about logic
depth — a design in this tree reported ``WNS -509.39 ns, fmax 2.0 MHz`` of which
489.40 ns was one INVx1 with 8265 loads, and P&R, which does buffer, came back
250x better. The stage now measures the difference instead of leaving the reader
to guess it, and this file is what holds that measurement still.

Two halves, because the measurement crosses a language boundary:

* **the awk that reads `sta.log`**, taken OUT OF `synth.sh` rather than retyped
  here. A copy of a parser is not a test of one: it passes forever while the
  script drifts. The programs are lifted by the shape of the substitution they
  sit in, run against captured OpenSTA output in `data/`, and checked against
  the numbers that run actually produced.
* **the report's reading of `area.txt`**, which has to survive a file written
  before these fields existed as well as one written after — the `synth` row of
  an archived run is still read by the same code.

The fixtures are real runs, cut down to the lines a parser sees;
`sta-two-groups.log` is the one constructed file and says so in its own header.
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
DATA = Path(__file__).resolve().parent / "data"


def _flow_report():
    spec = importlib.util.spec_from_file_location(
        "flow_report", REPO_ROOT / "scripts" / "flow_report.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["flow_report"] = mod
    spec.loader.exec_module(mod)
    return mod


# ── the awk, as synth.sh actually spells it ───────────────────────────────
# Each of the three parsers is a single-quoted awk program inside a `$( )` that
# ends in `"${STA_LOG}"`. Lifting them by that shape keeps this file honest: an
# edit to the script that changes what a parser emits shows up here, and one
# that removes a parser fails the count below rather than silently testing
# nothing. The programs contain no single quote, so a program is `[^']*`: a
# non-greedy `.*?` ran from another `$(awk '` (the slang noise record's, which
# reads no STA log) across to the next STA log parser's end.
_AWK = re.compile(r"""\$\(awk '([^']*)'\s*"\$\{STA_LOG\}"\)""")


def _programs() -> dict[str, str]:
    found = _AWK.findall(SYNTH_SH.read_text())
    assert len(found) == 3, (
        f"expected three sta.log parsers in {SYNTH_SH.name}, found {len(found)} — "
        "if one was added or removed, say so here too")
    by_kind: dict[str, str] = {}
    for prog in found:
        if "Startpoint" in prog:
            by_kind["hop"] = prog
        elif re.search(r"/\^max fanout\$/\s*\{ sect = 1", prog):
            by_kind["fanout"] = prog
        elif re.search(r"/\^max capacitance\$/\s*\{ sect = 1", prog):
            by_kind["capacitance"] = prog
    assert set(by_kind) == {"hop", "fanout", "capacitance"}, sorted(by_kind)
    return by_kind


def _run(kind: str, log: str) -> str:
    out = subprocess.run(["awk", _programs()[kind], str(DATA / log)],
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


# ── the dominant hop ──────────────────────────────────────────────────────

def test_hop_is_the_fanout_hop_when_one_net_carries_the_path():
    """4096 loads on a DFF output, 15.8585 ns of an 18.7243 ns arrival.

    The numbers are the captured run's, so this asserts the parser picked the
    largest Delay in the table and not the last row, the first, or the arrival.
    """
    assert _run("hop", "sta-fanout.log") == \
        "_28085_/QN (DFFHQNx1_ASAP7_75t_R) 15.8585 4096 18.7243"


def test_hop_is_an_ordinary_gate_when_the_path_is_deep():
    """fir's worst path: 34 gates, the largest of them 0.2848 of 1.2847 ns."""
    assert _run("hop", "sta-logic.log") == \
        "cell1/_0893_/Y (AOI21xp33_ASAP7_75t_R) 0.2848 37 1.2847"


def test_hop_comes_from_the_first_path_group_only():
    """A second group's worse path is a different clock's news, not this one's.

    `report_checks -group_path_count 1` prints one path per group. The reported
    WNS belongs to the first, so a 30 ns hop in the second must not be quoted
    beside it — which is what the parser's `done` flag is for.
    """
    assert _run("hop", "sta-two-groups.log").startswith("cell1/_0893_/Y ")


# ── the netlist's worst fanout and worst drive overload ───────────────────

def test_worst_fanout_row_is_the_pin_and_its_load_count():
    assert _run("fanout", "sta-fanout.log") == "rst 16 4097"
    assert _run("fanout", "sta-logic.log") == "rst 16 302"


def test_worst_capacitance_row_is_the_pin_its_limit_and_its_load():
    """The library's own word for 'past this I am not a driver any more'.

    4.0213 pF against a 0.0461 pF limit is 87x, and unlike the fanout yardstick
    the limit here is ASAP7's, not a number this repository chose.
    """
    assert _run("capacitance", "sta-fanout.log") == "_28085_/QN 0.0461 4.0213"
    assert _run("capacitance", "sta-logic.log") == "cell0/_0893_/Y 0.0230 0.0236"


def test_the_two_check_tables_do_not_read_each_other():
    """They sit one after the other in sta.log and have the same column shape.

    A parser that only looked for "a line with two numbers" would answer the
    fanout question with the capacitance table's row, so each is checked for
    naming a pin the OTHER table does not.
    """
    fanout, cap = _run("fanout", "sta-fanout.log"), _run("capacitance", "sta-fanout.log")
    assert fanout.split()[0] == "rst"
    assert cap.split()[0] == "_28085_/QN"


def test_parsers_stay_quiet_on_a_log_that_has_no_such_section(tmp_path):
    """An OpenSTA too old for these reports must leave the fields empty.

    Nothing downstream prints a field it did not get, so the honest failure mode
    is silence — not a zero, which would read as a measurement.
    """
    log = tmp_path / "sta.log"
    log.write_text("worst slack max 0.69\ntns max 0.00\n")
    for kind in ("hop", "fanout", "capacitance"):
        out = subprocess.run(["awk", _programs()[kind], str(log)],
                             capture_output=True, text=True, check=True)
        assert out.stdout.strip() == ""


# ── the verdict ───────────────────────────────────────────────────────────

# Both of these are awk BEGIN blocks with no input file, told apart by what they
# can print: one produces the share, the other the word. Anchoring on the output
# rather than on the surrounding `-v` list means reordering the variables does
# not silently swap which program a test is exercising — which it did once.
def _begin_block(marker: str) -> str:
    found = [b for b in re.findall(r"'(BEGIN\{[^']*\})'", SYNTH_SH.read_text())
             if marker in b]
    assert len(found) == 1, f"expected one awk BEGIN block printing {marker}, got {len(found)}"
    return found[0]


def _awk_begin(block: str, **vs) -> str:
    args = ["awk"]
    for k, v in vs.items():
        args += ["-v", f"{k}={v}"]
    out = subprocess.run(args + [block], capture_output=True, text=True,
                         check=True, stdin=subprocess.DEVNULL)
    return out.stdout.strip()


def _verdict(hop_ns: float, arrival_ns: float, fanout: int, yardstick: int = 16) -> str:
    return _awk_begin(_begin_block('"fanout"'),
                      h=hop_ns, a=arrival_ns, f=fanout, y=yardstick)


def _share(hop_ns: float, arrival_ns: float) -> str:
    return _awk_begin(_begin_block("%.1f%%"), h=hop_ns, a=arrival_ns)


def test_share_is_the_hop_against_the_arrival():
    assert _share(15.8585, 18.7243) == "84.7%"
    assert _share(0.2848, 1.2847) == "22.2%"


def test_share_refuses_to_divide_by_a_zero_arrival():
    """`?` and not `0.0%`: the share was not measurable, which is not the same
    as a hop that cost nothing."""
    assert _share(1.0, 0.0) == "?"


@pytest.mark.parametrize("hop,arrival,fanout,expected", [
    # the captured runs
    (15.8585, 18.7243, 4096, "fanout"),     # 84.7% of the path, 4096 loads
    (0.2848, 1.2847, 37, "logic"),          # 22.2% of the path, 37 loads
    # each half of the conjunction, refused alone
    (0.9, 1.0, 2, "logic"),                 # one slow cell, nothing broadcast
    (0.1, 1.0, 9000, "logic"),              # a huge net that is not on this path
    # the boundary the comment states: "at least half"
    (0.5, 1.0, 17, "fanout"),
    (0.4999, 1.0, 17, "logic"),
    (0.5, 1.0, 16, "logic"),                # "more than", not "at least"
])
def test_verdict_needs_both_a_dominant_hop_and_a_broadcast(hop, arrival, fanout, expected):
    """`fanout` means one hop is >= half the arrival AND drives past the yardstick.

    Either half alone means something else. A hop that is most of the path on a
    fanout of 2 is a genuinely slow cell and the slack is honest about it; a
    9000-load net that is not on the critical path has not cost this run
    anything yet, however much it will cost P&R.
    """
    assert _verdict(hop, arrival, fanout) == expected


def test_verdict_is_logic_when_the_arrival_is_zero():
    """A degenerate path cannot be blamed on fanout, and must not divide by zero."""
    assert _verdict(1.0, 0.0, 9000) == "logic"


# ── what the report makes of area.txt ─────────────────────────────────────

_TIMING_HEAD = """# top mapped to ASAP7 TT/RVT by hdl/scripts/synth.sh
first_check_problems\t0
cells\t16387
area_um2\t2150.302140
sequential_cells\t4097
sequential_area_um2\t1194.690000
sequential_share\t55.56%
clock_period_ps\t2000
wns_ns\t{wns}
tns_ns\t-68667.40
fmax_mhz\t53.3
critical_path\t_28085_ -> _24581_
"""

FANOUT_AREA = _TIMING_HEAD.format(wns="-16.76") + """critical_hop\t_28085_/QN (DFFHQNx1_ASAP7_75t_R)
critical_hop_ns\t15.8585
critical_hop_share\t84.7%
critical_hop_fanout\t4096
arrival_ns\t18.7243
worst_fanout_pin\trst
worst_fanout_loads\t4097
worst_cap_pin\t_28085_/QN
worst_cap_pf\t4.0213
worst_cap_limit_pf\t0.0461
max_fanout_yardstick\t16
timing_limited_by\tfanout
"""

LOGIC_AREA = _TIMING_HEAD.format(wns="0.69") + """critical_hop\tcell1/_0893_/Y (AOI21xp33_ASAP7_75t_R)
critical_hop_ns\t0.2848
critical_hop_share\t22.2%
critical_hop_fanout\t37
arrival_ns\t1.2847
worst_fanout_pin\trst
worst_fanout_loads\t302
max_fanout_yardstick\t16
timing_limited_by\tlogic
"""

LEGACY_AREA = _TIMING_HEAD.format(wns="0.69")


def _block(tmp_path, text):
    p = tmp_path / "area.txt"
    p.write_text(text)
    return _flow_report().synth_block(p)


def test_report_says_fanout_in_the_headline_and_once_in_the_body(tmp_path):
    head, lines = _block(tmp_path, FANOUT_AREA)
    body = "\n".join(lines)
    assert "fanout, not depth" in head
    assert "84.7%" in head and "4096 loads" in head
    assert body.count("This WNS is a fanout number, not a logic one.") == 1
    assert "**Dominant hop**" in body and "4096 loads" in body
    assert "**Worst fanout**" in body and "4097 loads" in body
    assert "4.0213 pF against a 0.0461 pF library limit" in body


def test_report_measures_the_same_thing_without_calling_it_fanout(tmp_path):
    """A deep path gets the numbers too — they are the evidence, not the verdict."""
    head, lines = _block(tmp_path, LOGIC_AREA)
    body = "\n".join(lines)
    assert "fanout, not depth" not in head
    assert "fanout number" not in body
    assert "**Dominant hop**" in body and "22.2% of the 1.2847 ns arrival" in body
    assert "**Worst fanout**" in body and "302 loads" in body
    # No capacitance row was measured for this one, and the sentence has to
    # close without it rather than printing a "?" against a library limit.
    assert "library limit" not in body


def test_report_still_reads_an_area_txt_written_before_these_fields(tmp_path):
    head, lines = _block(tmp_path, LEGACY_AREA)
    body = "\n".join(lines)
    assert "WNS 0.69 ns" in head and "fanout" not in head
    assert "**Worst slack**" in body
    assert "**Dominant hop**" not in body and "**Worst fanout**" not in body


def test_the_figures_netlist_box_carries_the_verdict(tmp_path):
    """The box is where `fmax 2.0 MHz` stood alone, which is what TODO #94 opens on."""
    fr = _flow_report()
    build = tmp_path / "build" / "synth"
    build.mkdir(parents=True)
    (build / "area.txt").write_text(FANOUT_AREA)
    notes = fr.graph_notes(tmp_path, {"synth": "ok"},
                           {"repo": str(tmp_path), "design_build": "build"})
    assert "53.3 MHz" in notes["mapped"]
    assert "fanout, not depth" in notes["mapped"]

    (build / "area.txt").write_text(LOGIC_AREA)
    notes = fr.graph_notes(tmp_path, {"synth": "ok"},
                           {"repo": str(tmp_path), "design_build": "build"})
    assert "fanout" not in notes["mapped"]


def test_flat_mapped_row_only_when_synth_measured_it(tmp_path):
    """P-0017: the flat-mapped figure is what front ends are compared on; an
    area.txt from before it has no such row and must not get an empty one."""
    flat = LOGIC_AREA + "flat_cells\t3445\nflat_sequential_cells\t526\nflat_area_um2\t393.805800\n"
    _, lines = _block(tmp_path, flat)
    row = [l for l in lines if "**Area, flat-mapped**" in l]
    assert row == ["| **Area, flat-mapped** | 393.81 µm² — 3445 cells, 526 sequential; "
                   "the RTL flattened before mapping, for comparing front ends |"]
    _, lines = _block(tmp_path, LOGIC_AREA)
    assert not any("flat-mapped" in l for l in lines)
