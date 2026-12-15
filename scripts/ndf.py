#!/usr/bin/env python3
"""`ndf` — the NDF linter and query CLI the format specifies and never shipped.

    scripts/ndf.py check                    # every rule; exit 1 on an error,
                                            # 2 when the tree only OWES clauses
    scripts/ndf.py check --strict           # warnings fail too
    scripts/ndf.py check --propose-stubs    # paste-ready clauses for the dangling refs
    scripts/ndf.py coverage                 # what VER-COV-001 asks for, split by gate= rung
    scripts/ndf.py trace PET-001            # the refinement subtree under one clause
    scripts/ndf.py status                    # open questions, grouped by blocked clause
    scripts/ndf.py options                   # kind=option clauses, defaults and ranges
    scripts/ndf.py new-id CUBE               # next free number for a prefix
    scripts/ndf.py diff spec-v0.3..HEAD      # clauses added / modified / superseded

`.agents/skills/ndf-spec/SKILL.md` tabulates seven toolchain functions and then
says *"There is no `ndf` CLI. The agent must emulate these toolchain functions."*
Every `designs/<name>/ndf/ndf.yaml` declares a `lint:` block, and `VER-COV-001` asks
for an `ndf coverage` report. None of it was executable, which is how the tree
acquired a duplicate clause ID and 34 dangling `[[refs]]` (report F11, F16, F21).
This module is that CLI, translated from the skill document rule by rule.

**Stdlib only, and deliberately so** (TODO #8): no PyYAML, no repository imports,
one file, so it can be handed to the upstream project as-is. `ndf.yaml` is read by
`read_manifest` below, a reader for exactly the six keys the linter needs rather
than a YAML implementation.

How the format is read — the convention `scripts/ndf_surface.py` already uses:

    clause     a heading carrying `{#ID}`, its `<!-- ndf: k=v … -->` metadata, and
               the body up to the next heading of any level
    refs       `[[ID]]` or `[[ID | display text]]`
    normative  ```` ```text ndf:normative ```` blocks inside a clause body

That is one anchor stricter than `review/tools/ndfcheck.py`, which pairs metadata
with the nearest *preceding* anchor wherever it appears. Heading-anchored parsing
excludes the `{#ID}` example in `ndf/README.md`, so at 2026-08-21 this counts 346
heading anchors and **345 distinct clause IDs** — one fewer than the anchors,
because `CUBE-ACC-001` is anchored twice (report F16) — where `ndfcheck.py`
counts 346 unique anchors. That script stays frozen as the r4 measurement instrument:
every before/after figure in `reports/report.md` was measured with it, so it must
not be "improved". This one is the linter, and has no obligation to reproduce an
old number — it has severities and real exit codes instead.

**Three severities, because "wrong" and "unwritten" are different findings.**
`error` means what the tree says is wrong and the fix is an edit; `owed` means
the tree does not yet say something the format requires and the fix is a
*clause*; `warning` is advisory. The repository already draws this line one
level up — `.agents/rules/repository.md` on flow stages: *"`MISSING` means the
repository owes this design that stage; `n/a` means it does not, and the
difference is what keeps the gap list honest."* Collapsing the two here is what
made a `spec` stage report "30 errors" for a tree with one wrong
reference and twenty-nine unwritten clauses, which reads as thirty broken things
and is not what a reader should take from it.

The split is not cosmetic: it decides the gate. `scripts/ndf-check.sh --strict`
FAILs on an error and records PARTIAL on a tree that is only owed clauses — the
same distinction `flow.sh` already makes for `lec`, `pnr` and `signoff`, where a
stage that answered part of its question is neither green nor a finding.

Rules, and where each comes from:

    duplicate-id        error    SKILL agent-as-linter · no two clauses share {#ID}
    dangling-ref        error/   SKILL · every [[ID]] resolves — severity comes
                        owed     from classify_dangling's verdict, see below
    comment-tombstone   warning  clause retirements written as HTML comments
    edge-target         error/   SKILL §4.1 · every typed-edge target exists;
                        owed     an unresolved target is classified like a [[ref]]
    metadata-schema     error    SKILL §4 tables · known keys, legal values
    id-prefix           error    ndf.yaml id-prefixes · the prefix is registered
    keyword-discipline  error    SKILL · req/constraint/verif carry RFC-2119;
                                 info carries neither MUST nor SHALL
    ban-words           error    ndf.yaml lint.ban-words · in level=must clauses
    layer-refines       owed     SKILL · L2→L1, L1→L0, L3 verif carries verifies=;
                                 a missing edge needs a clause authored, never an
                                 edit — which is why it is owed and not an error
    author-required     error    SKILL · kind=decision and kind=question need author=
    derived-from        warning  multi-base path resolution (see below)
    glossary-drift      warning  advisory heuristic — read its own docstring
    due-care            warning  needs --base · since= moved, or a clause newly
                                 marked deprecated / superseded-by=
    objective           error/   FMT-OBJ-001 · a kind=objective clause's rates=
                        warning  and reference= are well formed, one per tree;
                                 a tree that caps area and states a power
                                 figure with no objective is warned

**Dangling refs are classified, not merely counted** (TODO #8's other half). A
count says the tree is broken; a class says what the fix is:

    untracked   the anchor is on disk, in a file git does not track → `git add`
    malformed   the target is not an ID — a prefix ndf.yaml does not register
    retired     the clause was retired: `{#ID}` is in git history, or `cube.md`
                retires it in an HTML comment → write the tombstone
    reserved    every reference comes from a kind=question clause: a question
                naming the clause it wants to exist → write a level=tbd placeholder
    typo        within one edit of a live ID → correct the reference
    unknown     none of the above

`--propose-stubs` prints the paste-ready clause for each class, with the successor
and the prose lifted out of the comment where there is one.

On this tree: **20 retired, 1 reserved**, and TODO #8's design note is right —
these are retired-but-referenceable IDs. Where the note is worth sharpening is
*why* the format cannot express them, and the answer is one heading in
`20-behavior/cube.md`. "Deprecated v4 clauses (superseded by v5)" says the v4
clauses "are kept for traceability", and underneath it are twenty-one HTML
comments doing the keeping:

    <!-- CUBE-ISQ-001: ISQ 32-entry → superseded by CUBE-IQ-001. Q-045 -->

A complete supersession trail, successors included, written by hand in a place no
tool can read — because `status=superseded-by=` needs a clause to attach to, and
these IDs were retired at the *design* level before anyone projected them into
clauses. There was never a clause to mark. `git log -S` finds nothing for any of
them; the comment block finds all twenty. The `comment-tombstone` rule reads that
trail, and `open/Q-058.md` asks for the mechanism it is standing in for.

**`derived-from=` resolution is multi-base, and this is load-bearing.** Those
paths are written relative to one of several bases (repository root,
`designs/<name>/`, the NDF root, or the clause file's own directory), not
consistently to the clause file. Resolving against the clause file alone reports
33 unresolved targets, an artifact of the resolver; a target counts as unresolved
only when *no* base resolves it. This is the method correction in the report's
Reproducibility section — do not simplify it back to a single base.

TODO #8 owns this file. Wiring it into `scripts/flow.sh`'s `spec` stage and into
`pre-commit`, and shipping `scripts/ndf-check.sh` around it, is TODO #33.
"""
from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

DESIGNS_REL = "designs"
DEFAULT_DESIGN = "fir"
# The tree every rule and query reads. A module global because `load`,
# `Finding.render` and four of the commands all reach for it; `--design` rebinds
# it once in `main` (TODO #45) so a sibling tree under `designs/` can be linted
# with the same rules. Nothing else writes it, and the default is unchanged.
NDF_REL = f"{DESIGNS_REL}/{DEFAULT_DESIGN}/ndf"


def set_design(design: str) -> str:
    """Point the linter at `designs/<design>/ndf`, or at an explicit path.

    A value containing `/` is taken as a repository-relative path to the tree
    itself, so `--design designs/cva6-ara/ndf` and `--design cva6-ara` are the
    same request. Returns the path it settled on, for the caller to report.
    """
    global NDF_REL
    NDF_REL = design.strip("/") if "/" in design else f"{DESIGNS_REL}/{design}/ndf"
    return NDF_REL


def known_designs(root: Path | None = None) -> list[str]:
    """Every `designs/*/ndf/` that carries a manifest — what `--design` accepts.

    A manifest is the marker rather than the directory alone: a tree with no
    `ndf.yaml` lints, but with the manifest rules switched off, so it is not
    something to offer as a suggestion.

    Tracked manifests only, the way `scripts/design.py` enumerates designs (its
    `tracked_designs` is the one reader of that): a design that is a clone of
    its own repository is in the user's checkout and in no worktree, so a list
    read off the disk gave one commit two answers. `--design <name>` still
    lints such a tree; it is only never listed.
    """
    import importlib.util
    module = sys.modules.get("design_manifest")
    if module is None:
        script = REPO_ROOT / "scripts" / "design.py"
        spec = importlib.util.spec_from_file_location("design_manifest", script)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return module.tracked_designs(root, "ndf/ndf.yaml")

ERROR = "error"
# `owed` sits between them: the tree is not wrong, it is incomplete. A finding is
# owed when clearing it means *authoring* — a clause that does not exist yet, a
# tombstone for a retired ID, a refinement edge whose parent intent nobody has
# written. An error is something already written that says the wrong thing, and
# the difference is whether a reader should reach for the editor or for the
# `ndf-spec` skill. SEVERITY_ORDER is the reporting order, worst first.
OWED = "owed"
WARNING = "warning"
SEVERITY_ORDER = (ERROR, OWED, WARNING)

# Which classify_dangling verdicts are owed rather than wrong. `retired` wants a
# tombstone clause and `reserved` wants the level=tbd placeholder the question
# names — both are clauses nobody has written. The other four are errors because
# the fix is determined by what is already on disk: `git add` the file, correct
# the prefix, correct the reference. See classify_dangling for the verdicts.
OWED_VERDICTS = frozenset({"retired", "reserved"})


def severity_of_verdict(verdict: str) -> str:
    """ERROR or OWED for a classify_dangling verdict — the one place that maps it."""
    return OWED if verdict in OWED_VERDICTS else ERROR

# ---------------------------------------------------------------- the format

HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$", re.M)
ANCHOR = re.compile(r"\{#([A-Za-z0-9][A-Za-z0-9._-]*)\}")
META = re.compile(r"<!--\s*ndf:(.*?)-->", re.S)
META_KV = re.compile(r"([a-z][a-z-]*)=(\S+)")
WIKI = re.compile(r"\[\[([^\]|]+?)(?:\s*\|[^\]]*)?\]\]")
# `20-behavior/cube.md` retires twenty-one v4 clauses in HTML comments, under the
# heading "Deprecated clause anchors (for Q-*/D-* cross-reference resolution)":
#     <!-- CUBE-ISQ-001: ISQ 32-entry → superseded by CUBE-IQ-001. Q-045 -->
# That is a supersession trail written by hand because the format has nowhere to
# put one, and it is invisible to every tool — see `open/Q-058.md`. Reading it is
# what turns "34 dangling refs" into "twenty-one clauses were retired on purpose".
TOMBSTONE = re.compile(
    r"<!--\s*([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+-\d+)\s*:\s*(.*?)\s*-->", re.S)
