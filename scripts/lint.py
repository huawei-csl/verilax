#!/usr/bin/env python3
"""Static findings on a design's RTL, read by slang and held to a budget: the `lint` stage.

    scripts/lint.py --design <name> --out <build>/lint             # run, hold the counts to the budget
    scripts/lint.py --design <name> --out <build>/lint --update    # ... and rewrite the budget from this run
    scripts/lint.py --design <name> --sources                      # print the resolved read, run nothing

The industrial flow's F11 (lint: widths, latches, FSMs, combinational loops), and
the proposal's Stage 0: static findings on SystemVerilog nobody has annotated.
The RTL is read the way `synth` reads it, so a finding here is about the source
the layout is made from:

  - a design whose RTL is its own SystemVerilog (its `rtl` row is `n/a` and its
    `pnr/config.mk` exports VERILOG_FILES, the branch `hdl/scripts/synth.sh`
    takes) is read with the files, defines, include directories, top parameters,
    black boxes and slang arguments ORFS resolves for its synthesis, asked of
    ORFS's own make, after the design's `hw/syn/gen-sources.sh` has rebuilt the
    lists, as `synth` does first;
  - a design this repository generates is read from `<build>/<top>.f`, the
    file list `gen-rtl.sh` writes beside `<top>.v`.

One yosys run with the slang front end (`read_slang`, ORFS's flags: `-D SYNTHESIS
--keep-hierarchy --compat=vcs --ignore-assertions`) answers every rule:

    slang/<code>    each slang warning, by its -W name, with -Wconversion on
                    (width truncation and extension, sign conversion)
    latch           a $dlatch, $adlatch or $dlatchsr cell after `proc`
    comb-loop       a combinational loop, from `check`
    multi-driver    a wire with more than one driver, from `check`
    undriven        a wire of the source read and never driven, from `check`
    undriven-internal  the same for a net yosys made (`$name$<n>`, a procedural
                    variable or a temporary): counted apart, as it names no wire
                    a reader can find
    check-other     anything else `check` warns about
    vlx-unknown     a `vlx_` attribute whose word is not in the vocabulary
    vlx-anchor-unresolved   a module's `vlx_anchor` names a signal it does not have
    vlx-anchor-duplicate    two signals of one module claim the same anchor name

and two inventories that are not findings: the FSMs `fsm_detect` recognises, and
every `vlx_` attribute read back off the elaborated design. A slang error or a
yosys error is not a rule: nothing was checked, and the stage FAILs.

The attributes are the contract layer's carrier: `(* vlx_<word> = "..." *)` on a
module, a signal or an instance, legal SystemVerilog that every other tool
ignores. yosys-slang carries them into RTLIL, and this stage reads each one back
with the instance it landed on and its source line (`vlx.tsv`). Two forms of
`vlx_anchor`, the stable equivalence cut-point, are checked:

    (* vlx_anchor = "acc_q, valid_q" *) module m ...   every name is a signal of m
    (* vlx_anchor *) logic acc_q;                      the anchor is the signal itself
    (* vlx_anchor = "result" *) logic acc_q;           ... under the name given

Every other word of the vocabulary is listed as `unchecked`: read, with no meaning
given to it here yet.

The budget is `designs/<name>/lint-budget.tsv`, `rule<TAB>max<TAB>note`, as
`ndf-lint-budget.tsv` is for the spec: what the design's RTL carries today, so a
new finding is a failure and an old one is not. A rule absent from the file has a
budget of 0. Verdict, on stdout as one `[lint]` line and in `<out>/lint.tsv`:

    ok        every rule at or under its budget
    FAIL      a rule over its budget, or an elaboration error (exit 1)
    PARTIAL   counted, but the design has no budget to hold the counts to (exit 2)
    MISSING   the source set could not be assembled, or names a file that is not
              there (exit 42)

Writes, under `--out`: lint.tsv (rule, count, budget, state), findings.tsv
(rule, where, what), vlx.tsv (the attributes), fsm.tsv, lint.ys and lint.log
(the yosys run).

Environment: YOSYS_EXE, a yosys that loads the slang plugin (ORFS's; the one on
PATH may not), else `yosys`; ORFS_DIR, ORFS's flow directory (default
toolchains/openroad/flow); FLOW_BUILD_ROOT as for every stage.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import design as D  # noqa: E402
import verdict as V  # noqa: E402

REPO = D.REPO_ROOT
BUDGET = "lint-budget.tsv"

# ORFS's own slang flags (flow/scripts/synth_preamble.tcl), before the design's.
ORFS_SLANG = ["-D", "SYNTHESIS", "--keep-hierarchy", "--compat=vcs", "--ignore-assertions"]
# Ours, after the design's: the width and sign conversions F11 names.
LINT_SLANG = ["-Wconversion"]

# The structural rules, always written to a budget even at 0: a design that has
# none of them says so, and the first one is then a failure.
STRUCTURAL = ("latch", "comb-loop", "multi-driver", "undriven", "undriven-internal",
              "check-other",
              "vlx-unknown", "vlx-anchor-unresolved", "vlx-anchor-duplicate")

# The annotation vocabulary as the proposal's sketch states it (its annotation
# table and the variant figures). A `vlx_` word outside it is a finding: an
# annotation that means nothing is a typo every tool silently ignores.
VOCABULARY = {
    "anchor", "preserve",
    "free_impl", "free_sharing", "free_policy", "dont_care", "free_precision",
    "free_latency", "retimeable", "free_encoding", "free_order",
    "assume", "ensure", "transaction", "state_map",
    "contract", "budget", "score", "implements", "reference", "latency",
    "demands", "provenance", "uses",
}
CHECKED = {"anchor"}

SLANG_DIAG = re.compile(
    r"^(?:(?P<loc>[^\s:][^:]*:\d+:\d+): )?(?P<sev>warning|error): (?P<msg>.*?)"
    r"(?: \[-W(?P<code>[A-Za-z0-9_-]+)\])?\s*$")
FSM_FOUND = re.compile(r"Found FSM state register (\S+?)\.?$")


class Missing(Exception):
    """The source set cannot be assembled: MISSING, not FAIL."""


class Refused(Exception):
    """A tool or a file this stage cannot stand behind: FAIL."""


@dataclass
class Read:
    """What slang is handed: the same read synthesis makes."""
    top: str
    files: list[str]
    defines: list[str] = field(default_factory=list)    # "-D", "X" tokens, as ORFS has them
    incdirs: list[str] = field(default_factory=list)
    params: list[str] = field(default_factory=list)     # "-G", "k=v"
    blackboxes: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)      # the design's SYNTH_SLANG_ARGS
    origin: str = ""

    def args(self) -> list[str]:
        out = [*ORFS_SLANG, "--top", self.top]
        for d in self.incdirs:
            out += ["-I", d]
        out += self.defines + self.files + self.params
        for m in self.blackboxes:
            out += ["--blackboxed-module", m]
        return out + self.extra + LINT_SLANG


# ── the source set ───────────────────────────────────────────────────────────

def orfs_dir() -> Path:
    return Path(os.environ.get("ORFS_DIR") or REPO / "toolchains" / "openroad" / "flow")


ORFS_VARS = ("DESIGN_NAME", "VERILOG_FILES", "VERILOG_DEFINES", "VERILOG_INCLUDE_DIRS",
             "SYNTH_SLANG_ARGS", "SYNTH_BLACKBOXES", "ADDITIONAL_LIBS", "VERILOG_TOP_PARAMS",
             "CLKGATE_MAP_FILE")


def orfs_query(config: Path, work: Path) -> dict[str, str]:
    """The variables ORFS's synthesis reads, as ORFS's make resolves them."""
    orfs = orfs_dir()
    if not (orfs / "Makefile").is_file():
        raise Missing(f"no ORFS at {orfs}: init toolchains/openroad, or set ORFS_DIR")
    prints = "".join(f"$(info LINTVAR {v}=$({v}))" for v in ORFS_VARS)
    cmd = ["make", "-C", str(orfs), f"DESIGN_CONFIG={config}", f"WORK_HOME={work}",
           "ISSUE_VARIABLES=", f"--eval=print-lint: ; {prints}@:", "print-lint", "-s"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise Missing(f"ORFS could not resolve {config}: {r.stderr.strip()[-400:]}")
    out = {}
    for line in r.stdout.splitlines():
        if line.startswith("LINTVAR "):
            k, _, v = line[len("LINTVAR "):].partition("=")
            out[k] = v.strip()
    return out


def liberty_cells(paths: list[str]) -> list[str]:
    """The cells of ADDITIONAL_LIBS, which ORFS black-boxes for slang."""
    cells: list[str] = []
    for p in paths:
        try:
            text = Path(p).read_text(errors="replace")
        except OSError:
            continue
        cells += re.findall(r"^\s*cell\s*\(\s*\"?([A-Za-z_][\w$]*)\"?\s*\)", text, re.M)
    return sorted(set(cells))


def sv_read(design: D.Design, build: Path) -> Read:
    """A design whose RTL is its own SystemVerilog: ORFS's read, asked of ORFS."""
    ddir = REPO / design.dir
    gen = ddir / "hw" / "syn" / "gen-sources.sh"
    if gen.is_file():
        r = subprocess.run(["bash", str(gen), str(build / "syn")], capture_output=True, text=True)
        if r.returncode != 0:
            raise Missing(f"the source set could not be assembled: {gen.relative_to(REPO)} "
                          f"exited {r.returncode}: {(r.stderr or r.stdout).strip()[-400:]}")
    v = orfs_query(ddir / "pnr" / "config.mk", build / "lint" / "orfs-work")
    files = v.get("VERILOG_FILES", "").split()
    if not files:
        raise Missing(f"{design.dir}/pnr/config.mk resolves no VERILOG_FILES "
                      f"(is the source set fetched? hw/syn/gen-sources.sh writes the lists)")
    if v.get("CLKGATE_MAP_FILE"):
        files.append(v["CLKGATE_MAP_FILE"])
    params: list[str] = []
    tp = v.get("VERILOG_TOP_PARAMS", "").split()
    for k, val in zip(tp[0::2], tp[1::2]):
        params += ["-G", f"{k}={val}"]
    return Read(top=v.get("DESIGN_NAME") or design.top, files=files,
                defines=v.get("VERILOG_DEFINES", "").split(),
                incdirs=v.get("VERILOG_INCLUDE_DIRS", "").split(),
                params=params,
                blackboxes=sorted(set(v.get("SYNTH_BLACKBOXES", "").split())
                                  | set(liberty_cells(v.get("ADDITIONAL_LIBS", "").split()))),
                extra=v.get("SYNTH_SLANG_ARGS", "").split(),
                origin=f"{design.dir}/pnr/config.mk, as ORFS resolves it")


