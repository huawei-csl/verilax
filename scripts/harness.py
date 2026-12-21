#!/usr/bin/env python3
"""The harness manifest — reader, resolver, and the gap list it exists to print.

    scripts/harness.py classes            # the two design classes and what conformance means in each
    scripts/harness.py roles              # every role, its binding and its generator
    scripts/harness.py show fir           # one design, every role of its class resolved
    scripts/harness.py report             # the project: every design × every role, then TODO.md and the worktrees
    scripts/harness.py todo               # TODO.md alone: what waits on the user, then done, in progress, open
    scripts/harness.py todo-archive [-n]  # move closed items to TODO-archive/YYYY-MM.md beside it
    scripts/harness.py worktrees          # .agents/worktrees alone: landed, unlanded, in progress, empty
    scripts/harness.py inflight [--local] # work in flight anywhere: flow runs, cluster jobs, tmux, agents
    scripts/harness.py stages             # the stage map: order, owner, and what each stage writes
    scripts/harness.py freshness fir      # per stage: is what it last wrote still current?
    scripts/harness.py check              # exit non-zero if a manifest lies

`designs/<name>/ndf/` says what a design is. `designs/<name>/design.yaml` says
where its implementation, build tree and tests live. `harness.yaml` is the third
statement, and this file reads it: what has to EXIST for "generate this design
from its NDF" to be a finished sentence, and which of those things a script here
produces rather than a person.

TWO VERDICTS DO THE WORK and the difference between them is the whole point.
MISSING means the artifact has an address and has not been written — the
repository owes this design a file. `unbound` means nothing says where it lives:
no clause names it, no manifest records it, so no generator could write it and no
gate could find it. For a repository whose target is "hand me an NDF and the flow
runs to a GDS", the second is the worse verdict and it is the common one.

Resolution order per role is the manifest's `bound-by:` list, first hit wins, and
`check` fails when two of them resolve and disagree — two addresses for one
artifact is how a gate comes to test the file nobody edits.

A role is `n/a` when every `flow.sh` stage that consumes it is `n/a` for that
design, WITH the reason the design's own manifest gives. Derived rather than
declared, for `scripts/design.py:stage_verdict()`'s reason: the fact is already
in `design.yaml` and a second copy of it would eventually disagree with the first.
An `unserved` row does not excuse a role the way an `n/a` one does
— the design is owed what the stage does and the repository's stage cannot
provide it — so the role falls through to its bindings and reports `unbound` or
MISSING, which is the true state (TODO #87 closed the `n/a` these rows used to
inherit). A `repository:` binding resolves only for a design at least one of
whose consuming stages actually runs: the shared script IS the stage's harness,
and a design the stage does not serve is not served by the script either.

`report` ends with two sections the manifest does not own, because this is the
script a reader of the project opens first: the TODO list's burn-down (how many
items are done, which are in progress and whose, which are open and what blocks
them) and the state of every worktree under `.agents/worktrees` — whether its
commits are on `main`, whether it was verified, whether it is dirty or holds a
live run, and so which of them `scripts/wt.sh rm` may remove. `todo` and
`worktrees` print each alone. Both are read, never recorded: `TODO.md` is the
one list and git is the one record of what landed.

`inflight` reads what runs right now — flow runs, cluster jobs, tmux sessions on
the big-memory hosts, meridian's agents — through `scripts/inflight.py`, and
names the item and goal each serves; `todo` opens with its short form.

Both manifests are read by `scripts/manifest.py`, the one reader (TODO #197),
which needs PyYAML; beyond it, `design.py` and `inflight.py` this file imports
nothing of the repository's, and nothing outside the standard library.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import fnmatch
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = REPO_ROOT / "harness.yaml"


def _load_design_module(name: str = "design.py", as_name: str = "design_manifest"):
    """`scripts/design.py` as a module — the manifest reader, not a second copy."""
    script = REPO_ROOT / "scripts" / name
    spec = importlib.util.spec_from_file_location(as_name, script)
    if spec is None or spec.loader is None:          # pragma: no cover - install error
        raise SystemExit(f"harness: cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


DM = _load_design_module()

PRESENT, MISSING, UNBOUND, NA = "present", "MISSING", "unbound", "n/a"
FAILING: tuple[str, ...] = ()            # no verdict here fails a gate; `check` does that


# ---------------------------------------------------------------- presentation

class C:
    """ANSI, switched off in one place when the output is not a terminal."""
    on = sys.stdout.isatty()

    def __getattr__(self, name):
        codes = {"reset": "0", "dim": "2", "bold": "1", "red": "31", "green": "32",
                 "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36", "grey": "90"}
        return f"\x1b[{codes[name]}m" if C.on else ""


c = C()

PAINT = {PRESENT: "green", MISSING: "red", UNBOUND: "yellow", NA: "grey"}


def paint(verdict: str) -> str:
    return f"{getattr(c, PAINT[verdict])}{verdict}{c.reset}"


def table(head: tuple[str, ...], rows: list[tuple], plain: list[tuple] | None = None) -> None:
    """Column-aligned, measured on the UNPAINTED text so colour does not shift it."""
    measure = plain if plain is not None else rows
    width = [max(len(str(r[i])) for r in [head, *measure]) for i in range(len(head))]
    print("  ".join(str(h).ljust(w) for h, w in zip(head, width)))
    print("  ".join("-" * w for w in width))
    for row, raw in zip(rows, measure):
        cells = []
        for i, (cell, plain_cell) in enumerate(zip(row, raw)):
            pad = " " * (width[i] - len(str(plain_cell)))
            cells.append(f"{cell}{pad}" if i < len(head) - 1 else str(cell))
        print("  ".join(cells))


# ---------------------------------------------------------------- the manifest

def read_yaml(text: str) -> dict:
    """`harness.yaml`'s text, parsed by `scripts/manifest.py` (TODO #197)."""
    return DM.M.read(text, "harness.yaml")


def load() -> dict:
    if not MANIFEST.is_file():
        raise SystemExit(f"harness: no manifest at {MANIFEST.relative_to(REPO_ROOT)}")
    return DM.M.harness(MANIFEST)


# ---------------------------------------------------------------- resolution

def role_classes(role: dict) -> list[str]:
    value = role.get("classes", [])
    return value if isinstance(value, list) else [value]


def roles_for(manifest: dict, klass: str) -> dict[str, dict]:
    return {name: role for name, role in manifest["roles"].items()
            if klass in role_classes(role)}


def is_optional(role: dict) -> bool:
    """`optional: true` — admissible for the role's classes, not owed by them."""
    return str(role.get("optional", "")).lower() == "true"


# The detail of the one `n/a` a role earns from itself rather than from its
# stages. `ndf2harness.py` tests for it by identity, so the wording lives here.
NOT_OWED = "optional: admissible for this class, not owed, and nothing binds it"


def stages_of(role: dict) -> list[str]:
    value = role.get("stages", [])
    return value if isinstance(value, list) else [value]


def na_reason(design, role: dict) -> str:
    """`n/a` when every stage that consumes the role is `n/a` for this design.

    Derived, not declared. The reason printed is the design's own — a role the
    flow never reaches for this design is not a hole in the design, and the
    manifest already said why in the words of whoever decided it.

    An `unserved` stage is skipped by the flow but does NOT excuse the role:
    the design's manifest says it is owed what the stage does and the
    repository's stage cannot provide it, so the role resolves through its
    bindings and reports the gap — `unbound` or MISSING — instead of an `n/a`
    it has not earned (TODO #87).
    """
    stages = stages_of(role)
    if not stages:
        return ""
    reasons = []
    for stage in stages:
        verdict, reason = design.stage_verdict(stage)
        if verdict != DM.NA or stage in design.unserved:
            return ""
        reasons.append(f"{stage}: {reason}")
    return reasons[0]


NDF_META = re.compile(r"<!--\s*ndf:(.*?)-->", re.S)


def ndf_meta_paths(design, key: str) -> list[tuple[str, str]]:
    """Every `<key>=<path>` in the design's NDF, with the clause that carries it.

    This is the binding that makes a role generatable from the NDF alone: the
    specification naming its own artifact. `model` is already in
    `scripts/ndf.py`'s META_KEYS, and the repository uses it exactly once.
    """
    tree = REPO_ROOT / design.ndf
    if not design.ndf or not tree.is_dir():
        return []
    found: list[tuple[str, str]] = []
    for path in sorted(tree.rglob("*.md")):
        text = path.read_text(errors="replace")
        for block in NDF_META.finditer(text):
            meta = block.group(1)
            for token in meta.split():
                name, sep, value = token.partition("=")
                if sep and name == key and value:
                    clause = _clause_id(text, block.start())
                    found.append((value, clause))
    return found


def _clause_id(text: str, before: int) -> str:
    ids = re.findall(r"\{#([A-Za-z0-9][A-Za-z0-9._-]*)\}", text[:before])
    return ids[-1] if ids else "?"


def manifest_field(design, field: str) -> str:
    """A `design.yaml` field named by a `manifest:` binding — `harness.<role>` included."""
    if field.startswith("harness."):
        return design.harness.get(field.split(".", 1)[1], "")
    return {
        "ndf": design.ndf, "tests": design.tests, "surface": design.surface,
        "rtl.entry": design.entry, "build": design.build, "clock-ns": design.clock_ns,
    }.get(field, "")


def derived(design, template: str) -> str:
    """A path that is a function of the design's name, or "" if it is not one yet.

    A derived binding is an ADDRESS and not a file test: it resolves whether or
    not the file is there, so a design that is owed the artifact reports MISSING
    rather than `unbound`. The two verdicts answer different questions and
    collapsing them would lose the one this file is for.

    The exception is a template naming the top module, which a design without an
    implementation does not have. A `<top>`-shaped template with `<top>` still in
    it is not an address, so it resolves to nothing and the role reports
    `unbound`. No binding here needs it today — every derived template in
    `harness.yaml` is a function of the name alone, which is why `rv32i`'s
    constraints report MISSING (an address, nothing written) rather than
    `unbound` — and it is kept because `bindings:` states the derived binding as
    a function of "the design's name or top module", not of the name only.
    """
    path = template.replace("<name>", design.name)
    if "<top>" in path:
        if not design.top:
            return ""
        path = path.replace("<top>", design.top)
    return path


def resolve(design, name: str, role: dict) -> dict:
    """One role of one design: verdict, path, and which binding produced it."""
    na = na_reason(design, role)
    if na:
        return {"role": name, "verdict": NA, "path": "", "via": "", "detail": na,
                "conflicts": []}

    # A `repository:` binding is one script shared by every design THROUGH the
    # stage that runs it. A design none of whose consuming stages actually runs
    # — every one `unserved` — is not served by the script either, and letting
    # the binding resolve would report another design's harness as this one's
    # artifact.
    stages = stages_of(role)
    served = (not stages) or any(design.stage_verdict(s)[0] == DM.RUN for s in stages)

    hits: list[tuple[str, str, str]] = []                  # (via, path, detail)
    for binding in role.get("bound-by", []):
        kind, _, arg = binding.partition(":")
        if kind == "ndf-meta":
            for path, clause in ndf_meta_paths(design, arg):
                hits.append((f"ndf {clause} {arg}=", path, clause))
        elif kind == "manifest":
            path = manifest_field(design, arg)
            if path:
                hits.append((f"design.yaml {arg}", path, ""))
        elif kind == "derived":
            path = derived(design, arg)
            if path:
                hits.append(("derived", path, ""))
        elif kind == "repository" and served:
            hits.append(("repository", arg, ""))

    if not hits and is_optional(role):
        # Not owed, so not a gap (Q-002). A binding that does resolve is judged
        # like any other: an address with no file behind it is still MISSING.
        return {"role": name, "verdict": NA, "path": "", "via": "",
                "detail": NOT_OWED, "conflicts": []}
    if not hits:
        detail = "nothing names this artifact — not a clause, not the manifest"
        unserved = [s for s in stages if s in design.unserved]
        if unserved:
            detail += f"; {unserved[0]} is unserved: {design.unserved[unserved[0]]}"
        return {"role": name, "verdict": UNBOUND, "path": "", "via": "",
                "detail": detail, "conflicts": []}

    via, path, detail = hits[0]
    conflicts = sorted({p for _, p, _ in hits[1:] if p != path})
    verdict = PRESENT if (REPO_ROOT / path).exists() else MISSING
    return {"role": name, "verdict": verdict, "path": path, "via": via,
            "detail": detail, "conflicts": conflicts}


def resolve_design(manifest: dict, design) -> list[dict]:
    klass = design.harness_class
    if not klass:
        return []
    return [resolve(design, name, role)
            for name, role in roles_for(manifest, klass).items()]


# ---------------------------------------------------------------- the stages

# The manifest writes a stage's command and an artifact's path against the design
# in `<...>`, the same shape `bound-by:` already uses for `<name>`. Each one maps
# to the shell variable `flow.sh` already has, and the substitution is TEXTUAL and
# deliberately not evaluated here: `${PNR_VARIANT}` is rewritten mid-run by the
# relax-clock search and `${GEN_DIR}` can be overridden from the environment, so a
# value expanded in Python would be the one that was true when the run started.
SHELL_VARS = {
    "name": "${DESIGN}",
    "ndf": "${DESIGN_NDF}",
    "src": "${DESIGN_RTL_ROOT}",
    "top": "${DESIGN_TOP:-top}",
    "build": "${DESIGN_BUILD}",
    "tests": "${DESIGN_TESTS}",
    "surface": "${DESIGN_SURFACE}",
    "surface-test": "${DESIGN_SURFACE_TEST}",
    "variant": "${PNR_VARIANT}",
    "gen": "${GEN_DIR}",
    "repo": "${REPO_DIR}",
    "python": "${PYTHON}",
}

RUNNERS = {"bash": "bash ", "python": "${PYTHON} ", "direct": ""}

SQ = "'"
SQ_IN_SQ = "'\\''"                # a single quote, quoted, inside single quotes

KINDS = ("clauses", "pyloc", "file", "report", "measured", "dir", "none")

# Which kind of design writes an artifact, for the one stage that runs over two
# paths. See the `when` entry in `harness.yaml`'s artifacts header for why this
# is not a general per-design override.
WHENS = ("pycircuit", "vendored")

# What a design's `conform-*` legs compare against, for the three legs that
# write a different log per kind of oracle. `Design.oracle` derives it from what
# the design carries; see the `oracle` entry in `harness.yaml`'s artifacts header.
ORACLES = ("golden", "firmware", "differential")


def applies(art: dict, gen_rtl: bool, hdl: str = "", oracle: str = "") -> bool:
    """Whether this artifact is one THIS design writes.

    No `when:` means every design writes it, which is every artifact but the four
    that split `synth` between its own yosys and ORFS's slang front-end.

    `gen_rtl` is whether this design's `rtl` stage RUNS — not whether its
    pyCircuit source is on disk yet. The two come apart at exactly the design
    that matters: `rv32i` declares the whole generator path and has not written
    a line of it, so `DESIGN_HAS_IMPL` is 0 there while `<build>/<top>.v` is
    still the file its `synth` will map. What decides which path `synth` takes
    is whether anything in this repository emits that Verilog at all, and the
    design's own `flow:` table is where that is stated.
    """
    # `hdl:` narrows further, to the front end that writes it: `<top>.ir` is
    # pyCircuit's linked design, and a design built from its `rtl-spire:` block
    # (`--hdl spire`, TODO #168b) has none on disk. `hdl` is the design view's
    # own (`design.py select_hdl`); "" is the `rtl:` block, pyCircuit.
    if art.get("hdl") and art["hdl"] != (hdl or "pycircuit"):
        return False
    # `oracle:` narrows the conform legs' logs to the kind of oracle that writes
    # them: a golden suite's `pytest.log`, a firmware run's `run.log`. Not the
    # pyCircuit/vendored split -- `mempool`'s RTL is hand-written and its legs
    # run a golden suite (P-0025).
    if art.get("oracle") and art["oracle"] != oracle:
        return False
    when = art.get("when", "")
    if not when:
        return True
    return when == ("pycircuit" if gen_rtl else "vendored")


def vouches(art: dict) -> bool:
    """Whether this artifact, as an input, can on its own say a stage is current.

    Every one can but those that say `vouches: never` — see the artifacts header
    in `harness.yaml`.
    """
    return art.get("vouches") != "never"


def stages(manifest: dict) -> dict[str, dict]:
    """Every stage, in run order — the key order of the manifest's own block."""
    return manifest.get("stages", {})


def artifacts(manifest: dict) -> dict[str, dict]:
    return manifest.get("artifacts", {})


def listed(spec: dict, field: str) -> list[str]:
    """A field that may be one name or a list of them — `from`, `owed`, `classes`."""
    value = spec.get(field, [])
    if not value:
        return []
    return value if isinstance(value, list) else [value]


def lines_of(spec: dict, field: str) -> list[str]:
    """A `|` block as the lines it holds, blank ones dropped."""
    return [one for one in spec.get(field, "").splitlines() if one.strip()]


def writes_of(manifest: dict, stage: str) -> list[str]:
    """What a stage produces — derived from the artifacts, never declared twice."""
    return [name for name, art in artifacts(manifest).items()
            if art.get("by") == stage]


def shell(text: str) -> str:
    """`<...>` to the shell variable it names. An unknown key is left alone so
    `check` can report it rather than this quietly emitting a broken command."""
    for key, var in SHELL_VARS.items():
        text = text.replace(f"<{key}>", var)
    return text


def command_of(stage: dict) -> list[str]:
    """A stage's command lines, each prefixed by how it is run."""
    prefix = RUNNERS.get(stage.get("run", "direct"), "")
    return [shell(prefix + one) for one in lines_of(stage, "owner")]


def implemented(stage: dict) -> bool:
    """(i) in the stage map: something here runs it, rather than reporting a gap."""
    return bool(stage.get("owner") or stage.get("body"))


def graph(manifest: dict) -> tuple[dict[str, tuple[int, int]], list[tuple[str, str, str]]]:
    """Every drawn artifact's place, and the edges between them.

    An artifact is drawn when it declares a `kind:`; the rest are collected into
    the run record and are not boxes. An edge is `(from, artifact, by)` — one per
    input, which is what gives `lec` and `signoff` the two arrows each of them
    needs to be described truthfully.

    Placement is `at:` where the manifest states one, and otherwise DERIVED: the
    column is the artifact's depth in the `from` graph and the row its order
    within that column. That is what lets a design whose flow has a shape nobody
    drew get a figure at all, and it is why a new stage needs no coordinate.
    """
    arts = {name: art for name, art in artifacts(manifest).items() if art.get("kind")}
    # Ordered by the SOURCE artifact and then by the target, both in declaration
    # order, so everything leaving one box is emitted together. The order is not
    # cosmetic: `flow_report.py` assigns an edge its lane within a shared gutter
    # by the order it meets the edges, so a stable one keeps a figure stable
    # across runs.
    rank = {name: i for i, name in enumerate(arts)}
    edges = sorted(((src, name, art.get("by", ""))
                    for name, art in arts.items()
                    for src in listed(art, "from") if src in arts),
                   key=lambda e: (rank[e[0]], rank[e[1]]))

    inputs: dict[str, list[str]] = {name: [] for name in arts}
    for src, dst, _ in edges:
        inputs[dst].append(src)

    depth: dict[str, int] = {}

    def depth_of(name: str, seen: frozenset = frozenset()) -> int:
        """Longest path from a root. A cycle stops at the repeat — `check` is
        where a cycle is reported, so this must not recurse forever meanwhile."""
        if name in depth:
            return depth[name]
        if name in seen or not inputs[name]:
            return 0
        got = 1 + max(depth_of(src, seen | {name}) for src in inputs[name])
        depth[name] = got
        return got

    place: dict[str, tuple[int, int]] = {}
    used: dict[int, int] = {}
    # Every slot the manifest states outright, collected BEFORE any row is
    # derived. `used` is a high-water mark per column filled in declaration
    # order, so a derived artifact declared EARLIER than the `at:` that claims
    # its slot used to take that slot and be drawn underneath it: `implgate`
    # derived (2, 0) and `verilog` states `at: 2 0`, two boxes at one
    # coordinate. Stepping over a stated slot is what keeps "leave `at:` off"
    # true for the next artifact as well.
    taken: set[tuple[int, int]] = set()
    for art in arts.values():
        at = art.get("at", "")
        if at:
            col, row = (int(one) for one in at.split())
            taken.add((col, row))
    for name, art in arts.items():
        at = art.get("at", "")
        if at:
            col, row = (int(one) for one in at.split())
        else:
            col = depth_of(name)
            row = used.get(col, 0)
            while (col, row) in taken:
                row += 1
        used[col] = max(used.get(col, 0), row + 1)
        place[name] = (col, row)
    return place, edges


