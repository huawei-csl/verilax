"""`hdl/scripts/klayout-capped.sh` — every KLayout launch runs under a memory cap it cannot outgrow (TODO #123).

On 2026-10-12/13 the full ASAP7 deck over cva6-ara's 1.3 GB GDS ran 24 hours and
had to be killed by hand at more than 260 GB. This host's user slice caps RAM at
80 GiB and swap at nothing, so an uncapped KLayout that outgrows the slice is
paged — together with every neighbour in the slice — rather than stopped, and
`flow.sh --mem-floor`, which watches MemAvailable, never sees it: the slice cap
holds MemAvailable above the floor while the process grows into swap.

The wrapper runs the binary in a transient systemd scope with MemoryMax and
MemorySwapMax=0, and the cap is CHECKED from inside the scope before KLayout
starts: a cap that is not in force is a refusal (exit 78), never an uncapped run.
After the run it reads the scope's memory.peak and memory.events back into the
log, so a kill at the cap is recorded as one.

Four properties, each one line of code away from failing silently:

* the cap the caller asked for is the cap the process sees (read back from the
  cgroup KLayout runs in, not from the command line that asked for it);
* a run that outgrows it dies alone, exits 137, and the log says `KILLED at the
  cap` with the kernel's own oom_kill count — not just a bare 137;
* when no cap can be put in force the binary is NOT started;
* every launch site in the repository goes through it. A new script that calls
  `klayout` or `command -v klayout` itself fails here, not a day into a run.

The scope tests need `systemd-run --user --scope` to work where the tests run
(a user systemd with cgroup v2 memory delegation — this host). Where it does not,
they skip by name; the refusal test runs everywhere, because refusing is what the
wrapper does without one.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
WRAPPER = REPO_ROOT / "hdl" / "scripts" / "klayout-capped.sh"
SIGNOFF_SH = REPO_ROOT / "hdl" / "scripts" / "signoff.sh"

LAUNCH_SITES = ["hdl/scripts/signoff.sh", "hdl/scripts/pnr.sh", "hdl/scripts/drc-control.sh"]


def _scope_available() -> bool:
    try:
        return subprocess.run(
            ["systemd-run", "--user", "--scope", "--quiet",
             "-p", "MemoryMax=64M", "-p", "MemorySwapMax=0", "--", "true"],
            capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


needs_scope = pytest.mark.skipif(
    not _scope_available(),
    reason="systemd-run --user --scope cannot make a transient scope here")


def fake_klayout(tmp_path: Path, body: str) -> Path:
    """A stand-in binary: a shell script that does `body` with KLayout's argv."""
    fake = tmp_path / "klayout"
    fake.write_text("#!/usr/bin/env bash\n" + body + "\n", encoding="utf-8")
    fake.chmod(0o755)
    return fake


def run(*args: str, fake: Path, cap: str | None = None, path: str | None = None,
        timeout: int = 120) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KLAYOUT")}
    env["KLAYOUT_BIN"] = str(fake)
    if cap is not None:
        env["KLAYOUT_MEM_MAX"] = cap
    if path is not None:
        env["PATH"] = path
    return subprocess.run(["bash", str(WRAPPER), *args], env=env,
                          capture_output=True, text=True, timeout=timeout)


# ---------------------------------------------------------------- queries ----

def test_resolve_names_the_binary_and_cap_names_the_cap(tmp_path: Path) -> None:
    fake = fake_klayout(tmp_path, "true")
    assert run("--resolve", fake=fake).stdout.strip() == str(fake)
    assert run("--cap", fake=fake).stdout.strip() == "80G", "the default is the slice's own ceiling"
    assert run("--cap", fake=fake, cap="12G").stdout.strip() == "12G"


def test_a_cap_that_is_not_a_size_is_refused(tmp_path: Path) -> None:
    fake = fake_klayout(tmp_path, "true")
    proc = run("--cap", fake=fake, cap="lots")
    assert proc.returncode == 78
    assert "not a size" in proc.stderr


