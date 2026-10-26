#!/usr/bin/env python3
"""`harness.yaml` from the harness's NDF tree, and back — the catalogue half of TODO #132g.

    scripts/ndf2manifest.py --check     # exit 1 unless the tree rebuilds harness.yaml byte for byte
    scripts/ndf2manifest.py --write     # write harness.yaml from the tree
    scripts/ndf2manifest.py --absorb    # rewrite the tree's catalogue from harness.yaml

`docs/ndf-harness/` states what the harness is, and since D-0006 that includes
WHICH roles, stages, artifacts and generators exist: every chunk of
`harness.yaml` — one entry, its leading comments and all — is the normative
block of one clause under `10-architecture/manifest/`. Concatenating those
blocks in file and clause order IS the manifest, so "rebuild the harness from
its NDF" is a command and `--check` is its gate.

The two directions exist because `harness.yaml` is edited far more often than the
tree is read, and by agents who reach for the YAML. Edit either side, then run
the other direction: `--write` after a clause edit, `--absorb` after a YAML
edit. `scripts/tests/test_ndf2manifest.py` fails while the two disagree, so
neither can drift for longer than one commit.

**IDs are stable.** `--absorb` keys each chunk by its section and entry name and
keeps the clause ID that name already has; a new entry gets the next number in
its area, and an entry that left `harness.yaml` is kept as `status=deprecated`
and no longer generated, because a clause is never deleted (`designs/NDF.md`).

**The catalogue files are written by `--absorb`, whole.** Their prose is a fixed
template; anything worth saying about an entry belongs in its YAML comments,
which travel verbatim, or in a clause elsewhere in the tree.

Stdlib only, like `scripts/ndf.py` and `scripts/harness.py`.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = REPO_ROOT / "harness.yaml"
CATALOGUE = REPO_ROOT / "docs" / "ndf-harness" / "10-architecture" / "manifest"

TOP_KEY = re.compile(r"^([a-z][a-z0-9_.-]*):(.*)$")
ENTRY_KEY = re.compile(r"^  ([A-Za-z0-9][A-Za-z0-9_./-]*):")

# section -> (file, area, what an entry is called, the clause it refines, layer)
SECTIONS = {
    "provenance":  ("01-provenance.md",  "PROV",  "Provenance",  "HAR-PROV-001",  "L2"),
    "verdicts":    ("02-verdicts.md",    "VRD",   "Verdict",     "HAR-VRD-001",   "L2"),
    "bindings":    ("03-bindings.md",    "BIND",  "Binding kind", "HAR-BIND-001", "L3"),
    "classes":     ("04-classes.md",     "CLASS", "Class",       "HAR-CLASS-001", "L2"),
    "roles":       ("05-roles.md",       "ROLE",  "Role",        "HAR-ROLE-001",  "L3"),
    "generators":  ("06-generators.md",  "GEN",   "Generator",   "HAR-GEN-001",   "L3"),
    "stages":      ("07-stages.md",      "STAGE", "Stage",       "STG-STAGE-001", "L3"),
    "stage-notes": ("08-stage-notes.md", "NOTE",  "Stage note",  "STG-MAP-001",   "L2"),
    "artifacts":   ("09-artifacts.md",   "ART",   "Artifact",    "STG-ART-001",   "L3"),
}
TOP_FILE = "00-top.md"
BLOCK = re.compile(
    r"^## (?P<title>.*?) \{#(?P<id>MAN-[A-Z]+-\d+)\}\n"
    r"<!-- ndf: (?P<meta>.*?) -->\n\n.*?"
    r"```text ndf:normative\n(?P<text>.*?)```\n", re.S | re.M)


@dataclass
class Chunk:
    section: str      # "" for a top-level scalar, else the mapping section it sits in
    key: str          # the scalar's key, the section's own name, or the entry's name
    text: str         # verbatim, leading comments included, ending in "\n"

    @property
    def is_section(self) -> bool:
        return self.section == self.key


def split(manifest: str) -> list[Chunk]:
    """`harness.yaml` as chunks whose concatenation is the file, byte for byte.

    A chunk starts at a key line — a top-level key, or a two-space entry key inside
    a mapping section — and takes with it the comment and blank lines just above it
    that sit at the entry's indentation or shallower. A comment indented deeper
    stays with the entry it is inside.
    """
    lines = manifest.splitlines(keepends=True)
    chunks: list[Chunk] = []
    pending: list[str] = []
    current: list[str] | None = None
    section = ""
    for line in lines:
        top = TOP_KEY.match(line)
        entry = ENTRY_KEY.match(line) if section else None
        if top or entry:
            if current is not None:
                chunks[-1].text = "".join(current)
            if top:
                name, value = top.group(1), top.group(2).strip()
                section = name if not value and name in SECTIONS else ""
                chunks.append(Chunk(section, name, ""))
            else:
                chunks.append(Chunk(section, entry.group(1), ""))
            current = pending + [line]
            pending = []
            continue
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        if not stripped.strip() or (stripped.startswith("#") and indent <= 2):
            pending.append(line)
        else:
            if current is None:
                raise SystemExit(f"ndf2manifest: content before the first key: {line!r}")
            current += pending + [line]
            pending = []
    if current is None:
        raise SystemExit("ndf2manifest: harness.yaml has no keys")
    chunks[-1].text = "".join(current + pending)
    return chunks


def where(chunk: Chunk) -> tuple[str, str, str, str, str]:
    """(file, area, heading, refines, layer) for one chunk."""
    if not chunk.section:
        return TOP_FILE, "TOP", f"Top-level `{chunk.key}:`", "STG-MAP-001", "L2"
    file, area, noun, refines, layer = SECTIONS[chunk.section]
    if chunk.is_section:
        return file, "SECT", f"The `{chunk.key}:` section", "STG-MAP-001", "L2"
    return file, area, f"{noun} `{chunk.key}`", refines, layer


@dataclass
class Clause:
    id: str
    title: str
    meta: str
    text: str
    file: str

    @property
    def deprecated(self) -> bool:
        return "status=deprecated" in self.meta


def read_catalogue(root: Path = CATALOGUE) -> list[Clause]:
    out = []
    for path in sorted(root.glob("*.md")):
        for m in BLOCK.finditer(path.read_text()):
            out.append(Clause(m["id"], m["title"], m["meta"], m["text"], path.name))
    return out


def build(root: Path = CATALOGUE) -> str:
    """The manifest the tree states: every live block, in file then clause order."""
    return "".join(c.text for c in read_catalogue(root) if not c.deprecated)


FILE_HEAD = """\
# `harness.yaml` — {what}