# ---------------------------------------------------------------- freshness
#
# Whether what a stage last wrote is still worth the disk it is on. Nothing new
# is declared for this: the `artifacts:` block already names the file each stage
# WRITES and the files it was MADE FROM, and that graph answers a second
# question for free — a stage all of whose outputs are present and none of them
# older than any input has nothing left to compute. `scripts/flow.sh
# --freshness` prints the answer and `--reuse` acts on it (TODO #104).
#
# THE 2026-09-01 DEFECT IS WHY THIS IS CAREFUL, AND IT IS IN THIS FILE'S OWN
# HISTORY. ORFS's `make` reported the routed artifacts up to date over a netlist
# with 142 ports against the RTL's 96, and every number in that report described
# a design that had stopped existing. Three rules follow from it, and not one of
# them is a matter of taste:
#
#   * A stage whose inputs this manifest does not name reports `unknown`, never
#     `current`. `check-pycc` writes a tally with no `from:`, so nothing on disk
#     can say whether it still holds — and a verification stage that skips
#     reports green over a hole, which is the same rule `need` follows.
#   * `stale` PROPAGATES. `synth`'s netlist may be newer than the `<top>.v`
#     beside it today and still be stale, because `rtl` is about to rewrite that
#     file before `synth` would ever read it. A freshness table that reads each
#     stage in isolation says exactly the wrong thing about the second one.
#   * `current` is EVIDENCE and never an assertion. Every row carries both
#     timestamps and the file that carries the newer one, so a reader can
#     disagree with it — which is the whole of what `make` would not let anyone
#     do that afternoon.
#
# WHY A HASH AND NOT ONLY AN MTIME. `git checkout`, `git stash` and
# `scripts/slurm/pull.sh` all move mtimes over bytes that did not change, and
# this repository does all three daily; a period-search `pnr` costs three
# quarters of an hour. So when an input LOOKS newer, its content is compared
# against the fingerprint the stage left behind when it last ran, and identical
# bytes leave the stage `current` with the row saying so. The fingerprint is the
# only thing here that is written rather than derived — `<build>/.flow-stamps/`,
# one file per stage.
#
# THE STAMP IS ALSO THE RECORD THAT THE LAST RUN WAS OK (Q-005, D-0021). It is
# written only after `ok`, and `flow.sh` removes it before the stage runs again,
# so a stage that FAILed or was PARTIAL and left its outputs on disk has none —
# and a stage with no stamp is `stale`, never `current`, whatever its mtimes
# say. Otherwise `--reuse` would report a failure as `reused`. The cost is that
# a tree no run has stamped yet reuses nothing the first time.

CURRENT, STALE, ABSENT, UNKNOWN, ALWAYS = (
    "current", "stale", "absent", "unknown", "always")

# The verdicts in the order the table explains them, and what each one claims.
# `n/a` and MISSING are the flow's own words for the same two facts and are
# reported here unchanged rather than translated into a third vocabulary.
FRESHNESS = {
    CURRENT: "every output is present and no input is newer — `--reuse` skips it",
    STALE:   "an input changed, a stage above it will rewrite one, or its last run was not ok",
    ABSENT:  "an output the manifest declares was never written",
    UNKNOWN: "the manifest names nothing on disk that could answer — it runs",
    ALWAYS:  "the stage writes nothing of its own, so there is nothing to reuse",
    NA:      "this design has no need of what the stage does",
    MISSING: "this repository does not implement the stage",
}

# A directory is fingerprinted only when reading it costs less than the stage it
# might save. `designs/<name>/ndf` and the pyCircuit source are kilobytes and are
# exactly the trees a checkout touches; `<build>/sim` is 974 MB and `<build>/pnr`
# is 22 GB, and a freshness check that walks those is a stage of its own. Over
# the cap the row falls back to the mtime and says which it used.
DIGEST_CAP = 64 * 1024 * 1024

# Where a stage records what it read and wrote. Under the BUILD root and not the
# design's own tree, for the reason everything else a run generates is: it is an
# artifact of the run, it is gitignored with the rest of the root, and a
# `--build /tmp/try7` run fingerprints its own artifacts rather than overwriting
# the claims the design's real evidence rests on.
STAMP_DIR = ".flow-stamps"


def fill(design, text: str, build: str = "", variant: str = "base") -> str:
    """`<...>` resolved to a path this file can STAT.

    `shell()`'s counterpart, and a second function rather than a parameter on
    that one, because the two have opposite obligations: `shell()` must NOT
    evaluate — `${PNR_VARIANT}` is rewritten mid-run by the relax-clock search,
    so a value baked in here would be the one that was true when the run started
    — and this one must, because a path with a `${}` left in it cannot be
    stat'd. The run passes the variant it actually settled on.

    `<signoffdir>` is resolved here and not in SHELL_VARS because it is not a
    shell variable: `signoff.sh` keeps the base run at the top of `signoff/` and
    gives an exploration a subdirectory, and `flow_report.py` already spells that
    same split out for the figure.
    """
    values = {
        "name": design.name,
        "ndf": design.ndf,
        "src": design.rtl_root,
        "top": design.top or "top",
        "build": build or design.build,
        "tests": design.tests,
        "surface": design.surface,
        "surface-test": design.surface_test,
        "variant": variant,
        "repo": str(REPO_ROOT),
        "signoffdir": "signoff" if variant == "base" else f"signoff/{variant}",
    }
    for key, value in values.items():
        text = text.replace(f"<{key}>", value or "")
    return text


BYTECODE_DIRS = {"__pycache__"}
BYTECODE_SUFFIXES = {".pyc", ".pyo"}


def _bytecode(rel: Path) -> bool:
    """Whether a path is Python's byte-code cache, which no stage writes on purpose.

    Importing a design's `hw/*.py` inside a run's frozen copy writes a fresh
    `__pycache__/*.pyc` there, and counting it made the next run in that copy
    find every pyCircuit stage stale (P-0012, #162).
    """
    return rel.suffix in BYTECODE_SUFFIXES or any(part in BYTECODE_DIRS for part in rel.parts)


def _files(path: Path) -> list[tuple[Path, object]]:
    """Every regular file at or under a path, each with its one `stat`.

    One stat per file and not three: `<build>/sim` is a verilated model tree and
    the difference is measurable on a check that is supposed to be free.
    Python's byte-code cache is not a file of the path ([[STG-FRESH-003]]).
    """
    try:
        if path.is_file():
            return [(path, path.stat())]
        if path.is_dir():
            out = []
            for p in sorted(path.rglob("*")):
                if _bytecode(p.relative_to(path)):
                    continue
                try:
                    if p.is_file():
                        out.append((p, p.stat()))
                except OSError:
                    continue
            return out
    except OSError:
        return []
    return []


def age(path: Path) -> dict | None:
    """When a path was last written, and by which file — or None if it is not there.

    A directory's age is its NEWEST file, because that is when the stage that
    owns it last wrote there, and an EMPTY directory is not an artifact: it
    reports absent, which is what a half-cleaned build root deserves.
    """
    files = _files(path)
    if not files:
        return None
    witness, st = max(files, key=lambda ps: ps[1].st_mtime)
    return {"mtime": st.st_mtime, "witness": witness, "files": len(files),
            "bytes": sum(s.st_size for _, s in files)}


def digest(path: Path, cap: int = DIGEST_CAP, skip: tuple[str, ...] = ()) -> str:
    """A fingerprint of a path's CONTENT, or "" when it is too big to be worth one.

    A file is its own sha256. A directory is the sha256 of its sorted
    `relpath size sha256` lines, so a file added, removed, renamed or edited
    anywhere under it moves the digest and a touch does not. "" is not a
    failure — it is the honest answer that mtime is all this check can afford
    here, and every row that rests on it says which it used. `skip`: globs over
    a directory's relative paths whose files are left out (`fingerprint: except`).
    """
    files = _files(path)
    if skip and path.is_dir():
        files = [(p, st) for p, st in files
                 if not any(fnmatch.fnmatchcase(p.relative_to(path).as_posix(), g)
                            for g in skip)]
    if not files or sum(s.st_size for _, s in files) > cap:
        return ""
    if len(files) == 1 and files[0][0] == path:
        return _sha256(path)
    h = hashlib.sha256()
    for p, st in files:
        h.update(f"{p.relative_to(path)}\0{st.st_size}\0{_sha256(p)}\n".encode())
    return h.hexdigest()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


# What an artifact's `fingerprint:` may say: the part of a file a stage reads.
FINGERPRINTS = ("make", "keys", "except")


def fingerprint(path: Path, how: str = "") -> str:
    """`digest()`, unless the artifact says which part of the file a stage reads.

    A configuration file is mostly prose. `pnr/config.mk` explains every value
    it sets, and `design.yaml` holds a whole flow table and its reasons beside
    the one line `synth.sh` reads from it. A byte digest would make a stage stale
    over a reworded comment, so an artifact with `fingerprint:` is digested over
    what is read (TODO #174):

    - `make`: the file's make text with comments, blank lines and the layout
      of whitespace dropped, and continued lines joined. Any assignment edited,
      added or removed moves it; a comment does not. Unexpanded on purpose: a
      `$(WORK_HOME)` resolves to a different path in every checkout and frozen
      copy, and the same text must give the same fingerprint in all of them.
    - `keys <k>...`: the values of those top-level keys, in that order, read
      the way `scripts/design.py` reads them; a missing key reads as empty.
    - `except <glob>...`: a directory's digest without the files those globs
      match. The SoC generator writes documentation beside the package `synth`
      compiles, and a reworded `doc/uart.md` must not stale a synthesis.

    "" when the file cannot be read, which, as for `digest()`, means only mtime
    can answer.
    """
    if not how:
        return digest(path)
    kind, _, rest = how.partition(" ")
    if kind == "except":
        return digest(path, skip=tuple(rest.split()))
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    if kind == "make":
        lines = make_text(text)
    elif kind == "keys":
        lines = [f"{key}\t{top_level_value(text, key)}" for key in rest.split()]
    else:
        return ""
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def make_text(text: str) -> list[str]:
    """A makefile's lines as make reads them: continuations joined, comments
    (an unescaped `#` to the end of the line) and blank lines dropped, and every
    run of whitespace one space."""
    out = []
    for line in re.sub(r"\\\n", " ", text).splitlines():
        line = " ".join(re.split(r"(?<!\\)#", line, maxsplit=1)[0].split())
        if line:
            out.append(line)
    return out


def top_level_value(text: str, key: str) -> str:
    """`key:`'s value at the top level of a `design.yaml`, read by
    `scripts/manifest.py`, or "" when the key is not there or the text is not
    a manifest (then only mtime can answer, as for an unreadable file)."""
    try:
        value = DM.M.read(text).get(key, "")
    except DM.M.ManifestError:
        return ""
    return value.strip() if isinstance(value, str) else ""


def input_digest(io: dict, where: str) -> str:
    """The digest the stamp records for one of a stage's inputs, and the one the
    check compares against it: `fingerprint()` with the artifact's own rule."""
    return fingerprint(REPO_ROOT / where, io.get("fingerprint", {}).get(where, ""))


def stamp_path(design, stage: str, build: str = "") -> Path:
    return REPO_ROOT / (build or design.build) / STAMP_DIR / f"{stage}.tsv"


def read_stamp(path: Path) -> dict:
    """A stage's own record of what it read and wrote, as `{meta, in, out}`.

    Missing or unreadable is `{}` and never an error, but it is never
    `current` either: no stamp means the stage's last run did not return ok, or
    no run has stamped it yet (Q-005, D-0021). Anything this cannot parse is
    treated as absent for the same reason — a half-written stamp must not be
    able to make a stale stage look current.
    """
    got: dict = {"meta": {}, "in": {}, "out": {}}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    for line in text.splitlines():
        if line.startswith("# ") and "\t" in line:
            key, _, value = line[2:].partition("\t")
            got["meta"][key] = value
            continue
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 5 or parts[0] not in ("in", "out"):
            return {}
        role, where, mtime, size, sha = parts
        got[role][where] = {"mtime": mtime, "bytes": size, "sha256": sha}
    return got


def stamp_input(stamp: dict, where: str) -> dict:
    """What a stamp recorded for one input, however either side spells its path.

    `flow.sh` stamps with the build root it was given, which is repository-
    relative (`designs/rv32i/build/rv32i_core.v`); the board asks with the root
    it reads from the run's record, which is absolute. Looking the one up by the
    other's spelling found nothing, so every board called a stage whose netlist
    had merely been touched "out of sync" -- the digest that would have cleared
    it was never compared. A frozen copy (`.flow-src/`) links its build root back
    to the checkout's, so the last resort is the file the two names resolve to.
    {} when the stamp has no row for it.
    """
    ins = stamp.get("in", {}) if stamp else {}
    if where in ins:
        return ins[where]
    if os.path.isabs(where):
        rel = _rel(Path(where))
        if rel in ins:
            return ins[rel]
    try:
        real = (REPO_ROOT / where).resolve()
        for key, row in ins.items():
            if (REPO_ROOT / key).resolve() == real:
                return row
    except OSError:
        pass
    return {}


def write_stamp(design, stage: str, io: dict[str, list[str]], meta: dict,
                build: str = "") -> Path:
    """What this stage read and wrote, fingerprinted, for the next run to read.

    Written after the stage returned `ok` and never before: a stamp is a claim
    that these bytes produced those bytes, and a stage that failed halfway has
    not earned one. Inputs carry a digest where one is affordable and outputs
    carry size and mtime only — `collect_run` already hashes the outputs into
    the run's own MANIFEST.tsv, and the question this file answers is about the
    INPUTS: did what this stage read change since it read it.
    """
    out = stamp_path(design, stage, build)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# scripts/flow.sh — what `{stage}` read and wrote when it last returned ok.",
             "# Removed when the stage next starts and rewritten only by its next ok;",
             "# without it the stage is never current, so --reuse runs it again.",
             *(f"# {k}\t{v}" for k, v in meta.items()),
             "# role\tpath\tmtime\tbytes\tsha256"]
    for role in ("in", "out"):
        for where in io.get(role, []):
            got = age(REPO_ROOT / where)
            if not got:
                continue
            sha = input_digest(io, where) if role == "in" else ""
            lines.append(f"{role}\t{where}\t{got['mtime']:.6f}\t{got['bytes']}\t{sha or '-'}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def stage_io(manifest: dict, design, stage: str, build: str = "",
             variant: str = "base") -> dict[str, list[str] | dict[str, str]]:
    """The paths one stage writes and the paths it was made from, for this design.

    Both sides come out of the `artifacts:` block and neither is declared twice:
    outputs are the artifacts whose `by:` names this stage, inputs are the
    `from:` of those artifacts. `applies` drops the four rows that split `synth`
    between its own yosys and ORFS's front-end, so a design never counts the
    other path's files among its own.

    An input whose producing stage is `n/a` for this design is dropped too. The
    GDS is made from `verilog` OR `synthv` — alternatives, not a pair — and
    holding a vendored design's layout against a `<top>.v` no stage of it emits
    would report every routed design stale forever.
    """
    arts = artifacts(manifest)
    gen_rtl = design.flow.get("rtl") == DM.RUN
    oracle = design.oracle
    outs, ins, optional = [], [], []
    prints: dict[str, str] = {}
    for name in writes_of(manifest, stage):
        art = arts[name]
        if not applies(art, gen_rtl, design.hdl, oracle):
            continue
        where = fill(design, art["path"], build, variant)
        outs.append(where)
        if art.get("presence") == "optional":
            optional.append(where)
        for src in listed(art, "from"):
            source = arts.get(src, {})
            if not applies(source, gen_rtl, design.hdl, oracle):
                continue
            by = source.get("by")
            if by and design.stage_verdict(by)[0] != DM.RUN:
                continue
            source_at = fill(design, source.get("path", ""), build, variant)
            if source_at and source_at not in ins:
                ins.append(source_at)
                if source.get("fingerprint"):
                    prints[source_at] = source["fingerprint"]
    # A stage's own outputs are not its inputs, however the graph draws them.
    # `rtl` writes the MLIR, the Verilog lowered from it and the elaboration log
    # read from that, so two of its three arrows start and end inside the stage;
    # counting them made every `rtl` stale against itself.
    ins = [w for w in ins if w not in outs]
    return {"out": outs, "in": ins, "optional": optional,
            "fingerprint": {w: how for w, how in prints.items() if w in ins}}


