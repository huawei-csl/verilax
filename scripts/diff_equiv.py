#!/usr/bin/env python3
"""A design's RTL now held equivalent to its RTL at an earlier commit, at declared cut-points.

    scripts/diff_equiv.py --design <name> --out <dir>          # every check the design declares
    scripts/diff_equiv.py --design <name> --out <dir> --check cube_rs
    scripts/diff_equiv.py --design <name> --list               # the checks, and what each holds

The differential gate of the `diff-equiv` stage. A design that has transformed
part of its implementation (re-shaped a tree, re-timed a path) and claims the
function did not change declares the claim in `designs/<name>/diff-equiv.yaml`:

    checks:
      <check>:
        source: hw/cube_rs.py      # the pyCircuit source of the module, relative to the design
        module: CubeRs             # the Module that is the check's root
        base: <commit>             # the commit whose RTL is the reference (gold)
        match: ports registers     # the cut-points: what eqy may pair by name
        depth: '5'                 # optional: the induction length (default 5)
        sat-timeout: '600'         # optional: seconds one SAT instance may take (default 600)
        abc-timeout: '1800'        # optional: seconds ABC may take on one partition (default 1800)
        why: |
          what the transformation was, and why the function is claimed unchanged

The module is built twice, by the pyCircuit the checkout pins, through the route `gen-rtl.sh` takes (pycircuit
compile over the source's import closure, link, emit `--rtl-mode physical`,
the port wrapper), once from `base` and once from the tree as it is, and both are
read by yosys's slang front end as the SystemVerilog pyCircuit emitted, with no
sv2v in between. eqy then partitions the pair at the declared cut-points and
proves each partition with yosys `sat` (temporal induction).

A partition `sat` cannot close within `sat-timeout` seconds per SAT instance is
UNKNOWN to it, and if the partition holds no register of its own (every register
is a cut-point, so it is combinational between them) ABC's `iprove` gets it next,
capped at `abc-timeout`: both sides flattened, every undefined value made a free
input on BOTH sides, the two mitred and proved equal for every input. That is a
stronger claim than eqy's, which lets the reference's undefined bits be anything,
so a proof by ABC is a proof here; a difference ABC finds is not a refusal (it may
be one of those bits) and leaves the partition UNKNOWN. Decided by the user on
2026-12-21 (docs/ndf-harness D-0055): `sat` first, ABC for what it leaves. The
row's `why` says how many partitions each engine proved.

The cut-points are a declaration, not a default eqy guesses. Nothing is paired
by name unless the design named it: `ports` pairs the wrapper's ports,
`registers` pairs every register pyCircuit emits (`<path>.pyc_instance_<name>.q`).
pyCircuit numbers its internal nets (`pyc_net_<n>`), so the same name on both
sides says nothing about the function behind it; pairing them is refused.

The base is a commit of whichever repository tracks the design, which for a
design kept in its own clone is not this one. The reference is that commit's
tree, read with `git archive`, so an uncommitted edit never becomes the gold.

Verdict per check, in `<out>/diff-equiv.tsv` (with the base and the gate side's
commit, `+dirty` when the design's directory had uncommitted edits) and on stdout:

    PASS      every partition proved: the change is accepted at these cut-points
    FAIL      a partition has a counterexample: the change is refused
    UNKNOWN   no counterexample, and some partition's induction did not close
              within `depth`: not accepted, not refused
    ERROR     a build or a tool failed: nothing was checked

Exit 0 when every check passes, 1 when any is FAIL or ERROR, 2 when the worst is
UNKNOWN (the stage's `on-exit-2: partial`).

Environment: PYTHON's own interpreter runs this; PYCIRCUIT_ROOT / PYCIRCUIT_BIN
as for gen-rtl.sh; YOSYS_EXE a yosys that loads the slang plugin (ORFS's);
EQY the eqy launcher (default `eqy` on PATH), built against that yosys;
DIFF_EQUIV_JOBS the partitions proved at once (default PNR_CORES, else 8).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
HDL = REPO / "hdl" / "scripts"
CONFIG = "diff-equiv.yaml"
MATCH_WORDS = {"ports", "registers"}
REGISTER_Q = "*.pyc_instance_*.q"


class Refused(Exception):
    """A declaration or a build this script cannot stand behind: the check is ERROR."""


# ── the declaration ──────────────────────────────────────────────────────────

def load_checks(design_dir: Path) -> dict[str, dict]:
    path = design_dir / CONFIG
    if not path.is_file():
        raise Refused(f"{path} does not exist: the design declares no check")
    data = yaml.load(path.read_text(), Loader=yaml.BaseLoader) or {}
    checks = data.get("checks")
    if not isinstance(checks, dict) or not checks:
        raise Refused(f"{path}: no `checks:` map")
    out = {}
    for name, c in checks.items():
        if not isinstance(c, dict):
            raise Refused(f"{path}: check {name!r} is not a map")
        missing = [k for k in ("source", "module", "base", "match") if not c.get(k)]
        if missing:
            raise Refused(f"{path}: check {name!r} lacks {', '.join(missing)}")
        words = c["match"].split()
        unknown = set(words) - MATCH_WORDS
        if unknown:
            raise Refused(f"{path}: check {name!r}: match words {sorted(unknown)} are not "
                          f"{sorted(MATCH_WORDS)}")
        src = Path(c["source"])
        if src.is_absolute() or ".." in src.parts:
            raise Refused(f"{path}: check {name!r}: source must be relative, inside the design")
        nums = {}
        for key, default in (("depth", "5"), ("sat-timeout", "600"), ("abc-timeout", "1800")):
            v = c.get(key, default)
            if not v.isdigit() or int(v) < 1:
                raise Refused(f"{path}: check {name!r}: {key} {v!r} is not a positive integer")
            nums[key.replace("-", "_")] = int(v)
        out[name] = dict(c, match=words, **nums)
    return out


# ── the two sources ──────────────────────────────────────────────────────────

def git(repo: Path, *args: str, binary: bool = False):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if r.returncode != 0:
        raise Refused(f"git {' '.join(args)}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout if binary else r.stdout.decode()


def owner_repo(design_dir: Path) -> Path:
    """The repository that tracks the design: this one, or the design's own clone."""
    return Path(git(design_dir, "rev-parse", "--show-toplevel").strip())


