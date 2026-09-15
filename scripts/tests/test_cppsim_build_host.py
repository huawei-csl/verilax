"""`hdl/scripts/cppsim.sh`'s object directory, and the host it is shaped to.

`<build>/sim` is sized to the design and — silently, until TODO #95 — to the
host as well. Verilator rewrites `V<top>.mk` with local paths at every
verilate, so that file never carries a foreign path; but `verilated.mk` ends
with ``DEPS := $(wildcard *.d)`` / ``include $(DEPS)``, and a `.d` names its
source by ABSOLUTE path. A cluster run whose build tree came back through
`scripts/slurm/pull.sh` therefore leaves `.d` files rooted at the cluster's
checkout, and `make` stops on the first one it reads::

    No rule to make target '/storage/.../dpi_memutil.cc', needed by 'dpi_memutil.o'

`--MP` cannot cover it: verilator emits phony targets for the HEADERS a `.d`
lists, never for the primary source. So the directory records the host that
filled it and `--build` empties it when that changes.

Every test here drives the REAL script inside a fake repository, with bender,
verilator and make stubbed on PATH — the point is the decision, which is
milliseconds, not the fifteen-minute build behind it. What is checked:

* **a foreign directory is emptied, and all of it.** Not a list of suffixes:
  beside the `.d` and `.o` files sit precompiled headers, which are one g++
  version's binary, and `V<top>__verFiles.dat`, verilator's own cache of the
  last command line. A wipe that named extensions would have to be kept in
  step with whatever verilator writes next.
* **a directory this host already owns is left alone.** The build stays
  incremental, which is the whole reason not to clear unconditionally.
* **the marker is written.** Without it every build would find an unmarked
  directory holding objects, call it foreign, and rebuild from scratch forever.
* **it says which host**, because that is the question whoever reads it has.
* **`--check` and `--run` report a disagreement and never clear anything.**
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CPPSIM = REPO_ROOT / "hdl" / "scripts" / "cppsim.sh"

# The stubs. Each stands in for one thing --build shells out to, and does the
# least that lets the script reach its next step: bender emits a flist, the
# patch check passes, verilator writes nothing, and make leaves the model the
# script then insists on finding.
_BENDER = "#!/bin/sh\necho 'a.sv'\n"
_VERILATOR = "#!/bin/sh\nexit 0\n"
_MAKE = """#!/bin/sh
# `make -C <dir> ...` — link the "model" where the real one would land.
while [ $# -gt 0 ]; do
    [ "$1" = -C ] && { d="$2"; break; }
    shift
done
: > "$d/Vcva6ara_tb_verilator"
chmod +x "$d/Vcva6ara_tb_verilator"
"""


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    """A repository shaped like this one, holding one design and no tools.

    `cppsim.sh` derives everything from its own location, so a copy of it under
    `hdl/scripts/` roots the fake repo without the script being told anything.
    """
    repo = tmp_path / "repo"
    for d in (
        "hdl/scripts",
        "scripts",
        "bin",
        "designs/x/build/sim",
        "designs/x/build/soc/variants/baseline_cva6",
        "designs/x/hw/ara/hardware/deps/cva6",
        "designs/x/hw/ara-patches",
    ):
        (repo / d).mkdir(parents=True)
    shutil.copy(CPPSIM, repo / "hdl/scripts/cppsim.sh")
    (repo / "designs/x/build/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv").touch()
    (repo / "scripts/design.py").write_text('print("DESIGN_BUILD=designs/x/build")\n')
    for name, body in (
        ("designs/x/hw/ara-patches/apply.sh", "#!/bin/sh\nexit 0\n"),
        ("bin/bender", _BENDER),
        ("bin/verilator", _VERILATOR),
        ("bin/make", _MAKE),
    ):
        p = repo / name
        p.write_text(body)
        p.chmod(0o755)
    return repo


def cppsim(repo: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PATH=f"{repo / 'bin'}{os.pathsep}{os.environ['PATH']}")
    env["PYTHON"] = "python3"
    return subprocess.run(
        ["bash", str(repo / "hdl/scripts/cppsim.sh"), "--design", "x", *args],
        capture_output=True,
        text=True,
        env=env,
    )


def sim(repo: Path) -> Path:
    return repo / "designs/x/build/sim"


def fill_as_foreign(repo: Path) -> None:
    """The directory exactly as `pull.sh` leaves one: a `.d` naming the cluster.

    The precompiled header and `__verFiles.dat` are here because they are the
    two files a suffix list forgets, and the `.gch` is the one that would be
    handed to a g++ that did not write it.
    """
    d = sim(repo)
    (d / "dpi_memutil.d").write_text(
        "dpi_memutil.o: \\\n /shared/user/verilax/designs/x/dpi_memutil.cc\n"
    )
    (d / "dpi_memutil.o").touch()
    (d / "Vcva6ara_tb_verilator__pch.h.fast.gch").touch()
    (d / "Vcva6ara_tb_verilator__verFiles.dat").touch()


def marker(repo: Path) -> Path:
    return sim(repo) / ".build-host"


def test_an_unmarked_directory_is_emptied(sandbox: Path) -> None:
    """A dir holding objects and no marker cannot say whose they are.

    So it is treated as another host's — being wrong costs the rebuild this
    invocation was about to do anyway, and being right is the reported bug.
    """
    fill_as_foreign(sandbox)
    out = cppsim(sandbox, "--build")
    assert out.returncode == 0, out.stderr
    assert "never recorded which host" in out.stdout
    assert "clearing 4 file(s)" in out.stdout
    for leftover in ("*.d", "*.o", "*.gch", "*.dat"):
        assert list(sim(sandbox).glob(leftover)) == [], leftover


def test_the_marker_is_written_and_names_a_host(sandbox: Path) -> None:
    """Without this the fix would clear the directory on EVERY build."""
    fill_as_foreign(sandbox)
    cppsim(sandbox, "--build")
    recorded = marker(sandbox).read_text()
    assert f"root\t{sandbox}\n" in recorded
    assert "arch\t" in recorded and "verilator\t" in recorded and "cxx\t" in recorded
    # The hostname is a comment, never a compared field: every compute node
    # mounts the same checkout, so comparing names would throw away a good
    # build each time SLURM scheduled the next job somewhere else.
    assert "filled this directory on" in recorded


def test_a_directory_this_host_owns_stays_incremental(sandbox: Path) -> None:
    fill_as_foreign(sandbox)
    cppsim(sandbox, "--build")
    (sim(sandbox) / "keepme.o").touch()

    out = cppsim(sandbox, "--build")
    assert "clearing" not in out.stdout
    assert (sim(sandbox) / "keepme.o").exists()


@pytest.mark.parametrize(
    "field, value",
    [
        ("root", "/shared/user/verilax"),
        ("arch", "aarch64"),
        ("verilator", "/shared/user/miniforge3/bin/verilator Verilator 5.044"),
    ],
)
def test_any_field_of_the_identity_empties_it(sandbox: Path, field: str, value: str) -> None:
    """Three ways a directory stops belonging here, and the reported one is the
    first: the checkout it was built under. `arch` is in the identity because
    the cluster keeps ARM partitions in reach, and `verilator` because its
    prefix is an include path in every `.d` and the model's `-rpath`."""
    fill_as_foreign(sandbox)
    cppsim(sandbox, "--build")
    (sim(sandbox) / "keepme.o").touch()
    lines = [
        f"{field}\t{value}" if ln.startswith(f"{field}\t") else ln
        for ln in marker(sandbox).read_text().splitlines()
    ]
    marker(sandbox).write_text("\n".join(lines) + "\n")

    out = cppsim(sandbox, "--build")
    assert "was filled by another host" in out.stdout
    assert value in out.stdout, "the warning has to SAY what it read"
    assert not (sim(sandbox) / "keepme.o").exists()
    assert f"root\t{sandbox}\n" in marker(sandbox).read_text()


def test_an_empty_directory_says_nothing(sandbox: Path) -> None:
    """A first build is not a recovery, and should not read like one."""
    out = cppsim(sandbox, "--build")
    assert "clearing" not in out.stdout
    assert "another host" not in out.stdout
    assert marker(sandbox).exists()


def test_check_reports_a_foreign_directory_and_clears_nothing(sandbox: Path) -> None:
    fill_as_foreign(sandbox)
    cppsim(sandbox, "--build")
    marker(sandbox).write_text(
        marker(sandbox).read_text().replace(str(sandbox), "/shared/user/verilax")
    )

    out = cppsim(sandbox, "--check")
    assert out.returncode == 1
    assert "was filled by another host" in out.stdout
    assert "/shared/user/verilax" in out.stdout
    assert (sim(sandbox) / "Vcva6ara_tb_verilator").exists(), "--check never clears"


def test_run_refuses_a_model_from_another_host(sandbox: Path) -> None:
    """The alternative is the dynamic loader's own message about an -rpath."""
    fill_as_foreign(sandbox)
    cppsim(sandbox, "--build")
    marker(sandbox).write_text(
        marker(sandbox).read_text().replace(str(sandbox), "/shared/user/verilax")
    )

    out = cppsim(sandbox, "--run")
    assert out.returncode == 1
    assert "was not built on this host" in out.stdout
    assert "/shared/user/verilax" in out.stdout
    assert (sim(sandbox) / "Vcva6ara_tb_verilator").exists(), "--run never clears"


def test_a_directory_that_predates_the_marker_but_belongs_here_is_still_cleared(
    sandbox: Path,
) -> None:
    """The one case this trades away, stated so it is a decision and not a
    surprise: a perfectly good local object dir built before the marker existed
    is rebuilt once. It cannot prove it is ours, and the price of believing it
    wrongly is the failure this whole block exists to prevent."""
    fill_as_foreign(sandbox)
    cppsim(sandbox, "--build")
    marker(sandbox).unlink()
    (sim(sandbox) / "keepme.o").touch()

    out = cppsim(sandbox, "--build")
    assert "never recorded which host" in out.stdout
    assert not (sim(sandbox) / "keepme.o").exists()
