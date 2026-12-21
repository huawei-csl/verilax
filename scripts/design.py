#!/usr/bin/env python3
"""The implementation manifest for a design under `designs/` — reader and CLI.

    scripts/design.py list                  # every design and what it can run
    scripts/design.py show fir              # one design, resolved and checked
    scripts/design.py env fir               # shell-eval-able KEY=value lines
    scripts/design.py stages fir            # stage<TAB>verdict<TAB>reason
    scripts/design.py check fir             # exit non-zero if the manifest lies

`designs/<name>/ndf/` says what a design *is*. Nothing said where its
implementation, its build tree or its tests live, so every consumer wrote one
design's paths out by hand — its top module, its source root, its build root —
and a second design could not be run without overwriting the first one's artifacts
(TODO #59). `designs/<name>/design.yaml` is the missing half: one file per
design, naming the top module, the Python source root, the build root that the
design owns exclusively, and the stages it does not have, with the reason.

Two rules the whole scheme rests on:

**Every path is repo-relative.** No `../..`, no design-dir-relative form, no
resolution order to remember. `designs/fir/hw` in fir's manifest is the same
string as in `git grep`, which is the point. It also used to be the one place a
layout exception could hide — a design whose source lived outside its own tree,
in a top-level `srcs/` — and TODO #85 closed that: every path a design needs
now follows from its name.

`class:` and the `harness:` block are the third manifest's half of this one.
`harness.yaml` owns the class vocabulary and the role names — this file only
carries them, so a value it does not recognise is not an error here; it is
`scripts/harness.py check`'s to report, and one vocabulary with one owner is the
point.

A skipped stage is one of two different claims, and the manifest states which
(TODO #87), and the `flow:` table's verdict is which. `n/a` means the design
does not need what the stage does — fir has no program to run. `unserved` means
it does and the repository cannot provide it, because no stage here does what
that design is owed — rv32i is owed a program runner and this repository has
none. Every stage `harness.yaml` declares is answered for: by the design's own
row, or by its class's `default:` in `harness.yaml`, which the row overrides and
which is marked inherited wherever its reason is printed (TODO #91, #197).
The flow skips both the same way; `scripts/harness.py` reads them apart, so an
unserved stage never excuses a missing harness role.

**A design writes under its `build:` root and nowhere else.** That is the
invariant `--design` exists to hold; `check` verifies the manifests declare
distinct roots, because two designs sharing one is the bug this file prevents.

Both manifests are YAML read by `scripts/manifest.py`, the one reader, which
needs PyYAML (TODO #197); nothing else here goes beyond the standard library.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DESIGNS_REL = "designs"
MANIFEST = "design.yaml"

HARNESS = REPO_ROOT / "harness.yaml"


# Both manifests are read by `scripts/manifest.py`, the one reader (TODO #197).
# This file used to scan `harness.yaml`'s `stages:` and `roles:` blocks with ten
# lines apiece, to avoid importing `scripts/harness.py`, which imports this file;
# the shared reader removes the cycle rather than dodging it.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as M  # noqa: E402

_HARNESS = M.harness(HARNESS)

# The stage list, in the order the flow runs it: `stages:`'s key order.
STAGES = M.stages(_HARNESS)

# The role names `harness.yaml`'s `roles:` block declares. A `harness:` key
# becomes a shell variable name in `env`'s output, which `flow.sh` evaluates, so
# a key is checked against this set before it is ever printed.
ROLES = M.roles(_HARNESS)

# What a `harness:` key may look like: a lower-case role name, as harness.yaml
# spells them. Anything else would not be a safe shell variable suffix.
ROLE_KEY = re.compile(r"[a-z][a-z0-9-]*")


def harness_key_problems(design: "Design") -> list[str]:
    """Every `harness:` key that is malformed or names no role in harness.yaml."""
    out: list[str] = []
    for role in design.harness:
        if not ROLE_KEY.fullmatch(role):
            out.append(f"harness: key {role!r} is malformed — a role is lower-case "
                       f"letters, digits and '-'")
        elif role not in ROLES:
            out.append(f"harness: {role!r} is not a role in harness.yaml")
    return out

RUN, NA, UNSERVED = M.RUN, M.NA, M.UNSERVED

# The front ends a design may be written in besides pyCircuit, each declared as
# a `rtl-<hdl>:` block beside `rtl:` and selected for one run by FLOW_HDL
# (`scripts/flow.sh --hdl <hdl>`, TODO #168b). hdl -> how a reason names it.
HDLS = {"spire": "Spire HDL"}

# The keys a `rtl-<hdl>:` block may set. `top` is not among them: the block is
# the same design in another language, so it has the same top module, the same
# ports, the same tests and the same flow: table, and differs only in where its
# source is and how it is emitted.
ALT_RTL_KEYS = ("root", "entry", "module", "reset")

# The stages that exist only for a pyCircuit source, with the reason a design
# written in another HDL does not run them. Derived, like `params` and `unit`:
# a design's `flow:` table answers for its pyCircuit view, and these are what
# that answer becomes when the source is not pyCircuit's — a second table for
# the other view would be a second copy to drift.
PYCIRCUIT_ONLY = {
    "impl-gate": "the acceptance gate drives pyCircuit's compile/link/emit "
                 "(scripts/ndf2rtl.py); a {hdl} source is held to the NDF by the same "
                 "oracle in conform-rtl instead",
    "backends":  "{hdl} emits Verilog and no C++ model; Verilator over that Verilog is "
                 "the simulator (rtlsim), and no stage this design runs reads a C++ model",
    "check-pycc": "a check of the pyCircuit toolchain, which a {hdl} build does not use",
}

# What a `flow:` row may say. `run` needs no reason; the other two are claims
# about why the flow skips the stage and are useless without one.
VERDICTS = M.VERDICTS


@dataclass
class Design:
    """One `design.yaml`, resolved. Every path field is repo-relative."""

    name: str
    title: str = ""
    ndf: str = ""
    rtl_root: str = ""
    top: str = ""
    entry: str = ""
    module: str = ""
    # rtl.pycircuit: the pyCircuit rtl.entry is written in. Only "6"
    # (toolchains/pycircuit6) is known since pyCircuit 4 was retired, so the key
    # is optional and says nothing unset does; "4" is refused.
    pycircuit: str = ""
    # rtl.in-reset: `<port>=<value> ...`, what each named port reads while rst is
    # high — the pyCircuit 6 wrapper's one piece of logic (TODO #159a), and the
    # Spire route's wrapper's too: a `rtl-<hdl>:` view keeps it (TODO #168h).
    in_reset: str = ""
    # The front end this view of the design is written in: "" is the `rtl:`
    # block's own, pyCircuit; anything else is a `rtl-<hdl>:` block selected
    # by `select_hdl` (TODO #168b). `reset` is that block's reset style, which
    # only a Spire source takes: pyCircuit owns its own (synchronous `rst`).
    hdl: str = ""
    reset: str = ""
    # Every `rtl-<hdl>:` block the manifest declares, hdl -> {key: value},
    # read but not applied: `load` applies one when FLOW_HDL names it.
    alt_rtl: dict[str, dict[str, str]] = field(default_factory=dict)
    build: str = ""
    tests: str = ""
    surface: str = ""
    clock_ns: str = ""
    vt: str = ""
    lec_timeout_s: str = ""
    signoff_drc: str = ""
    ir_limit: str = ""
    # Where the design's technology macros' views are (TODO #167g): a directory
    # with lef/, lib/ and verilog/ holding one `<macro>.{lef,lib,v}` each, as
    # hdl/scripts/gen-srams.sh writes them beside the design's srams.cfg. Every
    # module the emitted RTL instantiates and does not define must be there.
    macro_views: str = ""
    harness_class: str = ""
    harness: dict[str, str] = field(default_factory=dict)
    # Every stage's verdict, stage -> verdict in stage order: the manifest's
    # `flow:` rows over its class's defaults from `harness.yaml` (TODO #197).
    # The two dicts under it are the skips split by verdict, each reason as it
    # is printed (an inherited one marked), which is the shape every reader here
    # and in `harness.py` asks for. `declared` is the stages the manifest itself
    # lists; `rows` keeps each stage's full answer.
    flow: dict[str, str] = field(default_factory=dict)
    rows: dict = field(default_factory=dict)
    declared: set = field(default_factory=set)
    legacy: list[str] = field(default_factory=list)     # pre-#91 block names found
    shape: list[str] = field(default_factory=list)      # what the YAML got wrong
    not_applicable: dict[str, str] = field(default_factory=dict)
    unserved: dict[str, str] = field(default_factory=dict)
    path: Path | None = None

    # ----------------------------------------------------------- derived facts
    @property
    def dir(self) -> str:
        return f"{DESIGNS_REL}/{self.name}"

    @property
    def budget(self) -> str:
        """`scripts/ndf-check.sh`'s per-design lint budget — one per tree.

        Derived from the name with no exception. The first tree's used to be an
        unsuffixed `ndf-lint-budget.tsv` in `scripts/`, because it was the only
        tree when it was written, and this property carried an `if` for it until
        TODO #85 gave it a suffix. That `if` is the shape of drift nothing fails
        on.

        It now lives inside the design, for the reason the build root does:
        every path a design needs is a function of its name and nothing else
        (`designs/README.md`, "One shape, and no exceptions"), and a per-design
        file parked in a directory of executables was the last exception left.
        Beside `design.yaml` rather than inside `ndf/`, because a budget is a
        fact about the linter's findings and not part of the normative
        description the tree states.
        """
        return f"{self.dir}/ndf-lint-budget.tsv"

    @property
    def experiments(self) -> str:
        """Where this design's experiments live — derived, like `budget`.

        An experiment is a run the design is not FOR: a sweep beside the target,
        a variant measured against main, a question asked once. The tree holds
        its question, its script and its recorded answer; everything it
        generates goes under `<build>/experiments/<slug>/`, which is the build
        root the design already owns exclusively.

        Not a manifest field, deliberately. `designs/README.md` ("One shape, and
        no exceptions") makes every path a function of the name, and a
        declaration a design could get wrong is a declaration this reader would
        have to carry an `if` for. Empty is never the answer here: the property
        names where experiments WOULD live, and whether any have been run is a
        question about the directory, not about the manifest.
        """
        return f"{self.dir}/experiments"

    @property
    def surface_test(self) -> str:
        """The pytest file that asserts `surface` — derived, not declared.

        `scripts/ndf_surface.py` prints the map and exits non-zero when the
        recorded verdicts have gone stale; the test is where a divergence
        actually fails a run, so `params` runs both. Which file that is follows
        from the test root the manifest already names, the same way `budget`
        follows from the design name — a second field could disagree with the
        first. Empty when the design declares no map, because then `params` is
        `n/a` and there is nothing to run.

        No exception here either, for `budget`'s reason: the first tree's file
        was `tests/unit/test_ndf_parameters.py` and TODO #85 renamed it to the
        convention rather than teaching this property the difference.
        """
        if not self.surface:
            return ""
        return f"{self.tests}/test_ndf_surface.py"

    @property
    def oracle(self) -> str:
        """What this design's `conform-*` legs compare an artifact against.

        `differential` (it brings `sim/verif/conform_gate.sh`), `golden` (an
        acceptance suite under its test root), `firmware` (no suite, but an RTL
        model its own self-checking programs run on), or `none`. Derived, in
        that order, from what the design carries: `hdl/scripts/conform.sh`
        reads it as `DESIGN_ORACLE` and `harness.yaml`'s `oracle:` key splits
        the legs' artifacts by it, so the two can never name different logs.

        It is not the pyCircuit/vendored split `when:` makes. A design with
        hand-written RTL can still have a golden suite (`mempool`), and its
        legs write `pytest.log`, never a firmware `run.log` (P-0025).
        """
        if (REPO_ROOT / self.dir / "sim" / "verif" / "conform_gate.sh").is_file():
            return "differential"
        if self.tests:
            return "golden"
        if self.stage_verdict("rtlsim")[0] == RUN:
            return "firmware"
        return "none"

    def stage_verdict(self, stage: str) -> tuple[str, str]:
        """`(run|n/a, reason)` for one stage.

        Two of these are *derived* rather than declared, because the fact that
        decides them is already in the manifest and writing it twice is how the
        two copies come to disagree: `params` needs a clause-to-code surface
        map, `unit` needs a test root. A manifest that names neither says so
        once, by leaving the field empty.

        An `unserved` row is `n/a` HERE — the flow must skip a stage nothing
        here can run — but the two verdicts are different claims and
        `harness.py` reads them apart: `n/a` means the design does not need what
        the stage does, `unserved` means it does and the repository's stage
        cannot provide it (TODO #87). `flow.sh` skips both and records an
        unserved one as `unserved`, so the status board keeps them apart too
        (TODO #144d).
        """
        if stage in self.not_applicable:
            return NA, self.not_applicable[stage]
        if stage in self.unserved:
            return NA, self.unserved[stage]
        if stage == "params" and not self.surface:
            return NA, "no clause-to-code surface map is declared for this design"
        if stage == "unit" and not self.tests:
            return NA, "no test root is declared for this design"
        if self.hdl and stage in PYCIRCUIT_ONLY and self.flow.get(stage) == RUN:
            return NA, PYCIRCUIT_ONLY[stage].format(hdl=HDLS.get(self.hdl, self.hdl))
        return RUN, ""

    def applicable(self) -> list[str]:
        return [s for s in STAGES if self.stage_verdict(s)[0] == RUN]


# ---------------------------------------------------------------- the manifest

# The top-level scalars `read_manifest` keeps, key -> Design field. A design's
# own stages read further keys through `env`; an unrecognised key is ignored.
SCALARS = {"title": "title", "ndf": "ndf", "build": "build", "tests": "tests",
           "surface": "surface", "clock-ns": "clock_ns", "vt": "vt",
           "lec-timeout-s": "lec_timeout_s", "ir-limit": "ir_limit",
           "macro-views": "macro_views",
           "signoff-drc": "signoff_drc", "class": "harness_class"}
RTL_KEYS = {"root": "rtl_root", "top": "top", "entry": "entry", "module": "module",
            "pycircuit": "pycircuit", "in-reset": "in_reset"}
# Folded to single spaces: lists of words a person may wrap.
FOLDED = ("signoff_drc", "in_reset")


def _scalar(design: Design, value, where: str) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    design.shape.append(f"{where} is a {'map' if isinstance(value, dict) else 'list'}, "
                        f"where one value belongs")
    return ""


def _block(design: Design, value, where: str) -> dict:
    if value in (None, ""):
        return {}
    if isinstance(value, dict):
        return value
    design.shape.append(f"{where} is not a block of `key: value` lines")
    return {}


def read_manifest(text: str, name: str) -> Design:
    """Read `design.yaml` — YAML, through `scripts/manifest.py`.

    Top-level scalars, an `rtl:` block, any `rtl-<hdl>:` blocks beside it, the
    `harness:` block and the `flow:` table. The table lists only the stages
    where the design differs from its class's defaults in `harness.yaml`; every
    other stage takes the default and is marked inherited (TODO #197). What the
    YAML gets wrong — a row in the old one-line form, a block where a value
    belongs — is collected for `problems()` rather than raised, so `check` can
    report every design.
    """
    design = Design(name=name)
    data = M.read(text, f"{DESIGNS_REL}/{name}/{MANIFEST}")
    for key in ("not-applicable", "unserved"):
        if key in data:
            design.legacy.append(f"`{key}:` is the old two-block form")
    design.name = _scalar(design, data.get("design"), "design:") or name
    for key, attr in SCALARS.items():
        setattr(design, attr, _scalar(design, data.get(key), f"{key}:"))
    for key, attr in RTL_KEYS.items():
        setattr(design, attr, _scalar(design, _block(design, data.get("rtl"), "rtl:").get(key),
                                      f"rtl.{key}"))
    for attr in FOLDED:
        setattr(design, attr, " ".join(getattr(design, attr).split()))
    for key, value in data.items():
        if key.startswith("rtl-"):
            block = _block(design, value, f"{key}:")
            design.alt_rtl[key[len("rtl-"):]] = {
                k: " ".join(_scalar(design, v, f"{key}.{k}").split()) for k, v in block.items()}
    design.harness = {k: _scalar(design, v, f"harness.{k}")
                      for k, v in _block(design, data.get("harness"), "harness:").items()}

    rows, declared, flow_problems = M.resolve_flow(
        _HARNESS, design.harness_class, _block(design, data.get("flow"), "flow:"))
    design.shape.extend(flow_problems)
    design.rows, design.declared = rows, declared
    design.flow = {stage: row.verdict for stage, row in rows.items()}
    design.not_applicable = {s: r.reason() for s, r in rows.items() if r.verdict == NA}
    design.unserved = {s: r.reason() for s, r in rows.items() if r.verdict == UNSERVED}
    return design


def tracked_paths(root: Path | None = None, pattern: str = MANIFEST) -> list[Path]:
    """Every `designs/*/<pattern>` the repository at `root` tracks, absolute.

    The one answer to "which designs carry X", for every script and test that
    enumerates designs. Tracked rather than present: the user's checkout can
    hold a design that is a clone of its own repository, excluded per clone and
    never committed here (designs/README.md, "A design this repository does not
    carry"), and a worktree never has it. A list read off the disk made the same
    commit green in every worktree and red in that checkout, so it is read off
    the index, where every checkout of one commit agrees. Such a design is still
    reachable by name — `load` reads the path — it is only never *enumerated*.

    `*` in `pattern` stands for one path component, as in a shell glob. A
    tracked file deleted from the working copy is not listed: the callers go on
    to read it. A root outside any repository (a test's scratch tree) has no
    index to ask, so there the directory is the list.
    """
    base = (root or REPO_ROOT).resolve()
    spec = f"{DESIGNS_REL}/*/{pattern}"
    done = subprocess.run(["git", "-C", str(base), "ls-files", "-z", "--", spec],
                          capture_output=True, text=True)
    if done.returncode != 0:
        return sorted(base.glob(spec))
    depth = len(Path(spec).parts)
    return sorted(base / line for line in done.stdout.split("\0")
                  if line and len(Path(line).parts) == depth
                  and Path(line).match(spec) and (base / line).is_file())


def tracked_designs(root: Path | None = None, marker: str = MANIFEST) -> list[str]:
    """The names of the designs whose `<marker>` is tracked (`tracked_paths`)."""
    base = (root or REPO_ROOT).resolve()
    return sorted({p.relative_to(base).parts[1] for p in tracked_paths(base, marker)})


def known_designs(root: Path | None = None) -> list[str]:
    """Every tracked `designs/*/design.yaml` — the designs a `check` loop visits.

    A design with an `ndf/` tree but no manifest is a specification the flow
    cannot run; `scripts/ndf.py designs` still lints it. The two lists differ on
    purpose, and `list` prints the difference rather than hiding it. Tracked
    only, see `tracked_designs`; `--design <name>` still accepts any manifest
    on disk.
    """
    return tracked_designs(root, MANIFEST)


def select_hdl(design: Design, hdl: str) -> Design:
    """`design` as written in `hdl`: its `rtl-<hdl>:` block applied (TODO #168b).

    "" and "pycircuit" are the `rtl:` block itself. Otherwise the block's
    source root, entry, module and reset replace the pyCircuit ones, the
    pyCircuit-only keys go, and the build root moves to `<build>/<hdl>`: the
    variant is the same design, so it lives inside the design's own root, and
    a separate root of its own is what keeps a variant run from overwriting the
    evidence of the design's pyCircuit runs — the invariant `build:` exists for.
    """
    if hdl in ("", "pycircuit"):
        return design
    block = design.alt_rtl.get(hdl)
    if block is None:
        have = ", ".join(sorted(design.alt_rtl)) or "none"
        raise SystemExit(f"design: {design.name} declares no rtl-{hdl}: block "
                         f"(its other front ends: {have})")
    from dataclasses import replace
    return replace(
        design, hdl=hdl,
        rtl_root=block.get("root", ""), entry=block.get("entry", ""),
        module=block.get("module", ""), reset=block.get("reset", ""),
        # in_reset stays: what the ports read while reset is asserted is the
        # design's (EXEC-RESET-001), and spire_export.py applies it as the
        # pyCircuit wrapper does (TODO #168h).
        pycircuit="",
        build=f"{design.build}/{hdl}" if design.build else "",
    )


def load(name: str, root: Path | None = None, *, hdl: str | None = None) -> Design:
    """One design's manifest, in the front end FLOW_HDL names.

    `hdl=None` reads FLOW_HDL, which `scripts/flow.sh --hdl` exports for its
    run, so every stage script and every reader that calls this sees the same
    view. FLOW_HDL applies only to a design that declares that front end: a
    `check` loop over all designs inside such a run must still read the others.
    `hdl=""` reads the manifest as declared.
    """
    base = (root or REPO_ROOT).resolve()
    path = base / DESIGNS_REL / name / MANIFEST
    if not path.is_file():
        have = ", ".join(known_designs(base)) or "none"
        raise SystemExit(
            f"design.py: no manifest at {path.relative_to(base)}\n"
            f"  designs with one: {have}\n"
            f"  a tree with an ndf/ but no design.yaml is a specification the flow\n"
            f"  cannot run — see designs/README.md"
        )
    design = read_manifest(path.read_text(), name)
    design.path = path
    want = os.environ.get("FLOW_HDL", "") if hdl is None else hdl
    if want and (hdl is not None or want in design.alt_rtl):
        design = select_hdl(design, want)
    return design


# ---------------------------------------------------------------- validation

# `signoff-drc:` -- which decks signoff's DRC leg runs for this design (TODO #122).
# Absent means the platform's full deck on its own engine. A design whose GDS the
# full deck does not finish on names a split instead, and the split has to be
# the WHOLE deck: metal + front + lup is every rule exactly once (front is every
# section but the metal stack, minus the one rule lup runs), and so is
# metal + near + far + lup (near + far is front, its two 1 mm rules apart so the
# rest can tile -- P-0007). The engines are the
# ones hdl/scripts/signoff.sh accepts for each deck, refused here first so a
# manifest cannot ask for a run that dies at its first line.
SIGNOFF_DRC_ENGINES = {"full": {"deep"}, "metal": {"deep", "tiled"},
                       "front": {"deep"}, "near": {"deep", "tiled"},
                       "far": {"deep"}, "lup": {"deep"}}
SIGNOFF_DRC_SPLITS = ({"metal", "front", "lup"}, {"metal", "near", "far", "lup"})


# `ir-limit:` -- the NDF clause that states this design's power-grid IR-drop
# limit, which the `ir-em` stage holds ORFS's static IR drop to (TODO #178). It
# names a clause and carries no number: hdl/scripts/orfs_checks.py reads the
# percentage out of the clause's `static IR drop` row at run time, so the tree
# stays the one place the limit is stated.
IR_LIMIT_ROW = "static IR drop"


def ir_limit_tree(design: Design, base: Path) -> tuple[Path | None, str, str]:
    """`(tree, clause id, error)` for this design's `ir-limit:`.

    A bare ID names a clause of the design's own tree. `<project>:<ID>` names a
    clause the tree inherits unchanged from another, the spelling a deltas-only
    tree uses for an inherited clause: the tree's `ndf.yaml` must list that tree
    under `sources:`, and the listed tree's `ndf.yaml` must say `project:
    <project>`. The clause is then read where it is stated, never copied.
    """
    own = base / design.ndf if design.ndf else None
    if ":" not in design.ir_limit:
        return own, design.ir_limit, ""
    project, clause = design.ir_limit.split(":", 1)
    manifest = own / "ndf.yaml" if own else None
    if manifest is not None and manifest.is_file():
        for m in re.finditer(r"^\s*-\s*(\S+)", manifest.read_text(errors="replace"), re.M):
            tree = own / m.group(1)
            yaml = tree / "ndf.yaml"
            if yaml.is_file() and re.search(rf"^project:\s*{re.escape(project)}\s*$",
                                            yaml.read_text(errors="replace"), re.M):
                return tree.resolve(), clause, ""
    return None, clause, (f"ir-limit: {design.ir_limit} names tree {project!r}, and "
                          f"{design.ndf}/ndf.yaml lists no source tree with that project")


def _check_ir_limit(design: Design, base: Path) -> list[str]:
    said = design.flow.get("ir-em")
    if not design.ir_limit:
        return (["flow: ir-em says run and no ir-limit: names the NDF clause that states "
                 "the limit"] if said == RUN else [])
    if said != RUN:
        return [f"ir-limit: is set ({design.ir_limit}) but the ir-em row does not say run"]
    tree, clause, err = ir_limit_tree(design, base)
    if err:
        return [err]
    anchor = "{#" + clause + "}"
    for md in sorted(tree.rglob("*.md")) if tree and tree.is_dir() else ():
        text = md.read_text(errors="replace")
        at = text.find(anchor)
        if at < 0:
            continue
        nxt = text.find("\n#", at)
        body = text[at:] if nxt < 0 else text[at:nxt]
        if "ndf:normative" not in body or IR_LIMIT_ROW not in body:
            return [f"ir-limit: {design.ir_limit} ({_rel_to(md, base)}) has no "
                    f"ndf:normative row starting {IR_LIMIT_ROW!r}"]
        return []
    return [f"ir-limit: {design.ir_limit} is not a clause of {_rel_to(tree, base) if tree else design.ndf}"]


def _rel_to(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path)


def _check_signoff_drc(design: Design) -> list[str]:
    if not design.signoff_drc:
        return []
    out, decks = [], []
    for spec in design.signoff_drc.split():
        deck, slash, engine = spec.partition("/")
        if not slash or deck not in SIGNOFF_DRC_ENGINES:
            out.append(f"signoff-drc: {spec!r} is not <deck>/<engine> with a deck of "
                       f"{', '.join(SIGNOFF_DRC_ENGINES)}")
            continue
        if engine not in SIGNOFF_DRC_ENGINES[deck]:
            out.append(f"signoff-drc: {deck} runs on {'/'.join(sorted(SIGNOFF_DRC_ENGINES[deck]))}, "
                       f"not {engine!r} (hdl/scripts/signoff.sh says why)")
        decks.append(deck)
    if out:
        return out
    if decks == ["full"]:
        return []
    if not any(sorted(decks) == sorted(s) for s in SIGNOFF_DRC_SPLITS):
        out.append(f"signoff-drc: {' '.join(decks)} is not the whole deck — either full/deep, "
                   f"or each deck of one split exactly once: "
                   f"{' | '.join(', '.join(sorted(s)) for s in SIGNOFF_DRC_SPLITS)}")
    if design.flow.get("signoff") not in (None, RUN):
        out.append("signoff-drc: is set but the signoff row does not say run")
    return out


def _check_macro_views(design: Design, base: Path) -> list[str]:
    """`macro-views:` names a directory with lib/ and verilog/ views that pair up."""
    if not design.macro_views:
        return []
    d = base / design.macro_views
    if not d.is_dir():
        return [f"macro-views: {design.macro_views} is not a directory"]
    out = []
    libs = {p.stem for p in (d / "lib").glob("*.lib")}
    models = {p.stem for p in (d / "verilog").glob("*.v")}
    lefs = {p.stem for p in (d / "lef").glob("*.lef")}
    if not libs:
        out.append(f"macro-views: {design.macro_views}/lib holds no .lib")
    for kind, have in (("verilog model", models), ("LEF", lefs)):
        for m in sorted(libs - have):
            out.append(f"macro-views: {m} has a liberty view and no {kind}")
    return out


def problems(design: Design, root: Path | None = None) -> list[str]:
    """What the manifest claims that the tree does not bear out.

    Split into two kinds by the caller, not here: a missing `entry:` file is the
    `impl` stage's whole subject and must not fail `check`, while a `build:`
    root shared with another design is a defect in the manifest itself.
    """
    base = (root or REPO_ROOT).resolve()
    out: list[str] = []

    if not design.build:
        out.append("no build: root — the design has nowhere to write")
    if not design.ndf:
        out.append("no ndf: tree")
    elif not (base / design.ndf).is_dir():
        out.append(f"ndf: {design.ndf} does not exist")

    # The `flow:` table, over its class's defaults. Every stage has an answer —
    # the design's own row or its class's default from `harness.yaml` — so a
    # stage added to the flow is answered for every design at once; what is
    # checked here is that each row the design does write is a real verdict, with
    # a reason for a skip (a claim with no grounds is a suppression), for a stage
    # that exists, and is a deviation rather than the default written twice.
    if design.legacy:
        out.append(f"{', '.join(design.legacy)} — the flow is one `flow:` table now, "
                   f"a row per stage saying run, n/a or unserved (TODO #91)")
    if not design.harness_class:
        out.append("no class: — nothing says which defaults from harness.yaml apply")
    elif design.harness_class not in M.classes(_HARNESS):
        out.append(f"class: {design.harness_class!r} is not a class harness.yaml declares "
                   f"({', '.join(M.classes(_HARNESS))})")
    out.extend(design.shape)

    # Two stages are decided by a field this manifest already has, so a row the
    # design writes for them is checked against it rather than trusted: stating
    # the same fact twice is how the two copies come to disagree. An inherited
    # `run` is not a claim of the design's, and `stage_verdict` derives n/a.
    for stage, field_name, value in (("params", "surface:", design.surface),
                                     ("unit", "tests:", design.tests)):
        said = design.flow.get(stage) if stage in design.declared else None
        if said == RUN and not value:
            out.append(f"flow: {stage} says run and {field_name} is empty — "
                       f"the stage has nothing to act on")
        elif said == NA and value:
            out.append(f"flow: {stage} says n/a and {field_name} names "
                       f"{value} — one of the two is wrong")

    out.extend(harness_key_problems(design))
    out.extend(_check_signoff_drc(design))
    out.extend(_check_ir_limit(design, base))
    out.extend(_check_macro_views(design, base))

    if design.rtl_root:
        if not design.top:
            out.append("rtl.root is set but rtl.top is not — nothing names the top module")
        if not design.entry:
            out.append("rtl.root is set but rtl.entry is not — nothing names the file to run")
        if design.pycircuit not in ("", "6"):
            out.append(f"rtl.pycircuit is {design.pycircuit!r} — the flow knows pyCircuit 6 "
                       "(toolchains/pycircuit6) only; pyCircuit 4 is retired (its last pin is "
                       "the tag legacy/pyc4-pnr on huawei-csl/pyCircuit)")
        if design.in_reset and not design.module:
            out.append("rtl.in-reset is set but rtl.module is not — only the pyCircuit "
                       "wrapper applies it")
        for item in design.in_reset.split():
            port, eq, value = item.partition("=")
            try:
                ok = bool(eq) and bool(re.fullmatch(r"\w+", port)) and int(value, 0) >= 0
            except ValueError:
                ok = False
            if not ok:
                out.append(f"rtl.in-reset entry {item!r} is not <port>=<non-negative integer>")
        if design.pycircuit == "6" and not design.module:
            out.append("rtl.pycircuit is 6 but rtl.module is not set — nothing names the "
                       "pyCircuit root module in rtl.entry")

    for hdl, block in design.alt_rtl.items():
        out.extend(_check_alt_rtl(design, hdl, block, base))

    # The invariant this file exists to hold.
    for other in known_designs(base):
        if other == design.name:
            continue
        try:
            theirs = load(other, base, hdl="")
        except M.ManifestError:
            continue                   # its own `check` reports it
        if theirs.build and theirs.build == design.build:
            out.append(f"build: {design.build} is also {other}'s build root — "
                       "two designs would overwrite each other's artifacts")
    return out


def parse_reset(text: str) -> tuple[str, bool, str] | None:
    """`sync|async [active-low] [port=<name>]` -> (kind, active_low, port), or None.

    The same grammar `hdl/scripts/spire_export.py` turns into a `spire.Reset`,
    checked here first so a manifest cannot ask for a run that dies at `rtl`.
    """
    words = text.split()
    if not words or words[0] not in ("sync", "async"):
        return None
    low, port = False, ""
    for w in words[1:]:
        if w == "active-low":
            low = True
        elif w.startswith("port=") and re.fullmatch(r"[A-Za-z_]\w*", w[5:]) and w[5:] != "clk":
            port = w[5:]
        else:
            return None
    return words[0], low, port or ("rst_n" if low else "rst")


def _check_alt_rtl(design: Design, hdl: str, block: dict[str, str], base: Path) -> list[str]:
    """A `rtl-<hdl>:` block: a known front end, complete, and pointing at itself."""
    out: list[str] = []
    where = f"rtl-{hdl}:"
    if hdl not in HDLS:
        out.append(f"{where} {hdl!r} is not a front end the flow knows ({', '.join(HDLS)})")
        return out
    if not design.rtl_root or not design.top:
        out.append(f"{where} declares a second front end for a design with no rtl: root "
                   "and top — it would have nothing to be a variant of")
    for key in block:
        if key not in ALT_RTL_KEYS:
            out.append(f"{where} {key!r} is not a key it takes ({', '.join(ALT_RTL_KEYS)}); "
                       "the top module, tests and flow: table are the design's own")
    for key in ALT_RTL_KEYS:
        if not block.get(key):
            out.append(f"{where} {key} is not set")
    root_, entry = block.get("root", ""), block.get("entry", "")
    if root_ and root_ == design.rtl_root:
        out.append(f"{where} root is rtl.root — the two sources would be one directory, and "
                   "the impl stage would count both")
    if root_ and entry and not entry.startswith(root_.rstrip("/") + "/"):
        out.append(f"{where} entry {entry} is not under its root {root_}")
    if block.get("reset") and parse_reset(block["reset"]) is None:
        out.append(f"{where} reset {block['reset']!r} is not "
                   "`sync|async [active-low] [port=<name>]`")
    return out


def gaps(design: Design, root: Path | None = None) -> list[str]:
    """Declared but not yet on disk — a work item, not a defect in the manifest.

    A design under construction declares where its implementation and its tests
    *will* live before either exists; that is the manifest doing its job. The
    flow reports each one as a MISSING stage at the stage that owns it, so
    failing `check` here as well would say the same thing twice and block the
    only workflow that fixes it.
    """
    base = (root or REPO_ROOT).resolve()
    out: list[str] = []
    if design.entry and not (base / design.entry).is_file():
        out.append(f"rtl.entry {design.entry} — the impl stage")
    for hdl, block in sorted(design.alt_rtl.items()):
        entry = block.get("entry", "")
        if entry and not (base / entry).is_file():
            out.append(f"rtl-{hdl}.entry {entry} — the impl stage under --hdl {hdl}")
    if design.tests and not (base / design.tests).is_dir():
        out.append(f"tests {design.tests} — the unit stage")
    if design.surface and not (base / design.surface).is_file():
        out.append(f"surface {design.surface} — the params stage")
    if design.surface_test and not (base / design.surface_test).is_file():
        out.append(f"surface test {design.surface_test} — the params stage")
    return out


def run_build(design: Design) -> str:
    """Where THIS run builds: `scripts/flow.sh --build`'s root, else the manifest's.

    `flow.sh` resolves `--build` once and exports it as FLOW_BUILD_ROOT,
    relative to the repository root. `env` hands it to every shell stage as
    DESIGN_BUILD; a Python stage that loads the design itself asks here, so the
    override has one spelling and a stage cannot read half its inputs from the
    design's own tree (P-0019: `impl-gate`'s `elab` gate did). `check` and
    `load` keep the manifest's `build:` -- what a design declares.
    """
    return os.environ.get("FLOW_BUILD_ROOT") or design.build


def has_impl(design: Design, root: Path | None = None) -> bool:
    base = (root or REPO_ROOT).resolve()
    return bool(design.entry) and (base / design.entry).is_file()


def has_rtl(design: Design, root: Path | None = None) -> bool:
    """Is there RTL to map at all — whoever wrote it (TODO #97).

    `has_impl` asks the narrower question, and it is the right one for every
    stage that consumes what pyCircuit emits. The physical stages ask this one
    instead: they map RTL to cells and a design that vendors SystemVerilog has
    as much to map as a design this repository generates.

    The second half is the design NAMING ITS OWN SOURCES, which is what an
    `export VERILOG_FILES` line in `pnr/config.mk` is. That predicate is not
    invented here — `hdl/scripts/synth.sh` and `hdl/scripts/pnr.sh` each branch
    on exactly it to take the SystemVerilog path, so a gate that asked anything
    else could let a stage through that those two then refuse, which would trade
    a wrong MISSING for a wrong FAIL.
    """
    if has_impl(design, root):
        return True
    base = (root or REPO_ROOT).resolve()
    config = base / DESIGNS_REL / design.name / "pnr" / "config.mk"
    if not config.is_file():
        return False
    return any(line.startswith("export VERILOG_FILES")
               for line in config.read_text(errors="replace").splitlines())


# ---------------------------------------------------------------- commands

def cmd_list(args) -> int:
    base = REPO_ROOT
    names = known_designs(base)
    spec_only = [one for one in tracked_designs(base, "ndf/ndf.yaml") if one not in names]
    if not names:
        print("no design manifests found under designs/*/design.yaml")
        return 1

    rows = []
    for name in names:
        d = load(name, base)
        rows.append((name, d.top or "—", d.rtl_root or "—", d.build,
                     "yes" if has_impl(d, base) else "no",
                     f"{len(d.applicable())}/{len(STAGES)}"))
    width = [max(len(str(r[i])) for r in rows + [("design", "top", "rtl root", "build", "impl", "stages")])
             for i in range(6)]
    head = ("design", "top", "rtl root", "build root", "impl", "stages")
    print("  ".join(h.ljust(w) for h, w in zip(head, width)))
    print("  ".join("-" * w for w in width))
    for r in rows:
        print("  ".join(str(c).ljust(w) for c, w in zip(r, width)))
    if spec_only:
        print()
        print(f"specification only (an ndf/ tree, no design.yaml): {', '.join(spec_only)}")
    return 0


def cmd_show(args) -> int:
    d = load(args.design)
    print(f"{d.name} — {d.title}")
    print(f"  manifest   {d.path.relative_to(REPO_ROOT)}")
    print(f"  ndf        {d.ndf}")
    print(f"  rtl root   {d.rtl_root or '— none declared'}")
    print(f"  top        {d.top or '—'}")
    print(f"  module     {d.module or '—'}")
    if d.rtl_root:
        print(f"  hdl        {HDLS.get(d.hdl, 'pyCircuit') if d.hdl else 'pyCircuit'}"
              f"{''.join(f'   (also: --hdl {h})' for h in sorted(d.alt_rtl) if h != d.hdl)}")
    if d.reset:
        print(f"  reset      {d.reset}")
    if d.in_reset:
        print(f"  in reset   {d.in_reset}")
    print(f"  entry      {d.entry or '—'}"
          f"{'' if not d.entry else ('  (present)' if has_impl(d) else '  (MISSING — this is the impl stage)')}")
    print(f"  build      {d.build}")
    print(f"  class      {d.harness_class or '— none declared (see harness.yaml)'}")
    print(f"  tests      {d.tests or '— none declared'}")
    print(f"  surface    {d.surface or '— none declared'}")
    if d.surface_test:
        print(f"  surface \u2713  {d.surface_test}")
    print(f"  budget     {d.budget}")
    if d.clock_ns:
        print(f"  clock      {d.clock_ns} ns")
    if d.vt:
        print(f"  vt         {d.vt}")
    if d.signoff_drc:
        print(f"  signoff-drc {d.signoff_drc}")
    if d.lec_timeout_s:
        print(f"  lec cap    {d.lec_timeout_s} s per module")
    if d.ir_limit:
        print(f"  ir-limit   {d.ir_limit}")
    for role, path in d.harness.items():
        print(f"  harness    {role:<20} {path}")
    print()
    return cmd_stages(args)


def cmd_stages(args) -> int:
    d = load(args.design)
    run = 0
    for stage in STAGES:
        verdict, reason = d.stage_verdict(stage)
        if verdict == RUN:
            run += 1
            inherited = stage not in d.declared and d.rows.get(stage) is not None \
                and d.rows[stage].inherited
            print(f"  {stage:<12} run{'   ' + M.INHERITED if inherited else ''}")
        elif stage in d.unserved:
            # Skipped like any n/a stage, but a different claim: the design is
            # owed what the stage does and the repository's stage cannot
            # provide it. `harness.py` reads the two apart.
            print(f"  {stage:<12} unserved   {reason}")
        else:
            print(f"  {stage:<12} n/a   {reason}")
    print(f"\n  {run} of {len(STAGES)} stages apply to {d.name}")
    return 0


def cmd_env(args) -> int:
    """One `eval`-able block, so a shell stage makes one call and not twelve."""
    want = os.environ.get("FLOW_HDL", "")
    # Explicit here, where `load` is lenient: a stage asked for a front end this
    # design does not declare must not quietly build the pyCircuit one.
    d = load(args.design, hdl=want) if want else load(args.design)
    # Every key below becomes a shell variable the caller evaluates; refuse a
    # manifest whose `harness:` block could inject anything, before printing.
    bad_keys = harness_key_problems(d)
    if bad_keys:
        raise SystemExit(f"design: {d.name}: refusing to emit env — "
                         + "; ".join(bad_keys))
    na = " ".join(s for s in STAGES if d.stage_verdict(s)[0] == NA)
    # Where this run builds: the manifest's `build:`, unless the flow was told
    # to use another root (`scripts/flow.sh --build`). The override belongs in
    # this block because this block is where every stage script asks the
    # question -- nine scripts deriving a build root apiece is nine chances for
    # one run to write half its evidence into the design's own tree.
    #
    # `env` only. `check` still reads the manifest, because what a design
    # DECLARES is what no two designs may share, and a run that wrote somewhere
    # else for an afternoon has not changed that declaration.
    build = run_build(d)
    pairs = [
        ("DESIGN_NAME", d.name),
        ("DESIGN_TITLE", d.title),
        ("DESIGN_DIR", d.dir),
        ("DESIGN_NDF", d.ndf),
        ("DESIGN_RTL_ROOT", d.rtl_root),
        ("DESIGN_TOP", d.top),
        ("DESIGN_ENTRY", d.entry),
        ("DESIGN_MODULE", d.module),
        ("DESIGN_IN_RESET", d.in_reset),
        ("DESIGN_HDL", d.hdl or ("pycircuit" if d.rtl_root else "")),
        ("DESIGN_RESET", d.reset),
        ("DESIGN_BUILD", build),
        ("DESIGN_CLASS", d.harness_class),
        ("DESIGN_TESTS", d.tests),
        ("DESIGN_ORACLE", d.oracle),
        ("DESIGN_SURFACE", d.surface),
        ("DESIGN_SURFACE_TEST", d.surface_test),
        ("DESIGN_BUDGET", d.budget),
        ("DESIGN_EXPERIMENTS", d.experiments),
        ("DESIGN_CLOCK_NS", d.clock_ns),
        ("DESIGN_VT", d.vt),
        ("DESIGN_LEC_TIMEOUT_S", d.lec_timeout_s),
        ("DESIGN_SIGNOFF_DRC", d.signoff_drc),
        ("DESIGN_IR_LIMIT", d.ir_limit),
        ("DESIGN_MACRO_VIEWS", d.macro_views),
        ("DESIGN_NA", na),
        ("DESIGN_UNSERVED", " ".join(s for s in STAGES if s in d.unserved)),
        ("DESIGN_HAS_IMPL", "1" if has_impl(d) else "0"),
        ("DESIGN_HAS_RTL", "1" if has_rtl(d) else "0"),
    ]
    for key, value in pairs:
        print(f"{key}={shlex.quote(value)}")
    # The `harness:` block, one variable per role. A repository-scope harness
    # script is generic by construction — it takes `--design` and nothing about
    # one design is written into it — but it still has to find THIS design's
    # corpus, and the manifest is where that binding already lives. Emitting it
    # here keeps the rule that a manifest has one reader: the alternative is a
    # second parse of design.yaml inside a shell script.
    for role, path in sorted(d.harness.items()):
        var = "DESIGN_HARNESS_" + role.upper().replace("-", "_")
        print(f"{var}={shlex.quote(path)}")
    # The reasons, one variable per stage, so the flow can print why it skipped.
    for stage in STAGES:
        verdict, reason = d.stage_verdict(stage)
        if verdict == NA:
            var = "DESIGN_NA_" + stage.upper().replace("-", "_")
            print(f"{var}={shlex.quote(reason)}")
    return 0


def cmd_check(args) -> int:
    names = [args.design] if args.design else known_designs()
    bad = 0
    for name in names:
        try:
            d = load(name, hdl="")     # what the manifest declares, every front end
        except M.ManifestError as err:
            bad += 1
            print(f"{name}: 1 problem(s)\n  - {err}")
            continue
        errs = problems(d)
        todo = gaps(d)
        if errs:
            bad += 1
            print(f"{name}: {len(errs)} problem(s)")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"{name}: manifest ok")
        for g in todo:
            print(f"  · not on disk yet: {g}")
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="design.py", description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("list", help="every design and what it can run")
    for cmd, helptext in (("show", "one design, resolved and checked"),
                          ("env", "shell-eval-able KEY=value lines"),
                          ("stages", "stage/verdict/reason for every stage")):
        p = sub.add_parser(cmd, help=helptext)
        p.add_argument("design")
    p = sub.add_parser("check", help="verify the manifests against the tree")
    p.add_argument("design", nargs="?")

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    return {
        "list": cmd_list, "show": cmd_show, "env": cmd_env,
        "stages": cmd_stages, "check": cmd_check,
    }[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