def gold_tree(design_dir: Path, base: str, dest: Path) -> tuple[str, Path]:
    """The design directory at `base`, unpacked under `dest`: (the full commit id, its root)."""
    owner = owner_repo(design_dir)
    commit = git(owner, "rev-parse", "--verify", f"{base}^{{commit}}").strip()
    rel = design_dir.resolve().relative_to(owner.resolve()).as_posix()
    args = ["archive", "--format=tar", commit] + ([rel] if rel != "." else [])
    blob = git(owner, *args, binary=True)
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        for m in tar.getmembers():
            if m.name.startswith("/") or ".." in Path(m.name).parts:
                raise Refused(f"git archive of {commit} holds an unsafe path {m.name!r}")
        tar.extractall(dest, filter="data")
    root = dest / rel if rel != "." else dest
    return commit, root


def gate_commit(design_dir: Path) -> str:
    """The commit the gate side was read at: the owning repository's HEAD, `+dirty` when the
    design's directory differs from it. `freedoms.py ledger` compares this commit's tree with
    the tree of the commit that declared a use, for a design whose commits are not this
    repository's and so cannot be matched by the board's own commit column."""
    owner = owner_repo(design_dir)
    head = git(owner, "rev-parse", "HEAD").strip()
    rel = os.path.relpath(design_dir.resolve(), owner.resolve())
    dirty = git(owner, "status", "--porcelain", "--untracked-files=no", "--", rel).strip()
    return head + ("+dirty" if dirty else "")


# ── one build: pyCircuit source -> SystemVerilog plus the port wrapper ─────────

def pycircuit_root() -> Path:
    """PYCIRCUIT_ROOT, else this checkout's toolchains/pycircuit6, else the main checkout's
    (a worktree's submodules stay uninitialised: hdl/scripts/toolchains.sh's rule)."""
    if os.environ.get("PYCIRCUIT_ROOT"):
        return Path(os.environ["PYCIRCUIT_ROOT"])
    own = REPO / "toolchains" / "pycircuit6"
    if (own / "include" / "verilog").is_dir():
        return own
    common = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--path-format=absolute",
                             "--git-common-dir"], capture_output=True, text=True).stdout.strip()
    main = Path(common).parent / "toolchains" / "pycircuit6" if common else own
    return main if (main / "include" / "verilog").is_dir() else own


