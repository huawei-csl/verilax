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

A second rule keeps designs/mempool/ apart from every other design (the user,
2026-10-27 for designs/mempool-pulp/, widened to all designs 2026-11-12):
designs/mempool/ is the paper alone, and designs/mempool-pulp/ admits more
sources. Facts may flow from the clean tree to the others, never back. A session
is marked when a call names another design (designs/<name>/ for any name but
mempool, or a glob over designs/), or searches recursively from a root that
holds them (the repo, a worktree, designs/ itself: Grep, Glob, grep -r, rg,
git grep, find -exec). A marked session may not:

  * Edit or Write under designs/mempool/;
  * run a Bash command that names designs/mempool/ (or runs inside it) and can
    write -- redirection, sed -i, cp/mv/rm, an interpreter, git apply/checkout/add;
  * git add, commit or push, or wt.sh land, from a checkout whose changes or
    branch touch designs/mempool/;
  * edit TODO #141's block in TODO.md (Edit, Write, or a Bash write naming #141),
    the text clean sessions act on: the 2026-11-12 audit found pulp-tree fixes
    relayed into the clean tree that way (docs/clean-room-audit.md).

The mark lives in ~/.cache/verilax-clean-room/<session_id> and never expires.
scripts/clean-room-audit.py checks the result at wt.sh verify, whatever route
a line took.
"""
import json
import os
import re
import shlex
import subprocess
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

TAINT_DIR = os.path.expanduser("~/.cache/verilax-clean-room")
CLEAN = "mempool"
DESIGN_REF = re.compile(r"designs/([\w.-]+|[*?\[{])")
CLEAN_TREE = re.compile(r"designs/mempool(?:/|\b(?!-))")
WRITERS = ("Edit", "Write", "NotebookEdit")
# A recursive search reads every file under its root.
SEARCH = re.compile(r"^\s*(?:\w+=\S*\s+)*"
                    r"(?:(?:e|f)?grep\b[^;&|]*?\s-\w*[rR]|rg\b|ag\b|ack\b|git\s+(?:-C\s+\S+\s+)?grep\b"
                    r"|find\b[^;&|]*?-exec)", re.M)
# What a shell command can write with. Strict on purpose: it is consulted only
# for a marked session's commands that name the clean tree.
BASH_WRITE = re.compile(
    r"(?:^|[^0-9&>-])>>?\s*(?!/dev/null|&)"
    r"|\bsed\s+(?:-\w+\s+)*-\w*i|\btee\b|\b(?:cp|mv|rm|touch|mkdir|ln|install|rsync|patch|truncate|dd)\b"
    r"|\bgit\s+(?:-C\s+\S+\s+)?(?:apply|checkout|restore|rm|mv|add|commit|stash|reset|cherry-pick|revert|merge|rebase|am|pull)\b"
    r"|\b(?:python3?|perl|ruby|node)\b|\bwt\.sh\s+(?:land|adopt|sync)\b")
COMMITS = re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?(?:add|commit|push)\b|\bwt\.sh\s+land\b")
TODO_ITEM = re.compile(r"^- \[.\] #141 ", re.M)
TOP_ITEM = re.compile(r"^- \[", re.M)


def names_other_design(text):
    """Does the text name a design other than the clean one: designs/<dir> for a
    design directory that is not `mempool` (designs/mempool-pulp counts), or a
    glob over the designs (designs/*/...)?"""
    for m in DESIGN_REF.finditer(text):
        name = m.group(1)
        if name in "*?[{" or (name != CLEAN and os.path.isdir(os.path.join(ROOT, "designs", name))):
            return True
    return False


def mark_path(session):
    return os.path.join(TAINT_DIR, re.sub(r"[^\w.-]", "_", session))


def leading_dir(cmd, cwd):
    """Where a command runs: its leading `cd X &&`, or a `git -C X`, else the hook's cwd."""
    m = re.match(r"\s*(?:\(\s*)?cd\s+(\"[^\"]+\"|'[^']+'|\S+)\s*(?:&&|;)", cmd)
    if not m:
        m = re.search(r"\bgit\s+-C\s+(\"[^\"]+\"|'[^']+'|\S+)", cmd)
    if m:
        d = os.path.expanduser(m.group(1).strip("\"'"))
        return os.path.abspath(os.path.join(cwd, d))
    return cwd


def broad_root(path):
    """Does a search rooted here read other designs: this repo (or a worktree of it) or its
    designs/ itself? Another project's designs/ (ORFS's flow/designs) holds no mempool."""
    path = path.rstrip("/") or "/"
    return (os.path.isdir(os.path.join(path, "designs", CLEAN))
            or (os.path.basename(path) == "designs" and os.path.isdir(os.path.join(path, CLEAN))))


# Verbs that print names or text but read no file of a design.
NAME_ONLY = {"ls", "echo", "printf", "meridian", "cd", "pwd", "date", "true", ":"}


def segments(cmd):
    """The simple commands of a shell line, each as its words: split on ; & | ( ) outside
    quotes, and on newlines (so a heredoc's body is read line by line, and a script that
    opens a design's file still names it)."""
    out = []
    for line in cmd.split("\n"):
        try:
            lex = shlex.shlex(line, posix=True, punctuation_chars=True)
            lex.whitespace_split = True
            lex.commenters = "#"
            toks = list(lex)
        except ValueError:
            toks = line.split()
        cur = []
        for t in toks:
            if t and set(t) <= set(";&|()"):
                if cur:
                    out.append(cur)
                cur = []
            else:
                cur.append(t)
        if cur:
            out.append(cur)
    return out


def search_reads_other_designs(w, here):
    """A recursive search reads its roots: the cwd when it names no path."""
    paths = []
    for t in w[1:]:
        if t.startswith("-"):
            continue
        if re.search(r"[$*?]", t) or "/" in t or os.path.exists(os.path.join(here, os.path.expanduser(t))):
            paths.append(t)
    if not paths:
        return broad_root(here)
    return any(broad_root(os.path.abspath(os.path.join(here, os.path.expanduser(t))))
               for t in paths if not re.search(r"[$*?]", t))


def reads_other_designs(tool, inp, cwd):
    """Would this call read (or name) a design other than the clean one?"""
    if tool in WRITERS:
        return names_other_design(inp.get("file_path") or inp.get("notebook_path") or "")
    if tool == "Grep":
        if names_other_design(json.dumps(inp)):
            return True
        return broad_root(os.path.abspath(os.path.join(cwd, inp.get("path") or ".")))
    if tool == "Glob":
        if names_other_design(json.dumps(inp)):
            return True
        root = os.path.abspath(os.path.join(cwd, inp.get("path") or "."))
        return broad_root(root) and not CLEAN_TREE.search(inp.get("pattern", ""))
    if tool != "Bash":
        return names_other_design(json.dumps(inp))
    here = cwd
    prev = []
    for w in segments(inp.get("command", "")):
        seg = " ".join(w)
        verb = w[0] if w else ""
        last, prev = prev, w
        # find | xargs grep: the files read are the ones find walked.
        if verb == "xargs" and last[:1] == ["find"] and search_reads_other_designs(last, here):
            return True
        if verb == "cd" and len(w) > 1:
            here = os.path.abspath(os.path.join(here, os.path.expanduser(w[1])))
            continue
        if verb in NAME_ONLY or re.match(r"\w+=", verb):
            continue
        if names_other_design(seg):
            return True
        if SEARCH.search(seg) and search_reads_other_designs(w, here):
            return True
    return False


def changed_paths(where):
    """Paths a commit, add, push or land run from `where` could carry onto main."""
    def git(*a):
        try:
            return subprocess.run(["git", "-C", where, *a], capture_output=True, text=True,
                                  timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return ""
    out = [ln[3:].split(" -> ")[-1] for ln in git("status", "--porcelain").splitlines()]
    base = git("merge-base", "HEAD", "main").strip()
    if base:
        out += git("diff", "--name-only", base, "HEAD").split()
    return out


def todo_141_edit(tool, inp, cmd):
    """Does this call change TODO #141's block (the clean tree's item and its sub-items)?"""
    if tool == "Bash":
        return bool(re.search(r"TODO\.md", cmd) and BASH_WRITE.search(cmd)
                    and re.search(r"#141(?![0-9])", cmd))
    path = inp.get("file_path") or ""
    if tool not in ("Edit", "Write") or os.path.basename(path) != "TODO.md":
        return False
    try:
        with open(path) as f:
            text = f.read()
    except OSError:
        return False
    def block(t):
        m = TODO_ITEM.search(t)
        if not m:
            return None
        end = TOP_ITEM.search(t, m.end())
        return m.start(), end.start() if end else len(t)
    span = block(text)
    if not span:
        return False
    if tool == "Write":
        new = inp.get("content", "")
        nspan = block(new)
        return not nspan or new[nspan[0]:nspan[1]] != text[span[0]:span[1]]
    old = inp.get("old_string", "")
    at = text.find(old) if old else -1
    while at != -1:
        if at < span[1] and at + len(old) > span[0]:
            return True
        if not inp.get("replace_all"):
            return False
        at = text.find(old, at + 1)
    return False


def contamination(tool, inp, session, cwd):
    """Mark a session that reads another design; refuse its routes into the clean tree.

    A marked session may not write designs/mempool/ by any tool, may not stage,
    commit, push or land a change there, and may not edit TODO #141's block,
    which clean sessions read and act on.
    """
    if not session:
        return None
    mark = mark_path(session)
    if reads_other_designs(tool, inp, cwd):
        try:
            os.makedirs(TAINT_DIR, exist_ok=True)
            open(mark, "a").close()
        except OSError:
            pass
        return None
    if not os.path.exists(mark):
        return None
    fresh = "Start a fresh session for clean-tree work, and hand it the task in words of your own"
    if tool in WRITERS:
        path = os.path.abspath(os.path.join(cwd, inp.get("file_path") or inp.get("notebook_path") or ""))
        if CLEAN_TREE.search(path):
            return (f"this session has read another design (designs/<other>/ or a search over "
                    f"designs/), so it may not write {path}: the clean tree takes nothing from "
                    f"the others. {fresh}")
    cmd = inp.get("command", "") if tool == "Bash" else ""
    if tool == "Bash":
        here = leading_dir(cmd, cwd)
        if (CLEAN_TREE.search(cmd) or CLEAN_TREE.search(here + "/")) and BASH_WRITE.search(cmd):
            return ("this session has read another design, so it may not run a command that "
                    f"can write into designs/mempool/. {fresh}")
        if COMMITS.search(cmd):
            hit = [p for p in changed_paths(here) if p.startswith("designs/mempool/")]
            if hit:
                return ("this session has read another design, so it may not stage, commit, push "
                        f"or land changes under designs/mempool/ ({', '.join(hit[:3])}"
                        f"{' ...' if len(hit) > 3 else ''}). {fresh}")
    if todo_141_edit(tool, inp, cmd):
        return ("this session has read another design, so it may not edit TODO #141's block: "
                "clean sessions read it and act on it. Put what you found under the item of the "
                "tree you read (#148 for designs/mempool-pulp/), or tell the user")
    return None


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
    why = contamination(ev.get("tool_name", ""), ev.get("tool_input") or {},
                        ev.get("session_id"), ev.get("cwd") or os.getcwd())
    if why:
        print(f"clean-room: {why}.", file=sys.stderr)
        return 2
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
