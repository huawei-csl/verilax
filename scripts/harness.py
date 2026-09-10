#!/usr/bin/env python3
"""The harness manifest — reader, resolver, and the gap list it exists to print.

    scripts/harness.py classes            # the two design classes and what conformance means in each
    scripts/harness.py roles              # every role, its binding and its generator
    scripts/harness.py show fir           # one design, every role of its class resolved
    scripts/harness.py report             # what is missing to regenerate — every design, every role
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
An `unserved:` stage does not excuse a role the way a `not-applicable:` one does
— the design is owed what the stage does and the repository's stage cannot
provide it — so the role falls through to its bindings and reports `unbound` or
MISSING, which is the true state (TODO #87 closed the `n/a` these rows used to
inherit). A `repository:` binding resolves only for a design at least one of
whose consuming stages actually runs: the shared script IS the stage's harness,
and a design the stage does not serve is not served by the script either.

Stdlib only, single file, no repository imports beyond `design.py` itself — the
contract `scripts/design.py`, `scripts/ndf.py` and
`scripts/design-consistency.py` keep, and for the same reason.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = REPO_ROOT / "harness.yaml"


def _load_design_module():
    """`scripts/design.py` as a module — the manifest reader, not a second copy."""
    script = REPO_ROOT / "scripts" / "design.py"
    spec = importlib.util.spec_from_file_location("design_manifest", script)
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
    """`harness.yaml` — a reader for this file's shape, not a YAML implementation.

    Two-space nesting, `key: value` scalars, nested maps, `[a, b]` flow lists and
    `|` block scalars. That is the whole subset the manifest uses, and keeping it
    to one this file can read in forty lines is what lets the shell stages call
    it before anything has been installed. Anything richer belongs in prose
    inside a block scalar, where it is read by people rather than parsed.
    """
    root: dict = {}
    stack: list[tuple[int, dict]] = [(-1, root)]
    lines = text.splitlines()
    i = 0

    while i < len(lines):
        raw = lines[i]
        i += 1
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        key, sep, value = raw.strip().partition(":")
        if not sep:
            raise SystemExit(f"harness.yaml:{i}: not a key: {raw.strip()!r}")
        key, value = key.strip(), value.strip()

        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]

        if value == "|":                                   # block scalar
            block: list[str] = []
            while i < len(lines):
                nxt = lines[i]
                if nxt.strip() and (len(nxt) - len(nxt.lstrip())) <= indent:
                    break
                block.append(nxt)
                i += 1
            pad = min((len(b) - len(b.lstrip()) for b in block if b.strip()), default=0)
            parent[key] = "\n".join(b[pad:] for b in block).strip("\n")
        elif not value:                                    # a nested map opens
            child: dict = {}
            parent[key] = child
            stack.append((indent, child))
        elif value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            parent[key] = [one.strip() for one in inner.split(",") if one.strip()]
        else:
            parent[key] = _strip_comment(value)
    return root


def _strip_comment(value: str) -> str:
    return value.split(" #", 1)[0].strip() if " #" in value else value.strip()


def load() -> dict:
    if not MANIFEST.is_file():
        raise SystemExit(f"harness: no manifest at {MANIFEST.relative_to(REPO_ROOT)}")
    return read_yaml(MANIFEST.read_text())


# ---------------------------------------------------------------- resolution

def role_classes(role: dict) -> list[str]:
    value = role.get("classes", [])
    return value if isinstance(value, list) else [value]


def roles_for(manifest: dict, klass: str) -> dict[str, dict]:
    return {name: role for name, role in manifest["roles"].items()
            if klass in role_classes(role)}


def stages_of(role: dict) -> list[str]:
    value = role.get("stages", [])
    return value if isinstance(value, list) else [value]


def na_reason(design, role: dict) -> str:
    """`n/a` when every stage that consumes the role is `n/a` for this design.

    Derived, not declared. The reason printed is the design's own — a role the
    flow never reaches for this design is not a hole in the design, and the
    manifest already said why in the words of whoever decided it.

    An `unserved:` stage is skipped by the flow but does NOT excuse the role:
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
    # — every one `unserved:` — is not served by the script either, and letting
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


# ---------------------------------------------------------------- commands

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
        # one generator — which is the state of eleven of these nineteen rows.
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

    have = sum(1 for g in manifest["generators"].values()
               if g.get("script", "none") != "none")
    owned = sum(len(g.get("writes", [])) for g in manifest["generators"].values()
                if g.get("script", "none") != "none")
    total_roles = len(manifest["roles"])
    reproducible = sum(1 for r in manifest["roles"].values()
                       if r.get("provenance") in ("generated", "agentic"))
    print()
    print(f"  {have} of {len(manifest['generators'])} named generators exist; they own "
          f"{owned} of {total_roles} roles.")
    print(f"  {reproducible} of {total_roles} roles survive a new NDF; the other "
          f"{total_roles - reproducible} arrive with a human.")
    print(f"  {c.grey}`harness.py show <design>` prints the reason behind every n/a, in the\n"
          f"  words of the manifest that declared it. The burn-down is TODO #86.{c.reset}")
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="harness.py", description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("classes", help="the design classes and what conformance means in each")
    sub.add_parser("roles", help="every role, its binding and its generator")
    p = sub.add_parser("show", help="one design, every role of its class resolved")
    p.add_argument("design")
    for cmd, helptext in (("report", "what is missing to regenerate"),
                          ("check", "verify the manifest against the tree")):
        p = sub.add_parser(cmd, help=helptext)
        p.add_argument("design", nargs="?")

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 2
    return {"classes": cmd_classes, "roles": cmd_roles, "show": cmd_show,
            "report": cmd_report, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