def generated_read(design: D.Design, build: Path) -> Read:
    """A design this repository generates: gen-rtl.sh's file list."""
    if not design.top:
        raise Missing(f"design {design.name} declares no top module: there is no RTL to read")
    flist = build / f"{design.top}.f"
    if not flist.is_file():
        raise Missing(f"no {flist}: run the rtl stage first (gen-rtl.sh writes it beside {design.top}.v)")
    files, incdirs = [], []
    for line in flist.read_text().splitlines():
        s = line.strip()
        if not s or s.startswith("//") or s.startswith("#"):
            continue
        if s.startswith("+incdir+"):
            incdirs += [d for d in s[len("+incdir+"):].split("+") if d]
        else:
            files.append(s)
    # The technology macros the RTL instantiates (gen-rtl.sh's <top>.macros):
    # their models are read and each is a black box, as synthesis takes it.
    macros = build / f"{design.top}.macros"
    names = macros.read_text().split() if macros.is_file() else []
    models = build / f"{design.top}.macros.f"
    if names and models.is_file():
        files += [l.strip() for l in models.read_text().splitlines()
                  if l.strip() and not l.strip().startswith("//")]
    return Read(top=design.top, files=files, incdirs=incdirs, blackboxes=names,
                origin=f"{flist.name}, the rtl stage's file list"
                       + (f", and {len(names)} macro model(s)" if names else ""))


