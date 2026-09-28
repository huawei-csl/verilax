#!/usr/bin/env python3
"""PreToolUse hook: refuse tool calls that would read a clean-room-banned repository.

The banned names are regexes in .agents/clean-room-sources.txt (one per line,
case-insensitive). A call is refused -- exit 2, reason on stderr, which Agent
Code hands back to the model -- when it would read a repository whose name
matches one:

  WebFetch     any URL matching a pattern
  WebSearch    a query matching a pattern that also asks for code or a repo
  Bash         a URL or git remote matching a pattern; `gh` or a remote git
               verb (clone/fetch/pull/ls-remote/remote/submodule) alongside a
               match; a path argument inside a matching git checkout
  Read, Grep, Glob, Edit, Write, NotebookEdit
               a path inside a local git checkout whose directory name matches

A matching name that is *not* a git checkout -- designs/mempool/ in this
repository, the paper PDF -- is allowed: the ban is on repositories, not on the
word. Fails open on a missing list or unparsable input, so a sparse checkout
still works; the list is the policy, this file only enforces it.
"""
import json
import os
import re
import shlex
import sys

ROOT = os.environ.get("AGENT_PROJECT_DIR") or os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIST = os.path.join(ROOT, ".agents", "clean-room-sources.txt")

CODE_WORDS = re.compile(
    r"github|gitlab|bitbucket|codeberg|gitee|sourcegraph|\brepo|\bgit\b|"
    r"source code|\brtl\b|verilog|\bhdl\b|\.sv\b", re.I)
URL = re.compile(r"(?:https?|git|ssh)://\S+|git@\S+|\b[\w.-]+:[\w./~-]+\.git\b", re.I)
GIT_REMOTE_VERB = re.compile(r"\bgit\s+(?:-\S+\s+)*(?:clone|fetch|pull|ls-remote|remote|submodule)\b")
# `gh` in command position only, so prose in an echo or heredoc does not trip it.
GH = re.compile(r"(?:^|[;&|(`]|\$\(|\bthen\b|\bdo\b)\s*gh\s", re.M)


def patterns():
    try:
        with open(LIST) as f:
            lines = [ln.split("#", 1)[0].strip() for ln in f]
    except OSError:
        return []
    return [re.compile(p, re.I) for p in lines if p]


def common_dir(checkout):
    """The git common dir of a checkout: `<x>/.git`, or what a worktree's `.git` file points into."""
    dot = os.path.join(checkout, ".git")
    if os.path.isdir(dot):
        return os.path.realpath(dot)
    try:
        with open(dot) as f:
            gitdir = f.read().split("gitdir:", 1)[1].strip()
    except (OSError, IndexError):
        return None
    gitdir = os.path.realpath(os.path.join(checkout, gitdir))
    head, tail = os.path.split(os.path.dirname(gitdir))
    return head if tail == "worktrees" else gitdir


OWN = common_dir(ROOT)


def banned_repo_dir(path, pats, cwd):
    """The matching git checkout that contains `path`, or None.

    A worktree of this repository (`.agents/worktrees/<slug>`) is never banned,
    whatever its slug says: its common dir is this repository's own.
    """
    p = os.path.abspath(os.path.join(cwd, os.path.expanduser(path)))
    while True:
        name = os.path.basename(p)
        if (name and any(r.search(name) for r in pats)
                and os.path.exists(os.path.join(p, ".git"))
                and common_dir(p) != OWN):
            return p
        parent = os.path.dirname(p)
        if parent == p:
            return None
        p = parent


def verdict(tool, inp, pats, cwd):
    hit = lambda s: any(r.search(s or "") for r in pats)
    if tool == "WebFetch":
        if hit(inp.get("url")):
            return f"URL {inp.get('url')!r} names a clean-room-banned repository"
    elif tool == "WebSearch":
        q = inp.get("query", "")
        if hit(q) and CODE_WORDS.search(q):
            return f"search {q!r} asks for a clean-room-banned repository's code"
    elif tool == "Bash":
        cmd = inp.get("command", "")
        for u in URL.findall(cmd):
            if hit(u):
                return f"command reaches remote {u!r}, a clean-room-banned repository"
        if hit(cmd) and (GIT_REMOTE_VERB.search(cmd) or GH.search(cmd)):
            return "command runs gh or a remote git verb against a clean-room-banned name"
        try:
            toks = shlex.split(cmd, comments=True)
        except ValueError:
            toks = cmd.split()
        for t in toks:
            if hit(t):
                d = banned_repo_dir(t.split("=", 1)[-1], pats, cwd)
                if d:
                    return f"command touches {d}, a clean-room-banned git checkout"
    else:
        for key in ("file_path", "path", "notebook_path"):
            v = inp.get(key)
            if v:
                d = banned_repo_dir(v, pats, cwd)
                if d:
                    return f"{key} is inside {d}, a clean-room-banned git checkout"
    return None


def main():
    pats = patterns()
    if not pats:
        return 0
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        return 0
    why = verdict(ev.get("tool_name", ""), ev.get("tool_input") or {}, pats,
                  ev.get("cwd") or os.getcwd())
    if why:
        print(f"clean-room: {why}. See .agents/clean-room-sources.txt -- designs/mempool "
              "is derived from its paper alone, and this source may not be read.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
