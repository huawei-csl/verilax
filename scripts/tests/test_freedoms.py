"""The freedom record and its gate (docs/ndf-harness HAR-FREE-001..003).

Each test builds a throwaway repository with a `main` holding one design: an
NDF tree with an option clause, a must clause and a MAY clause, and a surface
map binding a code constant to each of the first two. It branches, moves a
value, and runs `scripts/freedoms.py` there as `wt.sh verify` does. A moved
option value is refused until a `Uses:` trailer names its clause; the ledger
reads the trailers back with the rung of the stage that cleared each use.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
TOOL = REPO / "scripts" / "freedoms.py"
sys.path.insert(0, str(REPO / "scripts"))
import freedoms  # noqa: E402
import harness  # noqa: E402

TREE = """# Parameters

## Tap count {#PRM-TAPS-001}
<!-- ndf: kind=option level=should layer=L2 status=draft since=0.1 unit=taps default=6 explore=4,8 -->

```text ndf:normative
tap count N : default=6 explore=4,8 unit=taps
```

## Width {#PRM-W-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 -->

The sample width MUST be 8 bits.

## Early out {#PRM-MAY-001}
<!-- ndf: kind=req level=may layer=L1 status=draft since=0.1 -->

The block MAY skip a zero coefficient.
"""
MAP = """code:
  root: designs/d/hw
  module: d_params
facts:
  - {id: taps, clause: PRM-TAPS-001, code: {symbol: N_TAPS}, relation: eq}
  - {id: width, clause: PRM-W-001, code: {symbol: WIDTH}, relation: eq}
