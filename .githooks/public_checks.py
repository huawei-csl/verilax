#!/usr/bin/env python3
"""What must not reach a public repository, checked on the way in.

The forbidden-term scan (scan-forbidden.sh) checks words this repository keeps
private, from an untracked list. This script checks everything that is not a
secret word and so can live in the tree: the classes of leak the 2026-12-01
release review found here, each of which took a history rewrite to undo.

  staged                  pre-commit: staged paths, added lines, secrets (gitleaks)
  message <file>          commit-msg: the commit message
  push <remote> <url>     pre-push: reads git's ref lines on stdin
  range <rev>...          audit: every commit `git rev-list <rev>...` lists,
                          plus gitleaks and trufflehog over the same history

Checks, each with the name PUBLIC_CHECKS_SKIP takes (comma-separated) once a
person has decided a hit may be published:

  private-path   a path that belongs to the private half or the host
  symlink        a link to an absolute path or out of the repository
  submodule-url  a .gitmodules URL outsiders cannot clone
  home-path      /home/<user>/ or /storage/users/<user>
  private-ip     an RFC 1918 address
  email          an e-mail address (trailers excepted in messages)
  session-id     an agent session id ("session" + 8 hex digits; a UUID in a message)
  third-party    a new file with someone else's copyright and no notice
  secrets        gitleaks (commit, push) and trufflehog (push)
  push-ref       anything but main pushed to the public repository

Standard library only. Exit 1 on a hit, 2 on a usage or setup error.
"""
from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ZERO = "0" * 40
PUBLIC_REPO = re.compile(r"github\.com[:/]huawei-csl/verilax(\.git)?/?$")

# Paths that are the private half, the host's config or a session's logs. All
# of them are gitignored; this is the second guard, for `git add -f` and for a
# .gitignore that a change loosens.
PRIVATE_PATHS = [
    "TODO.md", "PROBLEMS.md",
    "verilax-private", "verilax-private/*",
    "docs/reports-internal", "docs/reports-internal/*",
    "docs/verilax-proposal", "docs/verilax-proposal/*",
    "designs/*/chat/*",
    ".githooks/forbidden-terms.local.txt",
    "hdl/scripts/local.env", "scripts/slurm/cluster.env",
    ".agents/worktrees/*", ".meridian/*",
]

CONTENT = {
    "home-path": re.compile(r"(?<![\w.])(/home/(?!<|\$|user\b|u\b|you\b)[a-z_][a-z0-9_-]*/"
                            r"|/storage/users/(?!<|\$)[a-z_][a-z0-9_-]*"
                            r"|(?<![\w./])~(?!<)[a-z_][a-z0-9_-]*/)"),
    "private-ip": re.compile(r"(?<![\d.])(10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
                             r"|192\.168\.\d{1,3}\.\d{1,3}"
                             r"|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?![\d.])"),
    "email": re.compile(r"(?<![\w.%+-])[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*"
                        r"\.(com|org|net|edu|gov|io|ai|ch|de|cn|uk|it|fr|eu|info|me)\b"),
    "session-id": re.compile(r"\bsession[ :=]+[0-9a-f]{8}\b", re.I),
}
MESSAGE_ONLY = [  # (check name, pattern): a UUID is how a session id is written in full
    ("session-id", re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")),
]
# Where a pattern is the subject matter, not a leak. Test fixtures write fake
# session ids; a fixture path is written /home/<you>/ or /home/u/, never a
# real user's (the review's A6), so home paths have no allowance.
SELF_TEST = ["scripts/tests/test_public_checks.py"]
CONTENT_ALLOW = {
    "session-id": ["scripts/tests/*", "designs/*/tests/*"],
    "home-path": SELF_TEST,
    "private-ip": SELF_TEST,
    "email": SELF_TEST,
}
TRAILER = re.compile(r"^[A-Za-z-]+-by: .*<[^>]+>\s*$")
# A license header line: an optional comment marker, then the notice.
COPYRIGHT = re.compile(r"^\s*(#+|//+|/?\*+|--|;+|%+|<!--|\.\.)?\s*"
                       r"(Copyright\s*(\(c\)|©)?\s*\d{4}|SPDX-License-Identifier:)", re.I)
OURS = re.compile(r"huawei", re.I)

skip = {s.strip() for s in os.environ.get("PUBLIC_CHECKS_SKIP", "").split(",") if s.strip()}
hits: list[str] = []


def hit(check: str, where: str, text: str = "") -> None:
    if check in skip:
        return
    text = text.strip()
    if len(text) > 160:
        text = text[:157] + "..."
    hits.append(f"  [{check}] {where}" + (f": {text}" if text else ""))


def git(*args: str, check: bool = True) -> str:
    return subprocess.run(["git", *args], check=check, capture_output=True, text=True,
                          errors="replace").stdout


def matches(path: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, g) for g in globs)


