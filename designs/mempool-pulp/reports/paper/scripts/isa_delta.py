#!/usr/bin/env python3
"""Which of the mempool variant's measurements does this variant's ISA leave unchanged?

TODO #R9, variant `mempool-pulp`. This tree has no implementation of its own:
it is designs/mempool/'s with four replaced clauses (ndf/README.md). Two of
them change what a program's instructions cost:

  CORE-OPEN-001  divide and remainder exit early (at most 32 cycles) where the
                 mempool core always takes 32 (D-0002)
  ISA-XPULP-001  the CORE-V encodings, and more instructions (D-0003)

so a cycle count measured on the mempool RTL holds for this variant only if
the binary's timed code divides nowhere, and uses no instruction whose
timing the deltas change. This script answers that from the binaries
themselves, statically:

  1. every program the reduced-cluster record holds is built exactly as
     designs/mempool/tests/mempool_sim.py builds it, once as it is and once
     with -g added; the two must be the same instructions, word for word but
     for immediates that hold data addresses (-g lengthens the OpenMP
     runtime's location strings, which moves .rodata), and the second gives
     each instruction its source line;
  2. every word of .text is decoded: the M-extension divides (div, divu, rem,
     remu), the mempool tree's MAC (custom-2) and post-increment loads and
     stores (custom-0 / custom-1, funct3 010), each attributed to the
     innermost function it was inlined from (llvm-addr2line -f -i);
  3. a divide is "timed" unless a frame of its inline chain is one of UNTIMED:
     the boot code, and the helpers that print after the timed region ends.

It also asks what an upstream compiler would emit if allowed this variant's
Xpulpimg (Clang 18's xcvalu, xcvmac, xcvmem): each kernel is compiled with
p_mac as plain C, and the static count of instructions and of cv.* mnemonics
is recorded, with any mnemonic outside D-0003's subset flagged. Static counts
only: no core runs these binaries.

Writes data/isa_delta.json; builds under designs/mempool-pulp/build/r9-paper/
(never under designs/mempool/, D-0001's one-way rule).

    python3 designs/mempool-pulp/reports/paper/scripts/isa_delta.py
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True               # no __pycache__ under designs/mempool/tests

HERE = Path(__file__).resolve().parent
PAPER = HERE.parent
DESIGN = PAPER.parents[1]                    # designs/mempool-pulp
REPO = DESIGN.parents[1]
MEMPOOL = REPO / "designs" / "mempool"       # read only
sys.path.insert(0, str(MEMPOOL / "tests"))
import mempool_sim as ms  # noqa: E402

CFG = "g4t2c2"                               # the ISA content is the same on every reduced cluster
KERNELS = ("matmul", "conv2d", "dct", "axpy", "dotp")
APPS = ("raytrace", "bfs", "histeq")
# never inside a timed region: the boot code, and the helpers that print after it
UNTIMED = {"_start", "putu", "puts_", "putc_", "puth", "report"}
OBJDUMP, ADDR2LINE = "llvm-objdump-18", "llvm-addr2line-18"

# D-0003's subset of the CORE-V groups (ISA-XPULP-001), as Clang 18 spells them
SUBSET = re.compile(r"^cv\.(l[bhw]u?|s[bhw]|mac|msu|mul[su]?(hh)?[su]?r?n|mac[su]?(hh)?[su]?r?n|"
                    r"mul(s|hhs|u|hhu)r?n|mac(s|hhs|u|hhu)r?n|abs|sleu?|minu?|maxu?|ext[hb][sz]|clipu?r?|clipu?)$")


def decode(word: int) -> str | None:
    op, f3, f7 = word & 0x7F, (word >> 12) & 7, word >> 25
    if op == 0x33 and f7 == 1 and f3 >= 4:
        return ("div", "divu", "rem", "remu")[f3 - 4]
    if op == 0x5B and f3 in (0, 1):
        return ("p.mac", "p.msu")[f3]
    if op == 0x0B and f3 == 2:
        return "p.lw+"
    if op == 0x2B and f3 == 2:
        return "p.sw+"
    return None


def text_words(elf: Path) -> list[tuple[int, int]]:
    """(address, word) for every instruction of .text."""
    out = subprocess.run([OBJDUMP, "-d", "--section=.text", str(elf)],
                         text=True, capture_output=True, check=True).stdout
    words = []
    for m in re.finditer(r"^\s*([0-9a-f]+):\s+((?:[0-9a-f]{2} ){4})", out, re.M):
        b = bytes.fromhex(m.group(2).replace(" ", ""))
        words.append((int(m.group(1), 16), int.from_bytes(b, "little")))
    return words


def same_code(a: Path, b: Path) -> tuple[bool, int]:
    """Whether two builds are the same instructions; and how many words differ,
    which may only be in an immediate (opcode, registers and funct fields equal)."""
    wa, wb = [w for _, w in text_words(a)], [w for _, w in text_words(b)]
    if len(wa) != len(wb):
        return False, -1
    diff = [(x, y) for x, y in zip(wa, wb) if x != y]
    # I-type (addi, loads, jalr) and U-type (lui, auipc): rd, rs1, funct3 and opcode equal
    keep = lambda w: w & (0xFFFFF if (w & 0x7F) not in (0x37, 0x17) else 0xFFF)
    return all(keep(x) == keep(y) and (x & 0x7F) in (0x13, 0x03, 0x67, 0x37, 0x17) for x, y in diff), len(diff)


def inline_chain(elf: Path, addrs: list[int]) -> dict[int, list[str]]:
    """Each address's inline chain, innermost function first: addr2line -a prints
    the address, then a function line and a file:line line per inline frame."""
    if not addrs:
        return {}
    out = subprocess.run([ADDR2LINE, "-f", "-i", "-a", "-e", str(elf), *map(hex, addrs)],
                         text=True, capture_output=True, check=True).stdout.splitlines()
    chains, cur, i = {}, None, 0
    while i < len(out):
        if re.fullmatch(r"0x[0-9a-f]+", out[i]):
            cur = int(out[i], 16)
            chains[cur] = []
            i += 1
        else:
            chains[cur].append(out[i])
            i += 2
    return chains


def symbol_of(elf: Path, addrs: list[int]) -> dict[int, list[str]]:
    """Each address's enclosing function symbol, as a one-frame chain."""
    out = subprocess.run([OBJDUMP, "-d", "--section=.text", str(elf)], text=True, capture_output=True,
                         check=True).stdout
    starts = sorted((int(m.group(1), 16), m.group(2)) for m in re.finditer(r"^([0-9a-f]+) <([^>]+)>:", out, re.M))
    res = {}
    for a in addrs:
        res[a] = [max((s for s in starts if s[0] <= a), default=(0, "?"))[1]]
    return res


