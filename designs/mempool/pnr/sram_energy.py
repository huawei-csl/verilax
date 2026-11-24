#!/usr/bin/env python3
"""Per-access SRAM energy for mempool's macros, from CACTI, for `power` only (D-0043).

    designs/mempool/pnr/sram_energy.py            # build CACTI if needed, write the views
    designs/mempool/pnr/sram_energy.py --check    # exit 1 if a written view is out of date

FakeRAM2.0's liberty (pnr/lib/, D-0006) charges a flat energy on every clock
edge, accessed or not: 1.345 pJ per edge on a 256x32 bank, 17.4 mW of the tile's
39 mW running matmul (D-0041, "What was spent"). This writes a second view of
each macro, pnr/lib-power/<name>.lib, identical to pnr/lib/<name>.lib except
for its power:

  * the clock pin's internal power is two `when`-conditional groups, read
    energy under `ce_in` and the write's extra energy under `we_in`, both on the
    rising edge (the macro samples there); the falling edge and an idle cycle
    cost nothing inside the macro (the clock net's own switching is still
    counted, from the pin's capacitance);
  * every other input pin's internal power is zero: CACTI's per-access energy
    already includes the address decoders, the drivers and the write circuitry
    those toggles feed, so keeping fakeram's 0.013 pJ per toggle counts them twice;
  * `cell_leakage_power` is CACTI's bank leakage.

OpenSTA weights a `when` group by the condition's duty (the fraction of time it
holds), and a registered enable's duty is the fraction of cycles it is high.
The split into `ce_in` (read energy on every access) and `we_in` (the write's
excess) makes the sum exact without a joint probability, provided `we_in` is
never high while `ce_in` is low. `check_we_implies_ce` in
reports/paper/scripts/sram_access_check.py checks that on a trace.

Only `hdl/scripts/power.sh` reads pnr/lib-power/ (STG-BODY-008, harness D-0026).
Synthesis and P&R keep reading pnr/lib/, so no layout goes stale over this.

The numbers: CACTI 7 (HewlettPackard/cacti, pinned below) at its smallest node,
22 nm, ITRS high-performance cells and periphery at its 0.8 V, 300 K, one
read-write port, a "ram" (no tags), optimised for dynamic energy. Scaled to
ASAP7's 7 nm and 0.7 V by E ~ C V^2 with C ~ the feature size (7/22), and
leakage by P ~ W V (7/22 x 0.7/0.8). D-0043 records why, and the sensitivity.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESIGN = HERE.parent
LIB_IN = HERE / "lib"
LIB_OUT = HERE / "lib-power"
RECORD = HERE / "sram-energy.json"
WORK = DESIGN / "build" / "cacti"

CACTI_REPO = "https://github.com/HewlettPackard/cacti.git"
CACTI_PIN = "1ffd8dfb10303d306ecd8d215320aea07651e878"  # 2017-06-19, CACTI 7.0

NODE_NM, VDD_NODE = 22.0, 0.8        # CACTI's 22 nm itrs-hp (tech_params/22nm.dat)
TARGET_NM, VDD_TARGET = 7.0, 0.7     # ASAP7, the macros' nom_voltage
DYN_SCALE = (TARGET_NM / NODE_NM) * (VDD_TARGET / VDD_NODE) ** 2
LEAK_SCALE = (TARGET_NM / NODE_NM) * (VDD_TARGET / VDD_NODE)

# name: (words, bits per word) -- the geometries of pnr/srams.cfg
MACROS = {
    "fakeram7_256x32m": (256, 32),
    "fakeram7_64x256m": (64, 256),
    "fakeram7_128x512m": (128, 512),
}

OVERRIDES = [  # CACTI's own cache.cfg, with these lines replaced
    ("-associativity", "1"),
    ("-read-write port", "1"),
    ("-exclusive read port", "0"),
    ("-exclusive write port", "0"),
    ("-UCA bank count", "1"),
    ("-technology (u)", f"{NODE_NM / 1000:.3f}"),
    ("-operating temperature (K)", "300"),
    ("-cache type", '"ram"'),
    ("-Add ECC -", '"false"'),
    ("-Core count", "1"),
    ("-Cache level (L2/L3) -", '"L2"'),
    ("-design objective (weight delay, dynamic power, leakage power, cycle time, area)", "0:100:0:0:0"),
    ("-deviate (delay, dynamic power, leakage power, cycle time, area)",
     "100000:100000:100000:100000:100000"),
    ("-Optimize ED or ED^2 (ED, ED^2, NONE):", '"NONE"'),
    ("-Print input parameters -", '"false"'),
]


def die(msg):
    sys.exit(f"sram_energy: {msg}")


def cacti_binary():
    src = WORK / "src"
    exe = src / "cacti"
    if not (src / ".git").is_dir():
        WORK.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--quiet", CACTI_REPO, str(src)], check=True)
    head = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    if head != CACTI_PIN:
        subprocess.run(["git", "-C", str(src), "checkout", "--quiet", CACTI_PIN], check=True)
        exe.unlink(missing_ok=True)
    if not exe.exists():
        subprocess.run(["make", "-C", str(src), "-j8"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return exe


def config(base, words, bits):
    size, block = words * bits // 8, bits // 8
    text = base
    for key, val in OVERRIDES + [("-size (bytes)", str(size)),
                                 ("-block size (bytes)", str(block)),
                                 ("-output/input bus width", str(bits))]:
        pat = re.compile(r"^" + re.escape(key) + r".*$", re.M)
        if not pat.search(text):
            die(f"CACTI's cache.cfg has no line {key!r}")
        text = pat.sub(lambda _m, k=key, v=val: f"{k} {v}", text, count=1)
    return text


def run_cacti(exe, name, words, bits):
    base = (exe.parent / "cache.cfg").read_text()
    cfg = WORK / f"{name}.cfg"
    cfg.write_text(config(base, words, bits))
    # CACTI opens tech_params/ relative to its cwd.
    out = subprocess.run([str(exe), "-infile", str(cfg)], cwd=exe.parent,
                         capture_output=True, text=True)
    (WORK / f"{name}.out").write_text(out.stdout + out.stderr)
    if out.returncode != 0:
        die(f"CACTI failed on {name} (exit {out.returncode}); see {WORK / (name + '.out')}")

    def num(label):
        m = re.search(re.escape(label) + r"\s*([0-9.eE+-]+)", out.stdout)
        if not m:
            die(f"no {label!r} in CACTI's output for {name}")
        return float(m.group(1))
    return {
        "read_nj": num("Total dynamic read energy per access (nJ):"),
        "write_nj": num("Total dynamic write energy per access (nJ):"),
        "leak_mw": num("Total leakage power of a bank (mW):"),
        "gate_leak_mw": num("Total gate leakage power of a bank (mW):"),
        "access_ns": num("Access time (ns):"),
        "area_mm2": num("Data array: Area (mm2):"),
    }


def scaled(c):
    read = c["read_nj"] * 1e3 * DYN_SCALE                     # pJ
    write = c["write_nj"] * 1e3 * DYN_SCALE
    leak = (c["leak_mw"] + c["gate_leak_mw"]) * 1e3 * LEAK_SCALE  # uW
    return {"read_pj": round(read, 5), "write_pj": round(write, 5),
            "leakage_uw": round(leak, 3)}


def find_block(text, start):
    """End index (exclusive) of the brace block whose '{' is at or after start."""
    i = text.index("{", start)
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return j + 1
    die("unbalanced braces")


def rewrite(text, name, e):
    # 1. every internal_power group outside the clock pin to zero
    pin_start = text.index("pin(clk)")
    clk_end = find_block(text, pin_start)
    clk = text[pin_start:clk_end]
    rest_head, rest_tail = text[:pin_start], text[clk_end:]
    vals = re.compile(r"(values\s*\(\s*)(\"[^)]*)(\))", re.S)
    out_parts = []
    for part in (rest_head, rest_tail):
        out_parts.append(_zero_internal(part, vals))
    rest_head, rest_tail = out_parts

    # 2. the clock pin: replace its one internal_power group with two conditional ones
    k = clk.index("internal_power")
    k_end = find_block(clk, k)
    tmpl = re.search(r"rise_power\((\w+)\)", clk[k:k_end])
    idx = re.search(r"index_1\s*\(([^)]*)\)", clk[k:k_end])
    if not tmpl or not idx:
        die(f"{name}: clock pin's internal_power has no rise_power template")
    t, ix = tmpl.group(1), idx.group(1)
    write_extra = max(e["write_pj"] - e["read_pj"], 0.0)

    def group(when, energy):
        v = f"{energy:.5f}"
        return (f"internal_power(){{\n"
                f"            when : \"{when}\";\n"
                f"            rise_power({t}) {{\n"
                f"                index_1 ({ix});\n"
                f"                values (\"{v}, {v}\")\n"
                f"            }}\n"
                f"            fall_power({t}) {{\n"
                f"                index_1 ({ix});\n"
                f"                values (\"0, 0\")\n"
                f"            }}\n"
                f"        }}")
    new_clk = (clk[:k] + group("ce_in", e["read_pj"]) + "\n        "
               + group("we_in", write_extra) + clk[k_end:])
    text = rest_head + new_clk + rest_tail

    # 3. leakage
    text, n = re.subn(r"(?m)^(\s*)cell_leakage_power\s*:\s*[0-9.eE+-]+\s*;",
                      lambda m: f"{m.group(1)}cell_leakage_power : {e['leakage_uw']:.3f};", text)
    if n != 1:
        die(f"{name}: expected one cell_leakage_power, found {n}")
    header = (f"/* GENERATED by designs/mempool/pnr/sram_energy.py from pnr/lib/{name}.lib\n"
              f"   for hdl/scripts/power.sh only (D-0043): CACTI 7 @ {CACTI_PIN[:10]}, 22 nm\n"
              f"   itrs-hp, scaled to 7 nm / 0.7 V. read {e['read_pj']:.4f} pJ, write\n"
              f"   {e['write_pj']:.4f} pJ per access, leakage {e['leakage_uw']:.2f} uW. Do not edit. */\n")
    return header + text


def _zero_internal(text, vals):
    out, pos = [], 0
    for m in re.finditer(r"internal_power\(\)", text):
        if m.start() < pos:
            continue
        end = find_block(text, m.start())
        out.append(text[pos:m.start()])
        out.append(vals.sub(lambda v: v.group(1) + re.sub(r"[0-9.eE+-]+", "0", v.group(2)) + v.group(3),
                            text[m.start():end]))
        pos = end
    out.append(text[pos:])
    return "".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if pnr/lib-power/ is not what pnr/lib/ and the record give")
    a = ap.parse_args()

    if a.check:
        rec = json.loads(RECORD.read_text())
        bad = []
        for name in MACROS:
            want = rewrite((LIB_IN / f"{name}.lib").read_text(), name, rec["macros"][name]["scaled"])
            got = (LIB_OUT / f"{name}.lib")
            if not got.exists() or got.read_text() != want:
                bad.append(name)
        if bad:
            die(f"out of date: {', '.join(bad)} (run designs/mempool/pnr/sram_energy.py)")
        print("sram_energy: pnr/lib-power/ is current")
        return

    exe = cacti_binary()
    rec = {"generator": "designs/mempool/pnr/sram_energy.py (D-0043)",
           "cacti": {"repo": CACTI_REPO, "commit": CACTI_PIN, "node_nm": NODE_NM,
                     "vdd": VDD_NODE, "cells": "itrs-hp", "periphery": "itrs-hp",
                     "temperature_k": 300},
           "scaling": {"target_nm": TARGET_NM, "vdd": VDD_TARGET,
                       "dynamic": round(DYN_SCALE, 5), "leakage": round(LEAK_SCALE, 5),
                       "rule": "E ~ C V^2, C ~ feature size; P_leak ~ W V"},
           "macros": {}}
    LIB_OUT.mkdir(exist_ok=True)
    for name, (words, bits) in MACROS.items():
        c = run_cacti(exe, name, words, bits)
        e = scaled(c)
        rec["macros"][name] = {"words": words, "bits": bits, "cacti_22nm": c, "scaled": e}
        (LIB_OUT / f"{name}.lib").write_text(rewrite((LIB_IN / f"{name}.lib").read_text(), name, e))
        print(f"{name:20s} read {e['read_pj']:.4f} pJ  write {e['write_pj']:.4f} pJ  "
              f"leak {e['leakage_uw']:.2f} uW")
    RECORD.write_text(json.dumps(rec, indent=2) + "\n")


if __name__ == "__main__":
    main()
