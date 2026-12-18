"""`scripts/slurm/pull.sh` brings a variant's run record back and folds it into its own board.

A variant's run (`flow.sh --hdl spire`) writes its record and board under its own
root, `designs/<d>/build/<variant>/reports/status/`. `pull.sh` pulled and folded
only `designs/*/reports/status/logs/runs/*`, so a Spire run on the cluster reached
the local variant board only by a hand fold (P-0031; `wt.sh`'s fold had the same
gap, P-0027).

Each test builds a scratch "cluster" checkout and a scratch local one holding a
copy of the real `pull.sh`. The cluster is reached through an `ssh` on PATH that
runs the remote command locally, so the real rsync and the real globs run; only
`flow_report.py` is a stub, which logs the board it was asked to fold into.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

PULL_SH = Path(__file__).resolve().parents[2] / "scripts" / "slurm" / "pull.sh"

FAKE_SSH = r"""#!/usr/bin/env bash
# ssh [options] host command...  ->  bash -c "command..." here
while [ $# -gt 0 ]; do
  case "$1" in
    -o|-l|-p|-i|-e|-F) shift 2 ;;
    -*) shift ;;
    *) break ;;
  esac
done
shift
exec bash -c "$*"
"""

FAKE_REPORT = r"""#!/usr/bin/env python3
import sys
with open(sys.argv[0] + ".log", "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
"""


def record(root: Path, rel: str, created: dict[str, bytes], date: str) -> None:
    """A run record at `rel` under `root`, whose MANIFEST names `created` (written too)."""
    d = root / rel
    d.mkdir(parents=True)
    (d / "meta.tsv").write_text(f"date\t{date}\n")
    (d / "run.tsv").write_text("synth\tok\t1\t-\t1\t1\n")
    lines = ["# artifacts"]
    for path, data in created.items():
        f = root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        lines.append(f"{path}\tsynth\t{len(data)}\t{hashlib.sha256(data).hexdigest()}\tyes")
    (d / "MANIFEST.tsv").write_text("\n".join(lines) + "\n")


@pytest.fixture
def sites(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    cluster = tmp_path / "cluster"
    (cluster / ".git").mkdir(parents=True)
    local = tmp_path / "local"
    (local / "scripts" / "slurm").mkdir(parents=True)
    shutil.copy(PULL_SH, local / "scripts" / "slurm" / "pull.sh")
    (local / "scripts" / "slurm" / "cluster.env").write_text(
        f'SLURM_HOST=fake\nSLURM_DIR="{cluster}"\nSLURM_LOGDIR=build/slurm\n')
    rep = local / "scripts" / "flow_report.py"
    rep.write_text(FAKE_REPORT)
    rep.chmod(0o755)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "ssh").write_text(FAKE_SSH)
    (bin_ / "ssh").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"}
    env.pop("SLURM_HOST", None)
    env.pop("SLURM_DIR", None)
    return cluster, local, env


def pull(local: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(["bash", str(local / "scripts" / "slurm" / "pull.sh")],
                       cwd=local, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def folds(local: Path) -> list[str]:
    log = local / "scripts" / "flow_report.py.log"
    return log.read_text().splitlines() if log.exists() else []


def test_a_variant_record_is_pulled_and_folded_into_its_own_board(sites):
    cluster, local, env = sites
    own = "designs/fir/reports/status/logs/runs/status_fir_aaaa"
    var = "designs/fir/build/spire/reports/status/logs/runs/status_fir_spire_bbbb"
    record(cluster, own, {"designs/fir/build/synth/fir.v": b"own\n"}, "2026-12-18T10:00:00Z")
    record(cluster, var, {"designs/fir/build/spire/synth/fir.v": b"spire\n"}, "2026-12-18T11:00:00Z")
    patch = cluster / "designs/fir/build/spire/reports/status/logs/patches/p1.patch"
    patch.parent.mkdir(parents=True)
    patch.write_text("diff\n")
    # Not in any MANIFEST: the rest of the variant's build root stays over there.
    (cluster / "designs/fir/build/spire/big.bin").write_bytes(b"x" * 64)

    pull(local, env)

    for rel in (own, var):
        assert (local / rel / "run.tsv").is_file(), rel
        assert (local / rel / ".folded").exists(), rel
    assert (local / "designs/fir/build/spire/synth/fir.v").read_bytes() == b"spire\n"
    assert (local / "designs/fir/build/synth/fir.v").read_bytes() == b"own\n"
    assert (local / "designs/fir/build/spire/reports/status/logs/patches/p1.patch").is_file()
    assert not (local / "designs/fir/build/spire/big.bin").exists()

    log = folds(local)
    assert len(log) == 2, log
    # Oldest first, each into the board under its own root -- never the variant into the design's.
    assert f"{local}/{own}" in log[0] and f"--out-dir {local}/designs/fir/reports/status" in log[0]
    assert f"{local}/{var}" in log[1]
    assert f"--out-dir {local}/designs/fir/build/spire/reports/status" in log[1]


def test_a_folded_variant_record_is_not_folded_again(sites):
    cluster, local, env = sites
    var = "designs/fir/build/spire/reports/status/logs/runs/status_fir_spire_bbbb"
    record(cluster, var, {}, "2026-12-18T11:00:00Z")
    pull(local, env)
    r = pull(local, env)
    assert len(folds(local)) == 1
    assert "no new runs" in r.stdout