def build(name: str, cfg, debug: bool, **kind) -> Path:
    """mempool_sim.build_program's binary, into this tree's build root, with -g if asked."""
    ms.BUILD = DESIGN / "build" / "r9-paper" / ("g" if debug else "plain")
    real = ms._run
    if debug:
        def _run(cmd, **kw):
            if Path(cmd[0]).name in ("clang", "clang++"):
                cmd = [*cmd, "-gline-tables-only"]
            return real(cmd, **kw)
        ms._run = _run
    try:
        ms.build_program(name, cfg, **kind)
    finally:
        ms._run = real
    return ms.BUILD / cfg.name / ("kernels" if kind.get("kernel") else "apps" if kind.get("app") else "sw") \
        / f"{name}.elf"


def analyse(name: str, cfg, **kind) -> dict:
    plain, dbg = build(name, cfg, False, **kind), build(name, cfg, True, **kind)
    same, ndiff = same_code(plain, dbg)
    # where -g moved the register allocation, fall back to the measured binary
    # and its symbols: coarser (an inlined helper is its caller), never wrong
    elf = dbg if same else plain
    words = text_words(elf)
    hits = [(a, decode(w)) for a, w in words if decode(w)]
    divaddrs = [a for a, k in hits if k in ("div", "divu", "rem", "remu")]
    chains = inline_chain(elf, divaddrs) if same else symbol_of(elf, divaddrs)
    divs = []
    for a, k in hits:
        if a in chains:
            ch = chains[a]
            divs.append({"addr": hex(a), "op": k, "chain": ch,
                         "timed": not any(fn in UNTIMED for fn in ch)})
    by_fn = Counter(d["chain"][0] if d["chain"] else "?" for d in divs)
    timed = [d for d in divs if d["timed"]]
    return {"program": name, "config": cfg.name, "attribution": "source lines (-gline-tables-only)" if same else "function symbols (-g moved the register allocation)", "instructions": len(words),
            "counts": dict(Counter(k for _, k in hits)), "divides": len(divs),
            "divides_by_function": dict(by_fn), "divides_timed": len(timed),
            "timed_divide_functions": sorted({d["chain"][0] if d["chain"] else "?" for d in timed})}


