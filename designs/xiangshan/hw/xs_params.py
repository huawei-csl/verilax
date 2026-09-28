"""The configuration of record, read out of the vendored Chisel at the pin.

This module is the **code side of the NDF-to-RTL gate**. It holds no parameter
values of its own: every constant below is *parsed*, at import time, out of
`designs/xiangshan/hw/xiangshan/` — the OpenXiangShan submodule pinned at
`a355c552` ([[CFG-PIN-001]]). `designs/xiangshan/tests/data/ndf_rtl_surface.yaml`
then compares each one against the clause that states it, and
`scripts/flow.sh`'s `params` stage runs that comparison.

**Why a parser rather than a table.** A hand-written table of these numbers
would be a second authority beside the clauses and the source — the exact thing
`designs/xiangshan/ndf/README.md` and the surface map both forbid. Transcribing
them would also make the gate vacuous: it would compare two copies of one
reading, and agree forever, including after a pin move that changed the design.
Parsing means the gate reads the Chisel every time it runs, so a pin move that
moves a parameter turns a row red instead of going unnoticed ([[Q-003]] is the
gap this does NOT close: reading a configuration is still not reading an
elaboration).

**Two families, because the tree states two columns.**

    MINIMAL_*   what `MinimalConfig` sets or inherits — the configuration of
                record, and what every sizing clause in `20-behavior/` states
    DEFAULT_*   the case-class default the same parameter carries before any
                configuration overrides it — `CFG-DIVERGE-001`'s second column

A parameter appears in both families when the tree states both. Where the two
are equal that is a fact about the configuration, not a bug in this file.

**What this does not attempt.** It reads *configuration*, not *elaboration*: the
composition's precedence rule is applied by hand where it matters (see
`MINIMAL_DCACHE_TOTAL_KB`) rather than by evaluating cde, and no structure here
is read out of a netlist. `Q-001` and `Q-003` are what that costs, and they say
so; this module deliberately does not paper over either.

Failure is loud on purpose. A missing submodule makes the constants absent and
the surface test skip with a reason; a *present* tree whose anchors have moved
raises, because a parser that silently returned nothing would turn every row
into `no-implementation` and read as "unimplemented" rather than "the pin moved".
"""
from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
XS = HERE / "xiangshan"

#: The pin every path below is read at. Stated once, here and in CFG-PIN-001.
PIN = "a355c5525a87981a89f50020ef4ddba8a29884df"

#: False in a clone that has not initialised the submodule. The surface test
#: skips on it rather than reporting every row as unimplemented.
AVAILABLE = (XS / "src" / "main" / "scala" / "top" / "Configs.scala").is_file()


class ChiselDrift(RuntimeError):
    """An anchor this module reads by is no longer where it was at the pin.

    Raised rather than returned, because the alternative — a constant quietly
    going missing — is reported by the surface map as `no-implementation`, which
    claims something different and much less alarming than what has happened.
    """


# ------------------------------------------------------------------ reading

def _read(rel: str) -> str:
    path = XS / rel
    if not path.is_file():
        raise ChiselDrift(f"{rel} is not in the vendored tree at {PIN[:8]}")
    return path.read_text(encoding="utf-8", errors="replace")


def _span(text: str, opener: str, what: str) -> str:
    """The parenthesised body that `opener` starts, balanced.

    Scala nests these parameter blocks several deep and the same key name —
    `nSets`, `numEntries`, `Size` — appears in more than one of them, so a flat
    regex over the file reads the wrong one. Every scoped lookup goes through
    here so that "the `numEntries` of `intPreg`" is what gets asked.
    """
    start = text.find(opener)
    if start < 0:
        raise ChiselDrift(f"{what}: no {opener!r} at {PIN[:8]}")
    depth, i = 0, text.index("(", start)
    for j in range(i, len(text)):
        if text[j] == "(":
            depth += 1
        elif text[j] == ")":
            depth -= 1
            if depth == 0:
                return text[i + 1:j]
    raise ChiselDrift(f"{what}: unbalanced parentheses after {opener!r}")