def resolve(design: D.Design, build: Path) -> Read:
    config = REPO / design.dir / "pnr" / "config.mk"
    own_sv = (design.stage_verdict("rtl")[0] == D.NA and config.is_file()
              and any(l.startswith("export VERILOG_FILES")
                      for l in config.read_text(errors="replace").splitlines()))
    read = sv_read(design, build) if own_sv else generated_read(design, build)
    absent = [f for f in read.files if not Path(f).is_file()]
    if absent:
        raise Missing(f"{len(absent)} of {len(read.files)} source file(s) are not there, "
                      f"the first {absent[0]} (a fetched source set: hdl/scripts/pulp-suite.sh fetch)")
    return read


# ── the yosys run ────────────────────────────────────────────────────────────

def yosys_exe() -> str:
    y = os.environ.get("YOSYS_EXE") or shutil.which("yosys")
    if not y:
        raise Refused("no yosys: set YOSYS_EXE to one that loads the slang plugin (ORFS's)")
    return y


def tcl_word(s: str) -> str:
    """One argument of a yosys script line, quoted if it needs to be."""
    return s if re.fullmatch(r"[\w./+=:,@-]+", s) else '"' + s.replace('"', '\\"') + '"'


def script(read: Read, out: Path) -> str:
    return "\n".join([
        "plugin -i slang",
        "read_slang " + " ".join(tcl_word(a) for a in read.args()),
        # Read the attributes back before anything rewrites the design.
        "select A:vlx_* a:vlx_*",
        f"write_json -selected {out / 'vlx.json'}",
        "select -clear",
        "proc",
        f"tee -q -o {out / 'check.txt'} check",
        f"tee -q -o {out / 'latches.txt'} select -list t:$dlatch t:$adlatch t:$dlatchsr",
        # As yosys's own `synth` does before `fsm`: without it fsm_detect finds
        # no state register on a slang read (ibex: 0 FSMs, 4 with it).
        "opt -nodffe -nosdff",
        f"tee -q -o {out / 'fsm.txt'} fsm_detect",
        "",
    ])


