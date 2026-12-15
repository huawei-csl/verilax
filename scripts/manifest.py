#!/usr/bin/env python3
"""The flow's manifests, read in one place: `harness.yaml` and every `design.yaml`.

    scripts/manifest.py check              # parse every manifest, exit 1 on the first that is not YAML
    scripts/manifest.py defaults [class]   # each stage's default verdict and reason, per class

Both files are YAML that `yaml.safe_load` accepts, and this module is their only
reader (TODO #197). Before it there were four partial ones: a line scanner for
`harness.yaml` in `harness.py`, two ten-line scans of its `stages:` and `roles:`
blocks in `design.py` (written to dodge an import cycle between the two), a
`design.yaml` reader in `design.py` that split a `flow:` row's verdict off its
prose at the first space, and a top-level key scan in `harness.py`'s
fingerprints. `design.py` and `harness.py` both import this module and neither
imports the other to read a file.

**Every scalar is a string.** The loader resolves no implicit types: `0.25`,
`6`, `true` and `SLVT` all arrive as the text written, which is what every
reader here compared against before, and what a shell variable holds anyway.
It is PyYAML's `BaseLoader` with one addition — a key written twice in one
mapping is refused, where PyYAML would keep the last silently. A block scalar's
trailing newline is dropped.

**A `flow:` row** is `run`, or a map with a verdict and the reason for it:

    flow:
      rtl: run
      cdc:
        verdict: n/a
        why: >-
          one clock domain with one reset (the charter), so there is no
          crossing to check

**Defaults per design class.** Each entry of `harness.yaml`'s `stages:` carries
`default:` — `run`, one `{verdict, why}` for every class, or one value per class
(`dataflow:`, `compute:`). A design's `flow:` table lists only where it differs:
a stage it does not list takes its class's default, and is marked inherited
wherever its reason is printed. So adding a stage edits `harness.yaml` alone.
"""
from __future__ import annotations

import argparse
import functools
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    import yaml
except ImportError:                                   # pragma: no cover - install error
    raise SystemExit("manifest: PyYAML is not installed for this interpreter "
                     f"({sys.executable}); the flow's manifests are YAML — "
                     "pip install pyyaml (pyproject.toml declares it)")

REPO_ROOT = Path(__file__).resolve().parent.parent
HARNESS = REPO_ROOT / "harness.yaml"

RUN = "run"
NA = "n/a"
UNSERVED = "unserved"
# What a `flow:` row, or a stage's default, may say. `run` needs no reason; the
# other two are claims about why the flow skips the stage and are useless
# without one.
VERDICTS = (RUN, NA, UNSERVED)

# What an inherited reason is printed with, wherever a reason is printed: the
# board, `design.py stages`, `harness.py report`. A design still answers for
# every stage visibly; this says the answer is its class's and not its own.
INHERITED = "[inherited]"


class ManifestError(SystemExit):
    """A manifest that is not the YAML this module reads."""


class _Loader(yaml.BaseLoader):
    """`BaseLoader` — every scalar a string — that refuses a repeated key."""

    def construct_mapping(self, node, deep=False):
        seen: set = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    "while reading a mapping", node.start_mark,
                    f"the key {key!r} is written twice", key_node.start_mark)
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _tidy(value):
    if isinstance(value, str):
        return value.strip("\n")
    if isinstance(value, list):
        return [_tidy(v) for v in value]
    if isinstance(value, dict):
        return {k: _tidy(v) for k, v in value.items()}
    return value


def read(text: str, where: str = "<manifest>") -> dict:
    """One manifest's text as nested dicts, lists and strings."""
    try:
        data = yaml.load(text, Loader=_Loader)
    except yaml.YAMLError as err:
        mark = getattr(err, "problem_mark", None)
        at = f"{where}:{mark.line + 1}" if mark else where
        problem = getattr(err, "problem", None) or str(err)
        raise ManifestError(f"{at}: not YAML this repository reads — {problem}") from None
    if data in (None, ""):
        return {}
    if not isinstance(data, dict):
        raise ManifestError(f"{where}: a manifest is a mapping at the top level")
    return _tidy(data)


def read_file(path: Path) -> dict:
    try:
        rel = str(path.relative_to(REPO_ROOT))
    except ValueError:
        rel = str(path)
    return read(path.read_text(encoding="utf-8"), rel)


@functools.lru_cache(maxsize=None)
def _harness_cached(path: str, mtime: float) -> dict:
    return read_file(Path(path))


def harness(path: Path | None = None) -> dict:
    """`harness.yaml`, parsed — cached per file and modification time."""
    p = Path(path or HARNESS)
    if not p.is_file():
        raise ManifestError(f"manifest: no harness manifest at {p}")
    return _harness_cached(str(p), p.stat().st_mtime)


def stages(h: dict) -> list[str]:
    """The flow's stages, in run order: `stages:`'s key order."""
    return list((h.get("stages") or {}).keys())


def roles(h: dict) -> frozenset[str]:
    return frozenset((h.get("roles") or {}).keys())


def classes(h: dict) -> list[str]:
    return list((h.get("classes") or {}).keys())


# ---------------------------------------------------------------- flow rows

@dataclass(frozen=True)
class Row:
    """One stage's answer for one design: what it says, and where that came from."""

    verdict: str
    why: str = ""
    inherited: bool = False

    def reason(self) -> str:
        """The reason as printed: an inherited one says so."""
        if not self.why:
            return ""
        return f"{INHERITED} {self.why}" if self.inherited else self.why