def test_the_wrapper_never_resolves_to_itself(tmp_path: Path) -> None:
    """A local.env that already points KLAYOUT_CMD here must not recurse."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("KLAYOUT")}
    env["KLAYOUT_BIN"] = str(WRAPPER)
    proc = subprocess.run(["bash", str(WRAPPER), "--resolve"], env=env,
                          capture_output=True, text=True, timeout=60)
    assert str(WRAPPER) not in proc.stdout.splitlines()


def test_a_version_query_is_passed_through_without_a_scope(tmp_path: Path) -> None:
    fake = fake_klayout(tmp_path, 'echo "KLayout 0.0.0-fake $*"')
    proc = run("-v", fake=fake)
    assert proc.returncode == 0
    assert proc.stdout.strip() == "KLayout 0.0.0-fake -v"
    assert "[klayout-capped]" not in proc.stderr, "ORFS asks -v at every parse; a scope per question is noise"


# ------------------------------------------------------------ the cap itself ----

CGROUP_PROBE = r'''
cg=/sys/fs/cgroup$(awk -F: '$1=="0"{print $3}' /proc/self/cgroup)
echo "max=$(cat "$cg/memory.max")"
echo "swap=$(cat "$cg/memory.swap.max")"
echo "args=$*"
'''


@needs_scope
def test_the_cap_is_what_the_process_sees(tmp_path: Path) -> None:
    """Read back from the cgroup the fake runs in, not from the command line."""
    fake = fake_klayout(tmp_path, CGROUP_PROBE)
    proc = run("-zz", "-r", "deck.lydrc", fake=fake, cap="256M")
    assert proc.returncode == 0, proc.stderr
    assert "max=268435456" in proc.stdout.splitlines()
    assert "swap=0" in proc.stdout.splitlines()
    assert "args=-zz -r deck.lydrc" in proc.stdout.splitlines(), "KLayout's argv must arrive intact"
    done = [l for l in proc.stderr.splitlines() if l.startswith("[klayout-capped] done ")]
    assert len(done) == 1, proc.stderr
    assert "exit=0" in done[0] and "cap_bytes=268435456" in done[0]
    assert "oom_kill=0" in done[0] and "scope=1" in done[0]
    assert re.search(r"peak_bytes=[1-9]\d*", done[0]), "the scope's memory.peak is the cost on the record"


@needs_scope
def test_a_run_that_outgrows_the_cap_is_killed_alone_and_says_so(tmp_path: Path) -> None:
    """400 MiB touched under a 64 MiB cap: the kernel kills inside the scope,
    the wrapper exits 137, and the log names the cap — the bare 137 ORFS's
    klayout.sh reported on 2026-10-13 is exactly what a reader could not act on."""
    fake = fake_klayout(tmp_path, "exec python3 -c 'x = b\"x\" * (400 * 2**20); print(len(x))'")
    proc = run("-zz", "-r", "deck.lydrc", fake=fake, cap="64M", timeout=300)
    assert proc.returncode == 137, (proc.returncode, proc.stderr)
    assert "KILLED at the 64M cap" in proc.stderr
    done = [l for l in proc.stderr.splitlines() if l.startswith("[klayout-capped] done ")]
    assert len(done) == 1 and "exit=137" in done[0]
    assert re.search(r"oom_kill=[1-9]", done[0]), "the kernel's own count, not an inference from 137"
    assert "swap_peak_bytes=0" in done[0], "MemorySwapMax=0: it must not have paged at all"


def test_no_cap_in_force_means_no_run(tmp_path: Path) -> None:
    """With no transient scope available, the wrapper asks the cgroup it is
    already in; a cap smaller than anything a login session carries cannot be
    in force there, so the binary must not start. Deterministic on every host:
    1M is below any slice, and a host with no cgroup limit at all fails the
    same test."""
    shim = tmp_path / "nosystemd"
    shim.mkdir()
    (shim / "systemd-run").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    (shim / "systemd-run").chmod(0o755)
    marker = tmp_path / "ran"
    fake = fake_klayout(tmp_path, f"touch {shlex.quote(str(marker))}")
    proc = run("-zz", "-r", "deck.lydrc", fake=fake, cap="1M",
               path=f"{shim}:{os.environ.get('PATH', '')}")
    assert proc.returncode == 78, (proc.returncode, proc.stderr)
    assert "[klayout-capped] refused:" in proc.stderr
    assert not marker.exists(), "KLayout was started without a cap"


# ------------------------------------------------------- the launch sites ----

@pytest.mark.parametrize("script", LAUNCH_SITES)
def test_every_launch_site_goes_through_the_wrapper(script: str) -> None:
    text = (REPO_ROOT / script).read_text(encoding="utf-8")
    assert 'KLAYOUT_CMD="${HERE}/klayout-capped.sh"' in text, f"{script} launches KLayout uncapped"
    assert 'export KLAYOUT_BIN="${KLAYOUT_BIN:-${KLAYOUT_CMD:-}}"' in text, \
        f"{script} does not hand the binary to the wrapper"
    assert 'make_args+=(KLAYOUT_CMD="${KLAYOUT_CMD}")' in text, f"{script} does not pass the wrapper to ORFS"
    assert '[ -n "${KLAYOUT_CMD:-}" ]' not in text, f"{script} still passes KLAYOUT_CMD only when set"


def test_nothing_else_looks_up_klayout_itself() -> None:
    """`command -v klayout` and a bare `klayout` call are a launch the wrapper
    never sees. Only the wrapper may resolve the binary."""
    offenders = []
    for path in [*(REPO_ROOT / "hdl" / "scripts").glob("*.sh"), *(REPO_ROOT / "scripts").glob("*.sh")]:
        if path == WRAPPER:
            continue
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if "command -v klayout" in line or '${KLAYOUT_CMD:-klayout}' in line:
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{i}: {stripped}")
    assert not offenders, "\n".join(offenders)


# ------------------------------------------- what signoff.sh reads back ----

def _cost_reader() -> str:
    """signoff.sh's drc_cost_from, lifted rather than restated."""
    text = SIGNOFF_SH.read_text(encoding="utf-8")
    found = re.findall(r"^drc_cost_from\(\) \{\n.*?^\}\n", text, re.S | re.M)
    assert len(found) == 1, "signoff.sh no longer defines drc_cost_from once — this test reads nothing"
    return found[0]