# --- what Clang 18 emits with this variant's Xpulpimg ---------------------------------

P_MAC_ASM = """static inline int32_t p_mac(int32_t acc, int32_t a, int32_t b) {
  asm volatile(".insn r 0x5b, 0, 0, %0, %1, %2" : "+r"(acc) : "r"(a), "r"(b));
  return acc;
}"""
P_MAC_C = """static inline int32_t p_mac(int32_t acc, int32_t a, int32_t b) {
  return acc + a * b;      /* R9 isa_delta.py: the compiler chooses the instruction */
}"""


def xcv_compile(k: str, cfg) -> dict:
    out = DESIGN / "build" / "r9-paper" / "xcv"
    shim = out / "shim"
    shim.mkdir(parents=True, exist_ok=True)
    rt = (ms.SW / "runtime.h").read_text()
    if rt.count(P_MAC_ASM) != 1:
        raise SystemExit("isa_delta: runtime.h's p_mac changed; refusing to compile something else")
    (shim / "runtime.h").write_text(rt.replace(P_MAC_ASM, P_MAC_C))
    tile_bits = (cfg.groups * cfg.tiles - 1).bit_length()
    seq_bytes = 1 << (ms.SEQ_BITS + (ms.BANKS_PER_TILE - 1).bit_length() + 2)
    defs = {"NUM_CORES": cfg.num_cores, "CORES_PER_TILE": cfg.cores, "NUM_TILES": cfg.num_tiles,
            "TILES_PER_GROUP": cfg.tiles, "TILE_BITS": tile_bits,
            "BANK_BITS": (ms.BANKS_PER_TILE - 1).bit_length(), "SEQ_BITS": ms.SEQ_BITS, "SEQ_BYTES": seq_bytes}
    res = {}
    for tag, march, inc in (("as_built", "rv32ima_zicsr", ms.SW),
                            ("xcv", "rv32ima_zicsr_xcvalu_xcvmac_xcvmem", shim)):
        obj = out / f"{k}.{tag}.o"
        subprocess.run(["clang", "--target=riscv32-unknown-elf", f"-march={march}", "-mabi=ilp32", "-O3",
                        "-ffreestanding", "-fno-builtin", "-I", str(inc), "-I", str(ms.SW), "-I", str(ms.KERNELS_DIR),
                        *(f"-D{a}={b}" for a, b in defs.items()), "-c", str(ms.KERNELS_DIR / f"{k}.c"),
                        "-o", str(obj)], check=True, capture_output=True, text=True)
        dis = subprocess.run([OBJDUMP, "-d", "--mattr=+xcvalu,+xcvmac,+xcvmem", str(obj)],
                             text=True, capture_output=True, check=True).stdout
        mn = [m.group(1) for m in re.finditer(r"^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2} ){4}\s*(\S+)", dis, re.M)]
        cv = Counter(x for x in mn if x.startswith("cv."))
        res[tag] = {"instructions": len(mn), "cv": dict(cv),
                    "outside_subset": sorted(x for x in cv if not SUBSET.match(x)),
                    "mul": mn.count("mul")}
    return res


def main() -> int:
    cfg = ms.Config.parse(CFG)
    progs = []
    for k in KERNELS:
        for name in (k, f"{k}_db"):
            progs.append(analyse(name, cfg, kernel=True))
            print(f"  {name:10s} {progs[-1]['divides']} divides, {progs[-1]['divides_timed']} timed", flush=True)
    for a in APPS:
        progs.append(analyse(a, cfg, app=True))
        print(f"  {a:10s} {progs[-1]['divides']} divides, {progs[-1]['divides_timed']} timed", flush=True)
    xcv = {k: xcv_compile(k, cfg) for k in KERNELS}
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True,
                          capture_output=True).stdout.strip()
    rec = {"written_by": "designs/mempool-pulp/reports/paper/scripts/isa_delta.py",
           "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "commit": head,
           "config": CFG, "compiler": subprocess.run(["clang", "--version"], text=True,
                                                     capture_output=True).stdout.splitlines()[0],
           "untimed_functions": sorted(UNTIMED), "programs": progs, "xcv_kernels": xcv}
    out = PAPER / "data" / "isa_delta.json"
    out.write_text(json.dumps(rec, indent=1) + "\n")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