def parse_row(value, where: str) -> tuple[Row | None, list[str]]:
    """A `flow:` row (or a stage default for one class) as a Row, or its problems."""
    out: list[str] = []
    if isinstance(value, str):
        if value == RUN:
            return Row(RUN), out
        if value.split(" ", 1)[0] in VERDICTS:
            out.append(f"{where}: {value.split(' ', 1)[0]!r} followed by prose is the old "
                       f"one-line form — write it as verdict: and why:")
        else:
            out.append(f"{where}: {value!r} is not one of {', '.join(VERDICTS)}")
        return None, out
    if not isinstance(value, dict):
        out.append(f"{where}: a row is `run`, or a map with verdict: and why:")
        return None, out
    for key in value:
        if key not in ("verdict", "why"):
            out.append(f"{where}: {key!r} is not a key a row takes (verdict, why)")
    verdict = value.get("verdict", "")
    why = " ".join(str(value.get("why", "")).split())
    if verdict not in VERDICTS:
        out.append(f"{where}: verdict {verdict!r} is not one of {', '.join(VERDICTS)}")
    elif verdict != RUN and not why:
        out.append(f"{where}: {verdict} with no why — an unexplained skip is a suppression")
    return (None if out else Row(verdict, why)), out


def _by_class(h: dict, value) -> bool:
    """Is a `default:` one answer per class, rather than one answer for all?"""
    return isinstance(value, dict) and bool(value) and any(k in classes(h) for k in value)


def stage_default(h: dict, stage: str, klass: str) -> tuple[Row | None, list[str]]:
    """`stages.<stage>.default` for one class: the answer a design inherits."""
    out: list[str] = []
    entry = (h.get("stages") or {}).get(stage)
    where = f"harness.yaml: stages.{stage}.default"
    if not isinstance(entry, dict) or "default" not in entry:
        out.append(f"{where} is missing — every stage answers for a design that does "
                   f"not list it")
        return None, out
    value = entry["default"]
    if _by_class(h, value):
        if klass not in value:
            out.append(f"{where} gives no answer for the {klass!r} class")
            return None, out
        value, where = value[klass], f"{where}.{klass}"
    row, problems = parse_row(value, where)
    return (Row(row.verdict, row.why, inherited=True) if row else None), problems


def default_problems(h: dict) -> list[str]:
    """Every stage has a default, and it answers for every class."""
    out: list[str] = []
    for stage in stages(h):
        value = ((h.get("stages") or {}).get(stage) or {}).get("default")
        for key in (value if _by_class(h, value) else ()):
            if key not in classes(h):
                out.append(f"harness.yaml: stages.{stage}.default.{key} is not a class "
                           f"({', '.join(classes(h))})")
        for klass in classes(h):
            for problem in stage_default(h, stage, klass)[1]:
                if problem not in out:
                    out.append(problem)
    return out


def resolve_flow(h: dict, klass: str, table: dict) -> tuple[dict[str, Row], set[str], list[str]]:
    """A design's `flow:` table over the class defaults.

    Returns every stage's Row in stage order, the stages the design itself
    lists, and the table's problems: a row for no stage, a malformed row, and a
    row that only repeats its class's default — a design lists its deviations.
    A stage whose default is broken is left out; `harness.py check` reports it.
    """
    rows: dict[str, Row] = {}
    declared: set[str] = set()
    out: list[str] = []
    known = stages(h)
    table = table if isinstance(table, dict) else {}
    for stage, value in table.items():
        if stage not in known:
            out.append(f"flow: {stage!r} is not a stage (see scripts/flow.sh --list)")
            continue
        row, problems = parse_row(value, f"flow: {stage}")
        out.extend(problems)
        if row is not None:
            rows[stage] = row
            declared.add(stage)
    resolved: dict[str, Row] = {}
    for stage in known:
        # No class, no defaults: `design.py check` says so once, by name.
        default = stage_default(h, stage, klass)[0] if klass else None
        if stage in rows:
            if default is not None and (rows[stage].verdict, rows[stage].why) == \
                    (default.verdict, default.why):
                out.append(f"flow: {stage} repeats the {klass} class's default from "
                           f"harness.yaml — delete the row")
            resolved[stage] = rows[stage]
        elif default is not None:
            resolved[stage] = default
    return resolved, declared, out


# ---------------------------------------------------------------- commands

def cmd_check(args) -> int:
    h = harness()
    bad = default_problems(h)
    for line in bad:
        print(line)
    done = __import__("subprocess").run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "--", "designs/*/design.yaml"],
        capture_output=True, text=True)
    for rel in done.stdout.split():
        try:
            read_file(REPO_ROOT / rel)
        except ManifestError as err:
            print(err)
            bad.append(rel)
    print("manifests ok" if not bad else f"{len(bad)} problem(s)")
    return 1 if bad else 0


def cmd_defaults(args) -> int:
    h = harness()
    for klass in [args.klass] if args.klass else classes(h):
        print(f"{klass}:")
        for stage in stages(h):
            row, problems = stage_default(h, stage, klass)
            if row is None:
                print(f"  {stage:<15} ?   {'; '.join(problems)}")
            else:
                print(f"  {stage:<15} {row.verdict:<9} {row.why}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="manifest.py", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("check", help="parse every manifest and check the stage defaults")
    p = sub.add_parser("defaults", help="each stage's default, per class")
    p.add_argument("klass", nargs="?", metavar="class")
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    return {"check": cmd_check, "defaults": cmd_defaults}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