def _read_cost(tmp_path: Path, log_text: str) -> dict[str, str]:
    log = tmp_path / "drc.log"
    log.write_text(log_text, encoding="utf-8")
    script = "\n".join([
        "set -euo pipefail",
        "declare -a EXTRA_ROWS=()",
        "mem_cap=80G",
        _cost_reader(),
        f"drc_cost_from {shlex.quote(str(log))}",
        'printf "peak=%s\\nhit=%s\\nrefused=%s\\n" "${DRC_PEAK_GIB}" "${DRC_CAP_HIT}" "${DRC_REFUSED}"',
        'printf "rows=%s\\n" "${EXTRA_ROWS[*]:-}"',
    ])
    proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return dict(line.split("=", 1) for line in proc.stdout.splitlines())


def test_signoff_reads_a_kill_at_the_cap_back(tmp_path: Path) -> None:
    out = _read_cost(tmp_path, "\n".join([
        '"not_interacting" in: asap7.lydrc:186',
        "[klayout-capped] done exit=137 wall_s=87061 peak_bytes=68039324672 cap_bytes=85899345920 swap_peak_bytes=0 oom_kill=1 scope=1",
        "[klayout-capped] KILLED at the 80G cap after 87061 s (...)",
        "",
    ]))
    assert out["hit"] == "1"
    assert out["peak"] == "63.4"
    assert out["refused"] == ""
    assert out["rows"].startswith("drc_mem_peak\t63.4 GiB")


def test_signoff_reads_a_clean_run_and_a_refusal_back(tmp_path: Path) -> None:
    clean = _read_cost(tmp_path, "[klayout-capped] done exit=0 wall_s=22 peak_bytes=1181116006 cap_bytes=85899345920 swap_peak_bytes=0 oom_kill=0 scope=1\n")
    assert clean["hit"] == "0" and clean["peak"] == "1.1" and clean["refused"] == ""
    refused = _read_cost(tmp_path, "[klayout-capped] refused: no memory cap of 80G is in force on /x (effective memory.max max)\n")
    assert refused["refused"].startswith("no memory cap of 80G is in force")
    assert refused["hit"] == "0" and refused["peak"] == "" and refused["rows"] == ""
    none = _read_cost(tmp_path, "nothing the wrapper wrote\n")
    assert none == {"peak": "", "hit": "0", "refused": "", "rows": ""}
