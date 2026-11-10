"""hdl/scripts/longrun.sh: the bookkeeping around DMTCP, without DMTCP (TODO #157).

The real checkpoint/restore was verified by hand on a host that has DMTCP (a grt
stopped mid-iteration and resumed gave an md5-identical 5_1_grt.odb; see the
script's header). What this file holds is what can break without that host:

* with no LONGRUN_DMTCP, the wrapper is a plain exec: same output, same exit code;
* a stopped entry with an image is RESTORED by the same command line, and a fresh
  launch is used otherwise;
* a failed restore keeps the image and leaves the entry `stopped`, so it can be
  retried (the first version deleted the image there);
* a finished entry's image is deleted.

The `dmtcp_launch` / `dmtcp_restart` stubs record how they were called and run
the command (launch) or exit with a chosen code (restart).
"""
from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LONGRUN = REPO / "hdl" / "scripts" / "longrun.sh"


def _stub(path: Path, body: str) -> None:
    path.write_text("#!/usr/bin/env bash\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _dmtcp(tmp: Path) -> Path:
    prefix = tmp / "dmtcp"
    b = prefix / "bin"
    b.mkdir(parents=True)
    # launch: skip its options up to the command (the first arg not starting with -
    # that is not an option's value), then run the command.
    _stub(b / "dmtcp_launch", f"""echo launch "$@" >> {tmp}/calls
while [ $# -gt 0 ]; do case "$1" in
  --new-coordinator|--no-gzip|--gzip) shift;;
  --coord-port|--port-file|--ckptdir|--interval) shift 2;;
  *) break;; esac; done
exec "$@"
""")
    _stub(b / "dmtcp_restart", f"""echo restart "$@" >> {tmp}/calls
exit "${{RESTART_RC:-0}}"
""")
    return prefix


def _run(args, env=None, cwd=None):
    e = dict(os.environ)
    e.pop("LONGRUN_DMTCP", None)
    e.update(env or {})
    return subprocess.run(["bash", str(LONGRUN), *args], capture_output=True, text=True, env=e, cwd=cwd)


def test_without_dmtcp_the_wrapper_is_a_plain_exec(tmp_path):
    w = _run(["wrapper", "/bin/sh", str(tmp_path / "state")])
    assert w.returncode == 0, w.stderr
    wrapper = w.stdout.strip()
    r = subprocess.run([wrapper, "-c", "echo hi; exit 7"], capture_output=True, text=True,
                       env={k: v for k, v in os.environ.items() if k != "LONGRUN_DMTCP"})
    assert (r.stdout, r.returncode) == ("hi\n", 7)
    assert not any((tmp_path / "state").iterdir()) or not list((tmp_path / "state").glob("*/argv"))


def test_launch_restore_and_a_failed_restore_keeps_the_image(tmp_path):
    prefix = _dmtcp(tmp_path)
    env = {"LONGRUN_DMTCP": str(prefix)}
    state = tmp_path / "state"
    cmd = ["exec", str(state), "--", "/bin/sh", "-c", "exit 0"]

    r = _run(cmd, env, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    (entry,) = [p for p in state.iterdir() if p.is_dir()]
    assert (entry / "state").read_text().startswith("done rc=0")
    assert "--no-gzip" in (tmp_path / "calls").read_text()
    assert not (entry / "ckpt").exists()

    # As `longrun.sh stop` leaves it: an image, state `stopped`.
    (entry / "ckpt").mkdir()
    (entry / "ckpt" / "ckpt_x.dmtcp").write_text("image")
    (entry / "state").write_text("stopped\n")

    r = _run(cmd, {**env, "RESTART_RC": "99"}, cwd=tmp_path)
    assert r.returncode == 99
    restart = (tmp_path / "calls").read_text().splitlines()[-1]
    assert restart.startswith("restart") and "gzip" not in restart and restart.endswith("ckpt_x.dmtcp")
    assert (entry / "state").read_text().strip() == "stopped"
    assert (entry / "ckpt" / "ckpt_x.dmtcp").exists()

    r = _run(cmd, env, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "calls").read_text().splitlines()[-1].startswith("restart")
    assert (entry / "state").read_text().startswith("done rc=0")
    assert not (entry / "ckpt").exists()


def test_a_different_command_line_is_a_different_entry(tmp_path):
    prefix = _dmtcp(tmp_path)
    env = {"LONGRUN_DMTCP": str(prefix)}
    state = tmp_path / "state"
    for script in ("exit 0", "true"):
        assert _run(["exec", str(state), "--", "/bin/sh", "-c", script], env, cwd=tmp_path).returncode == 0
    assert len([p for p in state.iterdir() if p.is_dir()]) == 2


def test_lib_extra_in_the_install_is_on_dmtcps_library_path(tmp_path):
    """#157e: the cluster's install keeps the chroot's missing libatomic in
    <prefix>/lib/extra, and LONGRUN_LDPATH defaults to it."""
    prefix = _dmtcp(tmp_path)
    (prefix / "lib" / "extra").mkdir(parents=True)
    cmd = ["exec", str(tmp_path / "state"), "--", "/bin/sh", "-c", 'echo "$LD_LIBRARY_PATH"']
    r = _run(cmd, {"LONGRUN_DMTCP": str(prefix), "LD_LIBRARY_PATH": "/x"}, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == f"{prefix}/lib/extra:/x"
    # An explicit LONGRUN_LDPATH wins.
    r = _run(cmd, {"LONGRUN_DMTCP": str(prefix), "LONGRUN_LDPATH": "/y", "LD_LIBRARY_PATH": ""}, cwd=tmp_path)
    assert r.stdout.strip() == "/y"