def freshness(manifest: dict, design, build: str = "",
              variant: str = "base") -> dict[str, dict]:
    """Every stage of one design: is what it last wrote still current?

    In the manifest's own order, which is the run order, which is also a
    topological order of the artifact graph — so a stage is always reached after
    everything that feeds it and `stale` can propagate in one pass.
    """
    arts = artifacts(manifest)
    every = stages(manifest)
    # Artifacts a stage EARLIER in this table is going to rewrite. The whole of
    # the propagation, and the reason it is a set of artifacts and not of stages:
    # what makes `synth` stale is that `<top>.v` is about to change, and the row
    # should be able to say so by name.
    doomed: dict[str, str] = {}
    rows: dict[str, dict] = {}
    # Inputs that can stale a stage and never vouch for one (`vouches: never`).
    side = {fill(design, art["path"], build, variant)
            for art in arts.values() if not vouches(art) and art.get("path")}
    for name, stage in every.items():
        io = stage_io(manifest, design, name, build, variant)
        row = {"stage": name, "outputs": io["out"], "inputs": io["in"],
               "out_time": None, "in_time": None, "witness": "",
               "stamp": read_stamp(stamp_path(design, name, build)),
               "verdict": UNKNOWN, "why": FRESHNESS[UNKNOWN]}
        rows[name] = row
        verdict_now = design.stage_verdict(name)[0]
        if verdict_now != DM.RUN:
            row["verdict"] = NA if verdict_now == DM.NA else verdict_now
            row["why"] = design.stage_verdict(name)[1] or FRESHNESS.get(NA, "")
            continue
        if not implemented(stage):
            row["verdict"] = MISSING
            row["why"] = (lines_of(stage, "missing") or [FRESHNESS[MISSING]])[0]
            continue
        if stage.get("reuse") == "never":
            # Declared, not guessed. `impl` counts hand-written pyCircuit source
            # and runs no tool, so its `src` artifact is an INPUT to the flow
            # wearing a `by:` — a `current` verdict there would be a claim about
            # the author, and propagating a `stale` one would dirty the whole
            # flow over a file the stage is never going to rewrite.
            row["verdict"] = ALWAYS
            row["why"] = (stage.get("reuse-why") or FRESHNESS[ALWAYS]).strip()
            continue
        if not io["out"]:
            row["why"] = f"{name} declares no artifact; nothing on disk can answer for it"
            continue
        if not io["in"]:
            row["why"] = (f"{io['out'][0]} is written by no input this manifest names, "
                          f"so nothing can say whether it still holds")
            continue

        ages = {where: age(REPO_ROOT / where) for where in io["out"] + io["in"]}
        gone = [w for w in io["out"] if not ages[w] and w not in io["optional"]]
        if gone:
            row["verdict"] = ABSENT
            row["why"] = f"{_short(gone[0])} was never written" + (
                f", and {len(gone) - 1} more" if len(gone) > 1 else "")
            doomed.update({w: name for w in io["out"]})
            continue
        # An output the stage writes only under a flag this flow does not pass
        # is not evidence of anything and must not be compared: `<top>.split/`
        # exists only for `gen-rtl.sh --split`, and holding every `rtl` against a
        # file no run of it has ever written reported the stage absent forever.
        for where in io["optional"]:
            if not ages[where]:
                io["out"] = [w for w in io["out"] if w != where]
        if not io["out"]:
            row["why"] = f"{name} wrote none of its optional artifacts; nothing can answer for it"
            continue
        # The OLDEST output and the NEWEST input: the weakest link on each side,
        # so a stage with one output from this morning and one from Tuesday is
        # not reported current on the strength of the fresher half.
        oldest = min((ages[w]["mtime"] for w in io["out"]))
        row["out_time"] = oldest
        present = [w for w in io["in"] if ages[w]]
        row["in_time"] = max((ages[w]["mtime"] for w in present), default=None)
        # Outputs with nothing on disk to hold them against. Not `current`: that
        # verdict is "newer than everything it was made from", and a comparison
        # against nothing establishes it vacuously -- which is the shape of every
        # false "up to date" this model exists to refuse. It can happen honestly:
        # `rv32i` declares the whole generator path and has written no pyCircuit
        # source, so `<src>` is an address and not a tree.
        #
        # An input that says `vouches: never` does not count here. The SDC is
        # one: a changed clock must make `synth` stale, but a vendored design's
        # `synth` names nothing else on disk, and an SDC older than the netlist
        # says nothing about the SystemVerilog the netlist was mapped from
        # (TODO #144a). It is still compared below, so it can only ever stale.
        vouching = [w for w in present if w not in side]
        if not vouching and not [w for w in io["in"] if w in doomed]:
            row["why"] = (f"none of the {len(io['in'])} input(s) {name} is made from is on "
                          f"disk, so nothing can say whether its output still holds")
            if len(present) == 1:
                row["why"] = (f"only {_short(present[0])} is on disk of what {name} is made "
                              f"from, and it is a constraint rather than a source: it can "
                              f"stale the stage but never say it still holds")
            elif present:
                row["why"] = (f"only {_short(present[0])} and {len(present) - 1} more are on "
                              f"disk of what {name} is made from, and they are constraints "
                              f"rather than sources: they can stale the stage but never say "
                              f"it still holds")
            continue

        upstream = [w for w in io["in"] if w in doomed]
        if upstream:
            row["verdict"] = STALE
            row["why"] = (f"after {doomed[upstream[0]]}, which will rewrite "
                          f"{_short(upstream[0])}")
            doomed.update({w: name for w in io["out"]})
            continue

        newer = [w for w in present if ages[w]["mtime"] > oldest]
        touched = []
        for where in newer:
            was = stamp_input(row["stamp"], where)
            now = input_digest(io, where)
            if was.get("sha256") and was["sha256"] != "-" and now and was["sha256"] == now:
                touched.append(where)          # newer mtime, same bytes
                continue
            row["verdict"] = STALE
            row["witness"] = _rel(ages[where]["witness"])
            row["why"] = f"{_short(row['witness'])} changed since {_short(io['out'][0])}"
            doomed.update({w: name for w in io["out"]})
            break
        else:
            # No stamp, no `current` (Q-005, D-0021). The stamp is written only
            # after `ok` and removed when the stage starts again, so its absence
            # says the last run FAILed, was PARTIAL or was stopped — outputs it
            # left on disk are not evidence, and reusing them would report a
            # failure as `reused`. Outputs are doomed: the rerun rewrites them.
            if not row["stamp"]:
                row["verdict"] = STALE
                row["why"] = (f"{name} has no stamp: its last run did not return ok, "
                              f"or no run of this flow has stamped it")
                doomed.update({w: name for w in io["out"]})
                continue
            row["verdict"] = CURRENT
            row["why"] = (f"{len(io['out'])} output(s) newer than "
                          f"{len(present)} input(s)")
            if touched:
                # A fingerprinted input (`fingerprint:`) may have been edited where
                # no stage reads it -- a comment in `config.mk` -- and "its bytes
                # did not change" would then be false.
                what = ("only where no stage reads it" if touched[0] in io["fingerprint"]
                        else "and its bytes did not change")
                verb = "edited" if touched[0] in io["fingerprint"] else "touched"
                row["why"] = (f"{_short(touched[0])} was {verb} {what}"
                              + (f" (+{len(touched) - 1} more)" if len(touched) > 1 else ""))
    # ONE LINE, always. A reason reaches three places that cannot hold a second
    # one: `run.tsv`, where a `reused` row's fourth column is tab-separated and a
    # newline would end the record early; the shell block `flow.sh` evals; and
    # the table above, which is a column of dates. Two of the sources here are
    # `|` blocks a person wrapped at 79 columns -- a stage's `reuse-why:` and a
    # design's own reason for an `n/a` -- so the folding is done once, here,
    # rather than at each of the three readers.
    for row in rows.values():
        row["why"] = " ".join(row["why"].split())
    return rows


def _rel(path: Path) -> str:
    """A path as this repository names it, or as itself when it is not in it.

    `--build /tmp/try7` puts a run's artifacts outside the tree, and
    `relative_to` raises there rather than returning something. A row that
    cannot name the file it is talking about is worse than a long path.
    """
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _short(where: str) -> str:
    """A path as a reader of this table knows it — the build root's own name for
    it, because every row of the table shares the prefix and none of them needs
    to spell it."""
    return where.split("/build/", 1)[-1] if "/build/" in where else where


def when(mtime: float | None) -> str:
    return "—" if not mtime else time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))


