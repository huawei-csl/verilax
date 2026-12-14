"""A bare `pytest` collects the design trees this repository tracks, and no other.

A design may sit at `designs/<name>/` as a clone of its own repository, excluded
per clone (designs/README.md, "A design this repository does not carry"). Its
suite belongs to that repository: it runs against that repository's pins, and
here it fails at import. The user's checkout has such a clone and no worktree
does, so collecting it made one commit's `pytest` green in every worktree and
red in that checkout. `scripts/design.py`'s `tracked_paths` keeps every list of
designs to the index for the same reason; this is the same rule for recursion.

Only recursion: a path named on the command line is collected as asked, so
`pytest designs/<name>/tests` still runs such a suite. What is left out is
counted in the header, never named — the name is the thing not published.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
_tracked: set[str] | None = None


def _tracked_designs() -> set[str] | None:
    """The `designs/<name>/` directories holding a tracked file; None outside a repository."""
    global _tracked
    if _tracked is None:
        done = subprocess.run(["git", "-C", str(HERE), "ls-files", "-z", "--", "."],
                              capture_output=True, text=True)
        if done.returncode != 0:
            return None
        _tracked = {Path(p).parts[0] for p in done.stdout.split("\0")
                    if p and len(Path(p).parts) > 1}
    return _tracked


def _named(path: Path, config) -> bool:
    """Was `path`, or something inside it, named on the command line?"""
    for arg in config.args:
        target = Path(str(arg).split("::", 1)[0])
        target = (target if target.is_absolute()
                  else Path(config.invocation_params.dir) / target).resolve()
        if target == path or path in target.parents:
            return True
    return False


def _untracked(config) -> list[Path]:
    tracked = _tracked_designs()
    if tracked is None:
        return []
    return sorted(one for one in HERE.iterdir()
                  if one.is_dir() and one.name not in tracked and not one.name.startswith(".")
                  and one.name != "__pycache__" and not _named(one, config))


def pytest_ignore_collect(collection_path: Path, config):
    path = Path(collection_path).resolve()
    if path.parent != HERE or not path.is_dir():
        return None
    return True if path in _untracked(config) else None


def pytest_report_header(config):
    left = len(_untracked(config))
    if left:
        return (f"designs/: {left} untracked design tree(s) not collected — "
                f"a clone of its own repository runs its own suite; name its path to run it here")
    return None