"""
FILES = {
    "designs/d/ndf/40-constraints/params.md": TREE,
    "designs/d/ndf/decisions/D-0001.md": "# D-0001: eight taps {#D-0001}\n",
    "designs/d/design.yaml": "name: d\nsurface: designs/d/tests/data/map.yaml\n",
    "designs/d/tests/data/map.yaml": MAP,
    "designs/d/hw/d_params.py": "N_TAPS = 6\nWIDTH: int = 8  # PRM-W-001\n",
    "README.md": "x\n",
}


def sh(repo: Path, *args: str) -> str:
    return subprocess.run(args, cwd=repo, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    sh(r, "git", "init", "-q", "-b", "main")
    sh(r, "git", "config", "user.email", "t@example.invalid")
    sh(r, "git", "config", "user.name", "t")
    sh(r, "git", "config", "commit.gpgsign", "false")
    for p, text in FILES.items():
        (r / p).parent.mkdir(parents=True, exist_ok=True)
        (r / p).write_text(text)
    sh(r, "git", "add", "-A")
    sh(r, "git", "commit", "-q", "--no-verify", "-m", "base")
    sh(r, "git", "checkout", "-q", "-b", "wt/x")
    return r


def commit(repo: Path, msg: str, write: dict[str, str] | None = None) -> str:
    for p, text in (write or {}).items():
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text(text)
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-q", "--no-verify", "--allow-empty", "-m", msg)
    return sh(repo, "git", "rev-parse", "HEAD").strip()


def run(repo: Path, *args: str) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(TOOL), *args], cwd=repo, capture_output=True,
                       text=True)
    return p.returncode, p.stdout + p.stderr


def taps(n: int) -> dict[str, str]:
    return {"designs/d/ndf/40-constraints/params.md":
            TREE.replace("default=6", f"default={n}")}


def test_a_branch_that_moves_no_option_passes(repo):
    commit(repo, "prose", {"README.md": "y\n",
                           "designs/d/hw/d_params.py": "N_TAPS = 6\nWIDTH: int = 9\n"})
    rc, out = run(repo, "check")
    assert rc == 0, out
    assert "no option value moved" in out


def test_a_moved_default_is_refused_until_a_trailer_names_it(repo):
    commit(repo, "eight taps", taps(8))
    rc, out = run(repo, "check")
    assert rc == 1
    assert "REFUSED   d:PRM-TAPS-001" in out and "default=8" in out
    commit(repo, "declare it\n\nUses: d:PRM-TAPS-001=8\nCleared-by: conform-rtl\n")
    rc, out = run(repo, "check")
    assert rc == 0, out
    assert "used      d:PRM-TAPS-001" in out and "cleared-by conform-rtl" in out


def test_the_design_may_be_left_out_when_the_commit_touches_one(repo):
    commit(repo, "eight taps\n\nUses: PRM-TAPS-001=8\n", taps(8))
    rc, out = run(repo, "check")
    assert rc == 0, out
    assert "declared" in out and "d:PRM-TAPS-001=8" in out


def test_a_normative_row_alone_is_a_move(repo):
    text = TREE.replace("tap count N : default=6", "tap count N : default=4")
    commit(repo, "four", {"designs/d/ndf/40-constraints/params.md": text})
    rc, out = run(repo, "check")
    assert rc == 1 and "REFUSED   d:PRM-TAPS-001" in out


def test_a_mapped_constant_of_an_option_is_a_move_and_of_a_must_clause_is_not(repo):
    commit(repo, "code takes eight", {"designs/d/hw/d_params.py":
                                      "N_TAPS = 8\nWIDTH: int = 8  # PRM-W-001\n"})
    rc, out = run(repo, "check")
    assert rc == 1
    assert "REFUSED   d:PRM-TAPS-001  designs/d/hw/d_params.py: N_TAPS = 6 → N_TAPS = 8" in out
    sh(repo, "git", "reset", "-q", "--hard", "main")
    commit(repo, "wider", {"designs/d/hw/d_params.py": "N_TAPS = 6\nWIDTH: int = 9\n"})
    assert run(repo, "check")[0] == 0


def test_a_new_option_clause_opens_a_freedom_and_is_not_refused(repo):
    text = TREE + ("\n## Depth {#PRM-D-001}\n<!-- ndf: kind=option level=should layer=L2 "
                   "status=draft since=0.1 default=2 -->\n\nDepth.\n")
    commit(repo, "a new knob", {"designs/d/ndf/40-constraints/params.md": text})
    assert run(repo, "check")[0] == 0


def test_a_malformed_trailer_fails_the_gate(repo):
    commit(repo, "oops\n\nUses: eight taps\n")
    rc, out = run(repo, "check")
    assert rc == 1 and "MALFORMED" in out


def board(repo: Path, stage: str, ran: str, patchid: str = "") -> None:
    logs = repo / "designs" / "d" / "reports" / "status" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "stages.tsv").write_text(
        "# stage\tverdict\tsecs\twhy\tran_at\trun\tcommit\tpatchid\thost\tcpu_s\trss_kib\n"
        f"{stage}\tok\t3\t\t2026-12-10 00:00 UTC\tstatus_d_x\t{ran[:8]}\t{patchid}\th\t\t\n")
    tally = repo / "designs" / "d" / "build" / "conform" / "rtl" / "stimulus.tsv"
    tally.parent.mkdir(parents=True, exist_ok=True)
    tally.write_text("compared\t1000\nmatched\t1000\noracle\tindependent\n")


def ledger(repo: Path, *extra: str) -> list[list[str]]:
    rc, out = run(repo, "ledger", "--main", "wt/x", "--format", "tsv", *extra)
    assert rc == 0, out
    return [line.split("\t") for line in out.splitlines()[1:]]


def test_the_ledger_reads_the_trailers_with_the_rung_and_the_evidence(repo):
    used = commit(repo, "eight taps (D-0001)\n\nUses: d:PRM-TAPS-001=8\n"
                        "Cleared-by: conform-rtl\n", taps(8))
    later = commit(repo, "unrelated", {"README.md": "y\n"})  # same designs/d tree
    board(repo, "conform-rtl", later)
    rows = ledger(repo)
    assert len(rows) == 1
    sha, design, clause, kind, value, by, rung, ev, decisions, who, prop = rows[0]
    assert (who, prop) == ("—", "—")
    assert (sha, design, clause, kind, value) == (used[:8], "d", "PRM-TAPS-001", "option", "8")
    assert (by, rung, decisions) == ("conform-rtl", "simulation", "D-0001")
    assert ev == f"conform-rtl: ok at {later[:8]}, 1000/1000 compared, independent"


def test_evidence_from_other_sources_or_a_dirty_tree_does_not_count(repo):
    first = commit(repo, "eight taps\n\nUses: d:PRM-TAPS-001=8\nCleared-by: conform-rtl\n",
                   taps(8))
    moved = commit(repo, "and four\n\nUses: d:PRM-TAPS-001=4\n", taps(4))
    board(repo, "conform-rtl", moved)
    ev = ledger(repo, "--no-detect")[1][7]
    assert ev.startswith("conform-rtl: no run on these sources")
    board(repo, "conform-rtl", first, patchid="abc123")
    assert "no run on these sources" in ledger(repo, "--no-detect")[1][7]


def test_a_use_with_no_stage_is_review_with_a_decision_and_none_without(repo):
    commit(repo, "skip zeros (D-0001)\n\nUses: d:PRM-MAY-001=skips zero coefficients\n",
           {"README.md": "y\n"})
    commit(repo, "eight\n\nUses: d:PRM-TAPS-001=8\n", taps(8))
    rows = ledger(repo, "--no-detect")
    assert [(r[2], r[3], r[6]) for r in rows] == [("PRM-TAPS-001", "option", "none"),
                                                  ("PRM-MAY-001", "may", "review")]


def test_the_ledger_lists_an_undeclared_move(repo):
    commit(repo, "eight taps, quietly", taps(8))
    rows = ledger(repo, "--range", "main..wt/x")
    assert [(r[2], r[6]) for r in rows] == [("PRM-TAPS-001", "undeclared")]


CANDIDATES = """# D-0001: eight taps {#D-0001}