def _span_after(text: str, anchor: str, then: str, what: str) -> str:
    """`_span`, but balancing the parentheses that follow `then`, not `anchor`.

    Two constructs here put a parenthesis between the name and the body that is
    wanted: `class MinimalConfig(n: Int = 1) extends Config(...)` and
    `new BaseConfig(n).alter((site, here, up) => {...})`. Balancing from the
    first parenthesis after the name returns the constructor argument list, and
    every key looked up inside it then reads as missing — which is a drift error
    about a file that has not drifted.
    """
    start = text.find(anchor)
    if start < 0:
        raise ChiselDrift(f"{what}: no {anchor!r} at {PIN[:8]}")
    return _span(text[start:], then, what)


def _case_class(text: str, name: str, what: str) -> str:
    """The parameter list of `case class <name>(...)`, balanced.

    Every `DEFAULT_*` below is scoped through this rather than searched for in
    the whole file, because a file holds more than one parameter class and the
    keys repeat across them. `coupledL2/L2Param.scala` is the case that proved
    it: `L1Param` declares `sets`/`ways` thirty lines above `L2Param`, so an
    unscoped read of "the L2's sets and ways" returned 32 x 8 and made the L2
    capacity 16 KiB instead of 32. It agreed with nothing and failed loudly, but
    a collision whose two values happened to be equal would have agreed with
    everything and failed never.
    """
    return _span(text, f"case class {name}", f"{what} ({name})")


def _int(text: str, key: str, what: str) -> int:
    """`key = <int>` — the assignment form a configuration override uses."""
    found = re.search(rf"\b{re.escape(key)}\s*=\s*(\d+)\b", text)
    if not found:
        raise ChiselDrift(f"{what}: no `{key} = <int>` at {PIN[:8]}")
    return int(found.group(1))


def _default(text: str, key: str, what: str) -> int:
    """`key: Int = <int>` — the declaration form a case-class default uses."""
    found = re.search(rf"\b{re.escape(key)}\s*:\s*Int\s*=\s*(\d+)\b", text)
    if not found:
        raise ChiselDrift(f"{what}: no `{key}: Int = <int>` at {PIN[:8]}")
    return int(found.group(1))


def _kb(size: str, what: str) -> int:
    """`"128KB"` / `"4MB"` -> KiB. The size strings the cache configs take."""
    found = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([KM])B", size.strip().upper())
    if not found:
        raise ChiselDrift(f"{what}: {size!r} is not a cache size string")
    return int(float(found.group(1)) * (1 if found.group(2) == "K" else 1024))


# ------------------------------------------------------------- the sources