def run_yosys(read: Read, out: Path) -> tuple[int, str]:
    ys = out / "lint.ys"
    ys.write_text(script(read, out))
    log = out / "lint.log"
    for f in ("vlx.json", "check.txt", "latches.txt", "fsm.txt"):
        (out / f).unlink(missing_ok=True)
    r = subprocess.run([yosys_exe(), "-q", "-l", str(log), "-s", str(ys)],
                       capture_output=True, text=True)
    text = log.read_text(errors="replace") if log.is_file() else ""
    return r.returncode, text + "\n" + r.stdout + "\n" + r.stderr


# ── reading the answers ──────────────────────────────────────────────────────

@dataclass
class Finding:
    rule: str
    where: str
    what: str


def slang_findings(log: str) -> tuple[list[Finding], list[Finding]]:
    """(warnings, errors) as slang printed them, each once."""
    warns, errs, seen = [], [], set()
    for line in log.splitlines():
        m = SLANG_DIAG.match(line.strip())
        if not m or (line.strip(), m["sev"]) in seen:
            continue
        seen.add((line.strip(), m["sev"]))
        f = Finding(f"slang/{m['code'] or 'other'}", m["loc"] or "", m["msg"])
        (errs if m["sev"] == "error" else warns).append(f)
    for line in log.splitlines():
        if line.startswith("ERROR:"):
            errs.append(Finding("yosys", "", line[len("ERROR:"):].strip()))
    return warns, errs