def third_party_listed(path: str, listing: str) -> bool:
    """Is the path, or a directory above it, named in THIRD_PARTY_LICENSES?"""
    for tok in re.findall(r"[A-Za-z0-9_.*-]+(?:/[A-Za-z0-9_.*-]*)+", listing):
        tok = tok.rstrip("/")
        if fnmatch.fnmatch(path, tok) or fnmatch.fnmatch(path, tok + "/*"):
            return True
    return False


# --- one change: its paths, modes and added lines -----------------------------

def check_change(label: str, diff_args: list[str], listing: str, listing_changed: bool) -> None:
    """diff_args: arguments to `git diff`/`git show` that print one change."""
    fmt = ["--format="] if diff_args[0] == "show" else []
    raw = git(*diff_args, "--raw", "--no-renames", "-z", *fmt, "--no-abbrev")
    fields = raw.split("\0")
    i = 0
    while i < len(fields) - 1:
        meta, path = fields[i], fields[i + 1]
        i += 2
        if not meta.startswith(":"):
            continue
        _, new_mode, _, new_sha, status = meta[1:].split(" ")[:5]
        if status.startswith("D"):
            continue
        if matches(path, PRIVATE_PATHS):
            hit("private-path", f"{label}{path}")
        if new_mode == "120000":
            target = git("cat-file", "blob", new_sha)
            norm = os.path.normpath(os.path.join(os.path.dirname(path), target))
            if target.startswith("/") or norm.startswith(".."):
                hit("symlink", f"{label}{path} -> {target}")
        if path == ".gitmodules":
            for url in re.findall(r"^\s*url\s*=\s*(\S+)", git("cat-file", "blob", new_sha), re.M):
                if not re.match(r"^https://github\.com/[\w.-]+/[\w.-]+?(\.git)?/?$", url):
                    hit("submodule-url", f"{label}.gitmodules", url)
        if status.startswith("A") and new_mode != "120000" and not listing_changed \
                and path != "THIRD_PARTY_LICENSES" and not path.startswith("LICENSES/"):
            head = git("cat-file", "blob", new_sha, check=False)[:4000]
            for line in head.splitlines():
                if COPYRIGHT.search(line) and not OURS.search(line):
                    if not third_party_listed(path, listing):
                        hit("third-party", f"{label}{path}",
                            line + "  (add it to THIRD_PARTY_LICENSES in the same commit)")
                    break

    path = "?"
    lineno = 0
    for line in git(*diff_args, "-U0", "--no-color", "--no-ext-diff", *fmt).splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else line[4:]
            continue
        if line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            lineno = int(m.group(1)) if m else 0
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        text = line[1:]
        for name, rx in CONTENT.items():
            if rx.search(text) and not matches(path, CONTENT_ALLOW.get(name, [])):
                hit(name, f"{label}{path}:{lineno}", text)
        lineno += 1


def check_message(label: str, text: str) -> None:
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            continue
        for name, rx in [*CONTENT.items(), *MESSAGE_ONLY]:
            if name == "email" and TRAILER.match(line):
                continue
            if rx.search(line):
                hit(name, f"{label}message line {n}", line)


# --- secret scanners ------------------------------------------------------------

def need(tool: str) -> str | None:
    path = shutil.which(tool)
    if path is None and "secrets" not in skip:
        hits.append(f"  [secrets] {tool} is not installed, so nothing was scanned for secrets.\n"
                    f"            Install a release binary (see .githooks/README.md).")
    return path