if AVAILABLE:
    _CONFIGS = _read("src/main/scala/top/Configs.scala")
    _PARAMS = _read("src/main/scala/xiangshan/Parameters.scala")
    _FRONTEND = _read("src/main/scala/xiangshan/frontend/FrontendParameters.scala")
    _ICACHE = _read("src/main/scala/xiangshan/frontend/icache/Parameters.scala")
    _FTQ = _read("src/main/scala/xiangshan/frontend/ftq/FtqParameters.scala")
    _IBUF = _read("src/main/scala/xiangshan/frontend/ibuffer/Parameters.scala")
    _DCACHE = _read("src/main/scala/xiangshan/cache/dcache/DCacheWrapper.scala")
    _L2 = _read("XSCache/src/main/scala/coupledL2/L2Param.scala")

    # `class MinimalConfig(n: Int = 1) extends Config(...)` — the whole
    # composition, balanced, so that a key read below cannot come from the
    # DefaultConfig that sits further down the same file.
    _MIN = _span_after(_CONFIGS, "class MinimalConfig", "extends Config", "MinimalConfig")
    # ...and the `alter` block inside it, which is where the core parameters are
    # set. Kept separate from _MIN because the cache helpers sit OUTSIDE it and
    # override it — CFG-PREC-001 and Q-001 are that distinction.
    _MIN_ALTER = _span_after(_MIN, "new BaseConfig", ".alter", "MinimalConfig alter block")
    _DEFAULT_CFG = _span_after(_CONFIGS, "class DefaultConfig", "extends Config", "DefaultConfig")

    # ----------------------------------------------- the line size, shared
    # 64 bytes, and every capacity below is computed with it rather than with a
    # literal, so a line-size change moves all of them together.
    _ICACHE_P = _case_class(_ICACHE, "ICacheParameters", "icache defaults")
    _DCACHE_P = _case_class(_DCACHE, "DCacheParameters", "dcache defaults")
    _L2_P = _case_class(_L2, "L2Param", "L2 defaults")
    _FTQ_P = _case_class(_FTQ, "FtqParameters", "ftq defaults")
    _IBUF_P = _case_class(_IBUF, "IBufferParameters", "ibuffer defaults")
    _FRONTEND_P = _case_class(_FRONTEND, "FrontendParameters", "frontend defaults")
    _CORE_P = _case_class(_PARAMS, "XSCoreParameters", "core defaults")

    _LINE_BYTES = _default(_ICACHE_P, "blockBytes", "ICacheParameters.blockBytes")

    # ------------------------------------------- MinimalConfig — the record
    MINIMAL_DECODE_WIDTH = _int(_MIN_ALTER, "DecodeWidth", "MinimalConfig")
    MINIMAL_RENAME_WIDTH = _int(_MIN_ALTER, "RenameWidth", "MinimalConfig")
    MINIMAL_ROB_COMMIT_WIDTH = _int(_MIN_ALTER, "RobCommitWidth", "MinimalConfig")
    MINIMAL_ROB_SIZE = _int(_MIN_ALTER, "RobSize", "MinimalConfig")
    MINIMAL_RAB_SIZE = _int(_MIN_ALTER, "RabSize", "MinimalConfig")
    MINIMAL_ISSUE_QUEUE_SIZE = _int(_MIN_ALTER, "IssueQueueSize", "MinimalConfig")
    MINIMAL_ISSUE_QUEUE_COMP_ENTRY_SIZE = _int(
        _MIN_ALTER, "IssueQueueCompEntrySize", "MinimalConfig")
    MINIMAL_VIRTUAL_LOAD_QUEUE_SIZE = _int(
        _MIN_ALTER, "VirtualLoadQueueSize", "MinimalConfig")
    MINIMAL_LOAD_QUEUE_RAR_SIZE = _int(_MIN_ALTER, "LoadQueueRARSize", "MinimalConfig")
    MINIMAL_LOAD_QUEUE_RAW_SIZE = _int(_MIN_ALTER, "LoadQueueRAWSize", "MinimalConfig")
    MINIMAL_STORE_BUFFER_SIZE = _int(_MIN_ALTER, "StoreBufferSize", "MinimalConfig")
    MINIMAL_STORE_BUFFER_THRESHOLD = _int(
        _MIN_ALTER, "StoreBufferThreshold", "MinimalConfig")

    # `StoreQueueSize` is not a parameter — Parameters.scala defines it as a
    # product, and MEM-SQ-001 states the product. Computing it here rather than
    # reading a literal is what makes the clause and the code the same claim.
    MINIMAL_STORE_QUEUE_SIZE = (
        _int(_MIN_ALTER, "StoreQueuePhysicalSize", "MinimalConfig")
        * _int(_MIN_ALTER, "StoreQueueMultiple", "MinimalConfig"))

    # The five physical register files, each inside its own parameter block.
    MINIMAL_INT_PHYS_REGS = _int(
        _span(_MIN_ALTER, "intPreg = IntPregParams", "MinimalConfig intPreg"),
        "numEntries", "MinimalConfig intPreg")
    MINIMAL_FP_PHYS_REGS = _int(
        _span(_MIN_ALTER, "fpPreg = FpPregParams", "MinimalConfig fpPreg"),
        "numEntries", "MinimalConfig fpPreg")
    MINIMAL_VF_PHYS_REGS = _int(
        _span(_MIN_ALTER, "vfPreg = VfPregParams", "MinimalConfig vfPreg"),
        "numEntries", "MinimalConfig vfPreg")

    _MIN_FRONTEND = _span(_MIN_ALTER, "frontendParameters = FrontendParameters",
                          "MinimalConfig frontend")
    MINIMAL_FETCH_BLOCK_SIZE = _int(_MIN_FRONTEND, "FetchBlockSize", "MinimalConfig")
    MINIMAL_FTQ_SIZE = _int(
        _span(_MIN_FRONTEND, "ftqParameters = FtqParameters", "MinimalConfig ftq"),
        "FtqSize", "MinimalConfig ftq")
    MINIMAL_IBUFFER_SIZE = _int(
        _span(_MIN_FRONTEND, "ibufferParameters = IBufferParameters",
              "MinimalConfig ibuffer"),
        "Size", "MinimalConfig ibuffer")

    # The instruction cache overrides ONLY its set count; ways and line size are
    # inherited, so the capacity is a product across two files. FE-ICACHE-001
    # states it that way and this computes it that way.
    MINIMAL_ICACHE_TOTAL_KB = (
        _int(_span(_MIN_FRONTEND, "icacheParameters = ICacheParameters",
                   "MinimalConfig icache"), "nSets", "MinimalConfig icache")
        * _default(_ICACHE_P, "nWays", "ICacheParameters.nWays")
        * _LINE_BYTES // 1024)

    # The first TLB block; MEM-TLB-001 states that all six carry the same width.
    MINIMAL_TLB_WAYS = _int(
        _span(_MIN_ALTER, "itlbParameters = TLBParameters", "MinimalConfig itlb"),
        "NWays", "MinimalConfig itlb")

    # ---- the three caches set OUTSIDE the alter block, by helper ----
    #
    # These are read from `_MIN` and not `_MIN_ALTER` on purpose, and the D-cache
    # is the reason: MinimalConfig sets `dcacheParametersOpt` in BOTH places, to
    # different geometries, and cde's `++` gives the helper precedence over the
    # alter block (CFG-PREC-001). The capacity agrees either way, which is why
    # MEM-DC-001 can state it and MEM-DC-002 cannot state the geometry — Q-001.
    # Reading the HELPER here is reading the term that wins.
    MINIMAL_DCACHE_TOTAL_KB = int(
        re.search(r"WithNKBL1D\(\s*(\d+)", _MIN).group(1))
    MINIMAL_L2_TOTAL_KB = _kb(
        re.search(r'L2CacheConfig\(\s*"([^"]+)"', _MIN).group(1), "MinimalConfig L2")
    MINIMAL_LLC_TOTAL_KB = _kb(
        re.search(r'OpenLLCConfig\(\s*"([^"]+)"', _MIN).group(1), "MinimalConfig LLC")

    # ------------------------------------ DefaultConfig and the case-class
    # defaults. CFG-DIVERGE-001's second column, and the two rows of it that are
    # weaker than the rest: the caches are never taken from their case-class
    # defaults by any configuration, so DEFAULT_*CACHE* below is what a reading
    # of the parameter file yields and NOT what DefaultConfig elaborates. The
    # tree says so in that clause; the names here carry the same distinction by
    # keeping DefaultConfig's own cache sizes under DEFAULT_CFG_*.
    DEFAULT_DECODE_WIDTH = _default(_CORE_P, "DecodeWidth", "XSCoreParameters")
    DEFAULT_RENAME_WIDTH = _default(_CORE_P, "RenameWidth", "XSCoreParameters")
    DEFAULT_ROB_SIZE = _default(_CORE_P, "RobSize", "XSCoreParameters")
    DEFAULT_RAB_SIZE = _default(_CORE_P, "RabSize", "XSCoreParameters")
    DEFAULT_ISSUE_QUEUE_SIZE = _default(_CORE_P, "IssueQueueSize", "XSCoreParameters")
    DEFAULT_VIRTUAL_LOAD_QUEUE_SIZE = _default(
        _PARAMS, "VirtualLoadQueueSize", "XSCoreParameters")
    DEFAULT_LOAD_QUEUE_RAR_SIZE = _default(
        _PARAMS, "LoadQueueRARSize", "XSCoreParameters")
    DEFAULT_STORE_BUFFER_SIZE = _default(_CORE_P, "StoreBufferSize", "XSCoreParameters")
    DEFAULT_STORE_BUFFER_THRESHOLD = _default(
        _PARAMS, "StoreBufferThreshold", "XSCoreParameters")
    DEFAULT_STORE_QUEUE_SIZE = (
        _default(_CORE_P, "StoreQueuePhysicalSize", "XSCoreParameters")
        * _default(_CORE_P, "StoreQueueMultiple", "XSCoreParameters"))
    DEFAULT_INT_PHYS_REGS = _int(
        _span(_CORE_P, "intPreg: PregParams = IntPregParams", "XSCoreParameters intPreg"),
        "numEntries", "XSCoreParameters intPreg")
    DEFAULT_FP_PHYS_REGS = _int(
        _span(_CORE_P, "fpPreg: PregParams = FpPregParams", "XSCoreParameters fpPreg"),
        "numEntries", "XSCoreParameters fpPreg")
    DEFAULT_VF_PHYS_REGS = _int(
        _span(_CORE_P, "vfPreg: VfPregParams = VfPregParams", "XSCoreParameters vfPreg"),
        "numEntries", "XSCoreParameters vfPreg")
    DEFAULT_FETCH_BLOCK_SIZE = _default(
        _FRONTEND, "FetchBlockSize", "FrontendParameters")
    DEFAULT_FTQ_SIZE = _default(_FTQ_P, "FtqSize", "FtqParameters")
    DEFAULT_IBUFFER_SIZE = _default(_IBUF_P, "Size", "IBufferParameters")
    DEFAULT_TLB_WAYS = _int(
        _span(_CORE_P, "itlbParameters: TLBParameters = TLBParameters",
              "XSCoreParameters itlb"),
        "NWays", "XSCoreParameters itlb")
    DEFAULT_ICACHE_TOTAL_KB = (
        _default(_ICACHE_P, "nSets", "ICacheParameters.nSets")
        * _default(_ICACHE_P, "nWays", "ICacheParameters.nWays")
        * _LINE_BYTES // 1024)
    DEFAULT_DCACHE_TOTAL_KB = (
        _default(_DCACHE_P, "nSets", "DCacheParameters.nSets")
        * _default(_DCACHE_P, "nWays", "DCacheParameters.nWays")
        * _LINE_BYTES // 1024)
    DEFAULT_L2_TOTAL_KB = (
        _default(_L2_P, "sets", "L2Param.sets")
        * _default(_L2_P, "ways", "L2Param.ways")
        * _LINE_BYTES // 1024)

    # What DefaultConfig actually composes for the three caches — the third set
    # of numbers CFG-DIVERGE-001 mentions and does not tabulate, and what the
    # PRM-* explore ranges are read against.
    DEFAULT_CFG_DCACHE_TOTAL_KB = int(
        re.search(r"WithNKBL1D\(\s*(\d+)", _DEFAULT_CFG).group(1))
    DEFAULT_CFG_L2_TOTAL_KB = _kb(
        re.search(r'L2CacheConfig\(\s*"([^"]+)"', _DEFAULT_CFG).group(1),
        "DefaultConfig L2")
    DEFAULT_CFG_LLC_TOTAL_KB = _kb(
        re.search(r'OpenLLCConfig\(\s*"([^"]+)"', _DEFAULT_CFG).group(1),
        "DefaultConfig LLC")

    # ------------------------------------------------------ the ISA surface
    XLEN = _default(_CORE_P, "XLEN", "XSCoreParameters")
    VLEN = _default(_CORE_P, "VLEN", "XSCoreParameters")
    ELEN = _default(_CORE_P, "ELEN", "XSCoreParameters")


if __name__ == "__main__":  # pragma: no cover - a reading aid, not a gate
    if not AVAILABLE:
        raise SystemExit(f"submodule not initialised: {XS}")
    for name, value in sorted(globals().items()):
        if re.fullmatch(r"[A-Z][A-Z0-9_]*", name) and isinstance(value, int):
            print(f"{name:<38} {value}")
