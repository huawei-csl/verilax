#!/usr/bin/env python3
"""orfs_checks.py — the `ir-em` and `antenna` stages: what ORFS already measures, read.

    orfs_checks.py ir-em   --design <name> [--variant <v>]   writes <build>/ir-em/[<v>/]ir-em.txt
    orfs_checks.py antenna --design <name> [--variant <v>]   writes <build>/antenna/[<v>/]antenna.txt

Every `pnr` already computes both figures and nothing used to read them.
ORFS's final report (`6_report.log`) runs OpenROAD's power-grid analysis (PSM): a
static, vectorless IR drop per supply net at one corner. Its route steps
(`5_1_grt.log`, `5_2_route.log`) run `check_antennas` after each antenna repair
and print `ANT-0002` (nets) and `ANT-0001` (pins) violation counts. This script
parses those log lines into a record. It runs no tool.

`ir-em` holds the worst static drop on every supply net to the limit the
design's NDF states. `design.yaml`'s `ir-limit:` names the clause, and its
`static IR drop` row is read out of that clause at run time. The number is
never copied here or into the manifest. The limit is a percentage of the
corner's supply: the highest `Supply voltage` among the nets PSM reports, which
is VDD. VSS is reported at 0 V, and its rise is held to the same fraction of VDD.
Exit 2 (PARTIAL) when every net is within the limit, because dynamic IR drop and
electromigration are not analysed and the clause's `dynamic IR drop` row is
reported as unmeasured. Exit 1 when a net exceeds it.

`antenna` reads the LAST check in `5_2_route.log`, the one after the final
repair. Exit 0 on zero net and zero pin violations, 1 on any. The global-route
check and the platform's missing diode cell (`GRT-0246`) are recorded, not judged.

A DESIGN HARDENED BY BLOCK (one with `hw/pnr/blocks-status.sh`, the reporter
`flow.sh`'s `pnr` runs for it) has no flat layout to read. Its top's
`pnr/<top>/config.mk` names the blocks (`XS_BLOCKS`) and the variant its
assembly takes each one from (`XS_BLOCK_VARIANT`), and both stages read every
block's logs at that variant, then the assembled top's (`FLOW_VARIANT`) once it
has them. A block over the limit, or with a violation, FAILs the stage. A block
whose logs are absent makes it MISSING unless another FAILs; the top not yet
assembled is recorded and does not.

No evidence is never a pass. A log that is missing, or that lacks the lines, gives
exit 42 (MISSING) and writes no file. It never writes a zero.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(os.environ.get("REPO_DIR") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(REPO / "scripts"))
import verdict as V  # noqa: E402  the 0 / 2 / 42 convention

PLATFORM = "asap7"
MISSING = V.MISSING

IR_BLOCK = re.compile(r"#+ IR report #+\n(.*?)\n#{10,}", re.S)
IR_FIELD = re.compile(r"^(?P<key>[A-Za-z ]+?)\s*:\s*(?P<value>\S+)", re.M)
NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
ANT_NET = re.compile(r"\[INFO ANT-0002\] Found (\d+) net violations")
ANT_PIN = re.compile(r"\[INFO ANT-0001\] Found (\d+) pin violations")
NO_DIODE = re.compile(r"\[WARNING GRT-0246\][^\n]*")


class Missing(Exception):
    """The evidence is not there; the stage reports MISSING, never a zero."""


def note(msg: str) -> None:
    print(f"[orfs-checks] {msg}", flush=True)


# ---------------------------------------------------------------- where

def design_of(name: str):
    import design as dm                      # scripts/design.py
    return dm.load(name, REPO)


def paths(d, variant: str) -> tuple[Path, Path]:
    """The ORFS log directory of this layout, and the build root."""
    import design as dm                      # scripts/design.py
    build = REPO / dm.run_build(d)
    logs = build / "pnr" / "logs" / PLATFORM / d.top / variant
    return logs, build


def block_layouts(d) -> list[tuple[str, str, bool]] | None:
    """`(label, ORFS log dir under logs/asap7/, required)` per block, then the top.

    None for a flat design. A design is hardened by block when it has the
    reporter `flow.sh`'s `pnr` runs instead of `pnr.sh`; its top's config.mk is
    evaluated by make, so the blocks and variants are the ones the assembly
    takes, never a copy of them.
    """
    ddir = REPO / "designs" / d.name
    if not (ddir / "hw" / "pnr" / "blocks-status.sh").is_file():
        return None
    cfg = ddir / "pnr" / d.top / "config.mk"
    if not cfg.is_file():
        raise SystemExit(f"{d.name}: hardened by block, and {rel(cfg)} does not exist")
    probe = (f"include {cfg}\n"
             "$(info BLOCKS=$(foreach b,$(XS_BLOCKS),$(b):$(call XS_BLOCK_VARIANT,$(b))))\n"
             "$(info NICK=$(DESIGN_NICKNAME))\n"
             "$(info TOP=$(FLOW_VARIANT))\n"
             "all: ;\n")
    with tempfile.NamedTemporaryFile("w", suffix=".mk") as mk:
        mk.write(probe)
        mk.flush()
        out = subprocess.run(["make", "-s", "-f", mk.name], capture_output=True, text=True,
                             cwd=cfg.parent, timeout=60).stdout
    got = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    pairs = [b.split(":", 1) for b in got.get("BLOCKS", "").split()]
    nick, top_variant = got.get("NICK", "").strip(), got.get("TOP", "").strip()
    if not pairs or not nick or any(len(p) != 2 or not p[1] for p in pairs):
        raise SystemExit(f"{d.name}: {rel(cfg)} names no XS_BLOCKS with an XS_BLOCK_VARIANT "
                         f"and a DESIGN_NICKNAME: got {out.strip()!r}")
    layouts = [(b, f"{nick}_{b}/{v}", True) for b, v in pairs]
    layouts.append(("top", f"{nick}/{top_variant or 'base'}", False))
    return layouts


def out_dir(build: Path, stage: str, variant: str) -> Path:
    return build / stage if variant == "base" else build / stage / variant


def rel(p: Path) -> str:
    s = str(p)
    return s[len(str(REPO)) + 1:] if s.startswith(str(REPO) + os.sep) else s


def clear(build: Path, stage: str, variant: str) -> Path:
    """The record this run writes, removed first: a MISSING run leaves none behind."""
    out = out_dir(build, stage, variant) / f"{stage}.txt"
    out.unlink(missing_ok=True)
    return out


def read_log(path: Path) -> str:
    if not path.is_file():
        raise Missing(f"no {rel(path)}: this layout has no ORFS log to read")
    return path.read_text(errors="replace")


def stamp(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write(out: Path, header: list[str], rows: list[tuple[str, object]]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    with tmp.open("w") as f:
        for line in header:
            f.write(f"# {line}\n" if line else "#\n")
        for key, value in rows:
            f.write(f"{key}\t{value}\n")
    tmp.replace(out)
    note(f"wrote {rel(out)}")


# ---------------------------------------------------------------- IR drop

def parse_ir(text: str) -> list[dict[str, str]]:
    """Every `IR report` block of a 6_report.log, one dict per net."""
    nets = []
    for block in IR_BLOCK.findall(text):
        fields = {m["key"].strip().lower(): m["value"] for m in IR_FIELD.finditer(block)}
        if "net" in fields:
            nets.append(fields)
    return nets


def volts(fields: dict[str, str], key: str, net: str) -> float:
    raw = fields.get(key)
    if raw is None or not NUMBER.fullmatch(raw):
        raise Missing(f"net {net}: no {key!r} figure in the IR report")
    return float(raw)


def ir_limits(d) -> tuple[str, float, float | None, str]:
    """(clause, static %, dynamic % or None, clause path), read out of the NDF."""
    import design as dm                      # scripts/design.py
    import ndf_surface as ns                 # scripts/ndf_surface.py
    named = getattr(d, "ir_limit", "")
    if not named:
        raise SystemExit(f"{d.name}: design.yaml names no ir-limit: clause — "
                         f"the ir-em row says run, and the limit is the NDF's to state")
    # A bare ID is the design's own tree's; `<project>:<ID>` a tree it inherits.
    tree, clause_id, err = dm.ir_limit_tree(d, REPO)
    if err:
        raise SystemExit(f"{d.name}: {err}")
    clauses = ns.load_clauses(tree)
    if clause_id not in clauses:
        raise SystemExit(f"{d.name}: ir-limit: {named} is not a clause of {rel(tree)}")
    clause = clauses[clause_id]
    static = ns.extract(clause, {"block": {"row": "static IR drop"}})
    try:
        dynamic = ns.extract(clause, {"block": {"row": "dynamic IR drop"}})
    except ns.SurfaceError:
        dynamic = None
    if not isinstance(static, (int, float)) or not 0 < static < 100:
        raise SystemExit(f"{clause_id}: static IR drop {static!r} is not a percentage")
    return clause_id, float(static), (float(dynamic) if isinstance(dynamic, (int, float)) else None), clause.path


def ir_em(d, variant: str) -> int:
    logs, build = paths(d, variant)
    out = clear(build, "ir-em", variant)
    clause_id, static_pct, dynamic_pct, clause_path = ir_limits(d)
    log = logs / "6_report.log"
    nets = parse_ir(read_log(log))
    if not nets:
        raise Missing(f"{rel(log)} has no IR report: ORFS's final report ran no power-grid analysis")
    supplies = {n["net"]: volts(n, "supply voltage", n["net"]) for n in nets}
    vdd = max(supplies.values())
    if vdd <= 0:
        raise Missing(f"{rel(log)}: no net reports a positive supply voltage")
    limit_v = vdd * static_pct / 100
    rows: list[tuple[str, object]] = [
        ("design", d.name), ("top", d.top), ("variant", variant), ("platform", PLATFORM),
        ("analysis", "static vectorless (OpenROAD PSM, ORFS final report)"),
        ("corner", ",".join(sorted({n.get("corner", "?") for n in nets}))),
        ("supply_v", f"{vdd:.4g}"),
        ("limit_clause", clause_id),
        ("limit_static_pct", f"{static_pct:g}"),
        ("limit_static_v", f"{limit_v:.4g}"),
        ("limit_dynamic_pct", f"{dynamic_pct:g}" if dynamic_pct is not None else "not stated"),
        ("nets", " ".join(n["net"] for n in nets)),
    ]
    worst_pct, worst_net, over = 0.0, "", []
    for n in nets:
        net = n["net"]
        drop = volts(n, "worstcase ir drop", net)
        avg = volts(n, "average ir drop", net)
        pct = 100 * drop / vdd
        rows += [(f"{net}_worst_drop_v", f"{drop:.4g}"), (f"{net}_average_drop_v", f"{avg:.4g}"),
                 (f"{net}_worst_drop_pct", f"{pct:.2f}")]
        if pct > worst_pct:
            worst_pct, worst_net = pct, net
        if drop > limit_v:
            over.append(f"{net} {pct:.2f} %")
    rows += [("worst_net", worst_net), ("worst_drop_pct", f"{worst_pct:.2f}"),
             ("static_verdict", "FAIL" if over else "within"),
             ("dynamic_ir", "not analysed"), ("electromigration", "not analysed")]
    header = [
        f"{d.top} power-grid IR drop by hdl/scripts/orfs_checks.py, read from ORFS's final report.",
        "STATIC AND VECTORLESS: PSM spreads the cells' power over the grid at one corner.",
        "No switching activity, so no dynamic IR drop, and no electromigration check.",
        f"limit: {clause_id} ({clause_path}), {static_pct:g} % of the {vdd:g} V supply, per net",
        f"source: {rel(log)} written {stamp(log)}",
        "",
    ]
    write(out, header, rows)
    note(f"supply {vdd:g} V, limit {static_pct:g} % ({limit_v * 1000:.1f} mV), "
         f"worst {worst_net} {worst_pct:.2f} %")
    if over:
        note(f"FAIL: static IR drop over {clause_id}'s {static_pct:g} %: {', '.join(over)}")
        return 1
    note("PARTIAL: static IR drop within the limit; dynamic IR drop and electromigration "
         "are not analysed" + (f" ({clause_id} states {dynamic_pct:g} % for dynamic)"
                                if dynamic_pct is not None else ""))
    return V.PARTIAL


def ir_em_blocks(d, variant: str, layouts: list[tuple[str, str, bool]]) -> int:
    """`ir-em` for a design hardened by block: every block, then the top."""
    _, build = paths(d, variant)
    out = clear(build, "ir-em", variant)
    clause_id, static_pct, dynamic_pct, clause_path = ir_limits(d)
    base = build / "pnr" / "logs" / PLATFORM
    rows: list[tuple[str, object]] = [
        ("design", d.name), ("top", d.top), ("variant", variant), ("platform", PLATFORM),
        ("hardened", "by block: each block's own final report, then the assembled top's"),
        ("analysis", "static vectorless (OpenROAD PSM, ORFS final report), per layout"),
        ("limit_clause", clause_id),
        ("limit_static_pct", f"{static_pct:g}"),
        ("limit_dynamic_pct", f"{dynamic_pct:g}" if dynamic_pct is not None else "not stated"),
        ("layouts", " ".join(label for label, _, _ in layouts)),
    ]
    worst_pct, worst_at, over, missing, sources = 0.0, "", [], [], []
    for label, where, required in layouts:
        log = base / where / "6_report.log"
        nets = parse_ir(log.read_text(errors="replace")) if log.is_file() else []
        if not nets:
            why = f"no IR report in {rel(log)}" if log.is_file() else f"no {rel(log)}"
            rows.append((f"{label}", ("MISSING: " if required else "not assembled: ") + why))
            if required:
                missing.append(label)
            continue
        supplies = {n["net"]: volts(n, "supply voltage", n["net"]) for n in nets}
        vdd = max(supplies.values())
        if vdd <= 0:
            raise Missing(f"{rel(log)}: no net reports a positive supply voltage")
        limit_v = vdd * static_pct / 100
        rows += [(f"{label}_layout", where), (f"{label}_supply_v", f"{vdd:.4g}")]
        sources.append(f"{rel(log)} written {stamp(log)}")
        for n in nets:
            net = n["net"]
            drop = volts(n, "worstcase ir drop", net)
            pct = 100 * drop / vdd
            rows += [(f"{label}_{net}_worst_drop_v", f"{drop:.4g}"),
                     (f"{label}_{net}_worst_drop_pct", f"{pct:.2f}")]
            if pct > worst_pct:
                worst_pct, worst_at = pct, f"{label} {net}"
            if drop > limit_v:
                over.append(f"{label} {net} {pct:.2f} %")
    rows += [("worst", worst_at or "none read"), ("worst_drop_pct", f"{worst_pct:.2f}"),
             ("over_limit", ", ".join(over) or "none"),
             ("missing", " ".join(missing) or "none"),
             ("static_verdict", "FAIL" if over else ("incomplete" if missing else "within")),
             ("dynamic_ir", "not analysed"), ("electromigration", "not analysed")]
    if missing and not over:
        raise Missing(f"no final report for block(s) {' '.join(missing)} at the variant the "
                      f"assembly takes: nothing over the limit among the rest, so no verdict")
    header = [
        f"{d.top} power-grid IR drop by hdl/scripts/orfs_checks.py, read from each block's "
        f"ORFS final report.",
        "STATIC AND VECTORLESS: PSM spreads the cells' power over the grid at one corner.",
        "No switching activity, so no dynamic IR drop, and no electromigration check.",
        f"limit: {clause_id} ({clause_path}), {static_pct:g} % of each layout's supply, per net",
        *(f"source: {src}" for src in sources),
        "",
    ]
    write(out, header, rows)
    note(f"limit {static_pct:g} %, worst {worst_at} {worst_pct:.2f} %")
    if over:
        note(f"FAIL: static IR drop over {clause_id}'s {static_pct:g} %: {', '.join(over)}")
        return 1
    note("PARTIAL: every block within the limit; dynamic IR drop and electromigration are "
         "not analysed")
    return V.PARTIAL


# ---------------------------------------------------------------- antennas

def antenna_counts(text: str, log: Path) -> list[tuple[int, int]]:
    """Every (net, pin) violation pair `check_antennas` printed, in order."""
    nets = [int(x) for x in ANT_NET.findall(text)]
    pins = [int(x) for x in ANT_PIN.findall(text)]
    if not nets or len(nets) != len(pins):
        raise Missing(f"{rel(log)} has {len(nets)} ANT-0002 and {len(pins)} ANT-0001 lines: "
                      f"no complete antenna check to read")
    return list(zip(nets, pins))


def antenna(d, variant: str) -> int:
    logs, build = paths(d, variant)
    out = clear(build, "antenna", variant)
    route = logs / "5_2_route.log"
    checks = antenna_counts(read_log(route), route)
    final_nets, final_pins = checks[-1]
    rows: list[tuple[str, object]] = [
        ("design", d.name), ("top", d.top), ("variant", variant), ("platform", PLATFORM),
        ("checks_in_route", len(checks)),
        ("violating_nets", final_nets), ("violating_pins", final_pins),
    ]
    grt = logs / "5_1_grt.log"
    if grt.is_file():
        try:
            g = antenna_counts(grt.read_text(errors="replace"), grt)[-1]
            rows += [("grt_violating_nets", g[0]), ("grt_violating_pins", g[1])]
        except Missing:
            rows.append(("grt_check", "no antenna check in 5_1_grt.log"))
    diode = NO_DIODE.search(route.read_text(errors="replace"))
    rows.append(("diode_cell", "none (GRT-0246: no CORE ANTENNACELL in the platform)" if diode
                 else "present"))
    rows += [("verdict", "FAIL" if final_nets or final_pins else "clean"),
             ("erc", "not run"), ("esd", "not run")]
    header = [
        f"{d.top} antenna check by hdl/scripts/orfs_checks.py, read from ORFS's route log.",
        "The last check_antennas of detailed routing: after its final antenna repair.",
        "An antenna check only. No ERC and no ESD check runs here.",
        f"source: {rel(route)} written {stamp(route)}",
        "",
    ]
    write(out, header, rows)
    if final_nets or final_pins:
        note(f"FAIL: {final_nets} net and {final_pins} pin antenna violations after the final repair")
        return 1
    note("ok: no antenna violation after the final repair")
    return 0


def antenna_blocks(d, variant: str, layouts: list[tuple[str, str, bool]]) -> int:
    """`antenna` for a design hardened by block: every block, then the top."""
    _, build = paths(d, variant)
    out = clear(build, "antenna", variant)
    base = build / "pnr" / "logs" / PLATFORM
    rows: list[tuple[str, object]] = [
        ("design", d.name), ("top", d.top), ("variant", variant), ("platform", PLATFORM),
        ("hardened", "by block: each block's own route log, then the assembled top's"),
        ("layouts", " ".join(label for label, _, _ in layouts)),
    ]
    failing, missing, sources = [], [], []
    for label, where, required in layouts:
        route = base / where / "5_2_route.log"
        try:
            nets, pins = antenna_counts(read_log(route), route)[-1]
        except Missing as gap:
            rows.append((label, ("MISSING: " if required else "not assembled: ") + str(gap)))
            if required:
                missing.append(label)
            continue
        sources.append(f"{rel(route)} written {stamp(route)}")
        rows += [(f"{label}_layout", where), (f"{label}_violating_nets", nets),
                 (f"{label}_violating_pins", pins)]
        if nets or pins:
            failing.append(f"{label} {nets} nets {pins} pins")
    rows += [("failing", ", ".join(failing) or "none"), ("missing", " ".join(missing) or "none"),
             ("verdict", "FAIL" if failing else ("incomplete" if missing else "clean")),
             ("erc", "not run"), ("esd", "not run")]
    if missing and not failing:
        raise Missing(f"no complete antenna check for block(s) {' '.join(missing)} at the "
                      f"variant the assembly takes")
    header = [
        f"{d.top} antenna check by hdl/scripts/orfs_checks.py, read from each block's route log.",
        "The last check_antennas of detailed routing: after its final antenna repair.",
        "An antenna check only. No ERC and no ESD check runs here.",
        *(f"source: {src}" for src in sources),
        "",
    ]
    write(out, header, rows)
    if failing:
        note(f"FAIL: antenna violations after the final repair: {', '.join(failing)}")
        return 1
    note("ok: no antenna violation in any block after its final repair")
    return 0


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("check", choices=("ir-em", "antenna"))
    ap.add_argument("--design", required=True)
    ap.add_argument("--variant", default="base")
    a = ap.parse_args(argv)
    d = design_of(a.design)
    try:
        layouts = block_layouts(d)
        if layouts is not None:
            return (ir_em_blocks(d, a.variant, layouts) if a.check == "ir-em"
                    else antenna_blocks(d, a.variant, layouts))
        return ir_em(d, a.variant) if a.check == "ir-em" else antenna(d, a.variant)
    except Missing as gap:
        note(f"MISSING: {gap}")
        return MISSING


if __name__ == "__main__":
    sys.exit(main())
