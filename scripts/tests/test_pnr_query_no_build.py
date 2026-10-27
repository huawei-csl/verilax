"""A make query in `pnr.sh` asks for a variable and builds nothing (#144c).

`pnr.sh` reads values back out of ORFS's make with an `--eval`'d print target:
the corner, and the standard-cell LEF it checks a cached `klayout.lyt` against.
The LEF query used to pass `"${make_args[@]}"`, which ends in the `--to` goal.
`synth.sh` runs `pnr.sh --to synth`, so that query was `make … synth
print-sc-lef` and ran synthesis to print a path, before the build proper ran.

Pinned here:

  * no `--eval` query in `pnr.sh` passes `make_args`, the build's own command line;
  * executed: the argument block and the LEF query, lifted verbatim out of the
    script as `test_pnr_gate.py` does, run against a stub `make` with `--to
    synth`; the query's goals are its print target alone, and the build's
    command line still carries `synth`.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PNR_SH = REPO_ROOT / "hdl" / "scripts" / "pnr.sh"
SRC = PNR_SH.read_text()


def _lift(start: str, end: str) -> str:
    i = SRC.index(start)
    j = SRC.index(end, i)
    return SRC[i:j + len(end)]


def test_no_query_passes_the_build_command_line() -> None:
    queries = re.findall(r"\$\(make\b(.*?)--eval=", SRC, re.S)
    assert queries, "no `$(make … --eval=…)` query found in pnr.sh — the pattern is wrong"
    for q in queries:
        assert "make_args" not in q, (
            f"a make query passes make_args, which carries the --to goal: make{q}--eval=")


def test_sc_lef_query_runs_no_goal_but_its_own(tmp_path: Path) -> None:
    args_block = _lift("make_args=(\n", '[ -n "${TO}" ]   && make_args+=("${TO}")\n')
    query = _lift("sc_lef=$(make ", "|| true)\n")
    script = "\n".join([
        # A stub make: logs each call's goals (the bare words, not VAR=, not
        # options or their values) one line per call, and answers the query.
        'make() {',
        '    local goals="" skip=0 a',
        '    for a in "$@"; do',
        '        if [ "$skip" = 1 ]; then skip=0; continue; fi',
        '        case "$a" in -C|-j) skip=1 ;; -*|*=*) ;; *) goals+="$a " ;; esac',
        '    done',
        '    printf "%s\\n" "${goals% }" >> "$LOG"',
        '    echo /lef/asap7sc7p5t_SL.lef',
        '}',
        'TO=synth ORFS=/orfs CONFIG=/c.mk WORK=/w CORES=1 JOBS=1 VARIANT=base',
        'OPENROAD_EXE=/or YOSYS_EXE=/ys HERE=/h INCDIRS="" UTIL=""',
        args_block,
        query,
        'echo "sc_lef=$sc_lef"',
        'echo "build=${make_args[*]}"',
    ])
    log = tmp_path / "make-goals.log"
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                       env={"LOG": str(log), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr
    assert "sc_lef=/lef/asap7sc7p5t_SL.lef" in r.stdout
    assert log.read_text().splitlines() == ["print-sc-lef"], (
        f"the LEF query ran goals {log.read_text()!r}; it must run print-sc-lef alone")
    build = next(l for l in r.stdout.splitlines() if l.startswith("build="))
    assert build.endswith(" synth"), f"the build lost its --to goal: {build}"
