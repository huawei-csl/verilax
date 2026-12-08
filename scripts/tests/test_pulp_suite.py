"""hdl/scripts/pulp-suite.sh: the PULP benchmark suite's designs, fetched by
allow-list. The archive also bundles designs this repository may not read, so
the allow-list itself is what these tests guard. No test touches the network."""
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "hdl" / "scripts" / "pulp-suite.sh"
BANS = REPO / ".agents" / "clean-room-sources.txt"


def run(*args, root):
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "HOME": str(root),
                               "PULP_SUITE_ROOT": str(root)})


def bans():
    return [re.compile(l.strip(), re.I) for l in BANS.read_text().splitlines()
            if l.strip() and not l.lstrip().startswith("#")]


def taken(text):
    """Every directory name the script extracts: the TREE_SHA256 keys."""
    block = re.search(r"declare -A TREE_SHA256=\((.*?)\n\)", text, re.S).group(1)
    return re.findall(r"\[([^\]]+)\]=", block)


def test_the_allow_list_is_the_four_designs(tmp_path):
    rows = [l.split("\t") for l in run("designs", root=tmp_path).stdout.splitlines()]
    assert [r[0] for r in rows] == ["serial-link", "cvfpu-fma", "ibex", "cv32e40p"]


def test_nothing_extracted_matches_a_clean_room_ban(tmp_path):
    src = SCRIPT.read_text()
    names = taken(src) + [c for r in run("designs", root=tmp_path).stdout.splitlines()
                          for c in r.split("\t")]
    assert len(taken(src)) == 7
    for pat in bans():
        assert not [n for n in names if pat.search(n)], pat.pattern
        # Nor anywhere in the script: a banned name there would be one edit from a member.
        assert not pat.search(src), pat.pattern


def test_every_taken_directory_has_a_digest(tmp_path):
    block = re.search(r"declare -A TREE_SHA256=\((.*?)\n\)", SCRIPT.read_text(), re.S).group(1)
    rows = re.findall(r"\[(\w+)\]=(\S+)", block)
    assert len(rows) == 7
    for key, digest in rows:
        assert re.fullmatch(r"[0-9a-f]{64}", digest), key


def test_check_refuses_a_missing_package(tmp_path):
    p = run("check", root=tmp_path)
    assert p.returncode != 0 and "run fetch" in p.stderr


def test_check_refuses_an_unknown_design(tmp_path):
    p = run("where", "nonsuch", root=tmp_path)
    assert p.returncode != 0 and "unknown design" in p.stderr


def test_where_names_the_design_directory(tmp_path):
    out = run("where", "cvfpu-fma", root=tmp_path).stdout.strip()
    assert out == f"{tmp_path}/pulp-benchmarks-v0.2.2/cvfpu"
