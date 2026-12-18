"""The public checks (.githooks/public_checks.py) and the forbidden-term
scan's --range mode, each on a throwaway repository."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ROOT / ".githooks" / "public_checks.py"
SCAN = ROOT / ".githooks" / "scan-forbidden.sh"


def run(repo: Path, *args: str, env: dict | None = None, stdin: str | None = None):
    full = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
            "PUBLIC_CHECKS_SKIP": "secrets", **(env or {})}
    return subprocess.run(list(args), cwd=repo, env=full, input=stdin,
                          capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "r"
    r.mkdir()
    for cmd in (["git", "init", "-q", "-b", "main"],
                ["git", "config", "user.name", "t"],
                ["git", "config", "user.email", "t@example.invalid"]):
        run(r, *cmd)
    (r / "THIRD_PARTY_LICENSES").write_text("1. Paths: vendor/lib/\n")
    (r / "a.txt").write_text("hello\n")
    run(r, "git", "add", "-A")
    run(r, "git", "commit", "-q", "-m", "first")
    return r


def staged(repo: Path, path: str, text: str, env: dict | None = None):
    p = repo / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    run(repo, "git", "add", "-f", path)
    return run(repo, "python3", str(CHECKS), "staged", env=env)


def test_clean_change_passes(repo):
    r = staged(repo, "b.txt", "nothing to see\n")
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("path,text,check", [
    ("b.txt", "cd /home/alice/projects\n", "home-path"),
    ("b.txt", "out=/storage/users/bob/tmp\n", "home-path"),
    ("b.txt", "host 192.168.4.20\n", "private-ip"),
    ("b.txt", "mail jane.doe@corp.com\n", "email"),
    ("b.txt", "measured in session 1a2b3c4d\n", "session-id"),
    ("TODO.md", "- [ ] #1\n", "private-path"),
    ("designs/fir/chat/log.jsonl", "{}\n", "private-path"),
    ("hdl/scripts/local.env", "X=1\n", "private-path"),
    ("vendor/other/x.c", "// Copyright 2019 Someone Else\n", "third-party"),
    ("vendor/other/y.py", "# SPDX-License-Identifier: GPL-2.0\n", "third-party"),
])
def test_each_leak_class_blocks(repo, path, text, check):
    r = staged(repo, path, text)
    assert r.returncode == 1
    assert f"[{check}]" in r.stderr


@pytest.mark.parametrize("text", [
    "see /home/<you>/projects and /storage/users/<you>/tmp\n",
    "url https://example.edu/~someone/page.html\n",
    "version 10.0.0.1.2 and 1.192.168.1\n",
    "write to someone@example.com\n",
    "@pytest.fixture and A@B.T\n",
    'COPYRIGHT_RX = "Copyright 2019 is a pattern here, not a header"\n',
])
def test_lookalikes_pass(repo, text):
    r = staged(repo, "b.txt", text)
    assert r.returncode == 0, r.stderr


def test_third_party_listed_or_listed_in_same_commit(repo):
    assert staged(repo, "vendor/lib/x.c", "// Copyright 2019 Someone Else\n").returncode == 0
    (repo / "THIRD_PARTY_LICENSES").write_text("1. Paths: vendor/lib/, vendor/other/\n")
    run(repo, "git", "add", "THIRD_PARTY_LICENSES")
    assert staged(repo, "vendor/other/y.c", "// Copyright 2019 Else\n").returncode == 0
    assert staged(repo, "ours.c", "// Copyright 2026 Huawei Technologies\n").returncode == 0


def test_test_fixtures_may_hold_fake_session_ids(repo):
    assert staged(repo, "scripts/tests/t.py", 'S = "session 0123abcd"\n').returncode == 0


def test_symlink_out_of_the_repo_blocks(repo):
    (repo / "link").symlink_to("../../elsewhere")
    run(repo, "git", "add", "link")
    r = run(repo, "python3", str(CHECKS), "staged")
    assert r.returncode == 1 and "[symlink]" in r.stderr


def test_submodule_url_must_be_public_github(repo):
    r = staged(repo, ".gitmodules",
               '[submodule "p"]\n\tpath = p\n\turl = https://git@git.overleaf.com/abc\n')
    assert r.returncode == 1 and "[submodule-url]" in r.stderr
    run(repo, "git", "rm", "-q", "--cached", ".gitmodules")
    r = staged(repo, ".gitmodules",
               '[submodule "p"]\n\tpath = p\n\turl = https://github.com/org/p.git\n')
    assert r.returncode == 0, r.stderr


def test_message_checks_and_trailers(repo, tmp_path):
    msg = tmp_path / "msg"
    msg.write_text("subject\n\nrun 7ea06039-0149-409e-a4e8-602ba6924868\n")
    r = run(repo, "python3", str(CHECKS), "message", str(msg))
    assert r.returncode == 1 and "[session-id]" in r.stderr
    msg.write_text("subject\n\nbody\n\nReviewed-by: A Person <a.person@corp.com>\n")
    assert run(repo, "python3", str(CHECKS), "message", str(msg)).returncode == 0


def test_skip_names_one_check(repo):
    r = staged(repo, "b.txt", "mail jane.doe@corp.com\n", env={"PUBLIC_CHECKS_SKIP": "secrets,email"})
    assert r.returncode == 0, r.stderr


def test_range_finds_what_a_later_commit_removed(repo):
    (repo / "b.txt").write_text("mail jane.doe@corp.com\n")
    run(repo, "git", "add", "b.txt")
    run(repo, "git", "commit", "-q", "--no-verify", "-m", "leak")
    run(repo, "git", "rm", "-q", "b.txt")
    run(repo, "git", "commit", "-q", "--no-verify", "-m", "gone")
    r = run(repo, "python3", str(CHECKS), "range", "main")
    assert r.returncode == 1 and "[email]" in r.stderr


def test_push_to_public_repo_takes_main_only(repo):
    sha = run(repo, "git", "rev-parse", "HEAD").stdout.strip()
    url = "https://github.com/huawei-csl/verilax.git"
    ok = run(repo, "python3", str(CHECKS), "push", "origin", url,
             stdin=f"refs/heads/main {sha} refs/heads/main {'0' * 40}\n")
    assert ok.returncode == 0, ok.stderr
    tag = run(repo, "python3", str(CHECKS), "push", "origin", url,
              stdin=f"refs/tags/t {sha} refs/tags/t {'0' * 40}\n")
    assert tag.returncode == 1 and "[push-ref]" in tag.stderr
    fork = run(repo, "python3", str(CHECKS), "push", "fork", "https://github.com/someone/verilax.git",
               stdin=f"refs/heads/topic {sha} refs/heads/topic {'0' * 40}\n")
    assert fork.returncode == 0, fork.stderr


def test_private_remote_is_not_checked(repo):
    (repo / "b.txt").write_text("mail jane.doe@corp.com\n")
    run(repo, "git", "add", "b.txt")
    run(repo, "git", "commit", "-q", "--no-verify", "-m", "leak")
    sha = run(repo, "git", "rev-parse", "HEAD").stdout.strip()
    line = f"refs/heads/main {sha} refs/heads/main {'0' * 40}\n"
    assert run(repo, "python3", str(CHECKS), "push", "mirror", "host:/x", stdin=line).returncode == 1
    run(repo, "git", "config", "--add", "verilax.privateRemote", "mirror")
    assert run(repo, "python3", str(CHECKS), "push", "mirror", "host:/x", stdin=line).returncode == 0


def test_forbidden_range_scans_paths_lines_and_messages(repo, tmp_path):
    terms = tmp_path / "terms.txt"
    terms.write_text("secretname\n")
    env = {"FORBIDDEN_TERMS_FILE": str(terms)}
    assert run(repo, "bash", str(SCAN), "--range", "main", env=env).returncode == 0
    (repo / "c.txt").write_text("about secretname\n")
    run(repo, "git", "add", "c.txt")
    run(repo, "git", "commit", "-q", "--no-verify", "-m", "x")
    run(repo, "git", "rm", "-q", "c.txt")
    run(repo, "git", "commit", "-q", "--no-verify", "-m", "the secretname leaves")
    r = run(repo, "bash", str(SCAN), "--range", "main", env=env)
    assert r.returncode == 1
    assert "+about secretname" in r.stderr and "message: the secretname leaves" in r.stderr


def test_the_published_history_has_no_secrets_or_leaks_beyond_session_ids():
    """main's own history, minus the one class the release has yet to decide."""
    r = run(ROOT, "python3", str(CHECKS), "range", "HEAD",
            env={"PUBLIC_CHECKS_SKIP": "secrets,session-id"})
    assert r.returncode == 0, r.stderr


# ── the subject's soft limit: a warning, never a refusal ─────────────────────

SUBJECT = ROOT / ".githooks" / "subject-length.sh"


@pytest.mark.parametrize("subject,warns", [
    ("x" * 99 + "\u2014", False),         # 100 characters, 102 bytes: at the limit
    ("x" * 100 + "\u2014", True),
    ("short", False),
])
def test_long_subject_warns_and_passes(tmp_path, subject, warns):
    msg = tmp_path / "msg"
    msg.write_text(f"# a comment git strips\n\n{subject}\n\n{'body ' * 40}\n")
    for args, stdin in (([str(msg)], None), (["-"], msg.read_text())):
        r = subprocess.run([str(SUBJECT), *args], input=stdin, capture_output=True, text=True,
                           env={**os.environ, "LC_ALL": "C"})
        assert r.returncode == 0
        assert ("101 characters" in r.stderr) == warns, r.stderr


def test_commit_msg_hook_runs_the_subject_check():
    hook = (ROOT / ".githooks" / "commit-msg").read_text()
    assert '"$dir/subject-length.sh" "$1"' in hook
