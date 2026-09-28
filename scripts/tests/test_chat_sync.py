"""`scripts/chat_sync.py`: a backup only ever grows, and nothing that was not a prefix is lost.

Each case builds a fake `~/.agents/projects/<project>/` and a fake `designs/` in a
temp directory and drives the CLI's `main()` against them, so the paths under test
are the ones a real run takes.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import chat_sync  # noqa: E402

SID = "7ea06039-0149-409e-a4e8-602ba6924868"


@pytest.fixture
def tree(tmp_path):
    projects = tmp_path / "projects"
    projects.mkdir()
    root = tmp_path / "designs"
    for name in ("alpha", "beta"):
        (root / name).mkdir(parents=True)
        (root / name / "design.yaml").write_text("name: x\n")
    (root / "not-a-design").mkdir()

    def run(*argv):
        return chat_sync.main(["--designs-root", str(root), "--projects-dir", str(projects), *argv])

    return projects, root, run


def manifest(root, design="alpha"):
    return json.loads((root / design / "chat" / "chats.json").read_text())


def main_state(root):
    return manifest(root)["chats"][0]["files"][f"{SID}.jsonl"]


def test_every_design_gets_a_self_ignoring_chat_dir(tree):
    projects, root, run = tree
    assert run("sync") == 0
    for name in ("alpha", "beta"):
        chat = root / name / "chat"
        assert manifest(root, name) == {"chats": []}
        assert (chat / ".gitignore").read_text().splitlines()[-1] == "*"
    assert not (root / "not-a-design" / "chat").exists()


def test_add_copies_then_growth_extends(tree):
    projects, root, run = tree
    src = projects / f"{SID}.jsonl"
    src.write_text('{"a":1}\n')
    assert run("add", "--design", "alpha", SID, "--note", "why") == 0
    backup = root / "alpha" / "chat" / f"{SID}.jsonl"
    assert backup.read_text() == '{"a":1}\n'
    assert main_state(root)["status"] == "synced"
    assert manifest(root)["chats"][0]["note"] == "why"

    src.write_text('{"a":1}\n{"b":2}\n')
    assert run("sync") == 0
    assert backup.read_bytes() == src.read_bytes()
    assert main_state(root)["size"] == src.stat().st_size
    assert "superseded" not in main_state(root)


def test_missing_source_keeps_backup_and_is_marked(tree):
    projects, root, run = tree
    src = projects / f"{SID}.jsonl"
    src.write_text("one\ntwo\n")
    run("add", "--design", "alpha", str(src))
    src.unlink()
    assert run("sync") == 0
    backup = root / "alpha" / "chat" / f"{SID}.jsonl"
    assert backup.read_text() == "one\ntwo\n"
    st = main_state(root)
    assert st["status"] == "missing" and st["missing_since"]
    assert manifest(root)["chats"][0]["status"] == "missing"
    first = st["missing_since"]
    run("sync")
    assert main_state(root)["missing_since"] == first   # the date it was FIRST found gone


@pytest.mark.parametrize("new, reason", [("x\n", "source shrank"),
                                         ("different, and longer\n", "source diverged")])
def test_shrunk_or_diverged_source_supersedes_the_backup(tree, new, reason):
    projects, root, run = tree
    src = projects / f"{SID}.jsonl"
    src.write_text("original log\n")
    run("add", "--design", "alpha", SID)
    src.write_text(new)
    assert run("sync") == 0
    chat = root / "alpha" / "chat"
    assert (chat / f"{SID}.jsonl").read_text() == new
    (sup,) = main_state(root)["superseded"]
    assert sup["reason"] == reason
    assert (chat / sup["file"]).read_text() == "original log\n"


def test_side_directory_is_backed_up_too(tree):
    projects, root, run = tree
    (projects / f"{SID}.jsonl").write_text("main\n")
    sub = projects / SID / "subagents"
    sub.mkdir(parents=True)
    (sub / "agent-1.jsonl").write_text("sub\n")
    run("add", "--design", "alpha", SID)
    chat = root / "alpha" / "chat"
    assert (chat / SID / "subagents" / "agent-1.jsonl").read_text() == "sub\n"
    (sub / "agent-1.jsonl").unlink()
    run("sync")
    files = manifest(root)["chats"][0]["files"]
    assert files[f"{SID}/subagents/agent-1.jsonl"]["status"] == "missing"
    assert (chat / SID / "subagents" / "agent-1.jsonl").exists()


def test_dry_run_changes_nothing(tree):
    projects, root, run = tree
    src = projects / f"{SID}.jsonl"
    src.write_text("a\n")
    run("add", "--design", "alpha", SID)
    before = (root / "alpha" / "chat" / "chats.json").read_text()
    src.write_text("a\nb\n")
    assert run("sync", "--dry-run") == 0
    assert (root / "alpha" / "chat" / f"{SID}.jsonl").read_text() == "a\n"
    assert (root / "alpha" / "chat" / "chats.json").read_text() == before


def test_default_projects_dir_encoding():
    assert chat_sync.default_projects_dir(Path("/home/u/projects/verilax")).name == \
        "-home-u-projects-verilax"


# --- attribution: which designs a chat is about ---------------------------------

def _log(path, *records):
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    return path


def _tool(name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}


def test_related_counts_what_the_session_did_not_what_it_was_told(tree):
    projects, root, run = tree
    log = _log(projects / f"{SID}.jsonl",
               {"type": "attachment", "attachment": {"content": "scripts/flow.sh --design alpha"}},
               {"type": "user", "message": {"content": [
                   {"type": "tool_result", "content": " M designs/alpha/x\n M designs/beta/y"}]}},
               _tool("Bash", command="cat designs/beta/design.yaml"))
    assert chat_sync.related(log, root) == {}          # context, results, and one read


@pytest.mark.parametrize("records, why", [
    ([_tool("Edit", file_path="/r/designs/alpha/ndf/a.md")], "wrote in its tree"),
    ([_tool("Bash", command="scripts/flow.sh --design alpha --to rtl")], "ran with --design"),
    ([{"type": "user", "message": {"content": "look at designs/alpha/ndf"}}], "named in a prompt"),
    ([_tool("Read", file_path=f"designs/alpha/f{i}") for i in range(3)], "3 tool calls in its tree"),
])
def test_related_rules(tree, records, why):
    projects, root, run = tree
    log = _log(projects / f"{SID}.jsonl", *records)
    assert chat_sync.related(log, root) == {"alpha": why}


def test_related_ignores_unknown_names_and_uses_cwd(tree):
    projects, root, run = tree
    log = _log(projects / f"{SID}.jsonl", _tool("Write", file_path="designs/not-a-design/x"))
    assert chat_sync.related(log, root, cwd=str(root / "beta" / "ndf")) == {"beta": "started in its tree"}


def test_hook_registers_once_prints_nothing_and_never_fails(tree, monkeypatch, capsys):
    import io
    projects, root, run = tree
    log = _log(projects / f"{SID}.jsonl", _tool("Write", file_path="designs/alpha/x"))
    payload = json.dumps({"session_id": SID, "transcript_path": str(log), "cwd": str(root.parent),
                          "hook_event_name": "Stop"})
    for _ in range(2):
        monkeypatch.setattr("sys.stdin", io.StringIO(payload))
        assert run("hook") == 0
    (entry,) = manifest(root)["chats"]
    assert entry["session"] == SID and entry["note"] == "auto: wrote in its tree"
    assert "source" not in entry                       # the default place; `sync` finds it
    assert not (root / "beta" / "chat").exists()       # only designs it is about are touched
    assert capsys.readouterr().out == ""               # SessionStart stdout would become context
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert run("hook") == 0


def test_discover_sweeps_nested_project_dirs_and_records_their_source(tree):
    projects, root, run = tree
    nested = projects.parent / (projects.name + "-designs-beta")
    nested.mkdir()
    _log(nested / f"{SID}.jsonl", {"type": "user", "cwd": str(root / "beta"), "message": {"content": "hi"}})
    assert run("discover", "--dry-run") == 0
    assert not (root / "beta" / "chat").exists()
    assert run("discover") == 0
    (entry,) = manifest(root, "beta")["chats"]
    assert entry["source"].endswith(f"-designs-beta/{SID}.jsonl")
    assert run("sync", "--design", "beta") == 0
    assert (root / "beta" / "chat" / f"{SID}.jsonl").exists()


def test_related_ignores_what_an_edit_writes_and_prompts_no_human_typed(tree):
    projects, root, run = tree
    log = _log(projects / f"{SID}.jsonl",
               _tool("Edit", file_path="/r/TODO.md", new_string="run `flow.sh --design alpha` on designs/alpha/"),
               {"type": "user", "promptSource": "sdk", "message": {"content": "You are Meridian: designs/alpha/"}},
               {"type": "user", "origin": {"kind": "task-notification"}, "message": {"content": "--design beta"}})
    assert chat_sync.related(log, root) == {}