SUCCESSOR = re.compile(r"superseded by\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+-\d+)")
NORMATIVE = re.compile(r"```text\s+ndf:normative\n(.*?)```", re.S)
FENCE = re.compile(r"```.*?```", re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
TBD_MARK = re.compile(r"⟨TBD[^⟩]*⟩")
DSE_MARK = re.compile(r"⟨DSE[^⟩]*⟩")

# SKILL.md §4 metadata tables. `status` is special-cased: `superseded-by=ID`
# carries its target inside the value, which is why it is not a plain enum.
KINDS = {"req", "arch", "def", "info", "decision", "question", "verif",
         "constraint", "option", "objective"}
LEVELS = {"must", "should", "may", "tbd"}
# The rung of designs/NDF.md § Authority that owns the fact a clause states.
AUTHORITIES = {"architecture", "microarchitecture", "reference"}
STATUSES = {"draft", "stable", "deprecated"}
QUESTION_STATUSES = {"open", "resolved", "closed"}
SUPERSEDED = re.compile(r"^superseded-by=([A-Za-z0-9][A-Za-z0-9._-]*)$")
META_KEYS = {
    "kind", "level", "layer", "status", "since", "author", "date", "model",
    # names the performance model, never the golden one (TODO #147)
    "perf-model",
    "origin", "origin-status", "authority", "unit", "default", "explore",
    # on kind=objective: the exchange rates and the run they are scored from
    "rates", "reference",
    # on kind=verif: the rung of the strongest check that discharges it today,
    # one of the strength ladder's rungs (see `ladder`)
    "gate",
    # edge keys — validated as ID lists by edge-target
    "refines", "depends-on", "conflicts-with", "verifies", "derived-from",
    "affects", "blocks", "couples-with",
    # --- NDF format 0.2 ---
    "modality", "refinement", "domain", "superseded-by",
    # Cross-project contract edges. Their targets are `ndf://project/ID`
    # identities in a LOCKED dependency graph, not clauses of this tree, so
    # they are known keys here and deliberately not in EDGE_KEYS: resolving
    # them is the pinned NDF compiler's job, against `ndf.lock`, and a rule
    # here that tried would report every one of them as dangling.
    "conforms-to", "tracks", "expected",
}

# Two dialects, one vocabulary. A tree whose design is maintained upstream on
# NDF format 0.2 is written in 0.2 — the spellings the format itself defines
# (normative_language.md §4, and the compiler's NodeKind / LifecycleStatus
# enums) — so that its clauses diff against their upstream twins without a
# translation step; a tree with no such upstream keeps the short forms this
# file grew up with. Rather than teach every rule both, `_canonicalise` folds
# a 0.2 block into the short forms below, once, at parse time, so a rule reads
# `level=` and gets an answer whichever spelling the file on disk used. A value
# in NEITHER dialect is passed through untouched, so `metadata-schema` still
# reports it verbatim.
DIALECT_KEYS = {"modality": "level", "refinement": "layer"}
DIALECT_KINDS = {"requirement": "req", "definition": "def",
                 "architecture": "arch", "verification": "verif",
                 "information": "info"}
DIALECT_STATUSES = {"active": "stable"}
EDGE_KEYS = ("refines", "depends-on", "conflicts-with", "verifies", "affects",
             "blocks", "couples-with")

# RFC-2119. MUST NOT / SHOULD NOT are covered by MUST / SHOULD.
RFC2119 = re.compile(r"\b(MUST|SHOULD|MAY|SHALL|REQUIRED|OPTIONAL)\b")
NON_NORMATIVE_BAN = re.compile(r"\b(MUST|SHALL)\b")

# Clauses whose kind makes RFC-2119 keywords mandatory, and the one whose kind
# forbids them. `def` sits between: definitions may be normative or not.
NORMATIVE_KINDS = {"req", "constraint", "verif", "objective"}
NON_NORMATIVE_KINDS = {"info"}


class NdfError(Exception):
    """The tree cannot be read at all — not a lint finding."""


@dataclass
class Clause:
    id: str
    path: str
    line: int
    level_heading: int
    title: str
    meta: dict[str, str]
    body: str
    blocks: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return self.meta.get("kind", "")

    @property
    def prefix(self) -> str:
        """`CUBE-ACC-001` → `CUBE`; `Q-047` → `Q`; `D-0025` → `D`."""
        return self.id.split("-", 1)[0]

    def edge(self, key: str) -> list[str]:
        raw = self.meta.get(key, "")
        return [one.strip() for one in raw.split(",") if one.strip()]

    @property
    def prose(self) -> str:
        """The body with fenced and inline code removed — what the prose rules read."""
        return INLINE_CODE.sub(" ", FENCE.sub(" ", self.body))

    @property
    def normative_prose(self) -> str:
        """`prose`, plus the contents of any ```` ```text ndf:normative ```` block.

        Those blocks *are* normative text — `CUBE-BANK-001` writes its port counts
        in one — so a MUST inside one has to count for `keyword-discipline`. They
        stay out of `prose` because `ban-words` reads that, and a block full of
        identifiers is not prose.
        """
        return self.prose + "\n" + "\n".join(self.blocks)


@dataclass
class Ref:
    """One `[[ID]]` occurrence, and the clause it was written inside."""
    target: str
    path: str
    line: int
    source: str  # the enclosing clause id, or "" for prose outside any clause


@dataclass
class Tombstone:
    """A clause retirement declared in an HTML comment instead of in the format."""
    id: str
    path: str
    line: int
    note: str
    successor: str = ""


@dataclass
class Finding:
    rule: str
    severity: str
    message: str
    path: str = ""
    line: int = 0
    clause: str = ""

    def render(self) -> str:
        where = self.path or NDF_REL
        if self.line:
            where = f"{where}:{self.line}"
        head = f"{where}: {self.severity}[{self.rule}]"
        if self.clause:
            head += f" {self.clause}:"
        return f"{head} {self.message}"


@dataclass
class Manifest:
    """The six `ndf.yaml` keys the linter needs, and nothing else."""
    id_prefixes: set[str] = field(default_factory=set)
    layers: list[str] = field(default_factory=list)
    edges: set[str] = field(default_factory=set)
    ban_words: list[str] = field(default_factory=list)
    require_keyword_in_req: bool = True
    group_of_prefix: dict[str, str] = field(default_factory=dict)


@dataclass
class Tree:
    clauses: list[Clause]          # every definition, duplicates included
    refs: list[Ref]
    files: list[str]
    manifest: Manifest
    root: Path | None              # None when loaded from a git ref
    rev: str = ""
    tombstones: dict[str, Tombstone] = field(default_factory=dict)
    untracked: dict[str, Clause] = field(default_factory=dict)
    """`{#ID}` → the clause, for anchors that sit in a file git does not track.

    Not part of the tree — `load()` reads tracked files only, and every rule
    still runs over `clauses` alone. This is here so `dangling-ref` can say
    *the file you defined this in is untracked* instead of guessing at a
    retirement that never happened. Empty when loaded from a git ref, where
    the question cannot arise.
    """

    @property
    def by_id(self) -> dict[str, Clause]:
        """First definition wins, so a duplicate ID does not stop the other rules."""
        out: dict[str, Clause] = {}
        for clause in self.clauses:
            out.setdefault(clause.id, clause)
        return out


# ---------------------------------------------------------------- the manifest

def read_manifest(text: str) -> Manifest:
    """Read `ndf.yaml`'s `id-prefixes`, `layers`, `edges`, `lint` and `groups`.

    A reader for this file's shape, not a YAML implementation: two-space nesting,
    `- item  # comment` lists, `key: value` scalars, and `[a, b]` flow sequences.
    That is the whole grammar `ndf.yaml` uses, and keeping it to that is what lets
    the linter stay dependency-free (TODO #8). Anything unrecognised is ignored
    rather than guessed at — a manifest key this reader cannot see becomes a rule
    that does not fire, never a wrong finding.
    """
    manifest = Manifest()
    section: str | None = None
    group: str | None = None

    def strip_comment(value: str) -> str:
        # `- CHR      # charter / intent` — the comment is not part of the value.
        return value.split("#", 1)[0].strip() if "#" in value else value.strip()

    def flow_list(value: str) -> list[str]:
        inner = value.strip().lstrip("[").rstrip("]")
        return [one.strip().strip("'\"") for one in inner.split(",") if one.strip()]

    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        line = raw.strip()

        if indent == 0:
            section = line.split(":", 1)[0] if ":" in line else None
            group = None
            continue

        if section == "id-prefixes" and line.startswith("- "):
            manifest.id_prefixes.add(strip_comment(line[2:]))
        elif section == "edges" and line.startswith("- "):
            manifest.edges.add(strip_comment(line[2:]))
        elif section == "layers" and ":" in line:
            manifest.layers.append(line.split(":", 1)[0].strip())
        elif section == "lint" and ":" in line:
            key, _, value = line.partition(":")
            key, value = key.strip(), strip_comment(value)
            if key == "ban-words":
                manifest.ban_words = flow_list(value)
            elif key == "require-keyword-in-req":
                manifest.require_keyword_in_req = value.lower() not in ("false", "no", "0")
        elif section == "groups":
            if indent == 2 and line.endswith(":"):
                group = line[:-1].strip()
            elif group and line.startswith("prefixes:"):
                for prefix in flow_list(line.split(":", 1)[1]):
                    manifest.group_of_prefix[prefix] = group

    return manifest


# ---------------------------------------------------------------- loading

def _canonicalise(meta: dict[str, str]) -> dict[str, str]:
    """Fold an NDF 0.2 metadata block into the short forms the rules read.

    The 0.2 key keeps its place beside the short one rather than being renamed
    away, so `metadata-schema`'s unknown-key check still sees what the file
    actually wrote and a repair message can name it.

    `status=superseded superseded-by=ID` is the one that is not a rename: 0.2
    splits into two keys what this file has always read as one value, and the
    packed form is what `SUPERSEDED` matches. Folding it back here keeps the
    supersession rules reading one shape.
    """
    for foreign, local in DIALECT_KEYS.items():
        if foreign in meta and local not in meta:
            meta[local] = meta[foreign]
    kind = meta.get("kind")
    if kind in DIALECT_KINDS:
        meta["kind"] = DIALECT_KINDS[kind]
    status = meta.get("status")
    if status in DIALECT_STATUSES:
        meta["status"] = DIALECT_STATUSES[status]
    if meta.get("status") == "superseded" and "superseded-by" in meta:
        meta["status"] = f"superseded-by={meta['superseded-by']}"
    return meta


def _parse_file(path: str, text: str) -> tuple[list[Clause], list[Ref], list[Tombstone]]:
    """Split one markdown file into clauses, and collect every `[[ref]]` in it.

    A ref is attributed to the clause whose body it falls in — which is what
    lets `dangling-ref` say *"only questions reference this id"* and classify it
    as reserved rather than broken.

    **A clause body runs to the next heading that either carries an anchor or is
    no deeper than the clause's own**, so an unanchored subsection stays inside
    the clause that owns it. `scripts/ndf_surface.py` stops at the next heading of
    any level, which is safe for the value extraction it does and wrong here:
    `open/Q-040.md` puts its `[[refs]]` under an unanchored `### Affected clauses`,
    and stopping early orphans them from the question that wrote them — which is
    exactly the attribution `dangling-ref`'s `reserved` class depends on.
    """
    line_of = _line_indexer(text)
    # A `#` line inside a fenced block is not a heading — it is a shell or YAML
    # comment, and markdown never reads it as one. `docs/ndf-harness`'s catalogue
    # quotes `harness.yaml` verbatim, and before this its comments ended the clause
    # that held them and orphaned the block.
    fenced = [(m.start(), m.end()) for m in FENCE.finditer(text)]
    headings = [h for h in HEADING.finditer(text)
                if not any(lo <= h.start() < hi for lo, hi in fenced)]
    clauses: list[Clause] = []
    spans: list[tuple[int, int, str]] = []

    for index, heading in enumerate(headings):
        anchor = ANCHOR.search(heading.group(2))
        if anchor is None:
            continue
        depth = len(heading.group(1))
        start = heading.end()
        end = len(text)
        for following in headings[index + 1:]:
            if len(following.group(1)) <= depth or ANCHOR.search(following.group(2)):
                end = following.start()
                break
        body = text[start:end]
        metadata = META.search(body)
        meta = _canonicalise(dict(META_KV.findall(metadata.group(1)))) if metadata else {}
        if metadata:
            body = body[metadata.end():]
        clauses.append(Clause(
            id=anchor.group(1),
            path=path,
            line=line_of(heading.start()),
            level_heading=len(heading.group(1)),
            title=ANCHOR.sub("", heading.group(2)).strip(),
            meta=meta,
            body=body.strip(),
            blocks=NORMATIVE.findall(body),
        ))
        spans.append((start, end, anchor.group(1)))

    # A `[[ref]]` inside an inline code span is a literal example of the syntax,
    # not a cross-reference: `ndf/README.md`'s Conventions list writes `[[ID]]`
    # that way and means the notation, not a clause. Fenced blocks are *not*
    # masked — `20-behavior/gmov.md` writes five real cross-references inside its
    # ASCII pipeline diagram, and those are edges like any other.
    literal = [(m.start(), m.end()) for m in INLINE_CODE.finditer(text)]
    refs = []
    for match in WIKI.finditer(text):
        if any(lo <= match.start() < hi for lo, hi in literal):
            continue
        source = next((cid for lo, hi, cid in spans if lo <= match.start() < hi), "")
        refs.append(Ref(match.group(1).strip(), path, line_of(match.start()), source))

    # Fenced blocks are masked here, unlike for refs: `open/Q-058.md` quotes three
    # of cube.md's retirement comments as an example of the problem, and a quoted
    # example is not a retirement.
    quoted = [(m.start(), m.end()) for m in FENCE.finditer(text)]
    tombstones = []
    for match in TOMBSTONE.finditer(text):
        if any(lo <= match.start() < hi for lo, hi in quoted):
            continue
        note = " ".join(match.group(2).split())
        successor = SUCCESSOR.search(note)
        tombstones.append(Tombstone(
            id=match.group(1), path=path, line=line_of(match.start()), note=note,
            successor=successor.group(1) if successor else ""))
    return clauses, refs, tombstones


def _line_indexer(text: str):
    starts = [0] + [m.end() for m in re.finditer(r"\n", text)]

    def line_of(offset: int) -> int:
        low, high = 0, len(starts) - 1
        while low < high:
            mid = (low + high + 1) // 2
            if starts[mid] <= offset:
                low = mid
            else:
                high = mid - 1
        return low + 1

    return line_of


def _git(*args: str) -> str:
    result = subprocess.run(["git", "-C", str(REPO_ROOT), *args],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise NdfError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def _owner_repo(path: Path) -> Path | None:
    """The git repository that tracks `path` — not necessarily this one.

    A design may sit under `designs/` as a clone of its own rather than a tree
    this repository carries: its history belongs to that repository and is
    pushed there, so `git ls-files` run *here* cannot see one file of it and the
    whole tree would read as untracked — every clause stranded, every reference
    dangling, on a tree that is fully committed where it lives. Asking the path
    which repository owns it is what makes `tracked` mean one thing for every
    design, which is what `--design` promises.
    """
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        return None
    return Path(result.stdout.strip())


def _ls_files(base: Path, rel: str, *flags: str) -> list[str]:
    """`git ls-files` over `rel`, run in whichever repository owns it.

    Paths come back relative to `base` whoever answered, because every caller
    reads them as `base / path` and prints them as the location of a finding.
    """
    owner = _owner_repo(base / rel)
    if owner is None:
        return []
    inner = os.path.relpath(base / rel, owner)
    result = subprocess.run(["git", "-C", str(owner), "ls-files", *flags, "--", inner],
                            capture_output=True, text=True)
    if result.returncode != 0:
        return []
    prefix = os.path.relpath(owner, base)
    return [line if prefix == "." else os.path.normpath(f"{prefix}/{line}")
            for line in result.stdout.split("\n") if line]


def load(root: Path | None = None, rev: str = "") -> Tree:
    """The tree, from the working copy (tracked files) or from a git ref.

    Tracked files only, via `git ls-files` / `git ls-tree`: an untracked clause
    file is invisible by construction, the same contract `review/tools/` states.
    Pass `--root` for a worktree at another commit if you would rather not.

    Tracked *by the repository that owns the tree*, which is not always this one
    — see `_owner_repo`. The rule is about whether a clause is committed, never
    about which history it was committed to.

    Invisible to the *rules*, that is. The anchors in an untracked file are still
    collected, into `Tree.untracked`, because "invisible" and "silently
    misdiagnosed" are not the same contract: a reference to a clause whose only
    definition is one `git add` away used to be reported as a retirement, which
    is the one thing it is not. Nothing else reads that map.
    """
    if rev:
        listing = _git("ls-tree", "-r", "--name-only", rev, "--", NDF_REL)
        files = sorted(p for p in listing.split("\n") if p.endswith(".md"))
        read = lambda path: _git("show", f"{rev}:{path}")  # noqa: E731
        base = None
    else:
        base = (root or REPO_ROOT).resolve()
        files = sorted(p for p in _ls_files(base, NDF_REL) if p.endswith(".md"))
        read = lambda path: (base / path).read_text(encoding="utf-8", errors="replace")  # noqa: E731

    if not files:
        available = ", ".join(known_designs(root)) or "none"
        raise NdfError(f"no tracked markdown under {NDF_REL}"
                       f"{f' at {rev}' if rev else ''} — wrong root, or the "
                       f"tree is untracked. Designs with a manifest: {available}")

    clauses: list[Clause] = []
    refs: list[Ref] = []
    tombstones: dict[str, Tombstone] = {}
    manifest = Manifest()
    for path in files:
        file_clauses, file_refs, file_tombstones = _parse_file(path, read(path))
        clauses.extend(file_clauses)
        refs.extend(file_refs)
        for tombstone in file_tombstones:
            tombstones.setdefault(tombstone.id, tombstone)
    try:
        manifest = read_manifest(read(f"{NDF_REL}/ndf.yaml"))
    except (OSError, NdfError):
        pass  # a tree without a manifest still lints, minus the manifest rules

    untracked: dict[str, Clause] = {}
    if base is not None:
        for path in _untracked_markdown(base):
            for clause in _parse_file(path, read(path))[0]:
                untracked.setdefault(clause.id, clause)

    return Tree(clauses=clauses, refs=refs, files=files, manifest=manifest,
                root=base, rev=rev, tombstones=tombstones, untracked=untracked)


# ---------------------------------------------------------------- the strength ladder

# `gate=` on a verif clause is valued from one scale, and the scale is a clause:
# the harness tree's strength ladder, which also ranks the stages that clear a
# freedom (`scripts/freedoms.py`). It is read out of that clause each time, by
# this one reader, so no script carries a second copy of the rungs.
LADDER_TREE = "docs/ndf-harness"
LADDER_CLAUSE = "HAR-FREE-002"
NO_STAGE = "—"
_LADDERS: dict[tuple[str, str], list[tuple[str, list[str], str]]] = {}


def ladder(root: Path | None = None, rev: str = "") -> list[tuple[str, list[str], str]]:
    """[(rung, the stages that provide it, the note)], strongest first, from HAR-FREE-002.

    Read from the working copy under `root`, or at `rev`, the same way `load`
    reads a tree. Empty when the clause is not there, which is the case for this
    file handed to a repository without the harness tree: `gate=` values are
    then reported as unchecked rather than wrong.
    """
    key = (str(root or REPO_ROOT), rev)
    if key in _LADDERS:
        return _LADDERS[key]
    if rev:
        listing = _git("ls-tree", "-r", "--name-only", rev, "--", LADDER_TREE)
        files = sorted(p for p in listing.split("\n") if p.endswith(".md"))
        read = lambda path: _git("show", f"{rev}:{path}")  # noqa: E731
    else:
        base = (root or REPO_ROOT).resolve()
        where = base / LADDER_TREE
        files = (sorted(str(p.relative_to(base)) for p in where.rglob("*.md"))
                 if where.is_dir() else [])
        read = lambda path: (base / path).read_text(encoding="utf-8", errors="replace")  # noqa: E731
    rungs: list[tuple[str, list[str], str]] = []
    for path in files:
        for clause in _parse_file(path, read(path))[0]:
            if clause.id != LADDER_CLAUSE or not clause.blocks:
                continue
            for line in clause.blocks[0].splitlines():
                if not line.strip():
                    continue
                rung, _, rest = line.strip().partition(" ")
                rest = rest.strip()
                if rest.startswith(NO_STAGE):
                    rungs.append((rung, [], rest[len(NO_STAGE):].strip()))
                else:
                    rungs.append((rung, rest.split(), ""))
            break
        if rungs:
            break
    _LADDERS[key] = rungs
    return rungs


def _untracked_markdown(base: Path) -> list[str]:
    """The `.md` files under `NDF_REL` that git does not track, working copy only.

    `--exclude-standard` so an ignored file stays ignored: the point is the file a
    person wrote and has not added yet, not build output that happens to land here.
    """
    return sorted(p for p in _ls_files(base, NDF_REL, "--others", "--exclude-standard")
                  if p.endswith(".md"))


# ---------------------------------------------------------------- rules

def rule_duplicate_id(tree: Tree) -> list[Finding]:
    """No two clauses share the same `{#ID}` (SKILL agent-as-linter)."""
    seen: dict[str, list[Clause]] = defaultdict(list)
    for clause in tree.clauses:
        seen[clause.id].append(clause)
    out = []
    for cid, group in sorted(seen.items()):
        if len(group) < 2:
            continue
        first, *rest = group
        for clause in rest:
            out.append(Finding(
                "duplicate-id", ERROR,
                f"already defined at {first.path}:{first.line} "
                f"({len(group)} definitions) — one of them needs a new ID",
                clause.path, clause.line, cid))
    return out


def classify_dangling(tree: Tree, use_history: bool = True) -> dict[str, dict]:
    """Group the dangling `[[refs]]` by *why* they dangle. See the module docstring.

    Precedence is untracked → malformed → retired → reserved → typo → unknown.
    `untracked` is first because it is the only verdict that is not an inference:
    the anchor is *there*, in a file on disk, and every other class is a guess
    about why it is not. An ID whose prefix is not even registered is not worth a
    history probe; a target that was retired wants a tombstone whatever else is
    true of it; and `reserved` outranks `typo` because a near-match is weak
    evidence next to a question that names the clause on purpose. `CUBE-ISQ-001`
    is the case that settles the tail of the order — it is one edit from the live
    `CUBE-IQ-001`, and `cube.md` says why that is not a typo: "CUBE-ISQ-001: ISQ
    32-entry → superseded by CUBE-IQ-001". The near match is still reported, as a
    hint on the verdict.

    The case that settles the head of it is rv32i's `spec` stage on 2026-09-07:
    `50-verification/model.md` was written but not added, so its four anchors were
    invisible while `acceptance.md`, tracked, referenced all four. The stage went
    red with "an anchor with this ID exists in git history and no longer does" —
    a sentence in which every clause is false — and `git add` with no edit to any
    file took it green. Four errors, and not one of them was about the NDF.

    `retired` has two kinds of evidence and prefers the better one. `git log -S`
    finds an anchor that used to be in the tree; `TOMBSTONE` finds a retirement
    the author wrote in an HTML comment because the format had nowhere else to put
    it. On this tree the second is what fires — every one of these IDs was retired
    at the design level before it was ever projected into a clause, so history has
    nothing to say and the comment block has everything.
    """
    live = tree.by_id
    by_target: dict[str, list[Ref]] = defaultdict(list)
    for ref in tree.refs:
        if ref.target not in live:
            by_target[ref.target].append(ref)

    kind_of = {cid: clause.kind for cid, clause in live.items()}
    # Sources come from the combined index, not from `occurrences`: a target that
    # a question links AND a decision points an `affects=` at is not reserved, and
    # only the index can see the second half of that.
    sources_of = reference_sources(tree)
    out: dict[str, dict] = {}
    for target, occurrences in sorted(by_target.items()):
        verdict, detail = classify_target(
            tree, target, sources_of.get(target, []),
            use_history=use_history, kind_of=kind_of)
        out[target] = {"verdict": verdict, "detail": detail,
                       "occurrences": occurrences,
                       "tombstone": tree.tombstones.get(target),
                       "untracked": tree.untracked.get(target)}
    return out


def reference_sources(tree: Tree) -> dict[str, list[str]]:
    """Every clause that names each unresolved ID — `[[refs]]` AND typed edges.

    The `reserved` verdict is the claim that *only questions* ask for an ID, and
    that has to hold over every way of asking. Counting `[[refs]]` alone made it
    depend on syntax: an `affects=X` from a decision left X looking as though
    nothing but a question wanted it, and the same ID would have been classified
    two ways depending on which rule was looking. This index is what both rules
    classify against, so a target has exactly one verdict per tree.
    """
    live = tree.by_id
    out: dict[str, list[str]] = defaultdict(list)
    for ref in tree.refs:
        if ref.target not in live:
            out[ref.target].append(ref.source)
    for clause in tree.clauses:
        for key in EDGE_KEYS:
            for target in clause.edge(key):
                if target not in live:
                    out[target].append(clause.id)
    return out


def classify_target(tree: Tree, target: str, sources: list[str], *,
                    use_history: bool = True,
                    kind_of: dict[str, str] | None = None) -> tuple[str, str]:
    """Why one ID does not resolve — the single place a verdict is decided.

    `classify_dangling` calls it for every dangling `[[ref]]`; `rule_edge_target`
    calls it for an unresolved `affects=` / `refines=` / `verifies=` target. They
    share it so that a typed edge and a wiki ref pointing at the same missing ID
    get the same verdict, and therefore the same severity. They did not before:
    an `affects=` at a reserved clause was a hard error while `[[the same ID]]`
    was owed, which made the gate's answer depend on which syntax the author had
    reached for rather than on what was missing.

    `sources` are the clause IDs doing the referencing — the `reserved` verdict
    is a statement about them (only questions ask for it), not about the target.
    """
    live = tree.by_id
    prefixes = tree.manifest.id_prefixes
    if kind_of is None:
        kind_of = {cid: clause.kind for cid, clause in live.items()}
    near = difflib.get_close_matches(target, live, n=1, cutoff=0.9)
    hint = f"; nearest live ID is {near[0]}" if near else ""
    tombstone = tree.tombstones.get(target)
    stranded = tree.untracked.get(target)
    if stranded is not None:
        return "untracked", (
            f"defined at {stranded.path}:{stranded.line}, in a file git "
            f"does not track — the linter reads tracked files only, so "
            f"`git add {stranded.path}` is the whole fix")
    if prefixes and target.split("-", 1)[0] not in prefixes:
        return "malformed", (
            f"prefix {target.split('-', 1)[0]!r} is not in ndf.yaml id-prefixes")
    if tombstone is not None:
        return "retired", (f"retired in an HTML comment at {tombstone.path}:"
                           f"{tombstone.line} — {tombstone.note}")
    if use_history and _ever_existed(tree, target):
        return "retired", (
            "an anchor with this ID exists in git history and no longer does" + hint)
    if sources and all(kind_of.get(s) == "question" for s in sources):
        questions = sorted(set(sources))
        return "reserved", ("only questions reference it: "
                            + ", ".join(questions[:4])
                            + (" …" if len(questions) > 4 else "") + hint)
    if near:
        return "typo", f"within one edit of {near[0]}"
    return "unknown", "never defined, never in history, no near match"


def _ever_existed(tree: Tree, clause_id: str) -> bool:
    """Did `{#ID}` ever exist under this design's `ndf/`? `git log -S` knows.

    Whichever repository holds that history. A design that is its own clone
    keeps its own, and asking this one would answer `never` for every clause
    such a tree has ever retired — turning `retired` into `unknown`, which is
    the one verdict a reader cannot act on.
    """
    if tree.root is None and not tree.rev:
        return False
    if tree.rev:
        owner, inner = REPO_ROOT, NDF_REL
    else:
        base = tree.root or REPO_ROOT
        found = _owner_repo(base / NDF_REL)
        if found is None:
            return False
        owner, inner = found, os.path.relpath(base / NDF_REL, found)
    result = subprocess.run(
        ["git", "-C", str(owner), "log", "-S", f"{{#{clause_id}}}", "--all",
         "--format=%H", "--", inner], capture_output=True, text=True)
    return result.returncode == 0 and bool(result.stdout.strip())


def rule_dangling_ref(tree: Tree, use_history: bool = True) -> list[Finding]:
    """Every `[[ID]]` resolves to a clause that exists (SKILL agent-as-linter)."""
    out = []
    for target, info in classify_dangling(tree, use_history).items():
        # The verdict already says whether the fix is an edit or a clause, so the
        # severity is read off it rather than decided a second time here. A
        # `reserved` target is the question naming the clause it wants written;
        # calling that an error told a reader the tree was broken when what it
        # was, was incomplete.
        for ref in info["occurrences"]:
            out.append(Finding(
                "dangling-ref", severity_of_verdict(info["verdict"]),
                f"[[{target}]] resolves to nothing — {info['verdict']}: "
                f"{info['detail']}",
                ref.path, ref.line, ref.source or "(prose)"))
    return out


def rule_comment_tombstone(tree: Tree) -> list[Finding]:
    """Clause retirements written as HTML comments instead of as clauses.

    `20-behavior/cube.md` retires twenty-one v4 CUBE clauses this way, each line
    naming the successor: *"CUBE-ISQ-001: ISQ 32-entry → superseded by
    CUBE-IQ-001. Q-045"*. The heading above them says the clauses are "kept for
    traceability", and they are not kept — they are described in a comment, which
    means `[[CUBE-ISQ-001]]` still dangles, `ndf trace` cannot see the
    supersession, and `ndf diff` cannot report it.

    This is not sloppiness, it is the format's gap: `status=superseded-by=` needs
    a clause to attach to, and these IDs were retired at the *design* level before
    anyone projected them into clauses, so there was never a clause to mark.
    `open/Q-058.md` asks for the missing mechanism. Until it exists, this rule is
    the only thing that reads the trail — hence a warning, not an error: the
    comment block is the best the tree could currently do.
    """
    live = tree.by_id
    out = []
    for tombstone in tree.tombstones.values():
        if tombstone.id in live:
            continue
        should_be = (f"status=superseded-by={tombstone.successor}"
                     if tombstone.successor
                     else "status=deprecated — the comment names no successor ID")
        out.append(Finding(
            "comment-tombstone", WARNING,
            "retired in an HTML comment, so no tool can see it; should be a "
            f"clause carrying {should_be} (open/Q-058.md)",
            tombstone.path, tombstone.line, tombstone.id))
    return out


def rule_edge_target(tree: Tree, use_history: bool = True) -> list[Finding]:
    """Every typed-edge target exists, and every edge key is one ndf.yaml allows.

    An unresolved target is classified by `classify_target`, exactly as a dangling
    `[[ref]]` is, so `affects=CUBE-ACCCVT-001` and `[[CUBE-ACCCVT-001]]` report the
    same verdict at the same severity. A malformed edge *key* is always an error:
    the key is a fact about this clause's own metadata, and no clause anyone might
    write elsewhere would make it legal.
    """
    live = tree.by_id
    allowed = tree.manifest.edges
    kind_of = {cid: clause.kind for cid, clause in live.items()}
    sources_of = reference_sources(tree)
    out = []
    for clause in tree.clauses:
        for key in EDGE_KEYS:
            if key not in clause.meta:
                continue
            if allowed and key not in allowed and key != "couples-with":
                out.append(Finding(
                    "edge-target", ERROR,
                    f"{key}= is not an edge type ndf.yaml declares",
                    clause.path, clause.line, clause.id))
            for target in clause.edge(key):
                if target not in live:
                    verdict, detail = classify_target(
                        tree, target, sources_of.get(target, [clause.id]),
                        use_history=use_history, kind_of=kind_of)
                    out.append(Finding(
                        "edge-target", severity_of_verdict(verdict),
                        f"{key}={target} does not resolve to a clause — "
                        f"{verdict}: {detail}",
                        clause.path, clause.line, clause.id))
        for target in clause.edge("verifies"):
            parent = live.get(target)
            if parent is not None and parent.meta.get("layer") not in ("L1", "L0", None):
                out.append(Finding(
                    "edge-target", WARNING,
                    f"verifies={target} points at a {parent.meta.get('layer')} clause; "
                    "SKILL §4.1 types this edge L3 verif → L1 contract",
                    clause.path, clause.line, clause.id))
    return out


def rule_metadata_schema(tree: Tree) -> list[Finding]:
    """Known keys and legal values, per SKILL.md §4's tables and ndf.yaml's layers."""
    layers = set(tree.manifest.layers) or {"L0", "L1", "L2", "L3"}
    out = []
    for clause in tree.clauses:
        if not clause.meta:
            out.append(Finding("metadata-schema", ERROR,
                               "no <!-- ndf: … --> metadata block",
                               clause.path, clause.line, clause.id))
            continue
        if not clause.body.strip():
            # The second `CUBE-ACC-001` is exactly this: heading, metadata, no
            # body. An empty normative clause states nothing and verifies nothing,
            # and it is how a duplicate ID gets introduced without anyone noticing.
            out.append(Finding("metadata-schema", ERROR,
                               f"kind={clause.kind or '?'} clause with an empty body",
                               clause.path, clause.line, clause.id))
        for key in sorted(clause.meta):
            if key not in META_KEYS:
                out.append(Finding("metadata-schema", ERROR,
                                   f"unknown metadata key {key}=",
                                   clause.path, clause.line, clause.id))
        kind = clause.meta.get("kind")
        if kind is None:
            out.append(Finding("metadata-schema", ERROR, "no kind=",
                               clause.path, clause.line, clause.id))
        elif kind not in KINDS:
            out.append(Finding("metadata-schema", ERROR,
                               f"kind={kind} is not one of {', '.join(sorted(KINDS))}",
                               clause.path, clause.line, clause.id))
        level = clause.meta.get("level")
        if level is not None and level not in LEVELS:
            out.append(Finding("metadata-schema", ERROR,
                               f"level={level} is not one of {', '.join(sorted(LEVELS))}",
                               clause.path, clause.line, clause.id))
        authority = clause.meta.get("authority")
        if authority is not None:
            if authority not in AUTHORITIES:
                out.append(Finding(
                    "metadata-schema", ERROR,
                    f"authority={authority} is not one of "
                    f"{', '.join(sorted(AUTHORITIES))}",
                    clause.path, clause.line, clause.id))
            elif authority == "reference" and kind != "info":
                # Reference material is read for rationale and numbers and
                # never binds (NDF.md § Authority); a clause that binds on it
                # has named the wrong owner, or is an info clause mislabelled.
                out.append(Finding(
                    "metadata-schema", ERROR,
                    f"authority=reference on kind={kind}: reference owns no "
                    "fact a clause can bind on; only kind=info may restate it",
                    clause.path, clause.line, clause.id))
            elif (authority == "architecture"
                  and clause.meta.get("origin-status") == "interpretation"):
                # `interpretation` means the source does not say it, and a
                # fact the architecture does not state is the tree's own.
                out.append(Finding(
                    "metadata-schema", ERROR,
                    "authority=architecture with origin-status=interpretation: "
                    "a fact the architecture does not state is not the "
                    "architecture's",
                    clause.path, clause.line, clause.id))
        gate = clause.meta.get("gate")
        if gate is not None:
            rungs = [rung for rung, _, _ in ladder(tree.root, tree.rev)]
            if kind != "verif":
                out.append(Finding(
                    "metadata-schema", ERROR,
                    f"gate= on kind={kind}: only a verif clause is discharged "
                    "by a check",
                    clause.path, clause.line, clause.id))
            elif not rungs:
                out.append(Finding(
                    "metadata-schema", WARNING,
                    f"gate={gate} is unchecked: no {LADDER_CLAUSE} under "
                    f"{LADDER_TREE} to read the rungs from",
                    clause.path, clause.line, clause.id))
            elif gate not in rungs:
                out.append(Finding(
                    "metadata-schema", ERROR,
                    f"gate={gate} is not a rung of {LADDER_CLAUSE} "
                    f"({', '.join(rungs)})",
                    clause.path, clause.line, clause.id))
        layer = clause.meta.get("layer")
        if layer is not None and layer not in layers:
            out.append(Finding("metadata-schema", ERROR,
                               f"layer={layer} is not a layer ndf.yaml declares",
                               clause.path, clause.line, clause.id))
        status = clause.meta.get("status")
        if status is not None:
            wanted = QUESTION_STATUSES if kind == "question" else STATUSES
            if status not in wanted and not SUPERSEDED.match(status):
                out.append(Finding(
                    "metadata-schema", ERROR,
                    f"status={status} is not legal for kind={kind} "
                    f"({', '.join(sorted(wanted))}"
                    f"{', superseded-by=ID' if kind != 'question' else ''})",
                    clause.path, clause.line, clause.id))
            superseded = SUPERSEDED.match(status)
            if superseded and superseded.group(1) not in tree.by_id:
                out.append(Finding(
                    "metadata-schema", ERROR,
                    f"status=superseded-by={superseded.group(1)} names a clause "
                    "that does not exist",
                    clause.path, clause.line, clause.id))
    return out


def rule_id_prefix(tree: Tree) -> list[Finding]:
    """Every clause ID uses a prefix `ndf.yaml` registers (and so is group-resolvable)."""
    prefixes = tree.manifest.id_prefixes
    if not prefixes:
        return []
    return [Finding("id-prefix", ERROR,
                    f"prefix {clause.prefix!r} is not in ndf.yaml id-prefixes",
                    clause.path, clause.line, clause.id)
            for clause in tree.clauses if clause.prefix not in prefixes]


def rule_keyword_discipline(tree: Tree) -> list[Finding]:
    """`req` clauses carry an RFC-2119 keyword; `info` clauses carry none.

    `ndf.yaml`'s `require-keyword-in-req` gates the first half. The second half is
    unconditional: SKILL.md states it as an invariant, not as configuration.
    """
    out = []
    for clause in tree.clauses:
        prose = clause.normative_prose
        if (clause.kind in NORMATIVE_KINDS
                and tree.manifest.require_keyword_in_req
                and clause.meta.get("level") != "tbd"
                and not RFC2119.search(prose)):
            out.append(Finding(
                "keyword-discipline", ERROR,
                f"kind={clause.kind} with no RFC-2119 keyword "
                "(MUST / SHOULD / MAY / MUST NOT) in its body",
                clause.path, clause.line, clause.id))
        if clause.kind in NON_NORMATIVE_KINDS:
            hit = NON_NORMATIVE_BAN.search(clause.prose)
            if hit:
                out.append(Finding(
                    "keyword-discipline", ERROR,
                    f"kind=info is non-normative but its body says {hit.group(1)}",
                    clause.path, clause.line, clause.id))
    return out


def rule_ban_words(tree: Tree) -> list[Finding]:
    """`ndf.yaml`'s `lint.ban-words`, in `level=must` clauses only.

    SKILL.md bans "handle" and "support" *"(without an object)"*, so those two need
    two tests, and both are needed — one alone gives false positives the tree
    proves out:

    * **an object must not follow.** `VID-MPMC-001` says "Each vid MUST support:"
      and then lists four objects. A lookahead for a bare following word misses
      that, because what follows is a colon and a bulleted list, so `_object_after`
      steps over list punctuation before deciding.
    * **the word must be in verb position.** `VID-000` ends a sentence with
      "…synchronization handle." — the noun, not the verb, and nothing is wrong
      with it. Only a `handle` preceded by an RFC-2119 keyword, an infinitive
      "to", a conjunction or a sentence start is the unimplementable kind.

    The other ban-words are unambiguous and matched literally.
    """
    words = tree.manifest.ban_words
    if not words:
        return []
    object_gated = {"handle", "support"}
    # "MUST handle", "to handle", "and handle", ". Handle" — the verb positions.
    VERB_POS = re.compile(
        r"(?:MUST(?:\s+NOT)?|SHOULD(?:\s+NOT)?|SHALL|MAY|CAN|WILL|to|and|or|then)\s+$"
        r"|(?:^|[.;:]\s+)$")
    out = []
    for clause in tree.clauses:
        if clause.meta.get("level") != "must":
            continue
        prose = clause.prose
        for word in words:
            if word in object_gated:
                pattern = re.compile(rf"\b{re.escape(word)}(?:s|ed|ing)?\b", re.I)
                hit = next((m for m in pattern.finditer(prose)
                            if not _object_after(prose, m.end())
                            and VERB_POS.search(prose[max(0, m.start() - 40):m.start()])),
                           None)
            else:
                hit = re.search(rf"\b{re.escape(word)}", prose, re.I)
            if hit:
                out.append(Finding(
                    "ban-words", ERROR,
                    f"level=must clause uses the banned word {hit.group(0)!r} "
                    f"(ndf.yaml lint.ban-words"
                    f"{' — no object follows' if word in object_gated else ''})",
                    clause.path, clause.line, clause.id))
    return out


def _object_after(text: str, offset: int) -> bool:
    """Does a word follow, stepping over a colon and any list punctuation?

    "MUST support:\\n\\n- Up to 3 producer slots" has an object; "handle." does not.
    """
    rest = text[offset:offset + 60].lstrip(" \t\r\n:;,*-–—`\"'()")
    return bool(rest) and (rest[0].isalnum() or rest[0] == "_")


def rule_layer_refines(tree: Tree) -> list[Finding]:
    """Layer consistency: L2 → L1, L1 → L0, and an L3 `verif` clause verifies something.

    SKILL.md exempts `kind=arch` and `kind=def` from the L1 → L0 requirement —
    an architectural or definitional clause may be the top of its own tree. Open
    questions are exempt from all of it: a question's job is to *not* be settled,
    and so are decisions, which record why rather than what. `kind=info` is
    exempt too, on the same reading: the ladder is a refinement hierarchy of
    *contracts*, and a non-normative note is not one.

    **A missing edge is OWED, not an error**, and the distinction is load-bearing
    here more than anywhere else in this file. Nothing about the clause is wrong;
    the tree simply does not yet say what intent it serves, and where most of
    them sit in files with no `layer=L0` clause at all, clearing them means
    *writing the intent layer* rather than adding an attribute. Note also that this rule fires on the mere ABSENCE of `refines=` —
    it does not check what the edge points at — so pasting `refines=` at any live
    ID would silence all twenty-eight and mean nothing. Recording them as owed
    keeps the debt countable and keeps the gate from inviting that.

    The `layer=L2 refines= only L0` case stays a WARNING: that clause has an
    edge, it is merely pointed one rung too high, which is an edit.
    """
    live = tree.by_id
    out = []
    for clause in tree.clauses:
        layer = clause.meta.get("layer")
        if clause.kind in ("question", "decision") or "/open/" in clause.path:
            continue
        parents = [live[t] for t in clause.edge("refines") if t in live]
        if layer == "L2":
            if not clause.edge("refines"):
                out.append(Finding("layer-refines", OWED,
                                   "layer=L2 with no refines= (SKILL: every L2 clause "
                                   "refines an L1 contract)",
                                   clause.path, clause.line, clause.id))
            elif parents and not any(p.meta.get("layer") in ("L1", "L2") for p in parents):
                out.append(Finding(
                    "layer-refines", WARNING,
                    "layer=L2 refines= only "
                    f"{', '.join(sorted({p.meta.get('layer', '?') for p in parents}))} "
                    "clauses; the ladder is L2 → L1",
                    clause.path, clause.line, clause.id))
        elif layer == "L1" and clause.kind not in ("arch", "def", "info"):
            if not clause.edge("refines"):
                out.append(Finding(
                    "layer-refines", OWED,
                    f"layer=L1 kind={clause.kind} with no refines= (SKILL: an L1 "
                    "contract refines an L0 intent unless it is kind=arch/def)",
                    clause.path, clause.line, clause.id))
        elif layer == "L3" and clause.kind == "verif" and not clause.edge("verifies"):
            out.append(Finding("layer-refines", OWED,
                               "layer=L3 kind=verif with no verifies= — an acceptance "
                               "criterion that checks no contract",
                               clause.path, clause.line, clause.id))
    return out


def rule_author_required(tree: Tree) -> list[Finding]:
    """`kind=decision` and `kind=question` clauses carry `author=` (SKILL)."""
    return [Finding("author-required", ERROR,
                    f"kind={clause.kind} with no author=",
                    clause.path, clause.line, clause.id)
            for clause in tree.clauses
            if clause.kind in ("decision", "question") and "author" not in clause.meta]


def rule_derived_from(tree: Tree) -> list[Finding]:
    """`derived-from=` paths resolve under at least one base. Multi-base — see the module docstring."""
    if tree.root is None:
        return []  # a git ref has no filesystem to resolve against
    root = tree.root
    # The design directory is a base because a projected tree's clauses write
    # paths relative to it (`../<source>.md`); derived from NDF_REL rather than
    # written out, so a sibling tree gets its own design directory (TODO #45).
    bases = [root, root / Path(NDF_REL).parent, root / NDF_REL]
    out = []
    for clause in tree.clauses:
        for one in clause.edge("derived-from"):
            path = one.split("#")[0].strip()
            if not path or path.startswith(("http", "§")):
                continue
            candidates = bases + [(root / clause.path).parent]
            if not any((base / path).exists() for base in candidates):
                out.append(Finding(
                    "derived-from", WARNING,
                    f"derived-from={one} resolves under no known base "
                    f"(repo root, {Path(NDF_REL).parent}/, the NDF root, "
                    "the clause's own dir)",
                    clause.path, clause.line, clause.id))
    return out


def rule_glossary_drift(tree: Tree) -> list[Finding]:
    """Advisory: a term of art used in a clause but neither defined nor cross-referenced.

    SKILL.md asks for "every capitalized term of art ... either defined in
    `glossary.md` or cross-referenced to its `DEF-*` clause", which needs a
    judgement about what counts as a term. The heuristic here is deliberately
    narrow, and the rule is a **warning** because of it: an ALL-CAPS or CamelCase
    token of 3+ characters, occurring in three or more distinct clauses (so a
    one-off is not a term), that is neither a glossary heading, nor a clause ID,
    nor an RFC-2119 keyword, nor an ndf.yaml prefix. It is a shortlist to read,
    not a verdict — it will name real acronyms the glossary chose not to define.

    **`[[refs]]` are stripped before tokenising, and this is what makes the rule
    usable.** `[[MEM-BYPASS-001]]` is a cross-reference, not prose using a term
    called "BYPASS", but the ALL-CAPS heuristic cannot tell the middle segment of
    a clause ID from an acronym. Reading `clause.prose` directly, the trees in
    `designs/` report 35 of 38 warnings, and 33 of 33, on ID fragments —
    `TOPO`, `NOORD`, `WAKE`, `COH`, `PORT` — which buries the handful of real
    findings. `NOT` joins the ignore list for the same reason: it is the tail of
    "MUST NOT", which fires on 55 cva6-ara clauses alone.
    """
    defined: set[str] = set()
    for clause in tree.clauses:
        if clause.kind != "def":
            continue
        defined.update(_terms(clause.title))
        defined.add(clause.title.strip())
        # `DEF-PRIORBUF-001` defines PriorBuf, so BUF is part of a defined term
        defined.update(clause.id.split("-")[1:-1])
        # a definition's own body spells the term in bold on first use
        for bold in re.findall(r"\*\*(.+?)\*\*", clause.body):
            defined.update(_terms(bold))
    contained = tuple(sorted(defined, key=len, reverse=True))

    prefixes = tree.manifest.id_prefixes
    seen: dict[str, set[str]] = defaultdict(set)
    for clause in tree.clauses:
        if clause.kind in ("question", "decision", "info"):
            continue
        for term in _terms(WIKI.sub(" ", clause.prose)):
            if term in defined or term in prefixes:
                continue
            if RFC2119.fullmatch(term) or term in ("TBD", "DSE", "NDF", "TODO", "NOT"):
                continue
            if any(term in whole for whole in contained if len(whole) > len(term)):
                continue
            seen[term].add(clause.id)

    out = []
    for term, users in sorted(seen.items()):
        if len(users) < 3:
            continue
        sample = sorted(users)[:3]
        out.append(Finding(
            "glossary-drift", WARNING,
            f"term of art {term!r} used by {len(users)} clauses "
            f"({', '.join(sample)}…) with no DEF-* clause and no [[ref]]"))
    return out


TERM = re.compile(r"\b(?:[A-Z]{3,}(?:[0-9]+)?|[A-Z][a-z]+(?:[A-Z][a-z]+)+)\b")


def _terms(text: str) -> set[str]:
    return set(TERM.findall(text))


def rule_due_care(tree: Tree, base: str = "") -> list[Finding]:
    """`since=` moved, or a clause newly marked `deprecated` / `superseded-by=`.

    SKILL.md's due-care item: neither may happen "without explicit human
    approval / confirmation", and a linter cannot see approval — so it reports
    the movement and leaves the judgement to the reviewer. Needs `--base REF`;
    without one there is nothing to compare against and the rule is skipped.
    """
    if not base:
        return []
    before = load(rev=base).by_id
    out = []
    for clause in tree.clauses:
        was = before.get(clause.id)
        if was is None:
            continue
        old_since, new_since = was.meta.get("since"), clause.meta.get("since")
        if old_since != new_since:
            out.append(Finding(
                "due-care", WARNING,
                f"since= moved {old_since} → {new_since} since {base}; the "
                "versioning scheme is not final, so this needs human approval",
                clause.path, clause.line, clause.id))
        old_status = was.meta.get("status", "")
        new_status = clause.meta.get("status", "")
        retiring = new_status == "deprecated" or SUPERSEDED.match(new_status)
        if retiring and new_status != old_status:
            out.append(Finding(
                "due-care", WARNING,
                f"status= moved {old_status or '(none)'} → {new_status} since "
                f"{base}; retiring a clause needs explicit human confirmation",
                clause.path, clause.line, clause.id))
    return out


# ---------------------------------------------------------------- the objective
#
# A tree's caps (CON-AREA, CON-PWR, CON-TIME) are separate bounds, and nothing
# relates them: an area target with no power term forbids every area-for-power
# move by construction. A `kind=objective` clause states how the tree trades
# one figure for another *inside* the caps, as exchange rates against area:
# `rates=area:1,energy:1,period:3` reads "1 % energy is worth 1 % area, 1 %
# period is worth 3 % area" (FMT-OBJ-001, the harness tree's D-0042). A run's
# score is the rate-weighted sum of its figures' log-ratios to `reference=`, in
# percent of area: 0 at the reference, lower is better, and the difference of
# two runs' scores does not depend on the reference at all. Every figure is
# one where lower is better, so no rate carries a sign.

OBJECTIVE_METRICS = {
    "area": "post-route design area in µm² (pnr.txt design_area_um2)",
    "energy": "energy per cycle in pJ: power.txt total_w x its clock period",
    "period": "achieved clock period in ps: 10^6 / pnr.txt fmax_mhz",
}
OBJECTIVE_UNITS = {"area": "µm²", "energy": "pJ", "period": "ps"}
# What "caps area" and "states a power figure" are read from, for the warning.
# By ID, because a constraint's kind does not say what it constrains.
AREA_CAP = re.compile(r"^CON-AREA-\d+$")
POWER_FIGURE = re.compile(r"^CON-(?:POW|PWR|POWER)-\d+$")


@dataclass
class Objective:
    """A tree's one `kind=objective` clause, parsed."""
    clause: str
    rates: dict[str, float]
    reference: dict[str, float]

    def score(self, figures: dict[str, float]) -> tuple[float | None, dict[str, float], list[str]]:
        """(score, per-metric terms, metrics missing) for one run's figures.

        No figure, no score: a run that measured two of three rated figures is
        not scored on the two (the harness's "no evidence is never a pass"), and
        the missing ones are named instead.
        """
        missing = [m for m in self.rates if figures.get(m) is None or figures[m] <= 0]
        if missing:
            return None, {}, missing
        terms = {m: r * 100.0 * math.log(figures[m] / self.reference[m])
                 for m, r in self.rates.items()}
        return sum(terms.values()), terms, []

    def delta(self, a: dict[str, float], b: dict[str, float]) -> tuple[float | None, list[str]]:
        """B's score less A's: negative is B better. The reference cancels."""
        missing = [m for m in self.rates
                   if not (a.get(m) and b.get(m) and a[m] > 0 and b[m] > 0)]
        if missing:
            return None, missing
        return sum(r * 100.0 * math.log(b[m] / a[m]) for m, r in self.rates.items()), []

    def describe(self) -> str:
        parts = [f"{m} {r:g}" for m, r in self.rates.items()]
        return f"{self.clause}: rates {', '.join(parts)} (% of area per 1 % of each)"


def parse_pairs(text: str, what: str) -> dict[str, float]:
    """`area:1,energy:1.5` -> {"area": 1.0, "energy": 1.5}; ValueError on anything else."""
    out: dict[str, float] = {}
    for part in text.split(","):
        name, sep, value = part.strip().partition(":")
        if not sep or not name:
            raise ValueError(f"{what}={text}: {part.strip()!r} is not metric:number")
        if name not in OBJECTIVE_METRICS:
            raise ValueError(f"{what}={text}: {name!r} is not one of "
                             f"{', '.join(OBJECTIVE_METRICS)}")
        if name in out:
            raise ValueError(f"{what}={text}: {name!r} given twice")
        try:
            number = float(value)
        except ValueError:
            raise ValueError(f"{what}={text}: {value!r} is not a number") from None
        if not math.isfinite(number) or number <= 0:
            raise ValueError(f"{what}={text}: {name} must be a positive number")
        out[name] = number
    return out


def _live(clause: Clause) -> bool:
    status = clause.meta.get("status", "")
    return status != "deprecated" and not SUPERSEDED.match(status)


def parse_objective(clause: Clause) -> Objective:
    """The clause's rates and reference, or ValueError saying what is wrong."""
    if "rates" not in clause.meta:
        raise ValueError("kind=objective with no rates=")
    rates = parse_pairs(clause.meta["rates"], "rates")
    if len(rates) < 2:
        raise ValueError(f"rates={clause.meta['rates']} relates nothing: "
                         "an exchange rate needs two figures")
    if "reference" not in clause.meta:
        raise ValueError("kind=objective with no reference=")
    reference = parse_pairs(clause.meta["reference"], "reference")
    if set(reference) != set(rates):
        raise ValueError(f"reference= names {', '.join(sorted(reference))} and rates= "
                         f"{', '.join(sorted(rates))}: they must name the same figures")
    return Objective(clause.id, rates, reference)


def objective_of(tree: Tree) -> Objective | None:
    """The tree's objective, None when it states none; NdfError when malformed."""
    found = [c for c in tree.clauses if c.kind == "objective" and _live(c)]
    if not found:
        return None
    if len(found) > 1:
        raise NdfError(f"{len(found)} kind=objective clauses "
                       f"({', '.join(c.id for c in found)}); a tree states one")
    try:
        return parse_objective(found[0])
    except ValueError as error:
        raise NdfError(f"{found[0].id}: {error}") from None


def read_objective(design: str, root: Path | None = None) -> Objective | None:
    """The objective of `designs/<design>/ndf`, for a reader outside this file.

    flow_report.py and noise.py ask this, so the clause has one reader. A
    design with no tree states no objective.
    """
    global NDF_REL
    saved = NDF_REL
    try:
        set_design(design)
        try:
            tree = load(root=root)
        except NdfError:
            return None
        return objective_of(tree)
    finally:
        NDF_REL = saved


def rule_objective(tree: Tree) -> list[Finding]:
    """FMT-OBJ-001: one well-formed objective; a warning where one is wanted."""
    out = []
    objectives = [c for c in tree.clauses if c.kind == "objective" and _live(c)]
    for clause in tree.clauses:
        if clause.kind == "objective":
            try:
                parse_objective(clause)
            except ValueError as error:
                out.append(Finding("objective", ERROR, str(error),
                                   clause.path, clause.line, clause.id))
        else:
            for key in ("rates", "reference"):
                if key in clause.meta:
                    out.append(Finding(
                        "objective", ERROR,
                        f"{key}= belongs on kind=objective, not kind={clause.kind or '?'}",
                        clause.path, clause.line, clause.id))
    for extra in objectives[1:]:
        out.append(Finding("objective", ERROR,
                           f"a second kind=objective clause; {objectives[0].id} is "
                           "the tree's objective, and a tree states one",
                           extra.path, extra.line, extra.id))
    if not objectives:
        area = [c for c in tree.clauses if _live(c) and AREA_CAP.match(c.id)]
        power = [c for c in tree.clauses if _live(c) and POWER_FIGURE.match(c.id)]
        if area and power:
            out.append(Finding(
                "objective", WARNING,
                f"{area[0].id} caps area and {power[0].id} states a power figure, "
                "and no kind=objective clause relates them: with no exchange rate "
                "every area-for-power move is forbidden by construction",
                area[0].path, area[0].line, area[0].id))
    return out


RULES = {
    "duplicate-id": rule_duplicate_id,
    "dangling-ref": rule_dangling_ref,
    "comment-tombstone": rule_comment_tombstone,
    "edge-target": rule_edge_target,
    "metadata-schema": rule_metadata_schema,
    "id-prefix": rule_id_prefix,
    "keyword-discipline": rule_keyword_discipline,
    "ban-words": rule_ban_words,
    "layer-refines": rule_layer_refines,
    "author-required": rule_author_required,
    "derived-from": rule_derived_from,
    "glossary-drift": rule_glossary_drift,
    "due-care": rule_due_care,
    "objective": rule_objective,
}


# ---------------------------------------------------------------- stubs

STUB_TEMPLATES = {
    "retired": """## {title} (retired) {{#{cid}}}
<!-- ndf: kind={kind} layer=L1 level=tbd status={status} -->

{note}

Tombstone. Kept so `[[{cid}]]` resolves and the supersession trail is machine
readable — the format's never-delete rule (SKILL.md, Supersession rule). Replaces
the HTML comment at {where}. `status=deprecated` and
`status=superseded-by=` both need explicit human confirmation before this lands.
""",
    "reserved": """## {title} {{#{cid}}}
<!-- ndf: kind={kind} layer=L1 level=tbd status=draft author=⟨TBD⟩ -->

⟨TBD: this clause is reserved by {sources} and not yet written. Projecting it is
what closes that question.⟩

Placeholder only. `level=tbd` is the format's sanctioned "we need a clause here
but have not decided its strength" (SKILL.md §4.7), which is why this is a real
clause and not a registry entry — see [[Q-058]] for whether that is the right
mechanism, since a placeholder clause counts toward coverage.
""",
    "untracked": """# {cid}: no stub — {detail}.
# The clause is written; nothing here needs authoring.
""",
    "typo": """# {cid}: no stub — {detail}. Fix the reference instead.
""",
    "malformed": """# {cid}: no stub — {detail}. Not a clause ID; fix or escape the reference.
""",
    "unknown": """## {title} {{#{cid}}}
<!-- ndf: kind=req layer=L1 level=tbd status=draft -->

⟨TBD: referenced by {sources}, never defined, never in git history. Either write
this clause or remove the reference.⟩
""",
}


def propose_stubs(tree: Tree, use_history: bool = True) -> str:
    """Paste-ready clauses for every dangling ref, one per class."""
    classified = classify_dangling(tree, use_history)
    if not classified:
        return "no dangling refs — nothing to propose\n"
    lines = []
    for verdict in ("untracked", "retired", "reserved", "unknown", "typo",
                    "malformed"):
        group = {cid: info for cid, info in classified.items()
                 if info["verdict"] == verdict}
        if not group:
            continue
        lines.append(f"\n{'=' * 72}\n{verdict}: {len(group)} target"
                     f"{'s' if len(group) != 1 else ''}\n{'=' * 72}")
        for cid, info in group.items():
            sources = sorted({ref.source for ref in info["occurrences"] if ref.source})
            tombstone = info.get("tombstone")
            # The comment already names the clause ("ACC Pool 128-entry → …"), and
            # that beats anything derivable from the ID.
            title = "⟨TBD: title⟩"
            if tombstone:
                title = re.split(r"→|->", tombstone.note)[0].strip() or title
            lines.append(STUB_TEMPLATES[verdict].format(
                cid=cid,
                kind="def" if cid.startswith("DEF-") else "req",
                detail=info["detail"],
                title=title,
                sources=", ".join(f"[[{s}]]" for s in sources) or "prose",
                status=(f"superseded-by={tombstone.successor}"
                        if tombstone and tombstone.successor else "deprecated"),
                note=(tombstone.note if tombstone
                      else "⟨TBD: what this clause said, and what replaced it⟩"),
                where=(f"{tombstone.path}:{tombstone.line}" if tombstone
                       else "(none)"),
            ))
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- commands

def cmd_check(tree: Tree, args) -> int:
    wanted = set(args.rule) if args.rule else set(RULES)
    wanted -= set(args.skip)
    unknown = wanted - set(RULES)
    if unknown:
        raise NdfError(f"no such rule: {', '.join(sorted(unknown))}")

    # Rules a run cannot evaluate say so. A silent 0 from a rule that never ran
    # reads as "clean", which is the one thing a linter must never imply.
    skipped: dict[str, str] = {}
    if not args.base:
        skipped["due-care"] = "needs --base REF"
    if tree.rev:
        skipped["derived-from"] = "no filesystem to resolve paths against at a git ref"

    findings: list[Finding] = []
    for name in RULES:
        if name not in wanted or name in skipped:
            continue
        if name in ("dangling-ref", "edge-target"):
            findings += RULES[name](tree, use_history=not args.no_history)
        elif name == "due-care":
            findings += rule_due_care(tree, base=args.base)
        else:
            findings += RULES[name](tree)

    errors = [f for f in findings if f.severity == ERROR]
    owed = [f for f in findings if f.severity == OWED]
    warnings = [f for f in findings if f.severity == WARNING]

    if args.format == "json":
        print(json.dumps({
            "tree": {"files": len(tree.files), "clauses": len(tree.clauses),
                     "ids": len(tree.by_id), "refs": len(tree.refs)},
            "rules": sorted(wanted - set(skipped)),
            "skipped": {k: v for k, v in skipped.items() if k in wanted},
            "errors": len(errors), "owed": len(owed), "warnings": len(warnings),
            "findings": [f.__dict__ for f in findings],
        }, indent=2, ensure_ascii=False))
    else:
        print(f"ndf check — {NDF_REL}{f' @ {tree.rev}' if tree.rev else ''}: "
              f"{len(tree.files)} files, {len(tree.clauses)} clauses, "
              f"{len(tree.by_id)} distinct IDs, {len(tree.refs)} [[refs]]")
        by_rule = defaultdict(list)
        for finding in findings:
            by_rule[finding.rule].append(finding)
        for name in RULES:
            if name not in wanted:
                continue
            group = by_rule.get(name, [])
            mark = (f"skipped ({skipped[name]})" if name in skipped
                    else f"{len(group)}")
            print(f"\n{name}: {mark}")
            shown = group if args.all else group[:args.limit]
            for finding in shown:
                print(f"  {finding.render()}")
            if len(group) > len(shown):
                print(f"  … {len(group) - len(shown)} more (--all)")
        print(f"\n{len(errors)} error(s), {len(owed)} owed, "
              f"{len(warnings)} warning(s)")

    if args.propose_stubs:
        print(propose_stubs(tree, use_history=not args.no_history))

    # Three outcomes, because there are three kinds of finding. 1 is "this tree
    # says something wrong"; 2 is "this tree is sound as far as it goes and owes
    # N clauses" — scripts/ndf-check.sh turns that into the flow's PARTIAL, the
    # same code lec, pnr and signoff already use for a stage that answered part
    # of its question. Owed findings never reach 1 on their own: a gap that the
    # tree records honestly is not a defect.
    if errors:
        return 1
    if warnings and args.strict:
        return 1
    return 2 if owed else 0


def cmd_coverage(tree: Tree, args) -> int:
    """What `VER-COV-001` asks for: must-level contracts against L3 verif clauses.

    The clause also names three specific gaps and says *"`ndf coverage` should
    report them until closed"*. It is reported by reading the clause's own
    `[[refs]]` rather than by hardcoding the three IDs here — the same discipline
    `scripts/ndf_surface.py` follows: a transcribed list would be a second
    authority next to the clause and would go stale the moment one closes. Two of
    the three are `layer=L2` and one is `level=tbd`, so none of them falls in the
    L1-must denominator, which is exactly why the clause names them by hand.
    """
    live = tree.by_id
    verified: set[str] = set()
    for clause in tree.clauses:
        if clause.kind == "verif":
            verified.update(clause.edge("verifies"))

    musts = [c for c in tree.clauses if c.meta.get("level") == "must"]
    l1_musts = [c for c in musts if c.meta.get("layer") == "L1"]
    uncovered = [c for c in l1_musts if c.id not in verified]
    uncovered_any_layer = [c for c in musts if c.id not in verified]
    declared_gaps = [(target, target in verified)
                     for ref in tree.refs if ref.source == "VER-COV-001"
                     for target in [ref.target] if target in live]

    tbd = sum(len(TBD_MARK.findall(c.body)) for c in tree.clauses)
    dse = sum(len(DSE_MARK.findall(c.body)) for c in tree.clauses)
    tbd_level = [c for c in tree.clauses if c.meta.get("level") == "tbd"]
    options = [c for c in tree.clauses if c.kind == "option"]
    open_options = [c for c in options if c.meta.get("status") != "stable"]
    questions = [c for c in tree.clauses if c.kind == "question"]
    open_questions = [c for c in questions if c.meta.get("status") == "open"]
    verifs = [c for c in tree.clauses if c.kind == "verif"]
    draft_verifs = [c for c in verifs if c.meta.get("status") == "draft"]

    # The per-rung split (FMT-META-001's `gate=`): every rung of the ladder is
    # printed, an empty one as 0, so a reader sees the rungs nothing reaches.
    # A verified contract is counted on the strongest rung among the verif
    # clauses that verify it; one whose verifiers carry no gate= is `ungated`.
    rungs = [rung for rung, _, _ in ladder(tree.root, tree.rev)]
    strength = {rung: i for i, rung in enumerate(rungs)}
    by_gate = {rung: 0 for rung in rungs}
    for clause in verifs:
        gate = clause.meta.get("gate")
        if gate in by_gate:
            by_gate[gate] += 1
    gated = sum(by_gate.values())
    verifiers: dict[str, list[Clause]] = defaultdict(list)
    for clause in verifs:
        for target in clause.edge("verifies"):
            verifiers[target].append(clause)
    contract_rung = {rung: 0 for rung in rungs}
    ungated_contracts = 0
    for clause in l1_musts:
        if clause.id not in verified:
            continue
        found = [strength[g] for v in verifiers[clause.id]
                 if (g := v.meta.get("gate")) in strength]
        if found:
            contract_rung[rungs[min(found)]] += 1
        else:
            ungated_contracts += 1

    rows = [
        ("L1 must-level contracts", len(l1_musts)),
        ("  verified by an L3 verif clause", len(l1_musts) - len(uncovered)),
        *[(f"    strongest gate={rung}", n) for rung, n in contract_rung.items()],
        *([("    ungated (no verifier carries gate=)", ungated_contracts)] if rungs else []),
        ("  not verified", len(uncovered)),
        ("must-level clauses, all layers", len(musts)),
        ("  not verified", len(uncovered_any_layer)),
        ("L3 verif clauses", len(verifs)),
        *[(f"  gate={rung}", n) for rung, n in by_gate.items()],
        *([("  no gate= (or one off the ladder)", len(verifs) - gated)] if rungs else []),
        ("  still status=draft", len(draft_verifs)),
        ("level=tbd clauses", len(tbd_level)),
        ("⟨TBD⟩ markers in bodies", tbd),
        ("⟨DSE⟩ markers in bodies", dse),
        ("kind=option clauses", len(options)),
        ("  not yet closed", len(open_options)),
        ("open Q-* questions", len(open_questions)),
        ("Q-* questions, all states", len(questions)),
    ]
    if args.format == "json":
        print(json.dumps({
            "counts": {name.strip(): value for name, value in rows},
            "gates": {
                "ladder": rungs,
                "verif_clauses": {**by_gate, "none-declared": len(verifs) - gated},
                "verified_l1_musts": {**contract_rung, "ungated": ungated_contracts},
            },
            "unverified_l1_musts": [c.id for c in uncovered],
            "declared_gaps": {cid: ("verified" if ok else "open")
                              for cid, ok in declared_gaps},
        }, indent=2, ensure_ascii=False))
    else:
        width = max(len(name) for name, _ in rows)
        print(f"ndf coverage — {NDF_REL}"
              f"{f' @ {tree.rev}' if tree.rev else ''}\n")
        for name, value in rows:
            print(f"  {name.ljust(width)}  {value:>5}")
        gap = 100.0 * len(uncovered) / max(1, len(l1_musts))
        print(f"\n  gap: {len(uncovered)}/{len(l1_musts)} L1 must-level contracts "
              f"({gap:.0f} %) have no acceptance criterion")
        if declared_gaps:
            still_open = sum(1 for _, ok in declared_gaps if not ok)
            print(f"\n  deliberate gaps VER-COV-001 names — {still_open} of "
                  f"{len(declared_gaps)} still open:")
            for cid, ok in declared_gaps:
                clause = live[cid]
                print(f"    {'closed' if ok else 'OPEN  '} {cid:20} "
                      f"{clause.meta.get('layer', '--')} "
                      f"level={clause.meta.get('level', '--'):6} {clause.title[:44]}")
        if args.list:
            print("\n  unverified L1 must-level contracts:")
            for clause in uncovered:
                print(f"    {clause.id:24} {clause.path}:{clause.line}")
        else:
            print("  (--list for the IDs)")
    return 0


def cmd_trace(tree: Tree, args) -> int:
    """The refinement subtree under one clause, following `refines=` downward."""
    live = tree.by_id
    if args.id not in live:
        raise NdfError(f"{args.id}: no such clause")
    children: dict[str, list[str]] = defaultdict(list)
    for clause in tree.clauses:
        for parent in clause.edge("refines"):
            children[parent].append(clause.id)

    def walk(cid: str, depth: int, seen: set[str]) -> None:
        clause = live[cid]
        meta = clause.meta
        print(f"{'  ' * depth}{cid:26} {meta.get('layer', '--'):3} "
              f"{meta.get('kind', '--'):10} {meta.get('level', '--'):6} "
              f"{meta.get('status', '--')}")
        if cid in seen:
            print(f"{'  ' * (depth + 1)}… cycle, stopping")
            return
        for child in sorted(children.get(cid, [])):
            walk(child, depth + 1, seen | {cid})

    print(f"ndf trace {args.id} — refines= subtree\n")
    walk(args.id, 0, set())
    return 0


def cmd_status(tree: Tree, args) -> int:
    """Open questions, grouped by the clause they block."""
    questions = [c for c in tree.clauses if c.kind == "question"]
    if not args.all:
        questions = [c for c in questions if c.meta.get("status") == "open"]
    by_blocked: dict[str, list[Clause]] = defaultdict(list)
    for clause in questions:
        targets = clause.edge("blocks") or ["(blocks nothing)"]
        for target in targets:
            by_blocked[target].append(clause)

    live = tree.by_id
    print(f"ndf status — {len(questions)} question"
          f"{'s' if len(questions) != 1 else ''}"
          f"{'' if args.all else ' with status=open'}, "
          f"grouped by blocks=\n")
    for target in sorted(by_blocked):
        mark = "" if target in live or target.startswith("(") else "  [dangling]"
        print(f"{target}{mark}")
        for clause in sorted(by_blocked[target], key=lambda c: c.id):
            print(f"    {clause.id:8} {clause.meta.get('status', '--'):9} "
                  f"{clause.title[:60]}")
    return 0


def cmd_options(tree: Tree, args) -> int:
    """`kind=option` clauses, with their defaults, ranges and couplings.

    The tree writes its option *rows* inside `ndf:normative` blocks rather than one
    clause per parameter, so each row is printed under its clause — that is where
    `default=` / `explore=` / `unit=` actually live.
    """
    options = [c for c in tree.clauses if c.kind == "option"]
    print(f"ndf options — {len(options)} kind=option clause"
          f"{'s' if len(options) != 1 else ''}\n")
    unresolved = 0
    for clause in options:
        print(f"{clause.id}  {clause.meta.get('status', '--')}  "
              f"level={clause.meta.get('level', '--')}  "
              f"couples-with={clause.meta.get('couples-with', '-')}")
        print(f"  {clause.path}:{clause.line}  {clause.title}")
        for block in clause.blocks:
            for line in block.splitlines():
                if "default=" not in line:
                    continue
                print(f"    {line.strip()}")
                if re.search(r"default=TBD\b", line):
                    unresolved += 1
        print()
    print(f"{unresolved} option row(s) still at default=TBD")
    return 0


def cmd_objective(tree: Tree, args) -> int:
    """The tree's objective: its rates and reference, or that it states none."""
    objective = objective_of(tree)
    if args.format == "json":
        print(json.dumps(None if objective is None else
                         {"clause": objective.clause, "rates": objective.rates,
                          "reference": objective.reference}))
        return 0
    if objective is None:
        print("no kind=objective clause: the tree states no exchange rate")
        return 0
    print(objective.describe())
    for metric, rate in objective.rates.items():
        print(f"  {metric:7s} rate {rate:<6g} reference "
              f"{objective.reference[metric]:g} {OBJECTIVE_UNITS[metric]}  "
              f"— {OBJECTIVE_METRICS[metric]}")
    print("score = sum of rate x 100 x ln(figure / reference), in % of area; "
          "lower is better")
    return 0


def cmd_new_id(tree: Tree, args) -> int:
    """The next free number for a prefix — no collision, no reuse.

    "No reuse" is the reason this reads git history as well as the tree: an ID that
    was used and retired must not come back on a different clause.
    """
    prefix = args.prefix.upper()
    if tree.manifest.id_prefixes and prefix not in tree.manifest.id_prefixes:
        raise NdfError(f"{prefix}: not in ndf.yaml id-prefixes — register it first")
    pattern = re.compile(rf"^{re.escape(prefix)}-(?:([A-Z0-9]+)-)?(\d+)$")
    area = args.area.upper() if args.area else None
    used: set[int] = set()
    widths: set[int] = set()

    def take(cid: str, record_width: bool) -> None:
        match = pattern.match(cid)
        if match and (area is None or match.group(1) == area):
            used.add(int(match.group(2)))
            if record_width:
                widths.add(len(match.group(2)))

    for cid in tree.by_id:
        take(cid, record_width=True)
    if not args.no_history:
        try:
            log = _git("log", "--all", "-G", rf"\{{#{prefix}-", "--format=%H",
                       "--", NDF_REL)
            for sha in log.split():
                # Restricted to the NDF path, or a commit that merely touched the
                # tree contributes every anchor elsewhere in its diff: this is how
                # `D-0042` — an example inside the deleted `normative_language.md`
                # — once presented itself as a used decision number.
                body = _git("show", "--format=", "-U0", sha, "--", NDF_REL)
                for cid in ANCHOR.findall(body):
                    take(cid, record_width=False)
        except NdfError:
            pass
    nxt = max(used) + 1 if used else 1
    # Pad to the width the tree already uses for this prefix (`Q-057`, `D-0025`).
    width = max(widths) if widths else 3
    stem = f"{prefix}-{area}-" if area else f"{prefix}-"
    print(f"{stem}{nxt:0{width}d}")
    if args.verbose:
        print(f"  {len(used)} number(s) already used "
              f"(tree and git history), highest {max(used) if used else 0}",
              file=sys.stderr)
    return 0


def cmd_diff(tree: Tree, args) -> int:
    """Clauses added / modified / retired between two refs, plus the coverage delta."""
    if ".." not in args.range:
        raise NdfError("diff takes A..B")
    before_ref, after_ref = args.range.split("..", 1)
    before = load(rev=before_ref).by_id
    after = load(rev=after_ref or "HEAD").by_id

    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified, retired, since_bumped = [], [], []
    for cid in sorted(set(before) & set(after)):
        old, new = before[cid], after[cid]
        if old.meta != new.meta or old.body != new.body:
            modified.append(cid)
        if old.meta.get("since") != new.meta.get("since"):
            since_bumped.append(
                f"{cid} {old.meta.get('since')} → {new.meta.get('since')}")
        new_status = new.meta.get("status", "")
        if new_status != old.meta.get("status", "") and (
                new_status == "deprecated" or SUPERSEDED.match(new_status)):
            retired.append(f"{cid} → {new_status}")

    print(f"ndf diff {before_ref}..{after_ref or 'HEAD'}\n")
    for name, items in (("added", added), ("removed (never legal — supersede instead)", removed),
                        ("substantively modified", modified),
                        ("retired", retired), ("since= bumped", since_bumped)):
        print(f"{name}: {len(items)}")
        for item in items[: (None if args.all else 20)]:
            print(f"  {item}")
        if not args.all and len(items) > 20:
            print(f"  … {len(items) - 20} more (--all)")
        print()
    return 0


# ---------------------------------------------------------------- entry point

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ndf",
        description="Lint and query an NDF tree under designs/ — the NDF CLI "
                    ".agents/skills/ndf-spec/SKILL.md specifies (TODO #8).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Rules: " + ", ".join(RULES))
    parser.add_argument("--root", type=Path, default=None,
                        help="repository root to read (default: this checkout)")
    parser.add_argument("--design", default=DEFAULT_DESIGN, metavar="NAME",
                        help="design tree under designs/ to read "
                             f"(default: {DEFAULT_DESIGN}); a value containing "
                             "a / is taken as the path to the tree itself")
    parser.add_argument("--rev", default="",
                        help="read the tree at this git ref instead of the working copy")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="run the lint rules")
    check.add_argument("--rule", action="append", default=[],
                       help="only this rule (repeatable)")
    check.add_argument("--skip", action="append", default=[],
                       help="skip this rule (repeatable)")
    check.add_argument("--strict", action="store_true",
                       help="exit 1 on warnings too")
    check.add_argument("--base", default="",
                       help="git ref the due-care rule compares against")
    check.add_argument("--propose-stubs", action="store_true",
                       help="print paste-ready clauses for the dangling refs")
    check.add_argument("--no-history", action="store_true",
                       help="skip the git-history probe that finds retired IDs")
    check.add_argument("--limit", type=int, default=10,
                       help="findings shown per rule (default 10)")
    check.add_argument("--all", action="store_true", help="show every finding")
    check.set_defaults(func=cmd_check)

    coverage = sub.add_parser("coverage", help="the VER-COV-001 report")
    coverage.add_argument("--list", action="store_true",
                          help="list the unverified must-level contracts")
    coverage.set_defaults(func=cmd_coverage)

    trace = sub.add_parser("trace", help="the refines= subtree under one clause")
    trace.add_argument("id")
    trace.set_defaults(func=cmd_trace)

    status = sub.add_parser("status", help="open questions by blocked clause")
    status.add_argument("--all", action="store_true",
                        help="resolved and closed questions too")
    status.set_defaults(func=cmd_status)

    options = sub.add_parser("options", help="kind=option clauses and their ranges")
    options.set_defaults(func=cmd_options)

    objective = sub.add_parser("objective",
                               help="the kind=objective clause: exchange rates and reference")
    objective.set_defaults(func=cmd_objective)

    new_id = sub.add_parser("new-id", help="next free number for a prefix")
    new_id.add_argument("prefix")
    new_id.add_argument("area", nargs="?", default=None,
                        help="the middle field, e.g. ACC in CUBE-ACC-001")
    new_id.add_argument("--no-history", action="store_true",
                        help="tree only; allows reusing a retired number")
    new_id.add_argument("--verbose", action="store_true")
    new_id.set_defaults(func=cmd_new_id)

    diff = sub.add_parser("diff", help="clause delta between two refs")
    diff.add_argument("range", help="A..B")
    diff.add_argument("--all", action="store_true")
    diff.set_defaults(func=cmd_diff)

    designs = sub.add_parser("designs", help="the design trees --design accepts")
    designs.set_defaults(func=None)  # answered in main, before any tree is read

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "designs":
            # Listed before `load`, because the reason to ask is not knowing
            # which name to pass — loading first would fail on the default.
            for name in known_designs(args.root):
                print(f"{name}\t{DESIGNS_REL}/{name}/ndf")
            return 0
        set_design(args.design)
        tree = load(root=args.root, rev=args.rev)
        return args.func(tree, args)
    except NdfError as error:
        print(f"ndf: {error}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
