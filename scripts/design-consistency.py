#!/usr/bin/env python3
"""Every design under `designs/` has the same shape — the checker that says so.

    scripts/design-consistency.py check              # every design; exit 1 on a DIVERGES
    scripts/design-consistency.py check fir          # one design
    scripts/design-consistency.py report             # the divergence burn-down, as Markdown
    scripts/design-consistency.py rules              # the canonical shape, printed
    scripts/design-consistency.py scaffold <name>    # the file set a new design needs

`scripts/design.py` reads one manifest and answers "where does THIS design keep
its things". Nothing asked whether the designs answer it the same way, and for
most of this repository's life they did not: the first tree kept its pyCircuit
source and its tests outside the directory named for it, and the two places
where that difference could not be derived were written into `design.py` as an
`if` on the design's own name. A per-design `if` in a manifest reader is the
shape of drift that nothing fails on, which is why this file exists — and why
`check_repository()` greps the reader for one rather than trusting that the last
one to go was the last one.

**The canonical shape is a function of the design's name and nothing else.**
That is the whole invariant. Given `<name>`, every path this repository needs is
already determined — `designs/<name>/hw`, `designs/<name>/tests`,
`designs/<name>/build`, `designs/<name>/ndf-lint-budget.tsv`,
`designs/<name>/experiments` — so a manifest states them to be checkable, not to
choose them. A design that needs a
different answer does not get a special case in the reader; it gets a
`flow:` row with the reason, which is a thing the gate can print.

Verdicts, and the difference between the last two is the point:

    ok         the tree matches the canonical shape
    n/a        this design does not have the thing, and its manifest says why
    pending    declared correctly, not on disk yet — work owed, not a defect
    DIVERGES   the tree and the canonical shape disagree

`pending` never fails the gate, for `scripts/design.py:gaps()`'s reason: a
design under construction declares where its implementation *will* live before
it exists, and failing on that would block the only workflow that fixes it.
`DIVERGES` always fails, because a divergence is not work in progress — it is
two conventions in one repository.

Stdlib only, single file, no repository imports beyond `design.py` itself — the
same contract `scripts/design.py` and `scripts/ndf.py` keep, and for the same
reason: the shell stages call it before anything has been installed.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_design_module():
    """`scripts/design.py` as a module — the manifest reader, not a second copy."""
    script = REPO_ROOT / "scripts" / "design.py"
    spec = importlib.util.spec_from_file_location("design_manifest", script)
    if spec is None or spec.loader is None:          # pragma: no cover - install error
        raise SystemExit(f"design-consistency: cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module                  # dataclasses resolve through sys.modules
    spec.loader.exec_module(module)
    return module


DM = _load_design_module()


def _carried(name: str) -> bool:
    """Does *this* repository track the design's manifest?

    A design may sit under `designs/` as a clone of its own rather than a tree
    this repository carries — `designs/README.md` ("A design this repository
    does not carry") states the arrangement and why it exists. It is a design
    like any other to the flow, which finds it by the same glob and runs it by
    the same stages. What it is not is a tree this repository can publish a row
    about, and `designs-index` is the one check that asks for exactly that.
    """
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "--error-unmatch", "--",
         f"designs/{name}/{DM.MANIFEST}"], capture_output=True, text=True)
    return result.returncode == 0

# ---------------------------------------------------------------- the shape

# The NDF members every tree carries. Not read out of `ndf.yaml`: that file
# declares ID prefixes, layers and edges, not directories, so the layout is a
# convention of `designs/README.md` ("Adding a design") and belongs here where a
# gate can see it. Extras are fine — a tree may carry a feature layer of its own
# beyond the numbered members, which is not a divergence — so this is a minimum,
# not an equality.
NDF_MEMBERS = (
    "ndf.yaml", "README.md", "NDF_changes.md",
    "00-charter", "10-architecture", "20-behavior", "30-interfaces",
    "40-constraints", "50-verification", "open", "decisions",
)

OK, NA, PENDING, DIVERGES = "ok", "n/a", "pending", "DIVERGES"
FAILING = (DIVERGES,)


@dataclass
class Finding:
    design: str
    check: str
    verdict: str
    detail: str = ""
    fix: str = ""

    @property
    def failed(self) -> bool:
        return self.verdict in FAILING


def canonical(name: str) -> dict[str, str]:
    """Every path a design of this name is supposed to use. The whole contract."""
    return {
        "ndf": f"designs/{name}/ndf",
        "hw": f"designs/{name}/hw",
        "tests": f"designs/{name}/tests",
        "build": f"designs/{name}/build",
        "budget": f"designs/{name}/ndf-lint-budget.tsv",
        "experiments": f"designs/{name}/experiments",
    }


# What an experiment directory carries. `README.md` is the question, the method
# and the recorded result; `run.sh` is what `scripts/experiment.py run` invokes.
# Anything else beside them is the experiment's own business — a collector, a
# plotting script, a fixed input — and not this gate's.
RUNNER = "run.sh"
EXPERIMENT_MEMBERS = ("README.md", RUNNER)

# A slug is a directory name and it is also a path under the build root
# (`<build>/experiments/<slug>/`), so it is spelled the way every other
# generated name here is.
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def experiment_problems(root: Path) -> list[str]:
    """What an `experiments/` tree carries that `scripts/experiment.py` cannot run.

    A directory and nothing else, so the rules are testable without a
    repository around them — and so the runner and the gate cannot drift into
    two readings of one convention.
    """
    slugs = sorted(one.name for one in root.iterdir()
                   if one.is_dir() and one.name != "__pycache__")
    loose = sorted(one.name for one in root.iterdir()
                   if one.is_file() and one.name != "README.md")
    bad_slug = [s for s in slugs if not SLUG.match(s)]
    incomplete = [f"{s}/{m}" for s in slugs for m in EXPERIMENT_MEMBERS
                  if not (root / s / m).exists()]
    unrunnable = [f"{s}/{RUNNER}" for s in slugs
                  if (root / s / RUNNER).exists()
                  and not os.access(root / s / RUNNER, os.X_OK)]

    out: list[str] = []
    if loose:
        out.append(f"{', '.join(loose)} sits beside the experiments rather than inside one")
    if bad_slug:
        out.append(f"{', '.join(bad_slug)} is not a lowercase slug")
    if incomplete:
        out.append(f"missing {', '.join(incomplete)}")
    if unrunnable:
        out.append(f"{', '.join(unrunnable)} is not executable")
    return out


def surface_map(tests: str) -> str:
    return f"{tests}/data/ndf_rtl_surface.yaml"


def surface_test(tests: str) -> str:
    return f"{tests}/test_ndf_surface.py"


# ---------------------------------------------------------------- helpers

def _exists(rel: str) -> bool:
    return (REPO_ROOT / rel).exists()


def _delta_base(ndf: str) -> str | None:
    """The sibling tree a delta tree inherits from, or None.

    A delta tree (mempool-pulp's) holds only the clauses it replaces and names
    the tree it inherits the rest from among its `sources:` as `../../<d>/ndf`;
    the members it does not carry are that tree's. A regex, like `_testpaths`,
    so this runs before anything is installed.
    """
    try:
        text = (REPO_ROOT / ndf / "ndf.yaml").read_text()
    except OSError:
        return None
    m = re.search(r"^\s*-\s*\.\./\.\./([\w.-]+)/ndf\b", text, re.M)
    return f"designs/{m.group(1)}/ndf" if m else None


def _testpaths() -> list[str]:
    """`pyproject.toml`'s `testpaths`, so "a bare pytest collects it" is checkable.

    A regex and not a TOML parse, deliberately: this file runs before anything
    is installed, and Python 3.10 has no `tomllib`.
    """
    text = (REPO_ROOT / "pyproject.toml").read_text()
    match = re.search(r"^testpaths\s*=\s*\[(.*?)\]", text, re.MULTILINE | re.DOTALL)
    if not match:
        return []
    return re.findall(r'"([^"]+)"', match.group(1))


def _reachable(tests: str, paths: list[str]) -> bool:
    candidate = Path(tests)
    return any(candidate == Path(p) or Path(p) in candidate.parents for p in paths)


# ---------------------------------------------------------------- per design

def check_design(name: str) -> list[Finding]:
    d = DM.load(name)
    want = canonical(name)
    out: list[Finding] = []

    def add(check: str, verdict: str, detail: str = "", fix: str = "") -> None:
        out.append(Finding(name, check, verdict, detail, fix))

    # -- the NDF tree. Every design has one; that is what makes it a design.
    if not d.ndf:
        add("ndf-root", DIVERGES, "the manifest names no ndf: tree",
            f"set `ndf: {want['ndf']}`")
    elif d.ndf != want["ndf"]:
        add("ndf-root", DIVERGES, f"ndf: {d.ndf}",
            f"the canonical location is {want['ndf']}")
    elif not _exists(d.ndf):
        add("ndf-root", PENDING, f"{d.ndf} is declared but not on disk")
    else:
        add("ndf-root", OK, d.ndf)

    missing = [m for m in NDF_MEMBERS if d.ndf and not _exists(f"{d.ndf}/{m}")]
    base = _delta_base(d.ndf) if d.ndf else None
    inherited = [m for m in missing if base and _exists(f"{base}/{m}")]
    missing = [m for m in missing if m not in inherited]
    if not d.ndf or not _exists(d.ndf):
        add("ndf-shape", PENDING, "no tree to check yet")
    elif missing:
        add("ndf-shape", DIVERGES, f"{d.ndf}/ lacks {', '.join(missing)}",
            "every tree carries the same members — see `rules`")
    elif inherited:
        add("ndf-shape", OK, f"{len(NDF_MEMBERS)} members, "
            f"{', '.join(inherited)} inherited from {base}/")
    else:
        add("ndf-shape", OK, f"{len(NDF_MEMBERS)} members")

    # -- the build root. The one invariant `--design` exists to hold.
    if d.build != want["build"]:
        add("build-root", DIVERGES, f"build: {d.build}",
            f"one root per design, named for it: {want['build']}")
    else:
        add("build-root", OK, d.build)

    # -- the pyCircuit source. `n/a` when the design declares no generator at
    #    all: rv32i is a specification and cva6-ara projects somebody else's
    #    RTL, and both say so with an `n/a` row in `flow:`.
    na_rtl = d.not_applicable.get("rtl") or d.not_applicable.get("impl")
    if not d.rtl_root:
        if na_rtl:
            add("rtl-root", NA, na_rtl)
        else:
            # MISSING, not a divergence: the flow's `impl` stage reports it with
            # the manifest as the evidence, and that is the honest state for a
            # design that is a specification and says so.
            add("rtl-root", PENDING,
                f"no rtl: block — the impl stage reports MISSING; the canonical "
                f"location when one is written is {want['hw']}")
    elif d.rtl_root != want["hw"]:
        add("rtl-root", DIVERGES, f"rtl.root: {d.rtl_root}",
            f"the canonical location is {want['hw']}")
    elif not _exists(d.rtl_root):
        add("rtl-root", PENDING, f"{d.rtl_root} is declared but not on disk")
    else:
        add("rtl-root", OK, d.rtl_root)

    # -- the entry file, derived from the root and the top module name.
    if not d.rtl_root:
        add("rtl-entry", NA, na_rtl or "no source root")
    else:
        # Under the source root and named for the top module — not
        # `<root>/<top>.py`. A design may compose its top from a package of its
        # own while `fir` is flat, and both are legitimate: what must hold is
        # that the file the flow runs lives inside the tree the design owns.
        under = d.entry.startswith(f"{d.rtl_root}/")
        named = Path(d.entry).name == f"{d.top}.py" if d.top else True
        if not d.entry:
            add("rtl-entry", DIVERGES, "rtl.root is set but rtl.entry is not",
                f"nothing names the file to run — set `entry: {want['hw']}/{d.top or '<top>'}.py`")
        elif not under:
            add("rtl-entry", DIVERGES, f"entry: {d.entry} is outside rtl.root {d.rtl_root}",
                "the file the flow runs belongs inside the tree the design owns")
        elif not named:
            add("rtl-entry", DIVERGES, f"entry: {d.entry} is not named for top {d.top}",
                f"the flow writes <top>.ir and <top>.v — name the entry {d.top}.py")
        elif not _exists(d.entry):
            add("rtl-entry", PENDING, f"{d.entry} — the impl stage")
        else:
            add("rtl-entry", OK, d.entry)

    # -- the test root.
    na_tests = d.not_applicable.get("unit")
    if not d.tests:
        if d.rtl_root:
            add("tests-root", DIVERGES, "a design with a generator declares no tests",
                f"set `tests: {want['tests']}`")
        else:
            add("tests-root", NA, na_tests or "specification only — nothing to test yet")
    elif d.tests != want["tests"]:
        add("tests-root", DIVERGES, f"tests: {d.tests}",
            f"the canonical location is {want['tests']}")
    elif not _exists(d.tests):
        add("tests-root", PENDING, f"{d.tests} — the unit stage")
    else:
        add("tests-root", OK, d.tests)

    # -- a bare `pytest` must collect the design's tests, or only the design
    #    whose root is in `testpaths` is regression-tested by the gate.
    paths = _testpaths()
    if not d.tests:
        add("pytest-reach", NA, "no test root")
    elif _reachable(d.tests, paths):
        add("pytest-reach", OK, f"under testpaths {paths}")
    else:
        add("pytest-reach", DIVERGES, f"{d.tests} is outside testpaths {paths}",
            "a bare `pytest` does not collect this design — add its root to "
            "pyproject.toml, or name a parent that covers every design")

    # -- the clause-to-code surface map and the test that asserts it. Both
    #    follow from the test root, which is why `design.py` should not need to
    #    be told either one.
    if not d.surface:
        add("surface-map", NA, "no clause-to-code surface map — the params stage is n/a")
        add("surface-test", NA, "no surface map to assert")
    else:
        expected = surface_map(want["tests"])
        if d.surface != expected:
            add("surface-map", DIVERGES, f"surface: {d.surface}",
                f"the map follows from the test root: {expected}")
        elif not _exists(d.surface):
            add("surface-map", PENDING, f"{d.surface} — the params stage")
        else:
            add("surface-map", OK, d.surface)

        want_test = surface_test(want["tests"])
        if d.surface_test != want_test:
            add("surface-test", DIVERGES, f"design.py derives {d.surface_test}",
                f"the canonical name is {want_test} — a per-design name is what "
                "puts an `if` in the reader")
        elif not _exists(d.surface_test):
            add("surface-test", PENDING, f"{d.surface_test} — the params stage")
        else:
            add("surface-test", OK, d.surface_test)

    # -- the NDF lint budget. One per tree, named for the tree.
    if d.budget != want["budget"]:
        add("lint-budget", DIVERGES, f"design.py derives {d.budget}",
            f"the canonical name is {want['budget']} — seed it with "
            f"`scripts/ndf-check.sh --design {name} --update`")
    elif not _exists(d.budget):
        add("lint-budget", PENDING, f"{d.budget} — seed it with "
            f"`scripts/ndf-check.sh --design {name} --update`")
    else:
        add("lint-budget", OK, d.budget)

    # -- the experiments tree. Absent is `n/a` and not `pending`: an experiment
    #    is a question somebody had, not work the repository owes, and a design
    #    that has not needed one owes no reason for that. What IS checkable is
    #    the shape of the ones that exist — `scripts/experiment.py` finds them
    #    by it, and a directory it cannot run is a directory nobody reruns.
    want_exp = want["experiments"]
    if d.experiments != want_exp:
        add("experiments-root", DIVERGES, f"design.py derives {d.experiments}",
            f"the canonical location is {want_exp} — it follows from the name, "
            "the way the build root does")
        add("experiments-shape", NA, "the tree is not where it would be checked")
    elif not _exists(want_exp):
        add("experiments-root", NA, "no experiments have been run for this design")
        # Emitted anyway, and not skipped: a check that is absent for some
        # designs measures nothing for any of them
        # (`test_every_check_runs_for_every_design`).
        add("experiments-shape", NA, "no experiments tree to check")
    else:
        root = REPO_ROOT / want_exp
        slugs = sorted(one.name for one in root.iterdir()
                       if one.is_dir() and one.name != "__pycache__")
        add("experiments-root", OK, f"{want_exp} — {len(slugs)} experiment(s)")

        detail = experiment_problems(root)
        if detail:
            add("experiments-shape", DIVERGES, "; ".join(detail),
                "an experiment is a directory named <slug> carrying "
                f"{' and '.join(EXPERIMENT_MEMBERS)} — see `rules`")
        elif not slugs:
            add("experiments-shape", PENDING, f"{want_exp} exists and holds none yet")
        else:
            add("experiments-shape", OK, f"{len(slugs)} × ({', '.join(EXPERIMENT_MEMBERS)})")

    # -- a README at the head of every tree the design owns. `designs/README.md`
    #    makes directory READMEs the canonical navigation layer, so a tree
    #    without one is unreachable from GitHub. The experiments tree is in the
    #    list only once it exists, for the reason above.
    for check, rel in (("readme-ndf", d.ndf), ("readme-hw", d.rtl_root),
                       ("readme-tests", d.tests),
                       ("readme-experiments",
                        want_exp if _exists(want_exp) else "")):
        if not rel:
            add(check, NA, "no such tree")
        elif not _exists(rel):
            add(check, PENDING, f"{rel} does not exist yet")
        elif _exists(f"{rel}/README.md"):
            add(check, OK, f"{rel}/README.md")
        else:
            add(check, DIVERGES, f"{rel}/ has no README.md",
                "directory READMEs are this repository's navigation layer")

    # -- the threshold flavour, stated in both places the two legs read it.
    for check, verdict, detail, fix in vt_findings(
            d, REPO_ROOT / "designs" / name, carried=_carried(name)):
        add(check, verdict, detail, fix)

    return out


# ---------------------------------------------------------------- the Vt

# ASAP7's cell threshold flavours, as hdl/scripts/synth.sh and the platform's
# ASAP7_USE_VT spell them.
VT_FLAVOURS = ("RVT", "LVT", "SLVT")
# The stages that map to cells and so read a flavour. A design that has either,
# served or still `unserved`, states one; `n/a` in both rows is the one way out.
VT_STAGES = ("synth", "pnr")
_USE_VT = re.compile(r"^[ \t]*(?:export[ \t]+)?ASAP7_USE_VT[ \t]*[:?]?=[ \t]*([^#\n]*)", re.M)


def config_vt(text: str) -> str | None:
    """The value a config.mk's last `ASAP7_USE_VT` assignment gives, or None.

    The last one, because make's is the last one too. Read from this file
    alone: a config that `include`s another one states the flavour again rather
    than leave the reader to follow the include (XSTop's does).
    """
    hits = _USE_VT.findall(text)
    return hits[-1].strip() if hits else None


def pnr_configs(design_dir: Path) -> list[Path]:
    """Every ORFS config under `<design>/pnr/` — the top's and each block's."""
    pnr = design_dir / "pnr"
    return sorted(pnr.rglob("config.mk")) if pnr.is_dir() else []


def vt_findings(d, design_dir: Path, carried: bool = True) -> list[tuple[str, str, str, str]]:
    """`(check, verdict, detail, fix)` for `vt` and `vt-pnr`.

    The ASAP7 platform and `synth.sh` both fall back to RVT when nothing is
    said, so a design that says nothing is measured at RVT and its record can
    only call that the platform's choice. Since 2026-12-09 every design states
    its flavour instead: `vt:` in its manifest, which `synth.sh` and `power.sh`
    read, and `ASAP7_USE_VT` in every `pnr/config.mk`, which ORFS reads. The two
    must agree, or synthesis and P&R measure against different libraries
    (fir's `pnr/config.mk` says why that is worse than no number).

    A design this repository does not carry is `n/a` here: its manifest and its
    configs are its own clone's, and so is the check.
    """
    rel = design_dir.name
    if not carried:
        why = "a clone of its own — its manifest and configs are not this repository's"
        return [("vt", NA, why, ""), ("vt-pnr", NA, why, "")]
    stages = [s for s in VT_STAGES if d.flow.get(s, DM.NA) != DM.NA]
    configs = pnr_configs(design_dir)
    if not stages and not configs:
        why = "synth and pnr are n/a — nothing here maps to cells"
        return [("vt", NA, why, ""), ("vt-pnr", NA, why, "")]

    out: list[tuple[str, str, str, str]] = []
    if not d.vt:
        out.append(("vt", DIVERGES,
                    f"{' and '.join(stages) or 'pnr/config.mk'} read a threshold flavour and "
                    "design.yaml names none — the platform default decides in silence",
                    f"state it: `vt: RVT` (the platform default) or the flavour the NDF names, "
                    f"and the same as ASAP7_USE_VT in every pnr/config.mk"))
    elif d.vt not in VT_FLAVOURS:
        out.append(("vt", DIVERGES, f"vt: {d.vt}",
                    f"one of {', '.join(VT_FLAVOURS)}, as synth.sh and ASAP7_USE_VT spell it"))
    else:
        out.append(("vt", OK, f"vt: {d.vt}", ""))

    if not configs:
        # Owed when pnr says run (pnr.sh stops without a config), so `pending`;
        # an unserved or n/a pnr owes none yet.
        verdict = PENDING if d.flow.get("pnr") == DM.RUN else NA
        out.append(("vt-pnr", verdict, "no pnr/config.mk yet — one, once written, sets "
                    "ASAP7_USE_VT to the manifest's `vt:`", ""))
        return out
    unset, differ = [], []
    for config in configs:
        where = f"{rel}/{config.relative_to(design_dir)}"
        got = config_vt(config.read_text())
        if got is None:
            unset.append(where)
        elif got != d.vt:
            differ.append(f"{where} says {got}")
    if unset or differ:
        detail = "; ".join(
            ([f"no ASAP7_USE_VT in {', '.join(unset)}"] if unset else []) + differ)
        out.append(("vt-pnr", DIVERGES, detail,
                    f"`export ASAP7_USE_VT = {d.vt or '<the manifest vt:>'}` in every "
                    "config.mk under pnr/, the same flavour as design.yaml's `vt:`"))
    else:
        out.append(("vt-pnr", OK, f"{len(configs)} config.mk, every one ASAP7_USE_VT = {d.vt}", ""))
    return out


# ---------------------------------------------------------------- repo wide

def check_repository() -> list[Finding]:
    """Checks that are about the set of designs, not about any one of them."""
    out: list[Finding] = []

    def add(check: str, verdict: str, detail: str = "", fix: str = "") -> None:
        out.append(Finding("(repository)", check, verdict, detail, fix))

    names = DM.known_designs()

    # The check this file was written for. A manifest reader that names a design
    # is a reader with a convention it cannot derive.
    source = (REPO_ROOT / "scripts" / "design.py").read_text()
    hits = [
        f"design.py:{n}"
        for n, line in enumerate(source.splitlines(), 1)
        if re.search(r"self\.name\s*==\s*[\"']", line)
    ]
    if hits:
        add("no-special-case", DIVERGES,
            f"{len(hits)} per-design branch(es) in the reader: {', '.join(hits)}",
            "each one is a path the canonical shape cannot derive — move the "
            "file to the convention, or make the exception a manifest field the "
            "gate can print")
    else:
        add("no-special-case", OK, "the reader derives every path from the name")

    # Two designs sharing a build root is what `--design` exists to prevent;
    # `design.py:problems()` is the check and this surfaces it here too, so one
    # command covers the whole contract.
    roots: dict[str, list[str]] = {}
    for name in names:
        roots.setdefault(DM.load(name).build, []).append(name)
    shared = {root: who for root, who in roots.items() if len(who) > 1}
    if shared:
        for root, who in shared.items():
            add("distinct-build-roots", DIVERGES, f"{root} is claimed by {', '.join(who)}",
                "two designs would overwrite each other's evidence silently")
    else:
        add("distinct-build-roots", OK, f"{len(roots)} roots for {len(names)} designs")

    # A design nobody can find from `designs/README.md` is a design outside the
    # navigation layer the documentation rules pin — for every design this
    # repository CARRIES. A design that is a clone of its own cannot be in that
    # index and must not be: the index is published, and not publishing the name
    # is the entire reason such a design is a clone rather than a tree here. The
    # navigation layer still closes for it; it closes in its own tree, where its
    # README and its TODO live.
    #
    # Counted, not named, and deliberately: this is a repository-level finding,
    # so it is the line that reaches `report`'s Markdown and from there TODO.md,
    # which is tracked and scanned. A count says everything a reader needs and
    # cannot carry a name into a file that is about to be published.
    index = (REPO_ROOT / "designs" / "README.md").read_text()
    carried = [n for n in names if _carried(n)]
    external = len(names) - len(carried)
    absent = [n for n in carried if n not in index]
    if absent:
        add("designs-index", DIVERGES, f"designs/README.md does not name {', '.join(absent)}",
            "add a row to its design table")
    elif external:
        add("designs-index", OK,
            f"all {len(carried)} carried designs are listed; {external} indexed "
            f"in the clone that owns it")
    else:
        add("designs-index", OK, f"all {len(names)} designs are listed")

    # A tree with an `ndf/` and no `design.yaml` is a specification the flow
    # cannot run. That is legitimate — but it should be visible, not silent.
    spec_only = sorted(
        one.parent.parent.name
        for one in (REPO_ROOT / "designs").glob("*/ndf/ndf.yaml")
        if one.parent.parent.name not in names
    )
    if spec_only:
        add("manifest-coverage", PENDING,
            f"{', '.join(spec_only)} have an ndf/ tree and no design.yaml")
    else:
        add("manifest-coverage", OK, "every ndf/ tree carries a manifest")

    return out


def collect(only: str | None = None) -> list[Finding]:
    names = [only] if only else DM.known_designs()
    out: list[Finding] = []
    for name in names:
        out.extend(check_design(name))
    if not only:
        out.extend(check_repository())
    return out


# ---------------------------------------------------------------- commands

_MARK = {OK: "ok", NA: "n/a", PENDING: "pending", DIVERGES: "DIVERGES"}


def cmd_check(args) -> int:
    findings = collect(args.design)
    by_design: dict[str, list[Finding]] = {}
    for f in findings:
        by_design.setdefault(f.design, []).append(f)

    bad = 0
    for design, group in by_design.items():
        fails = [f for f in group if f.failed]
        bad += len(fails)
        head = f"{design}: {len(fails)} divergence(s)" if fails else f"{design}: consistent"
        print(head)
        for f in group:
            if f.verdict == OK and not args.verbose:
                continue
            print(f"  {_MARK[f.verdict]:<9} {f.check:<20} {f.detail}")
            if f.fix:
                print(f"  {'':<9} {'':<20} → {f.fix}")
    print()
    print(f"{bad} divergence(s) across {len(by_design)} subject(s)"
          if bad else f"consistent across {len(by_design)} subject(s)")
    return 1 if bad else 0


def cmd_report(args) -> int:
    """The burn-down, as Markdown — the shape `reports/` and `TODO.md` use."""
    findings = collect(None)
    designs = DM.known_designs()
    checks = list(dict.fromkeys(f.check for f in findings if f.design != "(repository)"))
    grid = {(f.design, f.check): f for f in findings}

    fails = [f for f in findings if f.failed]
    print("# Design consistency\n")
    print(f"`scripts/design-consistency.py check` over {len(designs)} designs: "
          f"**{len(fails)} divergence(s)**.\n")
    print("The canonical shape is a function of the design's name and nothing "
          "else. A row that is not `ok` is either a thing this design does not "
          "have (`n/a`, with the manifest's reason), work owed (`pending`), or "
          "two conventions in one repository (`DIVERGES`).\n")

    print("| Check | " + " | ".join(f"`{n}`" for n in designs) + " |")
    print("| --- | " + " | ".join("---" for _ in designs) + " |")
    for check in checks:
        cells = []
        for name in designs:
            f = grid.get((name, check))
            cells.append("—" if f is None else
                         ("**DIVERGES**" if f.failed else _MARK[f.verdict]))
        print(f"| `{check}` | " + " | ".join(cells) + " |")

    repo = [f for f in findings if f.design == "(repository)"]
    print("\n## Repository-wide\n")
    for f in repo:
        mark = "**DIVERGES**" if f.failed else _MARK[f.verdict]
        print(f"- `{f.check}` — {mark}: {f.detail}")

    if fails:
        print("\n## The divergences\n")
        for f in fails:
            print(f"### `{f.design}` — `{f.check}`\n")
            print(f"{f.detail}\n")
            if f.fix:
                print(f"**Fix:** {f.fix}\n")
    return 0


def cmd_rules(args) -> int:
    print(__doc__.split("Stdlib only")[0].rstrip())
    print("\nThe canonical shape, for a design named <name>:\n")
    for key, value in canonical("<name>").items():
        print(f"  {key:<11} {value}")
    print(f"  {'surface':<11} {surface_map('designs/<name>/tests')}")
    print(f"  {'s-test':<11} {surface_test('designs/<name>/tests')}")
    print(f"\n  the ndf/ tree carries: {', '.join(NDF_MEMBERS)}")
    print(f"  an experiment is designs/<name>/experiments/<slug>/, carrying "
          f"{', '.join(EXPERIMENT_MEMBERS)}")
    print(f"  and it writes to designs/<name>/build/experiments/<slug>/, "
          f"which is gitignored")
    print(f"\n  a bare `pytest` must collect designs/<name>/tests — "
          f"pyproject testpaths is currently {_testpaths()}")
    print(f"\n  a design whose synth or pnr is not n/a states `vt:` ({', '.join(VT_FLAVOURS)}),"
          f"\n  and every config.mk under designs/<name>/pnr/ sets ASAP7_USE_VT to the same")
    return 0


def cmd_scaffold(args) -> int:
    """The file set a new design needs, in the order that makes each step checkable."""
    name = args.design
    want = canonical(name)
    if (REPO_ROOT / "designs" / name).exists():
        print(f"# designs/{name}/ already exists — this prints the full shape anyway,")
        print(f"# so `check {name}` is the thing to read for what is missing.\n")

    print(f"# Scaffold for a design named `{name}`. Every path is determined by")
    print("# the name; nothing here is a choice.\n")
    print(f"mkdir -p {want['ndf']}/{{{','.join(m for m in NDF_MEMBERS if '.' not in m)}}}")
    print(f"mkdir -p {want['hw']} {want['tests']}/data\n")
    print("# 1. the specification. `ndf-spec` walks the clause-authoring workflow.")
    for member in NDF_MEMBERS:
        if "." in member:
            print(f"#    {want['ndf']}/{member}")
    print(f"\n# 2. the manifest — designs/{name}/design.yaml:")
    print(f"""#
#      design: {name}
#      title: <one line>
#      ndf: {want['ndf']}
#      rtl:
#        root: {want['hw']}
#        top: <top_module>
#        entry: {want['hw']}/<top_module>.py
#      build: {want['build']}
#      tests: {want['tests']}
#      surface: {surface_map(want['tests'])}
#      vt: RVT                # ASAP7 threshold flavour; pnr/config.mk's ASAP7_USE_VT says the same
#      flow:                  # every stage, in the order the flow runs them
#        deps: run
#        spec: run
#        <stage>: n/a  <why this design does not have it>
#        <stage>: unserved  <why the repository cannot serve it, though it is owed>""")
    print(f"\n# 3. a README at the head of every tree it owns")
    for rel in (want["ndf"], want["hw"], want["tests"]):
        print(f"#    {rel}/README.md")
    print(f"\n# 4. the surface map and the test that asserts it")
    print(f"#    {surface_map(want['tests'])}")
    print(f"#    {surface_test(want['tests'])}")
    print(f"\n# 5. add {want['tests']} to pyproject.toml testpaths, "
          "or confirm a parent covers it")
    print(f"# 6. add a row for `{name}` to designs/README.md")
    print(f"# 7. its own NDF lint budget — {want['budget']} — seeded by the "
          "first command below")
    print(f"# 8. NOT now: {want['experiments']}/ — one directory per experiment,")
    print("#    each carrying README.md and run.sh. It is the one member of the")
    print("#    shape a design owes nothing for: it appears when there is a")
    print(f"#    question to ask, and `scripts/experiment.py run {name}/<slug>` runs it\n")
    print(f"scripts/ndf-check.sh --design {name} --update   # seed its lint budget")
    print(f"scripts/design.py check {name}                  # the manifest against the tree")
    print(f"scripts/design-consistency.py check {name}      # the shape against every other design")
    print(f"scripts/flow.sh --design {name} --dry-run       # what runs, and what does not apply")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="design-consistency.py", description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("check", help="every design against the canonical shape")
    p.add_argument("design", nargs="?")
    p.add_argument("-v", "--verbose", action="store_true", help="print the ok rows too")

    sub.add_parser("report", help="the divergence burn-down, as Markdown")
    sub.add_parser("rules", help="the canonical shape, printed")

    p = sub.add_parser("scaffold", help="the file set a new design needs")
    p.add_argument("design")

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    return {"check": cmd_check, "report": cmd_report,
            "rules": cmd_rules, "scaffold": cmd_scaffold}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