def pycircuit_bin() -> Path:
    return Path(os.environ.get("PYCIRCUIT_BIN")
                or pycircuit_root() / ".pycircuit_out" / "toolchain" / "install" / "bin")


def run(cmd: list[str], log: Path, cwd: Path | None = None) -> None:
    with open(log, "a") as f:
        f.write("$ " + " ".join(map(str, cmd)) + "\n")
        f.flush()
        r = subprocess.run(list(map(str, cmd)), stdout=f, stderr=subprocess.STDOUT, cwd=cwd)
    if r.returncode != 0:
        raise Refused(f"{Path(cmd[0]).name} {cmd[1] if len(cmd) > 1 else ''} failed (rc {r.returncode}); see {log}")


def emit(source: Path, module: str, out: Path) -> list[Path]:
    """Build `module` from `source`; returns the SystemVerilog files, wrapper last."""
    pyc = pycircuit_bin() / "pycircuit"
    if not pyc.exists():
        raise Refused(f"no pyCircuit at {pyc} (toolchains/README.md, 'Building it')")
    if not source.is_file():
        raise Refused(f"{source} does not exist")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    log = out / "build.log"
    # pyc_export.py's closure answers in resolved paths; the source and its root must be
    # too, or a relative --out (the flow passes one) cannot be matched against them
    source = source.resolve()
    root = source.parent
    r = subprocess.run([sys.executable, str(HDL / "pyc_export.py"), "closure", str(root), str(source)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise Refused(f"could not read the import closure of {source}: {r.stderr.strip()}")
    units, iflags = [], []
    for src in map(Path, r.stdout.split()):
        unit = out / "units" / src.relative_to(root).with_suffix("")
        unit.parent.mkdir(parents=True, exist_ok=True)
        run([pyc, "compile", "-c", src, "--source-root", root, *iflags, "-o", unit], log)
        units.append(unit)
        iflags += ["-I", unit]
    sym = f"{source.relative_to(root).with_suffix('').as_posix().replace('/', '.')}.{module}"
    run([pyc, "link", *units, "--top", sym, "-o", out / "top.ac"], log)
    run([pyc, "emit", out / "top.ac", "--target", "verilog", "--rtl-mode", "physical",
         "-o", out / "verilog"], log)
    ports = out / "verilog" / "ports.json"
    if not ports.is_file():
        raise Refused(f"pycircuit emit wrote no {ports}")
    r = subprocess.run([sys.executable, str(HDL / "pyc_export.py"), "wrapper", str(ports), "top"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise Refused(f"pyc_export.py wrapper: {r.stderr.strip()}")
    (out / "wrap.sv").write_text(r.stdout)
    emitted = sorted(p for p in (out / "verilog").rglob("*") if p.suffix in (".v", ".sv"))
    root6 = pycircuit_root()
    prims = sorted((root6 / "include" / "verilog").glob("*.v"))
    if not prims:
        raise Refused(f"pyCircuit's primitives were not found under {root6}/include/verilog")
    return emitted + prims + [out / "wrap.sv"]


def wrapper_ports(wrap: Path) -> list[str]:
    return re.findall(r"^\s*(?:input|output)\s+wire\s+(?:\[[^\]]+\]\s*)?(\w+)", wrap.read_text(), re.M)


# ── the eqy run ──────────────────────────────────────────────────────────────

def eqy_config(gold: list[Path], gate: list[Path], match: list[str], ports: list[str], depth: int) -> str:
    def read(files: list[Path]) -> str:
        return ("plugin -i slang\n"
                f"read_slang -D SYNTHESIS --top top {' '.join(map(str, files))}\n"
                "prep -top top\nflatten\n")
    rules = []
    if "ports" in match:
        rules += [f"final-gold-match {p}" for p in ports]
    if "registers" in match:
        rules.append(f"final-gold-match {REGISTER_Q}")
    # everything not declared above is unmatched: no name is a cut-point by accident
    rules += ["gold-nomatch *", "gate-nomatch *"]
    return ("# written by scripts/diff_equiv.py; the declaration is the design's diff-equiv.yaml\n"
            f"[gold]\n{read(gold)}\n[gate]\n{read(gate)}\n"
            "[match top]\n" + "\n".join(rules) + "\n\n"
            f"[strategy sat]\nuse sat\ndepth {depth}\n")


def tool_env() -> dict[str, str]:
    env = dict(os.environ)
    yosys = env.get("YOSYS_EXE") or shutil.which("yosys")
    if not yosys:
        raise Refused("no yosys: set YOSYS_EXE to one that loads the slang plugin")
    bindir = Path(yosys).resolve().parent
    env["YOSYS"] = str(yosys)
    env.setdefault("ABC", str(bindir / "yosys-abc"))
    env.setdefault("SMTBMC", str(bindir / "yosys-smtbmc"))
    # eqy's partition step calls a bare `yosys`: the same one must come first
    env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
    return env


SAT_TIMEOUT_LINE = "Interrupted SAT solver: TIMEOUT!"


def cap_sat(work: Path, seconds: int) -> int:
    """Give every partition's `sat` script a per-instance timeout, read as UNKNOWN.

    eqy's `sat` strategy has no timeout of its own, and its run.sh calls anything it
    does not recognise an ERROR; yosys prints SAT_TIMEOUT_LINE and exits 0 when
    `sat -timeout` fires. Patched between eqy's setup and its run."""
    n = 0
    for ys in sorted((work / "strategies").glob("*/sat/run.ys")):
        text = ys.read_text()
        if "sat -tempinduct" not in text:
            raise Refused(f"{ys}: no `sat -tempinduct` line to cap (eqy changed?)")
        ys.write_text(text.replace("sat -tempinduct", f"sat -timeout {seconds} -tempinduct", 1))
        sh = ys.with_name("run.sh")
        text = sh.read_text()
        anchor = 'elif grep "Reached maximum number of time steps'
        if anchor not in text:
            raise Refused(f"{sh}: eqy's run.sh changed; cannot read a sat timeout as UNKNOWN")
        sh.write_text(text.replace(anchor, (
            f'elif grep "{SAT_TIMEOUT_LINE}" run.log > /dev/null ; then\n'
            "\techo UNKNOWN > status\n"
            f"\techo \"sat timed out after {seconds} s on one instance\"\n" + anchor), 1))
        n += 1
    return n


def abc_prove(work: Path, partition: str, seconds: int, env: dict[str, str]) -> str:
    """ABC's `iprove` on a partition `sat` left UNKNOWN: `PASS`, or `UNKNOWN: <why>`.

    Only a partition with no register inside: a sequential one stays `sat`'s. Every
    undefined value is a free input on both sides, so a proof holds for eqy's weaker
    claim too; a difference found is not a counterexample to that claim."""
    il = work / "partitions" / f"{partition}.il"
    d = work / "strategies" / partition / "abc"
    d.mkdir(parents=True, exist_ok=True)
    def done(v: str) -> str:
        (d / "status").write_text(v.split(":")[0] + "\n")
        (d / "why").write_text(v + "\n")
        return v
    if not il.is_file():
        return done("UNKNOWN: no partition file")
    aig = d / "miter.aig"
    ys = (f"read_rtlil {il}; proc; flatten; "
          "select -assert-none t:$*ff* t:$*latch* t:$mem*; "
          "setundef -anyseq; "
          f"miter -equiv -flatten gold.{partition} gate.{partition} m; hierarchy -top m; "
          f"opt_clean; techmap; opt -fast; aigmap; write_aiger -zinit {aig}")
    yosys, abc = env.get("YOSYS") or "yosys", env.get("ABC") or "yosys-abc"
    r = subprocess.run([yosys, "-q", "-p", ys], capture_output=True, text=True, env=env or None)
    (d / "yosys.log").write_text(r.stdout + r.stderr)
    if r.returncode != 0:
        why = "holds a register: left to sat" if "Assertion failed" in r.stdout + r.stderr \
            else "the miter could not be built"
        return done(f"UNKNOWN: {why}")
    try:
        r = subprocess.run([abc, "-c", f"read_aiger {aig}; print_stats; strash; iprove"],
                           capture_output=True, text=True, timeout=seconds, env=env or None)
    except subprocess.TimeoutExpired:
        return done(f"UNKNOWN: ABC did not finish within {seconds} s")
    (d / "abc.log").write_text(r.stdout + r.stderr)
    io_ = re.search(r"i/o\s*=\s*\d+/\s*(\d+)", r.stdout)
    if not io_ or io_.group(1) != "1":
        return done("UNKNOWN: the miter has not exactly one output")
    if "UNSATISFIABLE" in r.stdout:
        return done("PASS")
    if "SATISFIABLE" in r.stdout:
        return done("UNKNOWN: ABC found inputs that differ (undefined bits free on both sides)")
    return done("UNKNOWN: ABC did not decide")


def partition_statuses(work: Path) -> dict[str, str]:
    """Each partition's verdict: `sat`'s, or ABC's PASS where `sat` left it UNKNOWN."""
    out = {}
    for st in sorted((work / "strategies").glob("*/sat/status")):
        v = st.read_text().strip() or "ERROR"
        abc = st.parent.parent / "abc" / "status"
        if v == "UNKNOWN" and abc.is_file() and abc.read_text().strip() == "PASS":
            v = "PASS"
        out[st.parent.parent.name] = v
    return out


def abc_proved(work: Path) -> int:
    return sum(p.read_text().strip() == "PASS" for p in (work / "strategies").glob("*/abc/status"))


def check_one(name: str, c: dict, design_dir: Path, outdir: Path, jobs: int) -> dict:
    t0 = time.monotonic()
    row = dict(check=name, module=c["module"], source=c["source"], base=c["base"], gate="",
               match=" ".join(c["match"]), depth=c["depth"], verdict="ERROR", partitions=0, proved=0,
               failed=0, unknown=0, wall_s=0, why="")
    cdir = outdir / name
    try:
        shutil.rmtree(cdir, ignore_errors=True)
        cdir.mkdir(parents=True)
        commit, gold_root = gold_tree(design_dir, c["base"], cdir / "gold-src")
        row["base"] = commit
        row["gate"] = gate_commit(design_dir)
        gold = emit(gold_root / c["source"], c["module"], cdir / "gold")
        gate = emit(design_dir / c["source"], c["module"], cdir / "gate")
        ports = wrapper_ports(cdir / "gate" / "wrap.sv")
        if ports != wrapper_ports(cdir / "gold" / "wrap.sv"):
            raise Refused("the ports differ between base and now: nothing to pair them by")
        cfg = cdir / f"{name}.eqy"
        cfg.write_text(eqy_config(gold, gate, c["match"], ports, c["depth"]))
        eqy = os.environ.get("EQY") or shutil.which("eqy")
        if not eqy:
            raise Refused("no eqy: set EQY (toolchains/README.md, 'eqy')")
        work = cdir / "eqy"
        env = tool_env()
        with open(cdir / "eqy.log", "w") as log:
            # set up (gold, gate, partitions, scripts), cap sat, then run eqy's own make file
            r = subprocess.run([eqy, "-m", "-j", str(jobs), "-d", str(work), "-f", str(cfg)],
                               stdout=log, stderr=subprocess.STDOUT, env=env, cwd=cdir)
            if (work / "strategies.mk").is_file():
                cap_sat(work, c["sat_timeout"])
                log.flush()
                r = subprocess.run(["make", f"-j{jobs}", "-C", str(work), "-f", "strategies.mk"],
                                   stdout=log, stderr=subprocess.STDOUT, env=env, cwd=cdir)
        left = [p for p, v in partition_statuses(work).items() if v == "UNKNOWN"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            list(pool.map(lambda p: abc_prove(work, p, c["abc_timeout"], env), left))
        st = partition_statuses(work)
        by_abc = abc_proved(work)
        if not st:
            raise Refused(f"eqy (rc {r.returncode}) proved nothing; see {cdir / 'eqy.log'}")
        counts = {k: sum(v == k for v in st.values()) for k in ("PASS", "FAIL", "UNKNOWN")}
        row.update(partitions=len(st), proved=counts["PASS"], failed=counts["FAIL"], unknown=counts["UNKNOWN"])
        bad = sorted(p for p, v in st.items() if v != "PASS")
        if any(v not in ("PASS", "FAIL", "UNKNOWN") for v in st.values()):
            row["verdict"], row["why"] = "ERROR", "a partition's strategy errored: " + " ".join(bad[:8])
        elif counts["FAIL"]:
            row["verdict"] = "FAIL"
            row["why"] = "counterexample in " + " ".join(p for p in bad if st[p] == "FAIL")[:400]
        elif counts["UNKNOWN"]:
            row["verdict"] = "UNKNOWN"
            row["why"] = (f"neither sat (depth {c['depth']}, {c['sat_timeout']} s an instance) nor "
                          f"ABC ({c['abc_timeout']} s) closed: " + " ".join(bad))[:400]
        elif r.returncode != 0:
            row["verdict"], row["why"] = "ERROR", f"every partition PASS but eqy exited {r.returncode}"
        else:
            row["verdict"] = "PASS"
            if by_abc:
                row["why"] = (f"sat proved {counts['PASS'] - by_abc}, ABC iprove {by_abc} that sat "
                              f"left after {c['sat_timeout']} s an instance")
    except Refused as e:
        row["why"] = str(e)
    except Exception as e:  # noqa: BLE001 — any other failure is ERROR with its cause, never a traceback's FAIL
        row["why"] = f"{type(e).__name__}: {e}"
    row["wall_s"] = round(time.monotonic() - t0)
    return row


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--design", required=True)
    ap.add_argument("--out", type=Path, help="where to write; the stage passes <build>/diff-equiv")
    ap.add_argument("--check", action="append", help="only these checks (repeatable)")
    ap.add_argument("--list", action="store_true", help="print the declared checks and exit")
    ap.add_argument("--design-dir", type=Path,
                    help="the design's directory, when it is not designs/<name> of this checkout")
    a = ap.parse_args(argv)
    design_dir = (a.design_dir or REPO / "designs" / a.design).resolve()
    try:
        checks = load_checks(design_dir)
    except Refused as e:
        print(f"diff-equiv: {e}", file=sys.stderr)
        return 1
    if a.list:
        for n, c in checks.items():
            print(f"{n}\t{c['module']}\t{c['source']}\tbase {c['base']}\tmatch {' '.join(c['match'])}")
        return 0
    if not a.out:
        ap.error("--out is required unless --list")
    if a.check:
        unknown = set(a.check) - set(checks)
        if unknown:
            ap.error(f"no such check: {', '.join(sorted(unknown))}")
        checks = {n: c for n, c in checks.items() if n in a.check}
    jobs = int(os.environ.get("DIFF_EQUIV_JOBS") or os.environ.get("PNR_CORES") or 8)
    # resolved: the flow passes a relative path through its frozen copy, where a design kept
    # in its own clone is a link, and pyCircuit refuses to publish a unit through a link
    # ("publication path traverses symlink"); eqy also runs in the check's own directory.
    # Only written to, never taken relative to the repository root.
    a.out = a.out.resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for n, c in checks.items():
        print(f"diff-equiv: {n}: {c['module']} ({c['source']}) now vs {c['base']}, "
              f"cut-points {' '.join(c['match'])}", flush=True)
        row = check_one(n, c, design_dir, a.out, jobs)
        print(f"diff-equiv: {n}: {row['verdict']} — {row['proved']}/{row['partitions']} partitions proved"
              f", {row['failed']} failed, {row['unknown']} unknown, {row['wall_s']} s"
              + (f" — {row['why']}" if row["why"] else ""), flush=True)
        rows.append(row)
    with open(a.out / "diff-equiv.tsv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    verdicts = {r["verdict"] for r in rows}
    return 1 if verdicts & {"FAIL", "ERROR"} else 2 if "UNKNOWN" in verdicts else 0


if __name__ == "__main__":
    sys.exit(main())