def instance(module: str) -> str:
    """yosys-slang's `<module>$<instance path>` as the instance path, else the name."""
    return module.split("$", 1)[1] if "$" in module else module


def check_findings(text: str) -> list[Finding]:
    """`check`'s warnings, one per wire: it names an undriven bus once per bit."""
    out: list[Finding] = []
    seen: set[str] = set()
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("Warning:"):
            continue
        msg = re.sub(r" \[\d+\]( is used but has no driver)", r"\1", s[len("Warning:"):].strip())
        if msg in seen:
            continue
        seen.add(msg)
        low = msg.lower()
        if "logic loop" in low:
            rule = "comb-loop"
        elif "conflicting driver" in low or "multiple driver" in low:
            rule = "multi-driver"
        elif "no driver" in low:
            # A source wire is `<module>.\<name>`; anything else is a net yosys made.
            rule = "undriven" if ".\\" in msg else "undriven-internal"
        else:
            rule = "check-other"
        m = re.search(r"module (\S+?):?$", msg) or re.search(r"(\S+)\.\\?\S+", msg)
        out.append(Finding(rule, instance(m.group(1)) if m else "", msg))
    return out


def latch_findings(text: str) -> list[Finding]:
    out = []
    for line in text.splitlines():
        s = line.strip()
        if "/" in s and not s.startswith(("Warning", "ERROR")):
            mod, _, cell = s.partition("/")
            out.append(Finding("latch", instance(mod), cell))
    return out


def fsms(text: str) -> list[str]:
    return [instance(m.group(1)) for m in map(FSM_FOUND.search, text.splitlines()) if m]


def attr_value(v) -> str:
    """A JSON attribute value: a valueless attribute reads as "" (yosys writes it as 1)."""
    s = str(v)
    if re.fullmatch(r"[01]+", s):
        return "" if int(s, 2) == 1 else str(int(s, 2))
    return s[:-1] if s.endswith(" ") else s


@dataclass
class Attr:
    word: str
    inst: str
    kind: str        # module | wire | cell
    obj: str
    value: str
    src: str
    check: str = "unchecked"


def read_vlx(path: Path) -> tuple[list[Attr], list[Finding]]:
    if not path.is_file():
        return [], []
    data = json.loads(path.read_text())
    attrs: list[Attr] = []
    findings: list[Finding] = []
    for mod, body in sorted((data.get("modules") or {}).items()):
        inst = instance(mod)
        nets = body.get("netnames") or {}
        objs = [("module", mod, body.get("attributes") or {})]
        objs += [("wire", n, w.get("attributes") or {}) for n, w in sorted(nets.items())]
        objs += [("cell", n, c.get("attributes") or {})
                 for n, c in sorted((body.get("cells") or {}).items())]
        anchors: Counter = Counter()
        for kind, name, a in objs:
            src = str(a.get("src", ""))
            for key, raw in sorted(a.items()):
                if not key.startswith("vlx_"):
                    continue
                word, value = key[4:], attr_value(raw)
                at = Attr(word, inst, kind, name if kind != "module" else "", value, src)
                if word not in VOCABULARY:
                    at.check = "unknown"
                    findings.append(Finding("vlx-unknown", f"{inst} {at.obj}".strip(),
                                            f"vlx_{word} is not in the vocabulary ({src})"))
                elif word == "anchor":
                    if kind == "module":
                        names = [n for n in re.split(r"[,\s]+", value) if n]
                        gone = [n for n in names if n not in nets]
                        if not names:
                            at.check = "unresolved"
                            findings.append(Finding("vlx-anchor-unresolved", inst,
                                                    f"vlx_anchor on a module names no signal ({src})"))
                        elif gone:
                            at.check = "unresolved"
                            findings.append(Finding("vlx-anchor-unresolved", inst,
                                                    f"vlx_anchor names {', '.join(gone)}, which "
                                                    f"{mod} does not have after elaboration ({src})"))
                        else:
                            at.check = "resolved"
                        anchors.update(names)
                    else:
                        anchors[value or name] += 1
                        at.check = "resolved"
                attrs.append(at)
        for name, n in sorted(anchors.items()):
            if n > 1:
                findings.append(Finding("vlx-anchor-duplicate", inst,
                                        f"anchor {name!r} is claimed {n} times in {mod}"))
    return attrs, findings