def clip(text: str, width: int) -> str:
    """One line, at most `width` columns. Cut at a word where there is one, so a
    truncated reason still ends on something a reader can search the manifest for."""
    one = " ".join(text.split())
    if len(one) <= width:
        return one
    cut = one[:width - 1]
    return (cut[:cut.rfind(" ")] if " " in cut[width // 2:] else cut).rstrip(" ,;") + "…"


def cmd_stages(args) -> int:
    """The stage map — what `scripts/flow.sh --list` prints."""
    manifest = load()
    rows = []
    for name, stage in stages(manifest).items():
        pad = "  " if stage.get("tier") == "verification" else ""
        rows.append(("i" if implemented(stage) else "-", pad + name,
                     stage.get("title", "").strip(), stage.get("map", "")))
        # A sub-step of the stage above it, run inside it, and worth a row of its
        # own because a reader looking for the driver gate will not find it under
        # a stage named for code generation.
        if stage.get("gate-title"):
            rows.append(("i", pad + "  (gate)", stage["gate-title"],
                         stage.get("gate-map", "")))
    wname = max(len(r[1]) for r in rows)
    wtitle = max(len(r[2]) for r in rows)
    print("Stage map — (i) implemented, (-) missing. "
          "Verification stages are indented.\n")
    for mark, name, title, owner in rows:
        colour = c.green if mark == "i" else c.yellow
        print(f"  {colour}{mark}{c.reset}  {name.ljust(wname)}  "
              f"{title.ljust(wtitle)}  {c.grey}{owner}{c.reset}")
    feeds = ndf_feeds(manifest)
    print("\nWhat the NDF feeds — per stage, the script that reads the clauses, "
          "and the roles they generate or name:\n")
    for name, rows in feeds.items():
        for i, (how, roles) in enumerate(rows):
            label = name if i == 0 else ""
            print(f"  {label.ljust(wname)}  {how}: {roles}")
    unfed = [n for n in stages(manifest) if n not in feeds]
    print(f"\n  Nothing in the NDF feeds: {', '.join(unfed)}")
    for body in manifest.get("stage-notes", {}).values():
        print()
        for line in body.splitlines():
            print(f"  {line}" if line.strip() else "")
    return 0


def ndf_feed(manifest: dict, role: dict) -> str:
    """How a role comes out of a design's NDF, or "" when nothing ties it to one.

    Read from the role's own fields: a `manifest:ndf` binding is the clause tree
    itself, a `generator:` writes the role from the clauses (or is owed and not
    written yet), and an `ndf-meta:` binding is a role the NDF names but nothing
    here writes. A role with none of the three arrives with a human, and the
    stage map should not suggest otherwise.
    """
    bound = role.get("bound-by", [])
    bound = bound if isinstance(bound, list) else [bound]
    if "manifest:ndf" in bound:
        return "the clause tree itself"
    gen = role.get("generator", "none")
    if gen != "none":
        script = manifest["generators"].get(gen, {}).get("script", "none")
        if script != "none" and (REPO_ROOT / script).is_file():
            return f"generated by {gen}"
        return f"owed {gen}, not written (by hand today)"
    meta = [b for b in bound if b.startswith("ndf-meta:")]
    if meta:
        return f"named by the NDF ({meta[0]}), {role.get('provenance', 'hand')}"
    return ""


def ndf_feeds(manifest: dict) -> dict[str, list[tuple[str, str]]]:
    """stage -> [(how, what)], in stage order, for the stage map.

    The stage map names each stage's script and nothing it reads, so a reader
    drawing the flow from it sees the NDF enter at `spec` and `impl` only, while
    the golden model, its stimulus and the constraints come out of it too. This
    is that half: a stage whose own script is one of `scripts/ndf*` reads the
    clauses itself, and every other link is read from the `roles:` block, not
    from a second copy of it.
    """
    every_class = {k for r in manifest["roles"].values() for k in role_classes(r)}
    out: dict[str, list[tuple[str, str]]] = {}
    for stage, entry in stages(manifest).items():
        groups: dict[str, list[str]] = {}
        command = f"{entry.get('owner', '')} {entry.get('map', '')}".split()
        script = next((w for w in command if w.startswith("scripts/ndf")), "")
        if script:
            groups["reads the clauses"] = [script]
        for name, role in manifest["roles"].items():
            if stage not in stages_of(role):
                continue
            how = ndf_feed(manifest, role)
            if not how:
                continue
            classes = role_classes(role)
            if set(classes) != every_class:
                how += f" [{', '.join(classes)}]"
            groups.setdefault(how, []).append(name)
        if groups:
            out[stage] = [(how, ", ".join(names)) for how, names in groups.items()]
    return out


def words(text: str) -> str:
    """One command as double-quoted shell words, `${...}` left to expand.

    Split with `shlex` and re-quoted one word per argument, so `flow.sh` can
    `eval "run ${cmd}"` and get the argv the manifest meant: `unit`'s
    `-m "not needs_sim and not needs_rtl"` stays ONE argument, and every path
    that expands to something with a space in it stays one too. Double quotes
    and not single, because the whole point is that `${PNR_VARIANT}` expands
    where it is used.
    """
    out = []
    for word in shlex.split(text):
        out.append('"' + word.replace("\\", "\\\\").replace('"', '\\"') + '"')
    return " ".join(out)


def quoted(text: str) -> str:
    """One whole line as one shell argument — a headline or a reason, which are
    sentences and must not be split into words."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def cmd_stage_env(args) -> int:
    """The stage map as shell assignments, for `flow.sh` to eval.

    The pattern `scripts/design.py env` established, and for its reason: one
    manifest read at the top of a run, and no second parser in bash. Values are
    single-quoted so the `${...}` inside them expands where they are USED, not
    where they are assigned.
    """
    manifest = load()
    every = stages(manifest)

    def emit(key: str, value: str) -> None:
        print(f"{SQ}".join((f"{key}=", value.replace(SQ, SQ_IN_SQ), "")))

    emit("FLOW_STAGES", " ".join(every))
    emit("FLOW_SOFT_FAIL", " ".join(n for n, s in every.items()
                                   if s.get("on-fail") == "soft"))
    emit("FLOW_PARTIAL", " ".join(n for n, s in every.items()
                                  if s.get("on-exit-2") == "partial"))
    emit("FLOW_MISSING_42", " ".join(n for n, s in every.items()
                                     if s.get("on-exit-42") == "missing"))
    emit("FLOW_BODY_SHELL", " ".join(n for n, s in every.items()
                                     if s.get("body") == "shell"))
    arts = artifacts(manifest)
    for name, stage in every.items():
        var = name.replace("-", "_")
        cmd = command_of(stage)
        if cmd:
            emit(f"FLOW_CMD_{var}", "\n".join(words(one) for one in cmd))
        if stage.get("needs-impl"):
            # The VALUE, not a flag: `required` and `rtl` are two different
            # questions about a design's sources and `flow.sh` gates on which.
            emit(f"FLOW_IMPL_{var}", stage["needs-impl"])
        if stage.get("needs-stage"):
            # The stage this one cannot act without, by name. `flow.sh` reads it
            # against THIS RUN's verdicts, so what is emitted is the dependency
            # and never an answer about it.
            emit(f"FLOW_AFTER_{var}", stage["needs-stage"])
        if stage.get("admits-partial"):
            # Which PARTIAL of that predecessor still admits this stage: `by-block`,
            # a block-hardened design's pnr with its top unassembled (D-0039).
            emit(f"FLOW_ADMITS_{var}", stage["admits-partial"])
        # What to call the gap when there is no implementation to run the stage
        # against. The command with every flag it needs answers a question
        # nobody asked; `gap` names the tool and the design.
        gap = stage.get("gap") or (lines_of(stage, "owner") or [""])[0]
        if gap:
            emit(f"FLOW_GAP_{var}", quoted(shell(gap)))
        if stage.get("needs"):
            emit(f"FLOW_NEEDS_{var}",
                 "\n".join(f"{quoted(tool)} {quoted(why)}"
                            for tool, why in stage["needs"].items()))
        if stage.get("requires"):
            emit(f"FLOW_REQUIRES_{var}", quoted(shell(stage["requires"])))
        if stage.get("missing"):
            emit(f"FLOW_MISSING_{var}",
                 " ".join(quoted(shell(one)) for one in lines_of(stage, "missing")))
        tally = [arts[a]["path"] for a in writes_of(manifest, name)
                 if arts[a].get("records") == "stimulus"]
        if tally:
            emit(f"FLOW_TALLY_{var}", shell(tally[0]))
    # Where this design's timing constraints live. `flow.sh` wrote the path out
    # by hand while the `constraints` role beside it already declared one.
    if args.design:
        role = manifest["roles"].get("constraints")
        if role:
            got = resolve(DM.load(args.design), "constraints", role)
            if got["path"]:
                emit("FLOW_SDC", got["path"])
    # The run record's own manifest: what to keep, what to fingerprint, and the
    # stage that wrote each one. `flow.sh` carried this list twice.
    # `applies`, because a run record that lists a file this design's flow cannot
    # write reports it `absent` forever: cva6-ara's `synth` delegates to ORFS and
    # never creates `<build>/synth/`, so three rows there were addressing a
    # directory no run of that design has ever made.
    viewed = DM.load(args.design) if args.design else None
    gen_rtl = (viewed.flow.get("rtl") == DM.RUN) if viewed else True
    for group in ("keep", "stamp"):
        rows = [f"{art['by']}\t{shell(art['path'])}"
                for art in arts.values()
                if art.get("collect") == group and art.get("by")
                and applies(art, gen_rtl, viewed.hdl if viewed else "",
                            viewed.oracle if viewed else "")]
        emit(f"FLOW_COLLECT_{group.upper()}", "\n".join(rows))
    return 0


# ---------------------------------------------------------------- commands

def cmd_freshness(args) -> int:
    """Every stage of one design, with the dates the verdict rests on.

    The table `scripts/flow.sh --freshness` prints. Two columns of clock time,
    because "when was this written" and "when did what it was written from last
    change" are the two facts a reader needs to disagree with the verdict, and
    a single "up to date" is precisely what nobody could disagree with on
    2026-09-01.
    """
    manifest = load()
    design = DM.load(args.design)
    build = args.build or os.environ.get("FLOW_BUILD_ROOT") or design.build
    rows = freshness(manifest, design, build, args.variant)

    if args.shell:
        def emit(key: str, value: str) -> None:
            print(f"{SQ}".join((f"{key}=", value.replace(SQ, SQ_IN_SQ), "")))
        emit("FLOW_CURRENT", " ".join(n for n, r in rows.items()
                                      if r["verdict"] == CURRENT))
        for name, row in rows.items():
            var = name.replace("-", "_")
            emit(f"FLOW_FRESH_{var}", row["verdict"])
            emit(f"FLOW_FRESHWHY_{var}", row["why"])
            emit(f"FLOW_FRESHAT_{var}", when(row["out_time"]))
        return 0

    paint_fresh = {CURRENT: c.green, STALE: c.yellow, ABSENT: c.yellow,
                   UNKNOWN: c.grey, ALWAYS: c.grey, NA: c.grey, MISSING: c.yellow}
    head = ("stage", "verdict", "written", "newest input", "why")
    body, plain = [], []
    for name, row in rows.items():
        # The n/a reasons are paragraphs -- a design's manifest argues its case
        # there and `flow.sh`'s summary prints the whole of it. This table is a
        # column of dates and the sentence has to fit beside them.
        cells = (name, row["verdict"], when(row["out_time"]),
                 when(row["in_time"]), clip(row["why"], 76))
        plain.append(cells)
        colour = paint_fresh.get(row["verdict"], "")
        body.append((name, f"{colour}{row['verdict']}{c.reset}", cells[2], cells[3],
                     f"{c.grey}{cells[4]}{c.reset}"))
    print(f"{c.bold}{design.name}{c.reset} — {build}/ against "
          f"{design.ndf or '⟨no NDF⟩'}"
          f"{', ' + design.rtl_root if design.rtl_root else ''}\n")
    table(head, body, plain)

    reusable = [n for n, r in rows.items() if r["verdict"] == CURRENT]
    print(f"\n  {c.green}{len(reusable)}{c.reset} stage(s) current — "
          f"`scripts/flow.sh --design {design.name} --reuse` skips them and says so "
          f"in its report.")
    print(f"  {c.grey}A `current` row is evidence, not a promise: it names both dates and "
          f"the file\n  that carries the newer one. Nothing here is reused unless "
          f"--reuse is given.{c.reset}")

    if args.artifacts:
        print(f"\n{c.bold}Per artifact{c.reset} — every path the verdicts above were "
              f"measured over.\n")
        arows, aplain = [], []
        for name, row in rows.items():
            if row["verdict"] in (NA, MISSING):
                continue      # a path this design's flow never opens
            for role in ("out", "in"):
                for where in row["outputs" if role == "out" else "inputs"]:
                    got = age(REPO_ROOT / where)
                    size = f"{got['bytes']:,}" if got else "—"
                    files = str(got["files"]) if got else "—"
                    cells = (name, "writes" if role == "out" else "reads",
                             _short(where), when(got["mtime"] if got else None),
                             files, size)
                    aplain.append(cells)
                    arows.append((f"{c.grey}{name}{c.reset}", cells[1], cells[2],
                                  cells[3], cells[4], cells[5]))
        if arows:
            table(("stage", "", "path", "written", "files", "bytes"), arows, aplain)
        else:
            print("  nothing — this design's stages declare no artifacts")
    return 0


def cmd_stamp(args) -> int:
    """Fingerprint what one stage just read and wrote, for the next run to read.

    Called by `flow.sh` after a stage returns `ok`, and by nothing else. Here
    rather than in bash because this file already knows which paths the stage
    touches and already has to hash them the same way the check will — two
    implementations of one fingerprint is how the check comes to disagree with
    the thing it checks.
    """
    manifest = load()
    design = DM.load(args.design)
    build = args.build or os.environ.get("FLOW_BUILD_ROOT") or design.build
    io = stage_io(manifest, design, args.stage, build, args.variant)
    if not io["out"]:
        return 0                      # nothing declared, nothing to stand behind
    meta = {"run": args.run, "commit": args.commit,
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    out = write_stamp(design, args.stage, io, {k: v for k, v in meta.items() if v},
                      build)
    if args.verbose:
        print(out.relative_to(REPO_ROOT))
    return 0


def cmd_classes(args) -> int:
    manifest = load()
    for name, klass in manifest["classes"].items():
        members = sorted(roles_for(manifest, name))
        designs = [d for d in DM.known_designs()
                   if DM.load(d).harness_class == name]
        print(f"{c.bold}{name}{c.reset} — {klass.get('title', '')}")
        print(f"  designs        {', '.join(designs) or '— none'}")
        print(f"  roles          {len(members)}: {', '.join(members)}")
        for field in ("what", "conformance", "ndf-must-specify"):
            body = klass.get(field, "")
            if body:
                print(f"\n  {c.cyan}{field}{c.reset}")
                for line in body.splitlines():
                    print(f"    {line}")
        print()
    return 0


def cmd_roles(args) -> int:
    manifest = load()
    rows, plain = [], []
    for name, role in manifest["roles"].items():
        cells = (name, ",".join(role_classes(role)), role.get("scope", ""),
                 (role.get("bound-by") or ["—"])[0],
                 role.get("generator", "none"), role.get("provenance", ""))
        plain.append(cells)
        gen = role.get("generator", "none")
        script = manifest["generators"].get(gen, {}).get("script", "none") if gen != "none" else "none"
        colour = c.green if script != "none" else (c.red if gen != "none" else c.grey)
        rows.append(cells[:4] + (f"{colour}{gen}{c.reset}", cells[5]))
    table(("role", "classes", "scope", "first binding", "generator", "provenance"), rows, plain)
    print()
    print(f"{c.grey}A generator in red is named by harness.yaml and does not exist. "
          f"See `harness.py report`.{c.reset}")
    return 0


def cmd_show(args) -> int:
    manifest = load()
    design = DM.load(args.design)
    klass = design.harness_class
    if not klass:
        print(f"{design.name}: no `class:` in {design.path.relative_to(REPO_ROOT)} — "
              f"nothing says which harness this design needs")
        return 1
    if klass not in manifest["classes"]:
        print(f"{design.name}: class {klass!r} is not one of "
              f"{', '.join(manifest['classes'])}")
        return 1

    print(f"{c.bold}{design.name}{c.reset} — {design.title}")
    print(f"  class      {klass} — {manifest['classes'][klass].get('title', '')}")
    print(f"  manifest   {design.path.relative_to(REPO_ROOT)}")
    print(f"  ndf        {design.ndf}")
    print()

    results = resolve_design(manifest, design)
    rows, plain = [], []
    for r in results:
        detail = r["path"] or r["detail"]
        plain.append((r["role"], r["verdict"], r["via"] or "—", detail))
        rows.append((r["role"], paint(r["verdict"]), r["via"] or "—", detail))
    table(("role", "", "bound by", "artifact"), rows, plain)

    counts = {v: sum(1 for r in results if r["verdict"] == v)
              for v in (PRESENT, MISSING, UNBOUND, NA)}
    print()
    print(f"  {counts[PRESENT]} present · {counts[MISSING]} MISSING · "
          f"{counts[UNBOUND]} unbound · {counts[NA]} n/a")
    for r in results:
        if r["conflicts"]:
            print(f"  {c.red}!{c.reset} {r['role']}: also bound to "
                  f"{', '.join(r['conflicts'])}")
    return 0


def headline(manifest: dict) -> tuple[str, str]:
    """The two numbers of HAR-VRD-003, as the two lines `report` ends its
    coverage with — and as README.md quotes them (`sync_readme`)."""
    gens = manifest["generators"].values()
    have = sum(1 for g in gens if g.get("script", "none") != "none")
    owned = sum(len(g.get("writes", [])) for g in gens if g.get("script", "none") != "none")
    roles = manifest["roles"].values()
    reproducible = sum(1 for r in roles if r.get("provenance") in ("generated", "agentic"))
    # A vendored role is on neither side of the count: generating it here would
    # be wrong, so it is not a gap, and it does not come out of a new NDF either
    # (HAR-PROV-005, Q-003).
    vendored = sum(1 for r in roles if r.get("provenance") == "vendored")
    counted = len(manifest["roles"]) - vendored
    return (f"{have} of {len(manifest['generators'])} named generators exist; they own "
            f"{owned} of {len(manifest['roles'])} roles.",
            f"{reproducible} of {counted} roles survive a new NDF; the other "
            f"{counted - reproducible} arrive with a human; {vendored} "
            f"{'is' if vendored == 1 else 'are'} vendored.")


# README.md quotes the headline as the repository's claim, so every `report`
# run puts what it just computed there (CLI-OUT-004). Only the region between
# these two comments is generated; the prose around it carries no number.
README = REPO_ROOT / "README.md"
README_TAG = "harness-report"
README_REGION = re.compile(rf"(<!--\s*{README_TAG}:[^>]*-->\n)(.*?)(<!--\s*/{README_TAG}\s*-->)",
                           re.DOTALL)


def readme_region(lines: tuple[str, ...]) -> str:
    """What the README holds between its `harness-report` markers."""
    body = "".join(f"  {line}\n" for line in lines)
    return f"```console\n$ scripts/harness.py report\n{body}```\n"


def sync_readme(lines: tuple[str, ...], path: Path = README) -> str:
    """Rewrite README.md's quoted headline when it is not `lines`.

    Returns the one line `report` prints about it, or "" when the README
    already agrees (it is then not touched). A tree with no README, as in a
    copy of `scripts/` alone, has nothing to keep true; a README that has lost
    its markers is said, not guessed at."""
    if not path.is_file():
        return ""
    text = path.read_text()
    match = README_REGION.search(text)
    if match is None:
        return (f"{_rel(path)} has no <!-- {README_TAG}: --> region; "
                f"its quoted headline was not checked")
    want = readme_region(lines)
    if match.group(2) == want:
        return ""
    path.write_text(text[:match.start(2)] + want + text[match.end(2):])
    return f"{_rel(path)}: its quoted headline was stale; rewritten from this run"


def cmd_report(args) -> int:
    """The gap list: what stands between a new NDF and a generated design."""
    manifest = load()
    names = [args.design] if args.design else DM.known_designs()
    designs = [DM.load(n) for n in names]

    print(f"{c.bold}Harness coverage — what exists, per design and per role{c.reset}\n")
    head = ("role", "from") + tuple(d.name for d in designs)
    rows, plain = [], []
    every = {d.name: {r["role"]: r for r in resolve_design(manifest, d)} for d in designs}
    for name, role in manifest["roles"].items():
        # `from` is the column that answers the question this file was written
        # for. A role can be `present` in every tree and still be `hand` in every
        # tree, and then the repository has one harness per design rather than
        # one generator — which is the state of every row the headline counts
        # as arriving with a human.
        prov = role.get("provenance", "")
        cells_plain, cells = [name, prov], [name, f"{c.green if prov in ('generated', 'agentic') else c.grey}{prov}{c.reset}"]
        for d in designs:
            r = every[d.name].get(name)
            verdict = r["verdict"] if r else "—"
            cells_plain.append(verdict)
            cells.append(paint(verdict) if r else f"{c.grey}—{c.reset}")
        rows.append(tuple(cells))
        plain.append(tuple(cells_plain))
    table(head, rows, plain)
    print(f"\n{c.grey}— means the role belongs to the other class; `from` is how the artifact\n"
          f"came to exist, and only `generated` and `agentic` survive a new NDF.{c.reset}")

    print(f"\n{c.bold}Unbound — nothing names the artifact, so nothing can generate it{c.reset}\n")
    unbound = [(d.name, r) for d in designs for r in every[d.name].values()
               if r["verdict"] == UNBOUND]
    if unbound:
        for name, r in unbound:
            role = manifest["roles"][r["role"]]
            print(f"  {name:<10} {r['role']:<20} would be bound by "
                  f"{', '.join(role.get('bound-by', [])) or '—'}")
    else:
        print("  none")

    print(f"\n{c.bold}Generators — what turns the NDF into each role{c.reset}\n")
    grows, gplain = [], []
    for gen, spec in manifest["generators"].items():
        script = spec.get("script", "none")
        owns = spec.get("writes", [])
        exists = script != "none" and (REPO_ROOT / script).is_file()
        cells = (gen, script, spec.get("provenance", ""), str(len(owns)),
                 "yes" if exists else "NO")
        gplain.append(cells)
        colour = c.green if exists else c.red
        grows.append(cells[:4] + (f"{colour}{cells[4]}{c.reset}",))
    table(("generator", "script", "provenance", "roles", "exists"), grows, gplain)

    lines = headline(manifest)
    print()
    for line in lines:
        print(f"  {line}")
    print(f"  {c.grey}`harness.py show <design>` prints the reason behind every n/a, in the\n"
          f"  words of the manifest that declared it. The burn-down is TODO #86.{c.reset}")
    synced = sync_readme(lines)
    if synced:
        print(f"  {c.yellow}{synced}{c.reset}")

    # TODO.md lives in the private half (a link into verilax-private/); a clone
    # without it reports the designs and the worktrees, not the list.
    todo = load_todo() if TODO.is_file() else None
    print()
    if todo is not None:
        print_todo(todo, load_problems(), touched=problem_touched())
    else:
        print(f"{c.grey}No TODO.md here: the list is kept in the private half.{c.reset}")
    primary = main_checkout()
    if primary is not None:
        print()
        print_worktrees(primary, todo["by_id"] if todo else {})
    return 0


def cmd_check(args) -> int:
    """Does the manifest describe this repository, or does it describe a wish?"""
    manifest = load()
    bad = 0

    for name, role in manifest["roles"].items():
        for klass in role_classes(role):
            if klass not in manifest["classes"]:
                print(f"role {name}: class {klass!r} is not declared under classes:")
                bad += 1
        for stage in stages_of(role):
            if stage not in DM.STAGES:
                print(f"role {name}: {stage!r} is not a flow.sh stage "
                      f"(see scripts/design.py STAGES)")
                bad += 1
        gen = role.get("generator", "none")
        if gen != "none" and gen not in manifest["generators"]:
            print(f"role {name}: generator {gen!r} is not declared under generators:")
            bad += 1
        for binding in role.get("bound-by", []):
            kind = binding.split(":", 1)[0]
            if kind not in manifest["bindings"]:
                print(f"role {name}: binding kind {kind!r} is not declared under bindings:")
                bad += 1
        if role.get("provenance") not in manifest["provenance"]:
            print(f"role {name}: provenance {role.get('provenance')!r} is not declared")
            bad += 1

    # ---- the stage map: every stage answers for every class -----------------
    # `design.py` takes its stage list from the same reader (scripts/manifest.py),
    # so the two can no longer disagree; what can go wrong is a stage with no
    # default, or one that leaves a class unanswered (TODO #197).
    every = stages(manifest)
    for problem in DM.M.default_problems(manifest):
        print(problem)
        bad += 1

    for name, stage in every.items():
        # `missing:` is two different things and the difference is `requires:`.
        # Alone, it says this repository does not implement the stage — that is
        # the (-) in the stage map. Beside a `requires:` it is the guard's answer
        # for a design whose own artifact is not there, and the stage still has a
        # command for the designs where it is.
        how = [k for k in ("owner", "body") if stage.get(k)]
        if stage.get("requires"):
            if not (how and stage.get("missing")):
                print(f"stage {name}: requires: needs both a command and the "
                      f"missing: body to report when the path is not there")
                bad += 1
        elif len(how) + bool(stage.get("missing")) != 1:
            print(f"stage {name}: names {how + ['missing'] * bool(stage.get('missing')) or 'none'} "
                  f"of owner/body/missing — a stage runs a command, or has a body "
                  f"here, or reports a gap")
            bad += 1
        if not stage.get("map"):
            print(f"stage {name}: no map: — the stage table has a column for who owns it")
            bad += 1
        for field, allowed in (("run", tuple(RUNNERS)), ("body", ("shell",)),
                               ("on-fail", ("soft",)), ("on-exit-2", ("partial",)),
                               ("on-exit-42", ("missing",)),
                               ("tier", ("verification",)),
                               ("reuse", ("never",)),
                               ("needs-impl", ("required", "rtl")),
                               ("admits-partial", ("by-block",))):
            value = stage.get(field)
            if value and value not in allowed:
                print(f"stage {name}: {field} {value!r} is not one of {allowed}")
                bad += 1
        # `reuse: never` takes a stage out of the freshness model in both
        # directions -- it is never `current` and it never makes anything below
        # it stale -- and a claim that strong states its reason in the row that
        # makes it, where `--freshness` prints it, rather than in prose a reader
        # has to go and find.
        if stage.get("reuse") and not stage.get("reuse-why"):
            print(f"stage {name}: reuse: {stage['reuse']} and no reuse-why: — "
                  f"--freshness prints that line as the verdict's reason")
            bad += 1
        if stage.get("reuse-why") and not stage.get("reuse"):
            print(f"stage {name}: reuse-why: with no reuse: — it explains nothing")
            bad += 1
        # A dependency that names a stage AFTER this one, or a stage that does not
        # exist, is a gate that can never be satisfied -- and because an unmet gate
        # skips silently rather than failing, nothing downstream would ever say so.
        need_stage = stage.get("needs-stage")
        if stage.get("admits-partial") and not need_stage:
            print(f"stage {name}: admits-partial without a needs-stage it could relax")
            bad += 1
        if need_stage:
            order = list(every)
            if need_stage not in every:
                print(f"stage {name}: needs-stage {need_stage!r} is not a stage in this file")
                bad += 1
            elif order.index(need_stage) >= order.index(name):
                print(f"stage {name}: needs-stage {need_stage!r} does not run before it")
                bad += 1
        for role in listed(stage, "owed"):
            if role not in manifest["roles"]:
                print(f"stage {name}: owed {role!r} is not a role in this file")
                bad += 1
        for text in command_of(stage) + lines_of(stage, "missing") + [stage.get("requires", "")]:
            for left in re.findall(r"<([a-z-]+)>", text):
                if left not in SHELL_VARS:
                    print(f"stage {name}: <{left}> is not a template key "
                          f"({', '.join(SHELL_VARS)})")
                    bad += 1

    # ---- the artifacts, and the graph they make -----------------------------
    arts = artifacts(manifest)
    for name, art in arts.items():
        if not art.get("path"):
            print(f"artifact {name}: no path:")
            bad += 1
        if art.get("by") and art["by"] not in every:
            print(f"artifact {name}: written by {art['by']!r}, which is not a stage")
            bad += 1
        for src in listed(art, "from"):
            if src not in arts:
                print(f"artifact {name}: made from {src!r}, which is not an artifact")
                bad += 1
        if "vouches" in art and vouches(art):
            print(f"artifact {name}: vouches {art['vouches']!r} — only `never` means anything")
            bad += 1
        if not vouches(art) and not art.get("why"):
            print(f"artifact {name}: vouches: never and no why: — say what it cannot answer for")
            bad += 1
        for field, allowed in (("kind", KINDS), ("collect", ("keep", "stamp")),
                               ("records", ("stimulus",)), ("when", WHENS),
                               ("oracle", ORACLES),
                               ("hdl", ("pycircuit", *DM.HDLS)),
                               ("presence", ("optional",))):
            value = art.get(field)
            if value and value not in allowed:
                print(f"artifact {name}: {field} {value!r} is not one of {allowed}")
                bad += 1
        how = art.get("fingerprint", "")
        if how:
            kind_, _, keys_ = how.partition(" ")
            if kind_ not in FINGERPRINTS:
                print(f"artifact {name}: fingerprint {how!r} is not one of "
                      f"{', '.join(FINGERPRINTS)}")
                bad += 1
            elif (kind_ in ("keys", "except")) != bool(keys_.split()):
                print(f"artifact {name}: fingerprint {how!r} — `keys` names the keys and "
                      f"`except` the globs, and nothing else takes arguments")
                bad += 1
            if art.get("by") and kind_ != "except":
                print(f"artifact {name}: fingerprint on a file a stage writes — it is "
                      f"for a hand-written input")
                bad += 1
        if art.get("kind") and not art.get("title"):
            print(f"artifact {name}: drawn (it has a kind) and has no title")
            bad += 1
        at = art.get("at", "")
        if at and not re.fullmatch(r"\d+ \d+", at):
            print(f"artifact {name}: at {at!r} is not a column and a row")
            bad += 1
        if art.get("collect") and not art.get("by"):
            print(f"artifact {name}: collected, and nothing says which stage wrote it")
            bad += 1
        # `presence: optional` says a stage writes this only under a flag the
        # flow does not always pass, and the freshness check reads it as "an
        # absence here is not evidence". A row that says so without saying WHY
        # is a hole the next reader has to re-derive from the stage's script.
        if art.get("presence") == "optional" and not art.get("why"):
            print(f"artifact {name}: presence: optional and no why: — say what writes it")
            bad += 1

    # A cycle would make the figure's own layout meaningless, and `graph`'s depth
    # walk stops at the repeat rather than reporting it, so it is asked here.
    inputs = {name: [s for s in listed(art, "from") if s in arts]
              for name, art in arts.items()}
    for name in arts:
        seen, front = set(), list(inputs[name])
        while front:
            one = front.pop()
            if one == name:
                print(f"artifact {name}: is made, transitively, from itself")
                bad += 1
                break
            if one in seen:
                continue
            seen.add(one)
            front += inputs.get(one, [])

    for gen, spec in manifest["generators"].items():
        for role in spec.get("writes", []):
            if role not in manifest["roles"]:
                print(f"generator {gen}: writes {role!r}, which is not a role")
                bad += 1
            elif manifest["roles"][role].get("generator") != gen:
                print(f"generator {gen}: claims {role!r}, which names "
                      f"{manifest['roles'][role].get('generator')!r} instead")
                bad += 1

    names = [args.design] if args.design else DM.known_designs()
    for name in names:
        design = DM.load(name)
        klass = design.harness_class
        if not klass:
            print(f"{name}: no `class:` — nothing says which harness this design needs")
            bad += 1
            continue
        if klass not in manifest["classes"]:
            print(f"{name}: class {klass!r} is not one of {', '.join(manifest['classes'])}")
            bad += 1
            continue
        for role in design.harness:
            if role not in manifest["roles"]:
                print(f"{name}: harness.{role} is not a role in harness.yaml")
                bad += 1
            elif klass not in role_classes(manifest["roles"][role]):
                print(f"{name}: harness.{role} belongs to "
                      f"{'/'.join(role_classes(manifest['roles'][role]))}, not to {klass}")
                bad += 1
        for r in resolve_design(manifest, design):
            if r["conflicts"]:
                print(f"{name}: {r['role']} resolves to {r['path']} via {r['via']} "
                      f"and also to {', '.join(r['conflicts'])} — two addresses for "
                      f"one artifact")
                bad += 1

    print(f"\n{'FAIL' if bad else 'ok'}: {bad} problem(s)" if bad else "harness.yaml: ok")
    return 1 if bad else 0


# ---------------------------------------------------------------- the project
#
# `report` is the harness's own answer — the roles — and then the two facts a
# reader asks next: what is left on the list, and which trees hold work that
# is not on `main` yet. Both readers live here because this is the script a
# reader opens first; both stay stdlib-only, and the second asks git rather
# than keeping a record that git would eventually disagree with.

TODO = REPO_ROOT / "TODO.md"
PROBLEMS = REPO_ROOT / "PROBLEMS.md"
WT_DIR = Path(".agents") / "worktrees"
MAIN_BRANCH = "main"

STATE = {" ": "open", "~": "in progress", "x": "done", "-": "dropped"}
MARK = {state: f"[{mark}]" for mark, state in STATE.items()}
STATE_ORDER = ("done", "in progress", "open", "dropped")
REMAINING = ("open", "in progress")

ITEM_RE = re.compile(r"^(?P<indent>[ \t]*)- \[(?P<state>[ x~-])\] (?P<text>.*)$")
_ID = r"R?\d+(?:[a-z]\d*)?"            # #131, #131c, #132g3
ID_RE = re.compile(rf"^\**#({_ID})\b")
REF_RE = re.compile(rf"#({_ID})\b")
NEEDS_RE = re.compile(r"\(needs ([^)]*)\)")
_DATE = r"\d{4}-\d{2}-\d{2}"
CLOSED_RE = re.compile(rf"— (?:done|decided|not taken|dropped) ({_DATE})")
# A done item names the commit that did its work: `— done YYYY-MM-DD, <sha>`,
# the sha `wt.sh land` printed (main's, after the rebase), or `no commit` when
# the item changed no tracked file. Checked for items closed on or after
# CLOSE_COMMIT_SINCE; earlier closes stay as they were written.
CLOSE_COMMIT_SINCE = "2026-12-03"
# The one line written at the close: what the item did, after `— done <date>, <sha>:`.
CLOSE_NOTE_RE = re.compile(rf"— (?:done|decided|not taken|dropped) {_DATE}[^:\n]*?: (?P<note>.+)")
CLOSE_COMMIT_RE = re.compile(rf"— (?:done|decided) {_DATE}[^:\n]*?"
                             r"(?:\b(?P<sha>[0-9a-f]{7,40})\b|(?P<none>no commit))")
# `— ~ <who>, session <id>[ (…)], <date>`, TODO.md's form, or meridian's
# `— ~ <who> (session <id>), <date>`.
CLAIM_RE = re.compile(rf"— ~ (?P<who>[^,(]+?)(?:, session (?P<session>\S+?)(?: \([^)]*\))?"
                      rf"| \(session (?P<psession>[^)\s]+)\)), (?P<date>{_DATE})")
RECLAIM_RE = re.compile(rf"re-claimed ({_DATE})")
NEXT_RE = re.compile(r"^Next (?P<kind>free|recurring) id: \*\*#(?P<id>R?\d+)\*\*")
SLUG_ITEM_RE = re.compile(rf"^todo-({_ID})$")
# What an item waits on, in a form the dispatcher reads (meridian's waiting.py):
# `(waiting: user)`, `(waiting: #120o)`, `(waiting: slurm <jobid> … [check-by
# YYYY-MM-DD])`, or `(waiting: file [host:]<path or glob> …)`. Meridian never
# dispatches the item while it holds and re-checks it every round; the agent it
# sends once the wait has ended deletes the field. One per item, in the item's
# own text. A slurm wait's `check-by` is when meridian sends a read-only
# progress check while the job still runs (48 h after the field's line was last
# committed when it has none); that check writes the status line and a new date.
WAITING_RE = re.compile(r"\(waiting:\s*([^)\n]+?)\s*\)", re.I)
_WAIT_PATH = r"(?:[A-Za-z0-9][\w.-]*:(?=[/~]))?[\w./*?\[\]~+@=,-]+"
WAITING_FORM_RE = re.compile(rf"user|(?:#{_ID}[\s,]*(?:and\s+)?)+|slurm(?:\s+\d+(?:_\d+)?,?)+"
                             rf"(?:\s+check-by\s+{_DATE})?|file(?:\s+{_WAIT_PATH})+", re.I)
# A recurring item's cadence, at the end of its header: `— every week; last
# 2026-12-14`. Meridian dispatches the item when last + cadence is due, and
# first when it is past that; `todo` prints it OVERDUE.
CADENCE_RE = re.compile(rf"— every (?P<every>[^;\n—]+?); last (?P<last>never|{_DATE})")
_CADENCE_UNIT = re.compile(r"(?:(\d+)\s*)?(hour|day|week|month|quarter|year)s?", re.I)
# `last` is a date, so a cadence shorter than a day is due every day.
_UNIT_DAYS = {"hour": 0, "day": 1, "week": 7, "month": 30, "quarter": 91, "year": 365}
GOALS_RE = re.compile(r"^\W*Goals\b")       # `## 🎯 Goals — …`
GOAL_HEAD_RE = re.compile(r"^###\s+(?P<goal>G\d+)\b")   # `### G3 — …` under the Goals
# An open item is a plan, not a log: about this many lines of 100 columns
# (a longer physical line counts as several). Over it, `todo` warns — never
# fails — and the run log belongs in the archive or the design's ITERATIONS.
ITEM_CAP = 40
ITEM_COLUMNS = 100
# The cap that bites: an open item over this many lines takes no new lines
# until its log moves out. `todo-cap` refuses a TODO.md commit that grows one
# (link-private.sh commit runs it); a trim, or an edit in place that keeps its
# size, always passes.
ITEM_HARD_CAP = 80
# A dependency clause, in every spelling the dispatcher reads (meridian's
# todo.py), so the archiver can mark one met once the item it names has left.
DEP_CLAUSE_RE = re.compile(r"\((?P<kw>needs|depends on|after|requires)\s+(?P<refs>[^)]+)\)", re.I)
DEP_MET = {"needs": "needed", "depends on": "depended on", "after": "came after",
           "requires": "required"}
REF_LIST_RE = re.compile(rf"(?:#{_ID}[\s,]*(?:and\s+)?)+")
# What waits on the user: one dated line per decision under `## 🚧 NEEDS USER
# INPUT`, not a checkbox, so no dispatcher reads it as work —
#     - ⏳ 2026-12-15 09:40 · #200 · <what is asked, ending in a question mark>
# since when (local date and time), which item(s) it holds (`no item` for a
# decision no item exists for yet, such as whether to open one), what is asked. The
# agent that stops for the user adds it; whoever records the answer removes it.
# `todo` prints these first; scripts/notify_user.py messages the user about one
# left unanswered for 30 minutes (inside working hours).
USER_INPUT_RE = re.compile(r"NEEDS USER INPUT")
DECISION_MARK = "- ⏳"
DECISION_RE = re.compile(rf"^- ⏳ (?P<date>{_DATE})(?: (?P<time>\d{{1,2}}:\d{{2}}))? · "
                         rf"(?P<refs>#{_ID}(?:,? #{_ID})*|no item) · (?P<ask>\S.*)$")


def todo_items(text: str) -> dict:
    """`TODO.md` as data: every checkbox item, with its state, id, section and tail.

    An item is a `- [ ]` line plus the lines under it that are indented deeper
    than it, up to the next item, a heading, or an unindented line — a
    paragraph at the section's own indent is the section's prose, not the
    item's, so a date in it is never read as the item's. A nested item belongs
    to the top-level item above it, and the parent's own text ends where its
    first sub-item begins. Nothing else in the file is parsed: the convention
    block's `- \\`- [ ]\\`` examples are not items, and the two `Next … id`
    counters are read as counters.
    """
    items: list[dict] = []
    counters: dict[str, str] = {}
    goals: list[tuple[int, str, str]] = []  # (line, which half, text) of the Goals section
    decisions: list[dict] = []              # the `- ⏳` lines under NEEDS USER INPUT
    half = ""                               # "achieved" / "required" while inside a goal
    goal = ""                               # `G3` while under `### G3 — …` in the Goals
    goal_rows: list[dict] = []              # the Goals' table rows, cell by cell
    section = ""
    current: dict | None = None            # the item still collecting lines
    parent: dict | None = None             # the last top-level item
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            if line.startswith("## "):
                section = line[3:].strip()
                goal = ""
            m = GOAL_HEAD_RE.match(line)
            if m:
                goal = m["goal"]
            current = parent = None
            half = ""
            continue
        if GOALS_RE.search(section):
            # The map, not items: prose bullets and a table, read for their refs.
            if line.startswith("|"):
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                if len(cells) >= 3 and not set(cells[0]) <= set("-: "):
                    goals.append((n, "achieved", " ".join(cells[:-1])))
                    goals.append((n, "required", cells[-1]))
                    goal_rows.append({"line": n, "goal": goal, "row": cells[0],
                                      "achieved": " ".join(cells[1:-1]), "required": cells[-1]})
                continue
            if line.startswith("- "):
                half = ("achieved" if line.startswith("- **Achieved")
                        else "required" if line.startswith("- **Still required") else "")
            elif not line.strip():
                half = ""
            goals.append((n, half, line))
            continue
        m = NEXT_RE.match(line)
        if m:
            counters[m["kind"]] = m["id"]
            current = None
            continue
        if line.startswith(DECISION_MARK) and USER_INPUT_RE.search(section):
            current = None
            m = DECISION_RE.match(line)
            decisions.append({"line": n, "last": n, "raw": line, "ok": bool(m),
                              "date": m["date"] if m else "", "time": (m["time"] or "") if m else "",
                              "refs": REF_RE.findall(m["refs"]) if m else [],
                              "ask": m["ask"].strip() if m else ""})
            continue
        if decisions and decisions[-1]["last"] == n - 1 and line.startswith("  ") \
                and not ITEM_RE.match(line):
            decisions[-1]["last"] = n           # a decision's continuation line
            decisions[-1]["ask"] += " " + line.strip()
            continue
        m = ITEM_RE.match(line)
        if m:
            indent = len(m["indent"].expandtabs(4))
            body = m["text"].strip()
            found = ID_RE.match(body)
            item = {"id": found.group(1) if found else "", "state": STATE[m["state"]],
                    "section": section, "line": n, "end": n, "indent": indent,
                    "parent": "", "lines": [body], "subs": []}
            if indent == 0:
                parent = item
            elif parent is not None:
                item["parent"] = parent["id"]
                parent["subs"].append(item)
                parent["end"] = n
            items.append(item)
            current = item
            continue
        if current is None or not line.strip():
            continue
        if len(line) - len(line.lstrip()) <= current["indent"]:
            current = None                 # section prose; the item is over
            continue
        current["lines"].append(line.strip())
        current["end"] = n
        if parent is not None and current is not parent:
            parent["end"] = n

    by_id = {i["id"]: i for i in items if i["id"]}
    rows = text.splitlines()
    for item in items:
        _finish_item(item, by_id)
        item["size"] = sum(max(1, -(-len(row.rstrip()) // ITEM_COLUMNS))
                           for row in rows[item["line"] - 1:item["end"]])
    return {"items": items, "next": counters, "by_id": by_id, "goals": goals,
            "goal_rows": goal_rows, "decisions": decisions}


def _finish_item(item: dict, by_id: dict[str, dict]) -> None:
    body = " ".join(item["lines"])
    bold = re.search(r"\*\*(.+?)\*\*", body)
    if bold:
        title = bold.group(1)
    else:
        title = ID_RE.sub("", body, count=1).strip()
        title = re.split(r" — | \(needs ", title, maxsplit=1)[0]
    item["title"] = title.strip().rstrip(".")
    item["needs"] = [ref for group in NEEDS_RE.findall(body) for ref in REF_RE.findall(group)]
    # A need that is not in the file was dropped with the design it belonged
    # to ("a gap means dropped"); it blocks nothing here.
    item["blocked_by"] = [ref for ref in item["needs"]
                          if by_id.get(ref, {}).get("state") in REMAINING]
    item["waiting"] = [w.strip() for w in WAITING_RE.findall(body)]
    item["cadences"] = [(m["every"].strip(), m["last"]) for m in CADENCE_RE.finditer(body)]
    item["date"] = item["who"] = item["session"] = item["commit"] = item["note"] = ""
    if item["state"] in ("done", "dropped"):
        closed = CLOSED_RE.search(body)
        item["date"] = closed.group(1) if closed else ""
        note = CLOSE_NOTE_RE.search(body)
        item["note"] = note["note"].strip() if note else ""
        named = CLOSE_COMMIT_RE.search(body)
        if named:
            item["commit"] = named["sha"] or "no commit"
    elif item["state"] == "in progress":
        claims = list(CLAIM_RE.finditer(body))
        if claims:
            last = claims[-1]
            item["who"], item["date"] = last["who"], last["date"]
            item["session"] = last["session"] or last["psession"]
        again = RECLAIM_RE.findall(body)
        if again:
            item["date"] = again[-1]
    del item["lines"]


def load_todo(path: Path = TODO) -> dict:
    if not path.is_file():
        raise SystemExit(f"harness: no TODO list at {_rel(path)} -- it is kept in the private half "
                         "(a link into verilax-private/), which this clone does not have")
    data = todo_items(path.read_text())
    data["archived"] = load_archive(archive_dir(path))
    # The real list is held to the boards; a scratch list (a test's) to none.
    # Boards are ignored files, written where the flow runs — the main
    # checkout — so a worktree reads main's.
    data["boards"] = (main_checkout() or REPO_ROOT) if path == TODO else None
    return data


# The archive ------------------------------------------------------------------
#
# Closed items leave TODO.md for `TODO-archive/YYYY-MM.md` beside the list's own
# file (the directory the link resolves into), by the month they closed. Their
# ids stay allocated and resolvable: Goals go on citing them, a need on one is
# met, and `todo` reads the directory so no citation dangles. `todo-archive`
# moves them; the weekly cleanup runs it once a month.

ARCHIVE_SUBS = "Sub-items of items still in TODO.md"
# The clean tree's item: a session that has read another design may not edit
# its block (.agents/hooks/clean-room.py), and the archiver cannot know which
# session runs it, so it leaves that block whole — sub-items and needs alike.
CLEAN_ROOM_ITEMS = ("141",)


def archive_dir(todo: Path = TODO) -> Path:
    return todo.resolve().parent / "TODO-archive"


def load_archive(directory: Path) -> dict[str, dict]:
    """Every archived item with an id → its parsed item, plus `file`."""
    out: dict[str, dict] = {}
    if not directory.is_dir():
        return out
    for f in sorted(directory.glob("*.md")):
        for item in todo_items(f.read_text())["items"]:
            if item["id"]:
                item["file"] = f.name
                out.setdefault(item["id"], item)
    return out


def _indent(row: str) -> int:
    return len(row) - len(row.lstrip())


def item_blocks(rows: list[str], data: dict) -> dict[int, int]:
    """Each item's line → the last line of its block: the item, every deeper
    line under it (its prose and its own sub-items), and blank lines between
    them, up to the next line at its indent or shallower, or a heading."""
    out = {}
    for item in data["items"]:
        start = item["line"]
        last = start
        k = start                          # 0-based index of the line after `start`
        while k < len(rows):
            row = rows[k]
            if row.startswith("#") or NEXT_RE.match(row):
                break
            if row.strip():
                if _indent(row.expandtabs(4)) <= item["indent"]:
                    break
                last = k + 1
            k += 1
        out[start] = last
    return out


def _close_month(item: dict, block: str) -> str:
    if item["date"]:
        return item["date"][:7]
    dates = re.findall(_DATE, block)
    return max(dates)[:7] if dates else "undated"


def archive_plan(text: str, archived: dict[str, dict]) -> tuple[str, dict, dict]:
    """What `todo-archive` would do to `text`: the list left behind, the blocks
    each month's file gains, and a report.

    A closed item leaves with its whole block when nothing inside it is still
    open — a top-level item under its section, a sub-item of an item that stays
    under that item's id. A dependency clause whose every id has left is
    marked met (`(needs #5)` → `(needed #5 — met)`), because the dispatcher
    holds an item whose need it cannot find in the file; a clause that is a
    plain list loses only its met ids to a second, met clause; a prose clause
    with an id still open is left and named in the report.
    """
    data = todo_items(text)
    rows = text.splitlines()
    blocks = item_blocks(rows, data)
    by_line = {i["line"]: i for i in data["items"]}
    top_of = {}                            # sub-item line → its top-level item
    for item in data["items"]:
        for sub in item["subs"]:
            top_of[sub["line"]] = item
    remaining = {i["line"] for i in data["items"] if i["state"] in REMAINING}
    clean = {k for i in data["items"] if i["indent"] == 0 and i["id"] in CLEAN_ROOM_ITEMS
             for k in range(i["line"], blocks[i["line"]] + 1)}

    take: list[tuple[int, int]] = []
    for item in data["items"]:
        start, end = item["line"], blocks[item["line"]]
        if item["state"] not in ("done", "dropped") or start in clean:
            continue
        if any(start < s[0] <= end for s in take) or any(a <= start <= b for a, b in take):
            continue                       # inside a block already taken
        if any(start < r <= end for r in remaining):
            continue                       # something under it is still open
        take.append((start, end))

    months: dict[str, list[tuple[str, str, str]]] = {}   # month → (section, group, block)
    moved: dict[str, str] = {}
    gone = set()
    for start, end in take:
        item = by_line[start]
        block = "\n".join(r[min(item["indent"], _indent(r)):] if r.strip() else ""
                          for r in rows[start - 1:end])
        top = top_of.get(start)
        group = f"#{top['id']} {top['title']}" if item["indent"] and top else ""
        month = _close_month(item, block)
        months.setdefault(month, []).append((item["section"], group, block))
        for k in range(start, end + 1):
            gone.add(k)
            if k in by_line and by_line[k]["id"]:
                moved[by_line[k]["id"]] = month
        # a blank line on both sides of the block would leave two in a row
        if start - 2 >= 0 and not rows[start - 2].strip() and end < len(rows) \
                and not rows[end].strip():
            gone.add(end + 1)

    in_items = {k for i in data["items"] for k in range(i["line"], blocks[i["line"]] + 1)} - clean
    left_ids = {i["id"] for n, i in by_line.items() if n not in gone and i["id"]}
    closed = (set(moved) | {i for i, a in archived.items()
                            if a["state"] in ("done", "dropped")}) - left_ids
    hand: list[str] = []
    met_clauses = 0

    def mark_met(m: re.Match) -> str:
        nonlocal met_clauses
        kw, refs = m["kw"], m["refs"]
        ids = REF_RE.findall(refs)
        met = [i for i in ids if i in closed]
        if not met:
            return m.group(0)
        word = DEP_MET[kw.lower()]
        met_clauses += 1
        if len(met) == len(ids):
            return f"({word} {refs.rstrip()} — met)"
        if REF_LIST_RE.fullmatch(refs.strip()):
            still = ", ".join("#" + i for i in ids if i not in met)
            return (f"({kw} {still}) ({word} {', '.join('#' + i for i in met)} — met)")
        met_clauses -= 1
        hand.append(m.group(0))
        return m.group(0)

    new = "\n".join(DEP_CLAUSE_RE.sub(mark_met, r) if n in in_items else r
                    for n, r in enumerate(rows, 1) if n not in gone)
    if text.endswith("\n"):
        new += "\n"
    # a section emptied leaves its rules and blank lines stacked: one of each
    new = re.sub(r"\n{3,}", "\n\n", new)
    new = re.sub(r"(?m)^---\n\n(?:---\n\n)+", "---\n\n", new)
    report = {"items": len(take), "ids": moved, "lines": len(gone),
              "met": met_clauses, "by_hand": hand}
    return new, months, report


def archive_text(old: str, month: str, gained: list[tuple[str, str, str]]) -> str:
    """A month's archive file with `gained` filed under its sections."""
    if not old.strip():
        old = (f"# TODO archive — {month}\n\n"
               "Items moved out of `TODO.md` when they closed, filed by the month they closed in.\n"
               "Their ids stay allocated: Goals cite them, a need on one is met, and\n"
               "`scripts/harness.py todo` reads this directory to resolve them.\n")
    rows = old.rstrip("\n").split("\n")

    def find(heading: str, level: str, start: int = 0, stop: int | None = None) -> int:
        stop = len(rows) if stop is None else stop
        for k in range(start, stop):
            if rows[k] == f"{level} {heading}":
                return k
        return -1

    def section_end(k: int, levels: tuple[str, ...]) -> int:
        j = k + 1
        while j < len(rows) and not rows[j].startswith(levels):
            j += 1
        return j

    def insert(at: int, block: str) -> None:
        while at > 0 and not rows[at - 1].strip():
            at -= 1
        rows[at:at] = ["", *block.split("\n")]

    for section, group, block in gained:
        h2 = ARCHIVE_SUBS if group else section
        k = find(h2, "##")
        if k < 0:
            rows.extend(["", f"## {h2}"])
            k = len(rows) - 1
        end2 = section_end(k, ("## ",))
        if not group:
            insert(end2, block)
            continue
        g = find(group, "###", k, end2)
        if g < 0:
            insert(end2, f"### {group}")
            end2 = section_end(k, ("## ",))
            g = end2 - 1
        insert(section_end(g, ("## ", "### ")), block)
    return "\n".join(rows) + "\n"


def cmd_todo_archive(args) -> int:
    path = TODO
    if not path.is_file():
        load_todo(path)                    # says where the list lives, and exits
    text = path.read_text()
    directory = archive_dir(path)
    new, months, report = archive_plan(text, load_archive(directory))
    print(f"todo-archive: {report['items']} closed item(s), {len(report['ids'])} id(s), "
          f"{report['lines']} line(s) out of {_rel(path)}; {report['met']} need clause(s) marked met")
    for month in sorted(months):
        print(f"  {month}.md  +{len(months[month])}")
    for clause in report["by_hand"]:
        print(f"  {c.yellow}by hand:{c.reset} {clause} names an id that left and one still open, in prose")
    if args.dry_run or not report["items"]:
        return 0
    if path.read_text() != text:
        print("todo-archive: TODO.md changed while it was being read; nothing written, run it again")
        return 1
    directory.mkdir(exist_ok=True)
    for month, gained in months.items():
        f = directory / f"{month}.md"
        f.write_text(archive_text(f.read_text() if f.is_file() else "", month, gained))
    path.write_text(new)                   # through the link: never a rename
    print(f"todo-archive: written; commit {_rel(path)} and {directory.name}/ in the private half")
    return 0


def cadence_days(every: str) -> int | None:
    """`week` → 7, `2 weeks` → 14, `day at 05:00 local` → 1, `6 hours` → 1; None if unreadable."""
    m = _CADENCE_UNIT.search(every)
    return max(1, int(m[1] or 1) * _UNIT_DAYS[m[2].lower()]) if m else None


def days_overdue(item: dict, today: _dt.date | None = None) -> int | None:
    """Days a recurring item is past last + cadence; None when on time or not one.

    Due today is on time; a chore that has never run has no date to be late
    against (meridian dispatches it anyway, as due).
    """
    if not item["id"].startswith("R") or item["state"] not in REMAINING \
            or len(item["cadences"]) != 1:
        return None
    every, last = item["cadences"][0]
    days = cadence_days(every)
    if last == "never" or days is None:
        return None
    today = today or _dt.date.today()
    late = (today - _dt.date.fromisoformat(last)).days - days
    return late if late > 0 else None


def is_own_id(ref: str, item_id: str) -> bool:
    """Whether `ref` is `item_id` itself or one of its sub-items: #120s or #120s2
    of #120, #132g3 of #132g — never #1200 of #120."""
    if not item_id or not ref.startswith(item_id):
        return False
    rest = ref[len(item_id):]
    return not rest or not (item_id[-1].isdigit() and rest[0].isdigit())


def waiting_problems(data: dict) -> list[str]:
    """Every waiting field is one the dispatcher can read, and every open
    recurring chore carries exactly one cadence it can read."""
    out = []
    for item in data["items"]:
        if item["state"] not in REMAINING:
            continue
        where = f"#{item['id'] or '?'} (line {item['line']})"
        if len(item["waiting"]) > 1:
            out.append(f"{where} carries {len(item['waiting'])} waiting fields; keep the one that "
                       f"holds — meridian reads only the first")
        for raw in item["waiting"]:
            if not WAITING_FORM_RE.fullmatch(raw):
                out.append(f"{where}: `(waiting: {raw})` is not `user`, `#<id>`, "
                           f"`slurm <jobid>… [check-by YYYY-MM-DD]` or `file [host:]<path>…` — "
                           f"meridian holds it forever")
            elif raw.lstrip().startswith("#"):
                own = [r for r in re.findall(rf"#({_ID})", raw) if is_own_id(r, item["id"])]
                if own:
                    out.append(f"{where}: `(waiting: {raw})` names its own "
                               + ", ".join(f"#{r}" for r in own)
                               + " — a parent is already held by its open sub-items, and a "
                                 "lettered sub-item goes out only through its parent, so this "
                                 "wait would hold them too; meridian ignores it")
        if item["indent"] == 0 and item["id"].startswith("R"):
            if not item["cadences"]:
                out.append(f"{where} is a recurring item with no `— every <unit>; last <date>` "
                           f"cadence")
            elif len(item["cadences"]) > 1:
                out.append(f"{where} carries {len(item['cadences'])} cadences; one `— every …; "
                           f"last …`, at the end of its header, is the one meridian reads")
            elif cadence_days(item["cadences"][0][0]) is None:
                out.append(f"{where}: cadence `every {item['cadences'][0][0]}` names no unit "
                           f"(hour, day, week, month, quarter, year)")
    return out


def ref_state(data: dict, ref: str) -> str | None:
    """An id's state: TODO.md's, else the closed-items archive's, else None."""
    item = data["by_id"].get(ref) or (data.get("archived") or {}).get(ref)
    return item.get("state") if item else None


def decision_since(d: dict) -> _dt.datetime | None:
    """When a decision line started waiting (local time); a bare date is its midnight."""
    if not d["ok"]:
        return None
    return _dt.datetime.fromisoformat(f"{d['date']} {d['time'] or '00:00'}")


def decision_problems(data: dict) -> list[str]:
    """NEEDS USER INPUT is the one list of what waits on the user.

    Every `- ⏳` line reads (date, time, the item, the question); an item that
    waits on the user has a line there; and a line whose items have all closed
    was answered and is still listed.
    """
    out = []
    decisions = data.get("decisions") or []
    asked = {ref for d in decisions for ref in d["refs"]}
    for d in decisions:
        where = f"NEEDS USER INPUT line {d['line']}"
        if not d["ok"]:
            out.append(f"{where} is not `- ⏳ YYYY-MM-DD HH:MM · #<id> · <what is asked>` "
                       f"(or `· no item ·`)")
            continue
        if not d["time"]:
            out.append(f"{where} gives a date but no time — since when is `YYYY-MM-DD HH:MM`")
        states = {ref: ref_state(data, ref) for ref in d["refs"]}
        if states and not any(s in REMAINING for s in states.values()):
            gone = ", ".join(f"#{ref} {s or 'unknown'}" for ref, s in states.items())
            out.append(f"{where} still asks for {gone} — answered? remove the line")
    for item in data["items"]:
        if item["state"] in REMAINING and any(w.lower() == "user" for w in item["waiting"]) \
                and item["id"] not in asked:
            out.append(f"#{item['id'] or '?'} (line {item['line']}) is waiting on the user but "
                       f"no NEEDS USER INPUT line says what is asked — add one")
    return out


def todo_tally(items: list[dict]) -> dict[str, int]:
    return {state: sum(1 for i in items if i["state"] == state) for state in STATE_ORDER}


def todo_problems(data: dict) -> list[str]:
    """What the list says about itself that is not true — the `check` of this reader."""
    out = []
    seen: dict[str, int] = {}
    for item in data["items"]:
        if item["indent"] == 0 and not item["id"]:
            out.append(f"line {item['line']}: a top-level item with no #id")
        if item["id"]:
            if item["id"] in seen:
                out.append(f"#{item['id']} is allocated twice (lines {seen[item['id']]} and {item['line']})")
            seen.setdefault(item["id"], item["line"])
        if item["state"] == "in progress" and not item["who"]:
            out.append(f"#{item['id'] or '?'} (line {item['line']}) is in progress with no claim line")
    for ident, item in data.get("archived", {}).items():
        if ident in seen:
            out.append(f"#{ident} is allocated twice (line {seen[ident]} and the archive's "
                       f"{item['file']})")
        seen.setdefault(ident, 0)
    out += close_commit_problems(data)
    out += waiting_problems(data)
    out += decision_problems(data)
    out += goals_problems(data)
    out += goal_board_findings(data)[0]
    numeric = [int(re.match(r"\d+", i).group()) for i in seen if not i.startswith("R")]
    free = data["next"].get("free", "")
    if free and numeric and int(free) <= max(numeric):
        out.append(f"next free id is #{free}, but #{max(numeric)} is already allocated")
    return out


def _on_main(sha: str) -> bool | None:
    """Is `sha` a commit main contains? None when this clone has no `main` to ask."""
    git = ["git", "-C", str(REPO_ROOT)]
    if subprocess.run(git + ["rev-parse", "-q", "--verify", "refs/heads/main"],
                      capture_output=True).returncode != 0:
        return None
    return subprocess.run(git + ["merge-base", "--is-ancestor", sha, "refs/heads/main"],
                          capture_output=True).returncode == 0


def close_commit_problems(data: dict, on_main=_on_main) -> list[str]:
    """Every item done on or after CLOSE_COMMIT_SINCE names a commit main has.

    Close an item after its work lands, with the sha `land` printed: a sha from
    the worktree's branch is gone once the rebase rewrites it.
    """
    out = []
    for item in data["items"]:
        if item["state"] != "done" or not item["date"] or item["date"] < CLOSE_COMMIT_SINCE:
            continue
        where = f"#{item['id'] or '?'} (line {item['line']})"
        if not item["commit"]:
            out.append(f"{where} is done but names no commit — close it as "
                       f"`— done {item['date']}, <sha>` (or `no commit`)")
        elif item["commit"] != "no commit" and on_main(item["commit"]) is False:
            out.append(f"{where} names commit {item['commit']}, which main does not have")
    return out


def goals_problems(data: dict) -> list[str]:
    """Is the Goals section still the map of the items? Silent when there is none.

    Every open or in-progress top-level item is cited somewhere in it, and no
    id it lists as *still required* has since been closed or dropped. The
    commit that changes an item's state is the one that keeps these true.
    """
    goals = data.get("goals") or []
    if not goals:
        return []
    out = []
    cited = {ref for _, _, text in goals for ref in REF_RE.findall(text)}
    for item in data["items"]:
        if item["indent"] == 0 and item["id"] and item["state"] in REMAINING \
                and item["id"] not in cited:
            out.append(f"#{item['id']} (line {item['line']}) is {item['state']} but no goal "
                       f"in TODO.md's Goals section cites it")
    flagged = set()
    archived = data.get("archived")
    for n, half, text in goals:
        for ref in REF_RE.findall(text):
            item = data["by_id"].get(ref) or (archived or {}).get(ref)
            if item is None and archived and ref not in flagged:
                flagged.add(ref)
                out.append(f"Goals (line {n}) cite #{ref}, which is in neither TODO.md nor "
                           f"its archive")
            if half == "required" and item and item["state"] in ("done", "dropped") \
                    and ref not in flagged:
                flagged.add(ref)
                out.append(f"#{ref} is {item['state']} but Goals (line {n}) still lists it "
                           f"as still required — move it to Achieved")
    return out


# The Goals against the boards ------------------------------------------------------
#
# G3's table says, design by design, what is achieved and what is still required
# to bring it through signoff. A row whose *still required* is `—` claims there is
# nothing left, and the design's board is what can contradict it: on 2026-12-14
# G3 said "signed off" over a board reading NOT SIGNED OFF, and "—" over an
# `ir-em` FAIL and DRC violations. So a `—` row is read against the board.
#
# The board's state is `logs/stages.tsv` (each stage's last verdict, whichever run
# wrote it — so a board mid-run still answers) and the candidate `RESULTS.tsv`
# beside it (the headline figures, `drc_own` among them). Both are ignored files:
# where they are absent the check says it could not look; it never passes then.
SIGNOFF_GOAL = "G3"
NOTHING_LEFT = {"—", "–", "-", ""}
# The bar G3 states (user, 2026-12-14): signed off means zero KLayout DRC
# violations in the design's own cells, the vendored library's listed apart; ASAP7
# ships no LVS deck, so LVS is `n/a`. The routed netlist must still agree, and the
# layout close outside its noise floor. `signoff.sh` judges the same bar (#228).
# A stage whose PARTIAL is the best verdict it can give in this repository does
# not contradict a `—`; every other PARTIAL does.
BOARD_CEILING = {
    "signoff": "PARTIAL whenever LVS is not made, and ASAP7 has no deck: judged by "
               "G3's bar instead",
    "ir-em": "PARTIAL when static IR drop is within the limit, since dynamic IR drop "
             "and electromigration are not analysed here; over the limit is a FAIL",
    "drift": "report-only: OUTSIDE makes it PARTIAL, never FAIL (D-0041)",
}
BOARD_BAD = ("FAIL", "PARTIAL", "MISSING", "KILLED")
BOARD_DIR = Path("reports") / "status"
DESIGN_NAME_RE = re.compile(r"`([\w.-]+)`")


def read_board(root: Path, design: str) -> dict | None:
    """A design's board as G3 reads it, or None when there is none to read.

    `stages`: stage -> its last verdict (`logs/stages.tsv`). `figures`: the base
    variant's headline figures from the candidate `RESULTS.tsv` beside it.
    """
    board = root / "designs" / design / BOARD_DIR
    try:
        rows = (board / "logs" / "stages.tsv").read_text().splitlines()
    except OSError:
        return None
    stages = {}
    for row in rows:
        cells = row.split("\t")
        if len(cells) >= 2 and not row.startswith("#"):
            stages[cells[0]] = cells[1]
    figures: dict[str, str] = {}
    try:
        header: list[str] = []
        for row in (board / "RESULTS.tsv").read_text().splitlines():
            if row.startswith("#") or not row.strip():
                continue
            cells = row.split("\t")
            if not header:
                header = cells
                continue
            rec = dict(zip(header, cells))
            if rec.get("variant", "base") == "base" and "figure" in rec:
                figures.setdefault(rec["figure"], rec.get("value", ""))
    except OSError:
        pass
    return {"stages": stages, "figures": figures, "path": board}


def signoff_bar(board: dict, closure: bool = True) -> str:
    """Why `board` is not signed off by G3's bar, or "" when it is. `closure=False`
    asks only what a "DRC-clean" claim rests on, which the noise floor is no part of."""
    verdict = board["stages"].get("signoff", "")
    if verdict not in ("ok", "PARTIAL"):
        return f"`signoff` is {verdict or 'absent'}"
    own, glsim = board["figures"].get("drc_own", ""), board["figures"].get("glsim", "")
    if not own:
        return "no own-cell DRC count beside the board (`drc_own`)"
    if own != "0":
        return f"{own} KLayout DRC violations in its own cells"
    if glsim != "pass":
        return f"gate-level sim is {glsim or 'not recorded'}"
    # The bar also asks for a layout that closes outside its noise floor, as
    # `signoff.sh`'s gate does (#228): a slack inside the floor is not a closure.
    said = board["figures"].get("closure", "")
    if closure and said != "closes":
        return f"`pnr` closure is {said or 'not recorded'}, not outside its noise floor"
    return ""


def declared_unserved(root: Path, design: str) -> set[str]:
    """Stages the design's own `design.yaml` says are `unserved`: gaps this design
    has. One its class leaves unserved everywhere is the repository's gap, not a
    claim of this row's."""
    try:
        doc = DM.M.read((root / "designs" / design / "design.yaml").read_text(), "design.yaml")
    except (OSError, SystemExit):      # no file; or not YAML (ManifestError is a SystemExit)
        return set()
    return {stage for stage, row in (doc.get("flow") or {}).items()
            if isinstance(row, dict) and row.get("verdict") == "unserved"}


def board_contradictions(board: dict, unserved: set[str] = frozenset()) -> list[str]:
    """What a board says that a `—` (nothing still required) would deny."""
    out = []
    for stage, verdict in board["stages"].items():
        if verdict in BOARD_BAD and not (verdict == "PARTIAL" and stage in BOARD_CEILING):
            out.append(f"`{stage}` {verdict}")
        elif verdict == "unserved" and stage in unserved:
            out.append(f"`{stage}` unserved")
    bar = signoff_bar(board)
    if bar:
        out.append(f"not signed off by G3's bar: {bar}")
    return out


# A claim of timing closure, in any of its forms: close, closes, closed, closing.
# A denial ("not closed", "none closes", "never closes") claims nothing.
CLOSES_RE = re.compile(r"(?<!\bnot )(?<!\bnone )(?<!\bnever )\bclos(?:e|es|ed|ing)\b", re.I)


def goal_board_findings(data: dict) -> tuple[list[str], list[str]]:
    """(problems, warnings) from holding G3's rows to the boards.

    A problem: a row whose *still required* is `—` while its design's board
    names something left. A warning: a board that is not there to read (a fresh
    clone, the cluster), or an *achieved* cell that says "signed off",
    "DRC-clean" or "closes" (any form) over a board that does not -- for a
    closure, a `pnr` that is not ok or a closure verdict that is not outside the
    design's noise floor.
    """
    root = data.get("boards")
    if root is None:
        return [], []
    problems, warnings = [], []
    for row in data.get("goal_rows", []):
        if row["goal"] != SIGNOFF_GOAL:
            continue
        for design in DESIGN_NAME_RE.findall(row["row"]):
            if not (root / "designs" / design).is_dir():
                continue
            where = f"Goals (line {row['line']}): {SIGNOFF_GOAL}'s `{design}` row"
            empty = row["required"] in NOTHING_LEFT
            board = read_board(root, design)
            if board is None:
                if empty:
                    warnings.append(f"{where} still requires nothing, and there is no board "
                                    f"to check that against ({_rel(root / 'designs' / design / BOARD_DIR)} "
                                    f"has no logs/stages.tsv) — not checked")
                continue
            if empty:
                said = board_contradictions(board, declared_unserved(root, design))
                if said:
                    problems.append(f"{where} still requires nothing (—), but its board says: "
                                    f"{'; '.join(said)} — name what is left, or bring the "
                                    f"board up to it")
            achieved = row["achieved"]
            claim = re.search(r"\bsigned off\b|\bDRC[- ]clean\b", achieved, re.I)
            bar = signoff_bar(board, closure=bool(re.search(r"\bsigned off\b", achieved, re.I)))
            if bar and claim:
                warnings.append(f"{where} says achieved \"signed off\" or \"DRC-clean\", but its "
                                f"board is not by G3's bar: {bar}")
            # Every form of the word (W2-P6): "closes at 3.6 ns" claimed no less
            # than "closed" did, and slipped past a check that read only the one.
            said = CLOSES_RE.search(achieved)
            pnr = board["stages"].get("pnr", "")
            if said and pnr not in ("ok", ""):
                warnings.append(f"{where} says achieved \"{said.group(0)}\", but its board's "
                                f"`pnr` is {pnr}")
            elif said and board["figures"].get("closure", "") != "closes":
                verdict = board["figures"].get("closure", "") or "not recorded"
                warnings.append(f"{where} says achieved \"{said.group(0)}\", but its board's "
                                f"closure is {verdict}, not outside its noise floor")
    return problems, warnings


def cap_refusals(old_text: str, new_text: str, cap: int = ITEM_HARD_CAP) -> list[tuple[str, str]]:
    """Open top-level items a TODO.md edit grows while over `cap` lines, as (id, why).

    Sizes are `todo_items`'s (rows of ITEM_COLUMNS). An item that is over the
    cap and no larger than before passes — a trim or an edit in place; one that
    grew, or a new item born over the cap, is refused. Closed items are not
    counted: closing one is how a log leaves.
    """
    before = {i["id"]: i["size"] for i in todo_items(old_text)["items"]
              if i["id"] and i["indent"] == 0}
    out = []
    for i in todo_items(new_text)["items"]:
        if not i["id"] or i["indent"] or i["state"] not in REMAINING or i["size"] <= cap:
            continue
        was = before.get(i["id"])
        if was is None or i["size"] > was:
            out.append((i["id"], f"#{i['id']} (line {i['line']}) is about {i['size']} lines"
                        + (f", up from {was}" if was is not None else "")
                        + f"; an open item over {cap} takes no new lines until its log moves "
                        f"out — trim it first (a `So far:` paragraph, the run log to "
                        f"TODO-archive/ or the design's ITERATIONS), then add yours"))
    return out


def cmd_todo_cap(args) -> int:
    """Refuse a TODO.md edit that grows an open item already over the cap.

    `TODO_CAP_SKIP=#N[,#M]` lets named items through — for an edit the user
    decided may grow one, never an agent's own call.
    """
    try:
        old_text = "" if args.old == "-" else Path(args.old).read_text()
        new_text = Path(args.new).read_text()
    except OSError as e:
        print(f"todo-cap: {e}", file=sys.stderr)
        return 2
    skip = {s.strip().lstrip("#") for s in os.environ.get("TODO_CAP_SKIP", "").split(",")}
    refused = False
    for item_id, why in cap_refusals(old_text, new_text):
        if item_id in skip:
            print(f"todo-cap: let through by TODO_CAP_SKIP: {why}", file=sys.stderr)
        else:
            print(f"todo-cap: {why}", file=sys.stderr)
            refused = True
    return 1 if refused else 0


def todo_warnings(data: dict) -> list[str]:
    """What the list should not be, without failing anything: an open item
    grown past ITEM_CAP lines; a Goals row its board could not check, or whose
    *achieved* cell reads past its board."""
    return [f"#{i['id']} (line {i['line']}) is about {i['size']} lines; an open item is capped "
            f"at about {ITEM_CAP} — its spec, a short `So far:` summary of what left and the last "
            f"status line stay; the run log moves to the archive or the design's ITERATIONS"
            + (f"; over {ITEM_HARD_CAP} it takes no new lines until trimmed (#R8)"
               if i["size"] > ITEM_HARD_CAP else "")
            for i in data["items"]
            if i["indent"] == 0 and i["state"] in REMAINING and i["size"] > ITEM_CAP] \
        + goal_board_findings(data)[1]


# PROBLEMS.md: every open problem is someone's ------------------------------------

PROBLEM_HEAD_RE = re.compile(r"^### (?P<id>P-\d{4}) — (?P<title>.*)$")
PROBLEM_FIELD_RE = re.compile(r"^- \*\*(?P<key>Status|Related):\*\*\s*(?P<value>.*)$")


def problem_entries(text: str) -> list[dict]:
    """PROBLEMS.md's entries: id, title, `Status:`, the section filed under, `Related:` refs.

    The section is `## Open` or `## Resolved`; the template's `### P-NNNN`
    has no number and is not an entry.
    """
    out: list[dict] = []
    filed = ""
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            filed = line[3:].strip().lower()
            continue
        m = PROBLEM_HEAD_RE.match(line)
        if m:
            out.append({"id": m["id"], "title": m["title"], "line": n, "filed": filed,
                        "status": "", "refs": []})
            continue
        m = PROBLEM_FIELD_RE.match(line)
        if m and out and filed in ("open", "resolved"):
            if m["key"] == "Status" and not out[-1]["status"]:
                out[-1]["status"] = m["value"].strip()
            elif m["key"] == "Related":
                out[-1]["refs"] += REF_RE.findall(m["value"])
    return out


def load_problems(path: Path = PROBLEMS) -> list[dict]:
    return problem_entries(path.read_text()) if path.is_file() else []


def problem_is_open(entry: dict) -> bool:
    """`open`, `open — reopened …`; `resolved` and `won't fix` are closed."""
    return entry["status"].lower().startswith("open")


def file_problems(text: str) -> tuple[str, list[str]]:
    """PROBLEMS.md with every entry filed where its `Status:` says, and the ids moved.

    Resolving a problem is an edit of its `Status:` line; the move follows by
    itself (`link-private.sh commit` runs `harness.py problems-file` before it
    stages the file). A closed entry under *Open* goes to the top of
    *Resolved*, which lists the latest resolution first; an open one under
    *Resolved* (a reopen) to the top of *Open*, newest first. An entry runs
    from its `### P-NNNN` line to the next heading; its text is not changed.
    Anything that is not exactly one `## Open` and one `## Resolved` is left
    alone — the checker names misfiled entries either way.
    """
    lines = text.splitlines(keepends=True)
    heads = [n for n, line in enumerate(lines) if line.startswith("## ")]
    names = [lines[n][3:].strip().lower() for n in heads]
    if names.count("open") != 1 or names.count("resolved") != 1:
        return text, []
    sections = dict(zip(names, heads))
    by_line = {e["line"] - 1: e for e in problem_entries(text)}
    misfiled = [n for n, e in by_line.items()
                if e["status"] and e["filed"] in ("open", "resolved")
                and (e["filed"] == "open") != problem_is_open(e)]
    if not misfiled:
        return text, []
    stops = sorted(set(heads) | {n for n, line in enumerate(lines) if line.startswith("### ")}
                   | {len(lines)})
    taken: dict[int, list[str]] = {}
    for n in misfiled:
        end = next(s for s in stops if s > n)
        block = lines[n:end]
        if block and not block[-1].endswith("\n"):
            block[-1] += "\n"
        while len(block) > 1 and not block[-1].strip():
            block.pop()
        taken[n] = block + ["\n"]
        for k in range(n, end):
            lines[k] = None                                   # type: ignore[call-overload]
    to_open = [b for n, b in sorted(taken.items()) if by_line[n]["filed"] == "resolved"]
    to_resolved = [b for n, b in sorted(taken.items()) if by_line[n]["filed"] == "open"]
    out: list[str] = []
    for n, line in enumerate(lines):
        if line is None:
            continue
        out.append(line)
        if n in (sections["open"], sections["resolved"]):
            # the heading's blank line, then the moved entries, then the rest
            gained = to_open if n == sections["open"] else to_resolved
            if gained:
                if n + 1 < len(lines) and lines[n + 1] is not None and not lines[n + 1].strip():
                    out.append(lines[n + 1])
                    lines[n + 1] = None                       # type: ignore[call-overload]
                else:
                    out.append("\n")
                for block in gained:
                    out.extend(block)
    return "".join(out), [by_line[n]["id"] for n in sorted(taken)]


def cmd_problems_file(args) -> int:
    """Move each PROBLEMS.md entry to the section its `Status:` says."""
    path = Path(args.path) if args.path else PROBLEMS
    try:
        text = path.read_text()
    except OSError as e:
        print(f"problems-file: {e}", file=sys.stderr)
        return 2
    new, moved = file_problems(text)
    if not moved:
        return 0
    entries = {e["id"]: e for e in problem_entries(new)}
    for pid in moved:
        print(f"problems-file: {pid} moved to {entries[pid]['filed'].capitalize()}")
    if args.dry_run:
        return 0
    if path.read_text() != text:
        print("problems-file: PROBLEMS.md changed while it was being read; nothing written, "
              "run it again", file=sys.stderr)
        return 1
    path.write_text(new)                   # through the link: never a rename
    return 0


def problem_owner_problems(problems: list[dict], data: dict) -> list[str]:
    """Every open problem cites, under `Related:`, an open or in-progress item —
    the one that will fix it — and every entry is filed where its status says.

    A problem whose item closed without fixing it is an orphan: give it a new
    owner (an item, or a sub-item of one) or resolve it.

    A recurring chore (`#R*`) never owns one. Chores such as #R7 find problems,
    and they never close, so a problem cited only by one looked owned forever
    while nobody was going to fix it (P-0013, P-0025 and P-0028 cited only #R7).
    """
    out = []
    for e in problems:
        where = f"{e['id']} (PROBLEMS.md line {e['line']})"
        if not e["status"]:
            out.append(f"{where} has no `Status:` line")
            continue
        live = problem_is_open(e)
        if live and e["filed"] != "open":
            out.append(f"{where} is open but filed under {e['filed'] or 'no section'} — "
                       f"move it to Open (`harness.py problems-file`)")
        elif not live and e["filed"] != "resolved":
            out.append(f"{where} is `{e['status'][:20]}` but filed under Open — "
                       f"move it to Resolved (`harness.py problems-file`)")
        if live:
            states = [(ref, ref_state(data, ref)) for ref in e["refs"]]
            if not any(s in REMAINING and not ref.startswith("R") for ref, s in states):
                cited = ", ".join(f"#{ref} {'recurring' if ref.startswith('R') else s or 'unknown'}"
                                  for ref, s in states) or "no item"
                out.append(f"{where} is open and owned by no open item (Related: {cited}) — "
                           f"cite the item that will fix it, or resolve it; a recurring chore "
                           f"finds problems but owns none")
    return out


# A problem nobody has touched in this long is flagged: is it still true, and is
# anyone on it? Touched = any line of its entry changed (blame of PROBLEMS.md).
PROBLEM_STALE_DAYS = 21


def problem_touched(path: Path = PROBLEMS) -> dict[str, _dt.date]:
    """When each entry of PROBLEMS.md last changed: the newest author date among
    its lines (`git blame` in the repository that tracks the file, the private
    half's for the link). An uncommitted line counts as today. {} when git
    cannot answer — then nothing is flagged."""
    real = path.resolve()
    if not real.is_file():
        return {}
    try:
        r = subprocess.run(["git", "-C", str(real.parent), "blame", "--line-porcelain",
                            "--", real.name], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if r.returncode != 0:
        return {}
    dates: list[_dt.date] = []
    when = None
    for line in r.stdout.splitlines():
        if line.startswith("author-time "):
            when = _dt.date.fromtimestamp(int(line.split()[1]))
        elif line.startswith("\t"):
            dates.append(when or _dt.date.today())
    head = re.compile(r"^(?:### (P-\d{4}) — |## )")
    out: dict[str, _dt.date] = {}
    current = None
    for n, line in enumerate(real.read_text().splitlines()):
        m = head.match(line)
        if m:
            current = m[1]
        if current and n < len(dates):
            out[current] = max(out.get(current, dates[n]), dates[n])
    return out


def problem_stale_warnings(problems: list[dict], touched: dict[str, _dt.date],
                           today: _dt.date | None = None) -> list[str]:
    """Open problems no line of which changed in PROBLEM_STALE_DAYS: a warning, not a failure."""
    today = today or _dt.date.today()
    out = []
    for e in problems:
        last = touched.get(e["id"])
        if problem_is_open(e) and last and (today - last).days > PROBLEM_STALE_DAYS:
            out.append(f"{e['id']} (PROBLEMS.md line {e['line']}) is open and untouched for "
                       f"{(today - last).days} days (since {last}) — still true? its owner "
                       f"writes what is known now, or it is resolved")
    return out


def print_decisions(data: dict, now: _dt.datetime | None = None) -> None:
    """What waits on the user, oldest first — the first thing `todo` prints."""
    decisions = [d for d in data.get("decisions") or [] if d["ok"]]
    now = now or _dt.datetime.now()
    print(f"{c.bold}Waiting on the user — {len(decisions)}{c.reset}"
          f"{'' if decisions else f'  {c.grey}(NEEDS USER INPUT is empty){c.reset}'}")
    for d in sorted(decisions, key=decision_since):
        age = now - decision_since(d)
        hours = age.total_seconds() / 3600
        span = (f"{int(age.total_seconds() // 60)} min" if hours < 1 else
                f"{hours:.0f} h" if hours < 48 else f"{age.days} d")
        refs = " ".join("#" + r for r in d["refs"]) or "no item"
        print(f"  {c.red}⏳{c.reset} {d['date']} {d['time'] or '--:--'} ({span:>6})  "
              f"{refs:<8} {clip(d['ask'], 90)}")
    print()


# meridian's agents: which items one is already on -----------------------------

# meridian's master runs each agent it dispatches in a tmux session on its own
# socket, named `mer-<project>-<item id>`, and the agent reports its state and
# task in `.meridian/agents/<project>-<item id>.json` (`meridian report`). An
# item read OVERDUE or open while such a session runs is not neglected: it is
# being worked, and the list should say so rather than invite a second agent.
MERIDIAN_SOCKET = os.environ.get("MERIDIAN_TMUX_SOCKET", "meridian")
MERIDIAN_WINDOW = 15 * 60  # seconds a beacon alone is believed: meridian's own window


def _meridian_safe(s: str) -> str:
    """meridian's tmux name rule: alphanumerics, `-` and `_`; the rest become `-`."""
    out = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(s))
    return out.strip("-") or "x"


def meridian_sessions() -> dict[str, float] | None:
    """meridian's tmux sessions, name -> created; None when its socket cannot be read
    (no server, no tmux, or a sandbox that does not see it)."""
    try:
        r = subprocess.run(["tmux", "-L", MERIDIAN_SOCKET, "list-sessions", "-F",
                            "#{session_name}\t#{session_created}"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    out = {}
    for line in r.stdout.splitlines():
        name, _, created = line.partition("\t")
        try:
            out[name] = float(created)
        except ValueError:
            out[name] = 0.0
    return out


def meridian_agents(checkout: Path | None = None, sessions: dict[str, float] | None = None,
                    now: float | None = None, read_socket: bool = True) -> dict[str, dict]:
    """Items meridian has an agent on: item id -> {state, task, since}.

    A live `mer-<project>-<id>` session is the proof, its beacon adds the state
    and task. When the socket cannot be read, a beacon counts on its own only
    while fresh (MERIDIAN_WINDOW), and not once it says `done`.
    """
    top = checkout or main_checkout() or REPO_ROOT
    project = _meridian_safe(top.name)
    prefix = f"mer-{project}-"
    if sessions is None and read_socket:
        sessions = meridian_sessions()
    now = time.time() if now is None else now
    out: dict[str, dict] = {}
    for name, created in (sessions or {}).items():
        if name.startswith(prefix) and len(name) > len(prefix):
            out[name[len(prefix):]] = {"state": "", "task": "", "since": created}
    beacons = top / ".meridian" / "agents"
    for f in sorted(beacons.glob(f"{project}-*.json")) if beacons.is_dir() else []:
        try:
            b = json.loads(f.read_text())
            updated = float(b.get("updated") or f.stat().st_mtime)
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        item = f.stem[len(project) + 1:]
        state, task = str(b.get("state") or ""), str(b.get("task") or "")
        if item in out:
            out[item].update(state=state, task=task)
        elif sessions is None and now - updated <= MERIDIAN_WINDOW and state != "done":
            out[item] = {"state": state, "task": task, "since": float(b.get("started") or updated)}
    # Claims meridian keeps instead of TODO.md (`meridian claim`, or written when it
    # dispatches): `.meridian/claims/<id>.json`. One whose holder is alive marks its
    # item too — an agent by its live session, an interactive session by its process.
    claims = top / ".meridian" / "claims"
    for f in sorted(claims.glob("*.json")) if claims.is_dir() else []:
        try:
            rec = json.loads(f.read_text())
            item, since = str(rec["item"]), float(rec.get("since") or f.stat().st_mtime)
        except (OSError, ValueError, TypeError, KeyError):
            continue
        if item in out:
            continue
        agent, pid = rec.get("agent"), rec.get("pid")
        if agent:
            if sessions is None or f"mer-{agent}" not in sessions:
                continue
            who = f"by {agent}"
        elif pid and _pid_alive(int(pid)):
            who = f"by session {str(rec.get('session') or '')[:8] or pid}"
        else:
            continue
        out[item] = {"state": "claimed", "task": who, "since": since}
    return out


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OverflowError):
        return True
    return True


def agent_tag(agent: dict) -> str:
    """`▶ agent working: <task>` — what the agent on an item says it is doing."""
    tag = "▶ agent" + (f" {agent['state']}" if agent.get("state") else "")
    return tag + (f": {clip(agent['task'], 40)}" if agent.get("task") else "")


def print_todo(data: dict, problems: list[dict] | None = None,
               agents: dict[str, dict] | None = None,
               inflight: tuple[list[dict], float] | None = None,
               touched: dict[str, _dt.date] | None = None) -> None:
    """The list as a reader wants it. `agents` is meridian_agents() unless given;
    `inflight` is inflight_brief()'s (rows, cache time, idle sessions), printed after the decisions;
    `touched` is problem_touched()'s, for the open problems nobody has touched."""
    agents = meridian_agents() if agents is None else agents
    items = data["items"]
    top = [i for i in items if i["indent"] == 0]
    subs = [i for i in items if i["indent"]]
    t, s = todo_tally(top), todo_tally(subs)
    remaining = [i for i in top if i["state"] in REMAINING]
    print_decisions(data)
    if inflight is not None:
        print_inflight_brief(*inflight)
    print(f"{c.bold}TODO.md — {len(top)} items: {c.green}{t['done']} done{c.reset}{c.bold} · "
          f"{c.yellow}{t['in progress']} in progress{c.reset}{c.bold} · "
          f"{t['open']} open · {c.grey}{t['dropped']} dropped{c.reset}")
    nxt = data["next"]
    print(f"  sub-items: {s['done']} done · {s['in progress']} in progress · {s['open']} open · "
          f"{s['dropped']} dropped; next free id #{nxt.get('free', '?')}, "
          f"next recurring #{nxt.get('recurring', '?')}")
    archived = data.get("archived") or {}
    if archived:
        a = todo_tally(list(archived.values()))
        print(f"  archive: {len(archived)} closed ids ({a['done']} done · {a['dropped']} dropped) "
              f"in {len({i['file'] for i in archived.values()})} month file(s)")
    print()

    rows, plain = [], []
    for section in dict.fromkeys(i["section"] for i in top):
        here = [i for i in top if i["section"] == section]
        st = todo_tally(here)
        open_subs = sum(1 for i in here for sub in i["subs"] if sub["state"] in REMAINING)
        cells = (clip(re.sub(r"^[^\w]+", "", section), 44), str(st["done"]),
                 str(st["in progress"]), str(st["open"]),
                 str(st["dropped"]), str(open_subs))
        plain.append(cells)
        left = st["in progress"] + st["open"]
        rows.append((cells[0], f"{c.green}{cells[1]}{c.reset}",
                     f"{c.yellow if st['in progress'] else c.grey}{cells[2]}{c.reset}",
                     f"{c.bold if left else c.grey}{cells[3]}{c.reset}",
                     f"{c.grey}{cells[4]}{c.reset}", cells[5]))
    table(("section", "done", "~", "open", "dropped", "open sub-items"), rows, plain)

    print(f"\n{c.bold}Remaining — {len(remaining)} items, {len([i for i in subs if i['state'] in REMAINING])} sub-items{c.reset}")
    on = [i for i in remaining
          if i["id"] in agents or any(s["id"] in agents for s in i["subs"])]
    if on:
        print(f"  {c.cyan}▶ meridian has an agent on {len(on)} of them{c.reset}")
    print()
    if not remaining:
        print("  none")
    for item in remaining:
        tail = []
        if item["state"] == "in progress":
            who = f"~ {item['who'] or '?'}"
            if item["session"]:
                who += f", {item['session']}"
            tail.append(f"{c.yellow}{who}, {item['date'] or 'undated'}{c.reset}")
        if item["blocked_by"]:
            tail.append(f"{c.red}blocked by {' '.join('#' + b for b in item['blocked_by'])}{c.reset}")
        if item["waiting"]:
            tail.append(f"{c.yellow}waiting: {item['waiting'][0]}{c.reset}")
        if item["id"].startswith("R"):
            late = days_overdue(item)
            tail.append(f"{c.red}{c.bold}OVERDUE{c.reset}{c.red} {late} d{c.reset}" if late
                        else f"{c.grey}recurring{c.reset}")
        if item["id"] in agents:
            tail.append(f"{c.cyan}{agent_tag(agents[item['id']])}{c.reset}")
        busy = [sub["id"] for sub in item["subs"] if sub["id"] in agents]
        if busy:
            tail.append(f"{c.cyan}▶ agent on {' '.join('#' + b for b in busy)}{c.reset}")
        left = [sub for sub in item["subs"] if sub["state"] in REMAINING]
        if item["subs"]:
            ids = " ".join("#" + sub["id"] for sub in left if sub["id"])
            tail.append(f"{len(left)} of {len(item['subs'])} sub-items open"
                        + (f" ({ids})" if ids else ""))
        mark = f"{c.yellow if item['state'] == 'in progress' else ''}{MARK[item['state']]}{c.reset}"
        print(f"  {mark} {'#' + item['id']:<6} {clip(item['title'], 70):<70}  {' · '.join(tail)}")

    closed = sorted((i for i in [*top, *(a for a in archived.values() if not a["indent"])]
                     if i["date"] and i["state"] in ("done", "dropped")),
                    key=lambda i: i["date"], reverse=True)[:5]
    if closed:
        # What each one asked and what it did -- a bare id says nothing without the file.
        # The title is the item's first bold phrase; one written after the close
        # marker is a phrase of the close note, not a title, and is left out.
        print(f"\n{c.bold}Last closed{c.reset}\n")
        for i in closed:
            note = i.get("note", "")
            title = i.get("title", "")
            if title and note and title in note:
                title = ""
            head = title or note
            print(f"  {c.grey}{MARK[i['state']]} {'#' + i['id']:<6} {i['date']}{c.reset}  {clip(head, 90)}")
            if title and note:
                print(f"  {' ' * 23}{c.grey}→ {clip(note, 88)}{c.reset}")
    for problem in todo_problems(data) + problem_owner_problems(problems or [], data):
        print(f"  {c.red}!{c.reset} {problem}")
    for warning in todo_warnings(data) + problem_stale_warnings(problems or [], touched or {}):
        print(f"  {c.yellow}~{c.reset} {warning}")


# the worktrees -----------------------------------------------------------------

def git(cwd: Path, *args: str) -> str:
    """git's stdout, or "" when it refuses — a row that cannot answer says so."""
    try:
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    except OSError:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def main_checkout(start: Path = REPO_ROOT) -> Path | None:
    """The clone's own directory — `.git`'s parent — from any worktree of it."""
    common = git(start, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common).parent if common else None


def live_runs(top: Path) -> list[str]:
    """What `wt.sh` refuses to rebase under: a flow or experiment pid that is alive."""
    found = []
    for pattern in ("designs/*/build*/.flow.pid", "designs/*/build*/.experiment.pid",
                    "build/*/.flow.pid", "build/*/.experiment.pid"):
        for f in sorted(top.glob(pattern)):
            try:
                pid = int(f.read_text().strip())
                cmdline = (Path("/proc") / str(pid) / "cmdline").read_bytes()
            except (OSError, ValueError):
                continue
            if b"flow.sh" in cmdline or b"experiment.py" in cmdline:
                found.append(f"{f.relative_to(top)} (pid {pid})")
    return found


def _ancestors() -> set[int]:
    """This process and its parents: a report run from inside a worktree is not
    evidence that the worktree is in use."""
    out, pid = set(), os.getpid()
    while pid > 1 and pid not in out:
        out.add(pid)
        try:
            stat = (Path("/proc") / str(pid) / "stat").read_text()
            pid = int(stat.rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return out


def processes_in(path: Path) -> int:
    """Processes whose working directory is inside `path` — a session or a tool
    still there. Best effort: Linux, and only what /proc lets this user read."""
    proc = Path("/proc")
    if not proc.is_dir():
        return 0
    skip, prefix, n = _ancestors(), str(path), 0
    for p in proc.iterdir():
        if not p.name.isdigit() or int(p.name) in skip:
            continue
        try:
            cwd = os.readlink(p / "cwd")
        except OSError:
            continue
        if cwd == prefix or cwd.startswith(prefix + "/"):
            n += 1
    return n


def worktree_facts(primary: Path) -> list[dict]:
    """Every worktree of the clone at `primary`, measured — nothing judged yet."""
    blocks, block = [], {}
    for line in git(primary, "worktree", "list", "--porcelain").splitlines() + [""]:
        if not line:
            if block:
                blocks.append(block)
            block = {}
        elif line.startswith("worktree "):
            block["path"] = line[len("worktree "):]
        elif line.startswith("HEAD "):
            block["head"] = line[len("HEAD "):]
        elif line.startswith("branch refs/heads/"):
            block["branch"] = line[len("branch refs/heads/"):]
        elif line == "detached":
            block["branch"] = ""
    wt_root = primary / WT_DIR
    facts = []
    for b in blocks:
        path = Path(b["path"])
        head, branch = b.get("head", ""), b.get("branch", "")
        slug = path.name if path.parent == wt_root else ""
        tip = git(primary, "log", "-1", "--format=%cs%x09%s", head).split("\t", 1)
        reflog = git(primary, "reflog", "show", "--format=%H", f"refs/heads/{branch}") if branch else ""
        gitdir = git(path, "rev-parse", "--path-format=absolute", "--git-dir")
        stamp = ""
        if gitdir:
            try:
                stamp = (Path(gitdir) / "wt-verified").read_text().strip()
            except OSError:
                stamp = ""
        facts.append({
            "path": path, "slug": slug, "head": head[:7], "branch": branch,
            "main": path == primary,
            "ahead": int(git(primary, "rev-list", "--count", f"{MAIN_BRANCH}..{head}") or 0),
            "behind": int(git(primary, "rev-list", "--count", f"{head}..{MAIN_BRANCH}") or 0),
            "dirty": len(git(path, "status", "--porcelain", "--untracked-files=no").splitlines()),
            "untracked": len(git(path, "ls-files", "--others", "--exclude-standard").splitlines()),
            "committed": len(reflog.splitlines()) > 1,
            "verified": bool(stamp) and stamp == git(path, "rev-parse", "HEAD^{tree}"),
            "live": live_runs(path),
            "procs": processes_in(path),
            "date": tip[0] if tip and tip[0] else "",
            "subject": tip[1] if len(tip) > 1 else "",
        })
    return facts


def item_for(fact: dict, by_id: dict[str, dict]) -> tuple[dict | None, bool]:
    """The TODO item a worktree is for, and whether the worktree is NAMED for it.

    A `todo-<id>` slug is the claim's home, so the item it names is the tree's
    item. Otherwise the first item the tip commit's subject cites is shown, as
    context only: a commit that mentions #120n does not make the tree #120n's.
    """
    m = SLUG_ITEM_RE.match(fact["slug"])
    if m and m.group(1) in by_id:
        return by_id[m.group(1)], True
    for ref in REF_RE.findall(fact["subject"]):
        if ref in by_id:
            return by_id[ref], False
    return None, False


# Two orders, for two jobs. VERDICTS is the order of harm: when several facts
# hold of one tree, the first one listed is the verdict (`worktree_verdict`).
# LIFECYCLE is the order of a task's life, which is how the table is sorted and
# the summary counted: a tree is made, its claim lands, work happens in it, the
# work is committed, it lands, the item closes.
VERDICTS = ("live run", "in progress", "in use", "unlanded", "claimed", "partly landed", "landed", "empty", "detached")
LIFECYCLE = ("empty", "claimed", "live run", "in progress", "in use", "unlanded", "partly landed", "landed", "detached")
VERDICT_PAINT = {"live run": "red", "in progress": "yellow", "in use": "yellow",
                 "unlanded": "magenta", "claimed": "cyan", "partly landed": "cyan", "landed": "green",
                 "empty": "grey", "detached": "grey"}


def worktree_verdict(f: dict, item: dict | None, named: bool = False) -> tuple[str, str]:
    """One word for the tree's state, and the sentence that says what to do.

    Decided in VERDICTS' order, the order of harm: a live run's build root must not be removed, dirt
    must not be discarded, and only a tree whose every commit is on `main` is
    `wt.sh rm`'s to remove — which is what `landed` and `empty` both say,
    `claimed` and `partly landed` excepted because the item the tree is named
    for is not done yet (`named`: the slug is `todo-<id>`, not merely a commit
    citing it). Such a tree was kept with `wt.sh land --keep`, often for the
    ignored build it holds, which `wt.sh rm` would delete; a plain `land`
    removes the tree itself, so `landed` is the leftover of a kept tree whose
    item has since closed.
    """
    slug = f["slug"] or f["path"].name
    item_state = item["state"] if item else ""
    if f["live"]:
        return "live run", "; ".join(f["live"]) + " — wait for it; never remove the tree under it (its build root is the run's)"
    if f["dirty"] or f["untracked"]:
        return "in progress", (f"{f['dirty']} uncommitted, {f['untracked']} untracked"
                               + (f"; {f['ahead']} commit(s) not on main" if f["ahead"] else ""))
    if f["procs"]:
        return "in use", f"{f['procs']} process(es) have their working directory here"
    if f["ahead"]:
        how = "verified" if f["verified"] else "not verified"
        note = f"{f['ahead']} commit(s) not on main, {how}, {f['behind']} behind — scripts/wt.sh land"
        if item_state == "done":
            note += f"; #{item['id']} is marked done but this is not on main"
        return "unlanded", note
    if not f["branch"]:
        return "detached", f"no branch; nothing beyond main — not wt.sh's to remove"
    if named and item_state == "in progress":
        return "claimed", f"#{item['id']} is in progress; everything committed is on main — keep"
    if named and item_state == "open" and f["committed"]:
        return "partly landed", (f"#{item['id']} is still open; what it committed is on main — keep "
                                 f"(its ignored build may be the only copy) until #{item['id']} is done")
    if f["committed"]:
        return "landed", f"everything it committed is on main — scripts/wt.sh rm {slug}"
    return "empty", f"never committed — scripts/wt.sh rm {slug}"


def print_worktrees(primary: Path, by_id: dict[str, dict]) -> None:
    facts = worktree_facts(primary)
    main = next((f for f in facts if f["main"]), None)
    inside = [f for f in facts if f["slug"]]
    outside = [f for f in facts if not f["slug"] and not f["main"]]

    print(f"{c.bold}Worktrees — {len(inside)} under {WT_DIR}{c.reset}")
    if main is not None:
        print(f"  main checkout: {main['branch'] or 'detached'}@{main['head']} {main['date']}, "
              f"{main['dirty']} uncommitted, {main['untracked']} untracked"
              + (f"; {c.red}LIVE RUN: {'; '.join(main['live'])}{c.reset}" if main["live"] else ""))
    print()

    judged = []
    for f in inside:
        item, named = item_for(f, by_id)
        judged.append((f, item, named, *worktree_verdict(f, item, named)))
    judged.sort(key=lambda j: (LIFECYCLE.index(j[3]), str(j[0]["path"])))

    rows, plain = [], []
    for f, item, named, verdict, note in judged:
        ref = "—" if item is None else (f"#{item['id']} {MARK[item['state']]}" if named
                                        else f"(#{item['id']} {MARK[item['state']]})")
        dirt = f"{f['dirty']}+{f['untracked']}" if f["dirty"] or f["untracked"] else "clean"
        cells = (f["slug"], f"+{f['ahead']}", f"-{f['behind']}", dirt,
                 "yes" if f["verified"] else ("no" if f["ahead"] else "—"),
                 f["date"] or "—", ref, verdict, note)
        plain.append(cells)
        colour = getattr(c, VERDICT_PAINT[verdict])
        rows.append((*cells[:7], f"{colour}{verdict}{c.reset}", f"{c.grey}{note}{c.reset}"))
    if rows:
        table(("worktree", "ahead", "behind", "dirty", "verified", "last commit", "item", "state", "note"),
              rows, plain)
    else:
        print("  none")

    counts = {v: sum(1 for j in judged if j[3] == v) for v in LIFECYCLE}
    removable = counts["landed"] + counts["empty"]
    print()
    print("  " + " · ".join(f"{n} {v}" for v, n in counts.items() if n)
          + (f" — {removable} removable with scripts/wt.sh rm" if removable else ""))
    if outside:
        print(f"\n  {c.grey}{len(outside)} other worktree(s) outside {WT_DIR}, not wt.sh's:{c.reset}")
        for f in outside:
            print(f"    {_rel(f['path'])}: {f['branch'] or 'detached'}@{f['head']} {f['date']}, "
                  f"+{f['ahead']} -{f['behind']}, {f['dirty']} uncommitted"
                  + (f", {c.red}LIVE RUN{c.reset}" if f["live"] else ""))


def cmd_todo(args) -> int:
    print_todo(load_todo(), load_problems(), inflight=inflight_brief(), touched=problem_touched())
    return 0


# Work in flight ---------------------------------------------------------------
#
# `scripts/inflight.py` probes; this links what it finds to TODO.md's items and
# goals. `inflight` asks every source (ssh included) and caches the remote rows;
# `todo` shows this host's live runs and that cache, and never waits on ssh.

def _inflight_module():
    return _load_design_module("inflight.py", "inflight_probe")


def _inflight_rows(raw: list[dict], agents: dict[str, dict] | None) -> list[dict]:
    IF = _inflight_module()
    if TODO.is_file():
        text = TODO.read_text()
        items = todo_items(text)["items"]
    else:
        text, items = "", []
    return IF.rows_for_reader(raw, IF.Linker(text, items), agents)


def inflight_brief() -> tuple[list[dict], float, list[dict]]:
    """This host's live flow runs, the cached rows of the last `inflight`, and the
    interactive sessions here idle over a day."""
    IF = _inflight_module()
    top = main_checkout() or REPO_ROOT
    raw = [dict(r, source="here") for r in IF.probe_local_checkouts(top)]
    at, cached = IF.read_cache(top)
    rows = _inflight_rows(raw + cached, agents={})
    return [r for r in rows if r["live"]], at, IF.probe_sessions(top)


# `todo` reads the cluster and tmux rows from the cache `inflight` last wrote and
# never uses ssh itself; a cache older than this is said to be STALE, because its
# rows may name jobs that have ended (W2: one 14 h 53 old was printed as current).
INFLIGHT_STALE_HOURS = 6


def print_inflight_brief(rows: list[dict], at: float, idle: list[dict] | None = None,
                         now: float | None = None) -> None:
    IF = _inflight_module()
    age = (now or time.time()) - at
    asof = (f"cluster and tmux as of {time.strftime('%H:%M', time.localtime(at))}"
            + (f", {IF._age(age)} ago" if age > 3600 else "")
            if at else "cluster and tmux not read yet")
    stale = bool(at) and age > INFLIGHT_STALE_HOURS * 3600
    print(f"{c.bold}In flight — {len(rows)}{c.reset}  {c.grey}({asof}; "
          f"scripts/harness.py inflight for all of it){c.reset}"
          + (f"\n  {c.yellow}STALE: the cluster and tmux rows are over {INFLIGHT_STALE_HOURS} h "
             f"old and may name work that has ended — `scripts/harness.py inflight` reads "
             f"them again{c.reset}" if stale else ""))
    for r in rows[:10]:
        item = (f"#{r['item']}{'*' if r['how'] == 'text' else ''}"
                + (f" · {r['goal']}" if r["goal"] else "")) if r["item"] else "?"
        print(f"  {c.cyan}▸{c.reset} {clip(r['where'], 22):<22} {clip(r['what'], 34):<34} "
              f"{item:<13} {r['for']:>9}  {clip(r['latest'], 60)}")
    if len(rows) > 10:
        print(f"  … and {len(rows) - 10} more")
    if idle:
        gib = sum(s.get("rss_kib", 0) for s in idle) / 1048576
        print(f"  {c.yellow}~ {len(idle)} interactive session{'s' if len(idle) > 1 else ''} here "
              f"idle over {IF.IDLE_HOURS:g} h ({gib:.1f} GB) — `scripts/harness.py inflight` "
              f"names them; close the ones that are done{c.reset}")
    print()


def cmd_inflight(args) -> int:
    IF = _inflight_module()
    top = main_checkout() or REPO_ROOT
    raw = IF.collect(top, local_only=args.local)
    if not args.local:
        IF.write_cache(top, raw)
    rows = _inflight_rows(raw, meridian_agents())
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    conf = IF.settings(top)
    read = ["this host"] + ([] if args.local else
                            ([f"the cluster ({conf['slurm_host']})"] if conf["slurm_host"] else [])
                            + [f"tmux on {h}" for h in conf["tmux_hosts"].split()])
    print(f"{c.bold}In flight — {sum(r['live'] for r in rows)} live{c.reset}  "
          f"{c.grey}read: {', '.join(read)}{c.reset}\n")
    if rows:
        IF.print_rows(rows, width=max(100, os.get_terminal_size().columns
                                      if sys.stdout.isatty() else 160), color=C.on)
    else:
        print("  nothing")
    if not args.local and not conf["tmux_hosts"]:
        print(f"\n{c.grey}no tmux hosts read: set INFLIGHT_TMUX_HOSTS (ssh aliases, `local` "
              f"for this host) in hdl/scripts/local.env{c.reset}")
    return 0


def cmd_worktrees(args) -> int:
    primary = main_checkout()
    if primary is None:
        print("harness: not in a git repository, so there are no worktrees to report")
        return 1
    print_worktrees(primary, load_todo()["by_id"] if TODO.is_file() else {})
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="harness.py", description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("classes", help="the design classes and what conformance means in each")
    sub.add_parser("roles", help="every role, its binding and its generator")
    p = sub.add_parser("show", help="one design, every role of its class resolved")
    p.add_argument("design")
    sub.add_parser("stages", help="the stage map, and what each stage owns")
    p = sub.add_parser("stage-env", help="the stage map as shell assignments")
    p.add_argument("design", nargs="?")
    p = sub.add_parser("freshness",
                       help="per stage: is what it last wrote still current?")
    p.add_argument("design")
    p.add_argument("--build", default="", help="the root to measure (default: the manifest's)")
    p.add_argument("--variant", default="base", help="the pnr variant this run measures")
    p.add_argument("--artifacts", action="store_true", help="every path, with its own date")
    p.add_argument("--shell", action="store_true", help="the verdicts as shell assignments")
    p = sub.add_parser("stamp", help="fingerprint what one stage read and wrote")
    p.add_argument("design")
    p.add_argument("stage")
    p.add_argument("--build", default="")
    p.add_argument("--variant", default="base")
    p.add_argument("--run", default="")
    p.add_argument("--commit", default="")
    p.add_argument("-v", "--verbose", action="store_true")
    for cmd, helptext in (("report", "the project: coverage per design, then TODO.md and the worktrees"),
                          ("check", "verify the manifest against the tree")):
        p = sub.add_parser(cmd, help=helptext)
        p.add_argument("design", nargs="?")
    sub.add_parser("todo", help="TODO.md: done, in progress, open, and what is left")
    p = sub.add_parser("todo-archive",
                       help="move closed items out of TODO.md into TODO-archive/YYYY-MM.md")
    p.add_argument("-n", "--dry-run", action="store_true", help="say what would move, write nothing")
    p = sub.add_parser("todo-cap",
                       help=f"refuse a TODO.md edit that grows an open item over {ITEM_HARD_CAP} lines")
    p.add_argument("old", help="TODO.md as committed (`-` for none)")
    p.add_argument("new", help="TODO.md as it would be committed")
    p = sub.add_parser("problems-file",
                       help="move each PROBLEMS.md entry to the section its Status: says")
    p.add_argument("path", nargs="?", help="the file (default: PROBLEMS.md)")
    p.add_argument("-n", "--dry-run", action="store_true", help="say what would move, write nothing")
    sub.add_parser("worktrees", help=f"every worktree under {WT_DIR}: landed, unlanded, in progress, empty")
    p = sub.add_parser("inflight", help="work in flight: flow runs, cluster jobs, tmux sessions, "
                                        "agents — each with its item, goal and latest result")
    p.add_argument("--local", action="store_true", help="this host only; no ssh")
    p.add_argument("--json", action="store_true", help="the rows as JSON")

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    return {"classes": cmd_classes, "roles": cmd_roles, "show": cmd_show,
            "report": cmd_report, "check": cmd_check, "stages": cmd_stages,
            "stage-env": cmd_stage_env, "freshness": cmd_freshness,
            "stamp": cmd_stamp, "todo": cmd_todo, "todo-archive": cmd_todo_archive,
            "todo-cap": cmd_todo_cap, "problems-file": cmd_problems_file,
            "worktrees": cmd_worktrees, "inflight": cmd_inflight}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