## Candidates

- candidate 4: predicted (2026-12-21): area_um2 600, arrival_ns 0.5
- candidate 8: predicted (2026-12-21): area_um2 900, arrival_ns 0.7
"""
CHOSEN = "- chosen 8\n"
SCORED = "- scored (status_d_1a2b3c4d): area_um2 900 vs 910 (+1.1 %)\n"
DEC = "designs/d/ndf/decisions/D-0001.md"


def proposal_column(repo: Path) -> tuple[str, str]:
    row = ledger(repo, "--no-detect")[-1]
    return row[9], row[10]


def test_a_proposal_is_complete_with_candidates_before_the_change_a_choice_and_a_score(repo):
    commit(repo, "predict", {DEC: CANDIDATES})
    commit(repo, "eight taps (D-0001)\n\nUses: d:PRM-TAPS-001=8\nProposed-by: agent\n", taps(8))
    assert proposal_column(repo) == ("agent", "D-0001: 2 candidates (4, 8), no `chosen` line; "
                                              "not scored")
    commit(repo, "chosen", {DEC: CANDIDATES + CHOSEN})
    assert proposal_column(repo)[1] == "D-0001: 2 candidates (4, 8), not scored"
    commit(repo, "scored", {DEC: CANDIDATES + CHOSEN + SCORED})
    assert proposal_column(repo)[1] == "D-0001: 2 candidates (4, 8), complete"
    rc, out = run(repo, "ledger", "--main", "wt/x", "--no-detect")
    assert "Proposed-by: agent — 1 rows on 1 designs, 1 with a complete proposal" in out


def test_candidates_written_with_the_change_are_not_a_prediction(repo):
    commit(repo, "eight taps (D-0001)\n\nUses: d:PRM-TAPS-001=8\nProposed-by: agent\n",
           {**taps(8), DEC: CANDIDATES + CHOSEN + SCORED})
    assert proposal_column(repo)[1].startswith("D-0001: no candidates predicted before")


def test_a_proposal_must_choose_what_the_commit_took(repo):
    commit(repo, "predict", {DEC: CANDIDATES})
    commit(repo, "four (D-0001)\n\nUses: d:PRM-TAPS-001=4\nProposed-by: agent\n", taps(4))
    commit(repo, "scored", {DEC: CANDIDATES + CHOSEN + SCORED})
    assert proposal_column(repo)[1].endswith("chosen 8, the commit took 4")


def test_a_user_pick_is_ledgered_and_owes_no_proposal(repo):
    commit(repo, "eight taps\n\nUses: d:PRM-TAPS-001=8\nProposed-by: user\n", taps(8))
    assert proposal_column(repo) == ("user", "—")


def test_a_malformed_or_doubled_proposed_by_fails_the_gate(repo):
    commit(repo, "eight\n\nUses: d:PRM-TAPS-001=8\nProposed-by: me\n", taps(8))
    rc, out = run(repo, "check")
    assert rc == 1 and "MALFORMED" in out and "Proposed-by: agent" in out
    sh(repo, "git", "reset", "-q", "--hard", "main")
    commit(repo, "eight\n\nUses: d:PRM-TAPS-001=8\nProposed-by: agent\nProposed-by: user\n",
           taps(8))
    rc, out = run(repo, "check")
    assert rc == 1 and "given twice" in out


def test_every_rung_is_printed_even_when_empty(repo):
    rc, out = run(repo, "ledger", "--main", "wt/x")
    assert rc == 0, out
    for rung in ("proof", "equivalence", "bounded", "simulation", "unit", "review", "none"):
        assert f"| {rung} | 0 |" in out


def test_the_ladder_names_only_verification_stages_and_no_stage_twice():
    rungs = freedoms.ladder(REPO)
    assert [r for r, _, _ in rungs] == ["proof", "equivalence", "bounded", "simulation", "unit",
                                        "review", "none"]
    stages = harness.stages(harness.load())
    named = [s for _, provided, _ in rungs for s in provided]
    assert len(named) == len(set(named))
    for s in named:
        assert stages.get(s, {}).get("tier") == "verification", s
    assert not rungs[0][1] and not rungs[2][1], "a proof or bounded stage now exists: update D-0040"


# ---------------------------------------------- a design another repository tracks

@pytest.fixture
def nested(repo):
    """`designs/n/` as a repository of its own inside the main one, as a design kept in its
    own clone is; the main repository's index never sees it."""
    n = repo / "designs" / "n"
    n.mkdir(parents=True)
    sh(n, "git", "init", "-q", "-b", "main")
    sh(n, "git", "config", "user.email", "t@example.invalid")
    sh(n, "git", "config", "user.name", "t")
    sh(n, "git", "config", "commit.gpgsign", "false")
    (repo / ".git" / "info" / "exclude").write_text("designs/n/\n")
    for p, text in FILES.items():
        if p.startswith("designs/d/"):
            dst = n / p.removeprefix("designs/d/")
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(text.replace("designs/d/", ""))
    sh(n, "git", "add", "-A")
    sh(n, "git", "commit", "-q", "--no-verify", "-m", "base")
    return n


