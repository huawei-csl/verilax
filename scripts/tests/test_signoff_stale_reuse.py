"""`signoff.sh` never keeps a DRC or LVS answer made from an older layout (#144b).

`signoff.sh` calls ORFS's `make drc` and `make lvs` with `-o 6_final.gds -o
6_final.v`, so make cannot re-route the design behind signoff's back (#121).
The same hold made a newer GDS invisible: under `-o` it is never newer than
anything, so a `6_drc.lyrdb` from an earlier layout read as up to date and the
record answered for a GDS it was not made from. `drop_stale` now compares each
product against the files actually named and removes one that is older.

Pinned here, against real GNU make and a Makefile with ORFS's own rules for the
two targets (`toolchains/openroad/flow/Makefile`, `drc:` and `lvs:`):

  * the bug itself: under `-o`, make keeps a lyrdb older than its GDS;
  * `drop_stale`, lifted verbatim out of the script, makes `make drc` and
    `make lvs` remake every product older than the GDS or the netlist, and
    leaves current ones alone;
  * the script calls it on the lyrdb before `make drc`, and on the CDL and the
    lvsdb before `make lvs`.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SIGNOFF_SH = REPO_ROOT / "hdl" / "scripts" / "signoff.sh"
SRC = SIGNOFF_SH.read_text()

# ORFS's rules, reduced to their prerequisites; each recipe logs its target.
MAKEFILE = """\
drc: 6_drc.lyrdb
6_drc.lyrdb: 6_final.gds deck.lydrc
\techo $@ >> made.log; touch $@
6_final.cdl: 6_final.v
\techo $@ >> made.log; touch $@
6_final_concat.cdl: 6_final.cdl cells.cdl
\techo $@ >> made.log; touch $@
lvs: 6_lvs.lvsdb
6_lvs.lvsdb: 6_final.gds deck.lylvs 6_final_concat.cdl
\techo $@ >> made.log; touch $@
"""
PRODUCTS = ("6_drc.lyrdb", "6_final.cdl", "6_final_concat.cdl", "6_lvs.lvsdb")


def _lift_drop_stale() -> str:
    i = SRC.index("drop_stale() {")
    j = SRC.index("\n}\n", i)
    return SRC[i:j + 3]


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    (tmp_path / "Makefile").write_text(MAKEFILE)
    # Inputs at t=100, every product made from them at t=200: all current.
    for f in ("6_final.gds", "6_final.v", "deck.lydrc", "deck.lylvs", "cells.cdl"):
        (tmp_path / f).touch()
        os.utime(tmp_path / f, (100, 100))
    for f in PRODUCTS:
        (tmp_path / f).touch()
        os.utime(tmp_path / f, (200, 200))
    return tmp_path


def _run(tree: Path, goal: str, drops: list[str]) -> list[str]:
    """`make -o 6_final.gds -o 6_final.v <goal>` after `drops`; what it made."""
    script = "\n".join([
        'step() { :; }',
        'REPO_DIR=/nonexistent',
        _lift_drop_stale(),
        *drops,
        f'make -s -o 6_final.gds -o 6_final.v {goal}',
    ])
    r = subprocess.run(["bash", "-euc", script], cwd=tree, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    log = tree / "made.log"
    return log.read_text().split() if log.exists() else []


def _newer(tree: Path, f: str) -> None:
    os.utime(tree / f, (300, 300))


def test_the_hold_alone_keeps_a_stale_drc(tree: Path) -> None:
    _newer(tree, "6_final.gds")
    assert _run(tree, "drc", []) == [], "make -o should keep the lyrdb: the bug this file pins"


def test_a_newer_gds_remakes_the_drc(tree: Path) -> None:
    _newer(tree, "6_final.gds")
    assert _run(tree, "drc", ['drop_stale 6_drc.lyrdb 6_final.gds']) == ["6_drc.lyrdb"]


def test_a_current_drc_is_kept(tree: Path) -> None:
    assert _run(tree, "drc", ['drop_stale 6_drc.lyrdb 6_final.gds']) == []
    assert (tree / "6_drc.lyrdb").exists()


LVS_DROPS = ['drop_stale 6_final.cdl 6_final.v',
             'drop_stale 6_lvs.lvsdb 6_final.gds 6_final.v']


def test_a_newer_netlist_remakes_the_lvs_chain(tree: Path) -> None:
    _newer(tree, "6_final.v")
    assert _run(tree, "lvs", LVS_DROPS) == ["6_final.cdl", "6_final_concat.cdl", "6_lvs.lvsdb"]


def test_a_newer_gds_remakes_the_lvsdb(tree: Path) -> None:
    _newer(tree, "6_final.gds")
    assert _run(tree, "lvs", LVS_DROPS) == ["6_lvs.lvsdb"]


def test_a_current_lvs_is_kept(tree: Path) -> None:
    assert _run(tree, "lvs", LVS_DROPS) == []


def test_the_script_drops_before_each_make() -> None:
    drc = re.search(r'drop_stale "\$\{lyrdb\}" "\$\{GDS\}"\n\s*make "\$\{make_args\[@\]\}" drc', SRC)
    assert drc, "signoff.sh must drop a stale lyrdb right before `make … drc`"
    lvs = SRC[SRC.index("leg_lvs() {"):]
    lvs = lvs[:lvs.index('make "${make_args[@]}" lvs')]
    assert 'drop_stale "${RES}/6_final.cdl" "${GATE_V}"' in lvs
    assert 'drop_stale "${db}" "${GDS}" "${GATE_V}"' in lvs


# --- a split-deck child that dies must not hand over the previous record -----
#
# `leg_drc_split` runs one `signoff.sh --only drc` child per deck and reads back
# the child's `signoff-<deck>.txt`. A child killed mid-run (OOM, a signal) leaves
# the PREVIOUS run's record in place; read as-is, it reported an older layout's
# DRC as this one's. Lifted verbatim and driven with a fake child.

def _lift_split() -> str:
    i = SRC.index("leg_drc_split() {")
    j = SRC.index("\n}\n", i)
    return SRC[i:j + 3]


OLD_RECORD = (
    "drc\tclean-subset\t9\told answer\n"
    "drc_deck\tmetal — 10 of 10 rules\n"
    "drc_violations_total\t0\n"
)


def _split(tmp_path: Path, child_body: str, *, old: bool) -> str:
    here = tmp_path / "here"
    here.mkdir()
    (here / "signoff.sh").write_text(child_body)
    out = tmp_path / "out"
    out.mkdir()
    rec = out / "signoff-metal.txt"
    if old:
        rec.write_text(OLD_RECORD)
        os.utime(rec, (100, 100))
    script = "\n".join([
        'step() { :; }; bad() { :; }; warn() { :; }; good() { :; }',
        f'. "{REPO_ROOT / "hdl" / "scripts" / "verdict.sh"}"',
        'declare -A VERDICT SECS NOTE',
        'record() { VERDICT["$1"]="$2"; NOTE["$1"]="${4:-}"; }',
        'EXTRA_ROWS=()',
        f'HERE={shlex.quote(str(here))}; OUT={shlex.quote(str(out))}',
        'REPO_DIR=/nonexistent; DESIGN=d; VARIANT=v; DRY=0; DESIGN_DIR=d',
        'DESIGN_SIGNOFF_DRC=metal/flat',
        _lift_split(),
        'leg_drc_split',
        'printf "%s\\t%s\\n" "${VERDICT[drc]}" "${NOTE[drc]}"',
    ])
    r = subprocess.run(["bash", "-euc", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_a_killed_deck_child_is_an_error_not_the_old_answer(tmp_path: Path) -> None:
    out = _split(tmp_path, "kill -9 $$\n", old=True)
    assert out.startswith("error\t"), out
    assert "exited 137" in out


def test_a_child_exiting_partial_over_an_old_record_is_an_error(tmp_path: Path) -> None:
    out = _split(tmp_path, "exit 2\n", old=True)
    assert out.startswith("error\t"), out


def test_a_reused_record_still_counts(tmp_path: Path) -> None:
    # SIGNOFF_DRC_REUSE: the child keeps the old record and exits 0.
    out = _split(tmp_path, "exit 0\n", old=True)
    assert out.startswith("pass\t"), out


def test_a_fresh_record_from_a_partial_child_counts(tmp_path: Path) -> None:
    body = f"cat > \"$(dirname \"$0\")/../out/signoff-metal.txt\" <<'R'\n{OLD_RECORD}R\nexit 2\n"
    out = _split(tmp_path, body, old=False)
    assert out.startswith("pass\t"), out