{lead} Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.
"""


def render_clause(cid: str, title: str, meta: str, text: str) -> str:
    return (f"## {title} {{#{cid}}}\n<!-- ndf: {meta} -->\n\n"
            f"```text ndf:normative\n{text}```\n")


def absorb(manifest: str, root: Path = CATALOGUE) -> list[str]:
    """Rewrite the catalogue from `manifest`, keeping every ID a name already has."""
    old = read_catalogue(root) if root.is_dir() else []
    by_name: dict[tuple[str, str], Clause] = {}
    numbers: dict[str, int] = {}
    for c in old:
        area = c.id.split("-")[1]
        numbers[area] = max(numbers.get(area, 0), int(c.id.split("-")[2]))
        key = re.search(r"`([^`]+?):?`", c.title)
        by_name[(c.file, key.group(1).rstrip(":") if key else c.title)] = c

    files: dict[str, list[str]] = {}
    seen: set[str] = set()
    notes = []
    for chunk in split(manifest):
        file, area, title, refines, layer = where(chunk)
        hit = by_name.get((file, chunk.key))
        if hit:
            cid = hit.id
        else:
            numbers[area] = numbers.get(area, 0) + 1
            cid = f"MAN-{area}-{numbers[area]:03d}"
            notes.append(f"new  {cid}  {title}")
        seen.add(cid)
        meta = (f"kind=arch layer={layer} status=draft since=0.1 refines={refines} "
                f"derived-from=harness.yaml")
        files.setdefault(file, []).append(render_clause(cid, title, meta, chunk.text))
    for c in old:
        if c.id not in seen:
            meta = c.meta if c.deprecated else c.meta.replace("status=draft", "status=deprecated")
            files.setdefault(c.file, []).append(render_clause(c.id, c.title, meta, c.text))
            if not c.deprecated:
                notes.append(f"gone {c.id}  {c.title} — kept as status=deprecated; confirm it")

    root.mkdir(parents=True, exist_ok=True)
    for file, clauses in files.items():
        section = next((s for s, v in SECTIONS.items() if v[0] == file), "")
        what = f"`{section}:`" if section else "the top-level scalars"
        lead = ("The schema version and title, with the header comment that says what the "
                "manifest is for." if not section else
                f"The `{section}:` block, one clause per entry.")
        (root / file).write_text(FILE_HEAD.format(what=what, lead=lead) + "\n"
                                 + "\n".join(clauses))
    return notes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--absorb", action="store_true")
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    ap.add_argument("--catalogue", type=Path, default=CATALOGUE)
    args = ap.parse_args(argv)

    if args.absorb:
        for note in absorb(args.manifest.read_text(), args.catalogue):
            print(f"ndf2manifest: {note}")
        print(f"ndf2manifest: {args.catalogue} rewritten from {args.manifest}")
        return 0
    built = build(args.catalogue)
    if args.write:
        args.manifest.write_text(built)
        print(f"ndf2manifest: {args.manifest} written from {args.catalogue}")
        return 0
    have = args.manifest.read_text()
    if built == have:
        print(f"ndf2manifest: {args.manifest.name} is what the tree states "
              f"({len(have.splitlines())} lines)")
        return 0
    diff = list(difflib.unified_diff(have.splitlines(keepends=True),
                                     built.splitlines(keepends=True),
                                     "harness.yaml", "built from docs/ndf-harness"))
    sys.stdout.writelines(diff[:60])
    print(f"\nndf2manifest: harness.yaml and docs/ndf-harness disagree. After a YAML edit run "
          f"`scripts/ndf2manifest.py --absorb`; after a clause edit, `--write`.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