def diff_equiv_record(repo: Path, design: str, gate: str, verdict: str = "PASS") -> None:
    tsv = repo / "designs" / design / "build" / "diff-equiv" / "diff-equiv.tsv"
    tsv.parent.mkdir(parents=True, exist_ok=True)
    tsv.write_text("check\tmodule\tsource\tbase\tgate\tverdict\n"
                   f"rs\tRs\thw/rs.py\tabc\t{gate}\t{verdict}\n")
    logs = repo / "designs" / design / "reports" / "status" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "stages.tsv").write_text(
        "# stage\tverdict\tsecs\twhy\tran_at\trun\tcommit\tpatchid\thost\tcpu_s\trss_kib\n"
        "diff-equiv\tok\t3\t\t2026-12-15 00:00 UTC\tstatus_n_x\tdeadbeef\t\th\t\t\n"
        "conform-rtl\tok\t3\t\t2026-12-15 00:00 UTC\tstatus_n_x\tdeadbeef\t\th\t\t\n")


def test_a_design_with_its_own_repository_is_ledgered_from_its_own_history(repo, nested):
    used = commit(nested, "radix four (D-0001)\n\nUses: PRM-TAPS-001=8\nCleared-by: diff-equiv\n",
                  {"ndf/40-constraints/params.md": TREE.replace("default=6", "default=8")})
    diff_equiv_record(repo, "n", used)
    rows = [r for r in ledger(repo, "--no-detect") if r[1] == "n"]
    assert len(rows) == 1
    sha, design, clause, kind, value, by, rung, ev, decisions, who, prop = rows[0]
    assert (who, prop) == ("—", "—")
    assert (sha, design, clause, kind, value) == (used[:8], "n", "PRM-TAPS-001", "option", "8")
    assert (by, rung, decisions) == ("diff-equiv", "equivalence", "D-0001")
    assert ev == f"diff-equiv: ok at {used[:8]}, 1/1 checks PASS"


def test_its_evidence_counts_only_from_a_clean_gate_on_the_same_sources(repo, nested):
    used = commit(nested, "x\n\nUses: PRM-TAPS-001=8\nCleared-by: diff-equiv, conform-rtl\n",
                  {"ndf/40-constraints/params.md": TREE.replace("default=6", "default=8")})
    later = commit(nested, "y", {"hw/d_params.py": "N_TAPS = 8\nWIDTH: int = 8\n"})
    diff_equiv_record(repo, "n", later)
    ev = [r for r in ledger(repo, "--no-detect") if r[1] == "n"][0][7]
    assert ev.startswith("diff-equiv: no run on these sources")
    # the board's own commit is this repository's: it cannot vouch for the design's sources
    assert "conform-rtl: ok on the board, sources not recorded" in ev
    diff_equiv_record(repo, "n", used + "+dirty")
    ev = [r for r in ledger(repo, "--no-detect") if r[1] == "n"][0][7]
    assert ev.startswith("diff-equiv: no run on these sources")


def test_a_decision_of_its_own_tree_makes_a_bare_use_review(repo, nested):
    commit(nested, "skip zeros (D-0001)\n\nUses: PRM-MAY-001=skips zero coefficients\n")
    rows = [r for r in ledger(repo, "--no-detect") if r[1] == "n"]
    assert [(r[2], r[3], r[6]) for r in rows] == [("PRM-MAY-001", "may", "review")]