def gitleaks(*args: str) -> None:
    if "secrets" in skip or not need("gitleaks"):
        return
    r = subprocess.run(["gitleaks", "git", "--no-banner", "--redact", *args, "."],
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        hit("secrets", "gitleaks", (r.stdout + r.stderr).strip().replace("\n", "\n    "))


def trufflehog(ref: str) -> None:
    if "secrets" in skip or not need("trufflehog"):
        return
    top = git("rev-parse", "--show-toplevel").strip()
    r = subprocess.run(["trufflehog", "git", f"file://{top}", "--branch", ref, "--no-update",
                        "--no-verification", "--fail", "--json"],
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        found = [l for l in r.stdout.splitlines() if '"SourceMetadata"' in l]
        hit("secrets", "trufflehog", f"{len(found)} finding(s); rerun it with --json to see them"
            if found else r.stderr.strip()[-400:])


# --- modes ------------------------------------------------------------------------

def listing_at(rev: str | None) -> str:
    spec = f"{rev}:THIRD_PARTY_LICENSES" if rev else ":THIRD_PARTY_LICENSES"
    return git("show", spec, check=False)


def staged() -> None:
    changed = "THIRD_PARTY_LICENSES" in git("diff", "--cached", "--name-only").split()
    check_change("", ["diff", "--cached"], listing_at(None), changed)
    gitleaks("--pre-commit", "--staged")


def commits(revs: list[str]) -> None:
    # A file is judged against the notices of the tree being published (the
    # tip), not of the commit that added it: history predates the listing.
    listing = listing_at(revs[0])
    for sha in git("rev-list", "--reverse", *revs).split():
        short = sha[:10]
        parents = git("rev-list", "--parents", "-n1", sha).split()[1:]
        args = ["show", sha] if parents else ["show", "--root", sha]
        if len(parents) > 1:
            args = ["diff", parents[0], sha]
        check_change(f"{short} ", args, listing, False)
        check_message(f"{short} ", git("show", "-s", "--format=%B", sha))


def push(remote: str, url: str) -> None:
    private = git("config", "--get-all", "verilax.privateRemote", check=False).split()
    if remote in private or url in private:
        return
    public_repo = bool(PUBLIC_REPO.search(url))
    for line in sys.stdin.read().splitlines():
        local_ref, local_sha, remote_ref, _remote_sha = line.split()
        if public_repo and remote_ref != "refs/heads/main":
            hit("push-ref", f"{local_ref} -> {remote_ref}",
                "the public repository carries main only (no branches, no tags)")
        if local_sha == ZERO:
            continue
        new = [local_sha, "--not", f"--remotes={remote}"]
        commits(new)
        # the forbidden terms, over everything this push would publish
        r = subprocess.run([str(Path(__file__).with_name("scan-forbidden.sh")), "--range", *new])
        if r.returncode != 0:
            hits.append("  [forbidden-term] see above")
        # secrets: the whole history being pushed, which takes seconds
        gitleaks(f"--log-opts={local_sha}")
        trufflehog(local_sha)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    mode, rest = argv[0], argv[1:]
    if mode == "staged":
        staged()
    elif mode == "message" and len(rest) == 1:
        check_message("", Path(rest[0]).read_text(errors="replace"))
    elif mode == "push" and len(rest) == 2:
        push(*rest)
    elif mode == "range" and rest:
        commits(rest)
        tip = git("rev-parse", rest[0]).strip()
        gitleaks(f"--log-opts={' '.join(rest)}")
        trufflehog(tip)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    if hits:
        print("\nBLOCKED: content that must not reach a public repository.\n", file=sys.stderr)
        print("\n".join(hits), file=sys.stderr)
        print("\nFix the content (README.md#publishing says what goes where). If a person has\n"
              "decided a hit may be published, skip that one check by name:\n"
              "  PUBLIC_CHECKS_SKIP=<check>[,<check>] git commit|push ...\n"
              "Never --no-verify: it skips the secret scan and the forbidden terms too.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