# ── the budget ───────────────────────────────────────────────────────────────

def budget_path(design: D.Design) -> Path:
    return REPO / design.dir / BUDGET


def read_budget(path: Path) -> dict[str, int] | None:
    if not path.is_file():
        return None
    out = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        try:
            out[parts[0].strip()] = int(parts[1])
        except (IndexError, ValueError):
            raise Refused(f"{path}: not `rule<TAB>max<TAB>note`: {line!r}") from None
    return out


def write_budget(path: Path, design: str, counts: Counter, read: Read) -> None:
    rows = sorted(set(STRUCTURAL) | set(counts))
    lines = [
        "# Per-rule finding budget for scripts/lint.py (the lint stage).",
        "# rule<TAB>max<TAB>note",
        "# What the design's RTL carries today: a count above its row fails the stage,",
        "# a count below it is a finding fixed (lower the row with --update). A rule",
        "# with no row has a budget of 0. slang/<code> is slang's -W name.",
        f"# Written by --update for design: {design}",
    ]
    lines += [f"{r}\t{counts.get(r, 0)}\t" for r in rows]
    path.write_text("\n".join(lines) + "\n")


# ── the stage ────────────────────────────────────────────────────────────────

def tsv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    clean = [[str(c).replace("\t", " ").replace("\n", " ") for c in r] for r in rows]
    path.write_text("\n".join("\t".join(r) for r in [header, *clean]) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", required=True)
    ap.add_argument("--out", help="where to write (default <build>/lint)")
    ap.add_argument("--update", action="store_true",
                    help="rewrite designs/<name>/lint-budget.tsv from this run's counts")
    ap.add_argument("--sources", action="store_true",
                    help="print what slang would be handed, and stop")
    a = ap.parse_args(argv)

    try:
        design = D.load(a.design)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001 - a manifest that does not load is a usage error
        print(f"[lint] {a.design}: {e}", file=sys.stderr)
        return 1
    build = REPO / D.run_build(design)
    out = Path(a.out) if a.out else build / "lint"
    if not out.is_absolute():
        out = REPO / out
    out.mkdir(parents=True, exist_ok=True)

    try:
        read = resolve(design, build)
    except Missing as e:
        print(f"[lint] MISSING — {e}")
        return V.MISSING
    except Refused as e:
        print(f"[lint] FAIL — {e}")
        return V.FAIL
    print(f"[lint] {a.design}: top {read.top}, {len(read.files)} file(s) from {read.origin}")
    if a.sources:
        print("read_slang " + " ".join(read.args()))
        return V.OK

    try:
        rc, log = run_yosys(read, out)
    except Refused as e:
        print(f"[lint] FAIL — {e}")
        return V.FAIL
    warns, errs = slang_findings(log)
    if "plugin" in log and "slang" in log and "ERROR: Can't load module" in log:
        errs.append(Finding("yosys", "", "the slang plugin does not load: set YOSYS_EXE to ORFS's yosys"))
    if rc != 0 and not errs:
        errs.append(Finding("yosys", "", f"yosys exited {rc} (see {out / 'lint.log'})"))

    structural: list[Finding] = []
    attrs: list[Attr] = []
    found_fsms: list[str] = []
    if not errs:
        structural += check_findings(_text(out / "check.txt"))
        structural += latch_findings(_text(out / "latches.txt"))
        found_fsms = fsms(_text(out / "fsm.txt"))
        attrs, vlx_findings = read_vlx(out / "vlx.json")
        structural += vlx_findings
        for name in ("check.txt", "latches.txt", "fsm.txt"):
            if not (out / name).is_file():
                errs.append(Finding("yosys", "", f"yosys wrote no {name}: the run did not finish"))

    findings = warns + structural
    tsv(out / "findings.tsv", ["rule", "where", "what"],
        [[f.rule, f.where, f.what] for f in errs + findings])
    tsv(out / "vlx.tsv", ["word", "instance", "kind", "object", "value", "src", "check"],
        [[f"vlx_{x.word}", x.inst, x.kind, x.obj, x.value, x.src, x.check] for x in attrs])
    tsv(out / "fsm.tsv", ["instance.state_register"], [[f] for f in found_fsms])

    counts = Counter(f.rule for f in findings)
    if errs:
        tsv(out / "lint.tsv", ["rule", "count", "budget", "state"],
            [["elaboration-error", str(len(errs)), "0", "FAIL"]])
        for e in errs[:10]:
            print(f"[lint] error {e.where} {e.what}".rstrip())
        print(f"[lint] FAIL — {len(errs)} elaboration error(s): nothing was checked "
              f"(the read: {out / 'lint.ys'})")
        return V.FAIL

    bpath = budget_path(design)
    if a.update:
        write_budget(bpath, a.design, counts, read)
        print(f"[lint] budget rewritten: {bpath.relative_to(REPO)}")
    budget = read_budget(bpath)

    rows, over, under = [], [], []
    for rule in sorted(set(STRUCTURAL) | set(counts) | set(budget or {})):
        n, cap = counts.get(rule, 0), (budget or {}).get(rule, 0)
        state = "—" if budget is None else ("OVER" if n > cap else "under" if n < cap else "at")
        (over if state == "OVER" else under if state == "under" else []).append(rule)
        rows.append([rule, str(n), "" if budget is None else str(cap), state])
    rows += [["fsm (inventory)", str(len(found_fsms)), "", "—"],
             ["vlx (inventory)", str(len(attrs)), "", "—"]]
    tsv(out / "lint.tsv", ["rule", "count", "budget", "state"], rows)

    nwarn = sum(n for r, n in counts.items() if r.startswith("slang/"))
    nrules = sum(1 for r in counts if r.startswith("slang/"))
    for x in attrs:
        print(f"[lint] vlx_{x.word} {x.inst} {x.kind} {x.obj} = {x.value!r} — {x.check} ({x.src})")
    for rule in over:
        for f in [f for f in findings if f.rule == rule][:5]:
            print(f"[lint] {rule}: {f.where} {f.what}".rstrip())
    # The board's headline (flow_report.py's HEADLINE, cut at 90 characters):
    # the counts alone, since the status column already carries the verdict.
    print(f"[lint] {nwarn} slang ({nrules} rules) · {counts['latch']} latch · "
          f"{counts['comb-loop']} loop · {counts['multi-driver']} multi-drv · "
          f"{counts['undriven']} undriven · {len(found_fsms)} FSM · {len(attrs)} vlx_")
    if budget is None:
        print(f"[lint] PARTIAL — no budget ({bpath.relative_to(REPO)}): counted, not held; "
              f"seed it with --update")
        return V.PARTIAL
    if over:
        print(f"[lint] FAIL — over budget: {', '.join(over)} (findings.tsv has each one)")
        return V.FAIL
    tail = f"; under budget: {', '.join(under)} (lower it with --update)" if under else ""
    print(f"[lint] ok — every rule at budget{tail}")
    return V.OK


def _text(p: Path) -> str:
    return p.read_text(errors="replace") if p.is_file() else ""


if __name__ == "__main__":
    sys.exit(main())
