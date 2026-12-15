"""`hdl/scripts/rtlsim.sh`'s object directory, and the host it is shaped to.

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

And, from TODO #99, the fields that comparison can honestly use. Two of the
four are answers from tools — `verilator --version`, `g++ --version` — that a
host need not have installed, and recording "not installed" as an empty string
made ignorance indistinguishable from a tool that differs. A whole-marker `!=`
then refused a local model on any host without verilator, under a printout of
its own `root` line naming this very checkout. So:

* **a field is compared only when both sides carry a value for it**, in either
  direction — this host cannot read it, or the marker never recorded it.
* **`root` and `arch` always compare**, so the identity never degrades to
  nothing and #95's foreign checkout is still caught however little is here.
* **a field that went unchecked is said out loud**, because a check that did
  not run must not read like one that passed.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
RTLSIM = REPO_ROOT / "hdl" / "scripts" / "rtlsim.sh"

# The stubs. Each stands in for one thing --build shells out to, and does the
# least that lets the script reach its next step: bender emits a flist, the
# patch check passes, verilator writes nothing, and make leaves the model the
# script then insists on finding.
_BENDER = "#!/bin/sh\necho 'a.sv'\n"
_VERILATOR = "#!/bin/sh\nexit 0\n"
_MAKE = """#!/bin/sh
# `make -C <dir> ...` — link the "model" where the real one would land. It is a
# script that prints the end-of-test marker the run stage greps for, so a --run
# that gets past the host gate can be seen to reach a PASS and not merely to
# stop complaining.
while [ $# -gt 0 ]; do
    [ "$1" = -C ] && { d="$2"; break; }
    shift
done
printf '#!/bin/sh\\necho "Core Test *** SUCCESS *** (exit code = 0)"\\n' \
    > "$d/Vcva6ara_tb_verilator"
chmod +x "$d/Vcva6ara_tb_verilator"
"""


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    """A repository shaped like this one, holding one design and no tools.

    `rtlsim.sh` derives everything from its own location, so a copy of it under
    `hdl/scripts/` roots the fake repo without the script being told anything.
    """
    repo = tmp_path / "repo"
    for d in (
        "hdl/scripts",
        "scripts",
        "bin",
        "designs/x/build/sim",
        "designs/x/build/fw/hello",
        "designs/x/build/soc/variants/baseline_cva6",
        "designs/x/hw/ara/hardware/deps/cva6",
        "designs/x/hw/ara-patches",
        # an SoC: without it rtlsim.sh hands the design to rtlsim.py (TODO #131c)
        "designs/x/hw/soc",
    ):
        (repo / d).mkdir(parents=True)
    shutil.copy(RTLSIM, repo / "hdl/scripts/rtlsim.sh")
    shutil.copy(RTLSIM.parent / "toolchains.sh", repo / "hdl/scripts/toolchains.sh")
    shutil.copy(RTLSIM.parent / "verdict.sh", repo / "hdl/scripts/verdict.sh")
    (repo / "designs/x/build/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv").touch()
    # One program, so --run and --check get past "no programs" to the verdict
    # the host gate is actually being asked for.
    (repo / "designs/x/build/fw/hello/hello.elf").touch()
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


def rtlsim(repo: Path, *args: str, blind_to: tuple[str, ...] = ()) -> subprocess.CompletedProcess:
    """Run the real script. `blind_to` names tools this host must NOT be able to
    find: the stub is removed and every PATH entry holding a real one is
    dropped, so `command -v <tool>` genuinely answers nothing — which is the
    whole of TODO #99 and cannot be faked with a stub that fails, since
    `command -v` would still find that.
    """
    for tool in blind_to:
        (repo / "bin" / tool).unlink(missing_ok=True)
    dirs = [str(repo / "bin"), *os.environ["PATH"].split(os.pathsep)]
    if blind_to:
        dirs = [d for d in dirs if not any((Path(d) / t).exists() for t in blind_to)]
        path = os.pathsep.join(dirs)
        # On a host that keeps the hidden tool in /usr/bin, the line above takes
        # the shell utilities with it and the test would fail for the wrong
        # reason. Say so rather than report that.
        missing = [t for t in ("python3", "sed", "timeout") if not shutil.which(t, path=path)]
        if missing:
            pytest.skip(f"cannot hide {blind_to} without also hiding {missing}")
    env = dict(os.environ, PATH=os.pathsep.join(dirs))
    env["PYTHON"] = "python3"
    return subprocess.run(
        ["bash", str(repo / "hdl/scripts/rtlsim.sh"), "--design", "x", *args],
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
    out = rtlsim(sandbox, "--build")
    assert out.returncode == 0, out.stderr
    assert "never recorded which host" in out.stdout
    assert "clearing 4 file(s)" in out.stdout
    for leftover in ("*.d", "*.o", "*.gch", "*.dat"):
        assert list(sim(sandbox).glob(leftover)) == [], leftover


def test_the_marker_is_written_and_names_a_host(sandbox: Path) -> None:
    """Without this the fix would clear the directory on EVERY build."""
    fill_as_foreign(sandbox)
    rtlsim(sandbox, "--build")
    recorded = marker(sandbox).read_text()
    assert f"root\t{sandbox}\n" in recorded
    assert "arch\t" in recorded and "verilator\t" in recorded and "cxx\t" in recorded
    # The hostname is a comment, never a compared field: every compute node
    # mounts the same checkout, so comparing names would throw away a good
    # build each time SLURM scheduled the next job somewhere else.
    assert "filled this directory on" in recorded


def test_a_directory_this_host_owns_stays_incremental(sandbox: Path) -> None:
    fill_as_foreign(sandbox)
    rtlsim(sandbox, "--build")
    (sim(sandbox) / "keepme.o").touch()

    out = rtlsim(sandbox, "--build")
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
    rtlsim(sandbox, "--build")
    (sim(sandbox) / "keepme.o").touch()
    lines = [
        f"{field}\t{value}" if ln.startswith(f"{field}\t") else ln
        for ln in marker(sandbox).read_text().splitlines()
    ]
    marker(sandbox).write_text("\n".join(lines) + "\n")

    out = rtlsim(sandbox, "--build")
    assert "was filled by another host" in out.stdout
    assert value in out.stdout, "the warning has to SAY what it read"
    assert not (sim(sandbox) / "keepme.o").exists()
    assert f"root\t{sandbox}\n" in marker(sandbox).read_text()


def test_an_empty_directory_says_nothing(sandbox: Path) -> None:
    """A first build is not a recovery, and should not read like one."""
    out = rtlsim(sandbox, "--build")
    assert "clearing" not in out.stdout
    assert "another host" not in out.stdout
    assert marker(sandbox).exists()


def test_check_reports_a_foreign_directory_and_clears_nothing(sandbox: Path) -> None:
    fill_as_foreign(sandbox)
    rtlsim(sandbox, "--build")
    marker(sandbox).write_text(
        marker(sandbox).read_text().replace(str(sandbox), "/shared/user/verilax")
    )

    out = rtlsim(sandbox, "--check")
    assert out.returncode == 1
    assert "was filled by another host" in out.stdout
    assert "/shared/user/verilax" in out.stdout
    assert (sim(sandbox) / "Vcva6ara_tb_verilator").exists(), "--check never clears"


def test_run_refuses_a_model_from_another_host(sandbox: Path) -> None:
    """The alternative is the dynamic loader's own message about an -rpath."""
    fill_as_foreign(sandbox)
    rtlsim(sandbox, "--build")
    marker(sandbox).write_text(
        marker(sandbox).read_text().replace(str(sandbox), "/shared/user/verilax")
    )

    out = rtlsim(sandbox, "--run")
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
    rtlsim(sandbox, "--build")
    marker(sandbox).unlink()
    (sim(sandbox) / "keepme.o").touch()

    out = rtlsim(sandbox, "--build")
    assert "never recorded which host" in out.stdout
    assert not (sim(sandbox) / "keepme.o").exists()


# --------------------------------------------------------------------------
# TODO #99: the fields this host can actually read.
#
# `root` and `arch` need nothing installed. `verilator` and `cxx` are answers
# from tools that may not be here at all, and the first version of this block
# recorded "not installed" as an empty string and compared the whole marker
# with `!=`. --build could afford that — `need verilator` has already run by
# the time it asks — but --check and --run had not, so on a host with no
# verilator every marker disagreed and a local model was refused under a
# printout of its own `root` line naming this very checkout.
# --------------------------------------------------------------------------


def test_run_accepts_this_host_s_model_when_verilator_is_not_installed(
    sandbox: Path,
) -> None:
    """The reported bug, end to end: build here, then run with no verilator."""
    rtlsim(sandbox, "--build")
    assert "verilator\t" in marker(sandbox).read_text(), "the marker records one"

    out = rtlsim(sandbox, "--run", blind_to=("verilator",))
    assert out.returncode == 0, out.stdout + out.stderr
    assert "was not built on this host" not in out.stdout
    assert "1 passed, 0 failed" in out.stdout


def test_a_field_that_went_unchecked_is_said_out_loud(sandbox: Path) -> None:
    """Silence would make a check that did not run look like one that passed.

    The model's `-rpath` is the failure this whole block exists to pre-empt, so
    a run that could not compare the field it comes from says which one.
    """
    rtlsim(sandbox, "--build")
    out = rtlsim(sandbox, "--run", blind_to=("verilator",))
    assert "verilator went unchecked" in out.stdout

    out = rtlsim(sandbox, "--check", blind_to=("verilator",))
    assert out.returncode == 0, out.stdout + out.stderr
    assert "verilator went unchecked" in out.stdout


def test_a_foreign_checkout_is_still_refused_without_verilator(sandbox: Path) -> None:
    """Being unable to read one field is not permission to skip the others.

    `root` is the field that carries #95 — the absolute path every `.d` names
    its source by — and it is readable on any host, so the identity never
    degrades to nothing however little is installed.
    """
    rtlsim(sandbox, "--build")
    marker(sandbox).write_text(
        marker(sandbox).read_text().replace(str(sandbox), "/shared/user/verilax")
    )

    out = rtlsim(sandbox, "--run", blind_to=("verilator",))
    assert out.returncode == 1
    assert "was not built on this host" in out.stdout
    assert "its root is not this one's" in out.stdout, "it names the field it read"


def test_a_marker_that_records_no_cxx_is_not_a_disagreement(sandbox: Path) -> None:
    """The same rule from the other side, for a marker written by a host that
    could not answer either: a field only one of the two carries is not
    compared, rather than compared against nothing and lost."""
    rtlsim(sandbox, "--build")
    kept = [
        ln for ln in marker(sandbox).read_text().splitlines() if not ln.startswith("cxx\t")
    ]
    marker(sandbox).write_text("\n".join(kept) + "\n")

    out = rtlsim(sandbox, "--check")
    assert out.returncode == 0, out.stdout + out.stderr
    assert "cxx went unchecked" in out.stdout


def test_build_still_clears_a_directory_whose_marker_falls_short(sandbox: Path) -> None:
    """--build parts company with the other two here, exactly as it already does
    over a marker that is missing altogether: a field it cannot compare counts
    against the directory, because being wrong costs the rebuild it was about
    to do anyway. It has every answer — `need verilator` saw to that."""
    fill_as_foreign(sandbox)
    rtlsim(sandbox, "--build")
    (sim(sandbox) / "keepme.o").touch()
    kept = [
        ln
        for ln in marker(sandbox).read_text().splitlines()
        if not ln.startswith("verilator\t")
    ]
    marker(sandbox).write_text("\n".join(kept) + "\n")

    out = rtlsim(sandbox, "--build")
    assert "cannot account for its verilator" in out.stdout
    assert not (sim(sandbox) / "keepme.o").exists()
    # And it is written back whole, so the next build is incremental again
    # instead of clearing the directory forever over the same silence.
    assert "verilator\t" in marker(sandbox).read_text()
    out = rtlsim(sandbox, "--build")
    assert "clearing" not in out.stdout
