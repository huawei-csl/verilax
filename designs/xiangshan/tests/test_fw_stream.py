"""The benchmark this design's one number was measured on, held against the clause.

CON-IPC-001 states 1.389 instructions per cycle over CoreMark. CON-SAME-001 is
the precondition that makes such a figure comparable at all: the cores being
compared must have executed the *same instructions*, demonstrated rather than
assumed. The campaign demonstrated it statically — the five CoreMark translation
units compile to byte-identical objects across boards, 2,819 instructions — and
until the firmware was vendored here, that was a fact this repository could only
cite.

It is now a fact this repository reproduces. `designs/xiangshan/fw/coremark/` is
the port the measurement used, the `fw` stage builds it, and this file counts
what came out and holds it against the number CON-SAME-001 states.

**The count is read out of the clause, not written here.** Same rule as the
surface map: a transcribed 2819 would be a second authority beside the clause,
and would agree with itself after the clause had moved.

What this does NOT establish: that the design executes them. Nothing here runs
the program — `rtlsim` and `conform-rtl` are `unserved` for exactly that reason
(Q-003), and VER-SAME-001 records this as the *static* half of a criterion whose
runtime half was met elsewhere.

Skipped rather than failed when the objects are absent: `fw` runs after `unit`
in the flow, so in a fresh checkout there is nothing to count yet.
"""
from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
DESIGN = HERE.parent
SCRIPT = REPO_ROOT / "scripts" / "ndf_surface.py"

SPEC = importlib.util.spec_from_file_location("ndf_surface", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
SURFACE = importlib.util.module_from_spec(SPEC)
sys.modules.setdefault(SPEC.name, SURFACE)
SPEC.loader.exec_module(SURFACE)

CLAUSES = SURFACE.load_clauses(DESIGN / "ndf")
FW_OUT = DESIGN / "build" / "fw" / "coremark"

#: The five EEMBC translation units the identity claim is about. The port and
#: the board glue are deliberately NOT here: they differ per board by
#: construction, and they sit outside the timed region.
UNITS = ("core_main", "core_list_join", "core_matrix", "core_state", "core_util")

#: An objdump disassembly line: `   1a:\t<encoding>\t<mnemonic>`.
ENCODED = re.compile(r"^\s+[0-9a-f]+:\s", re.M)

OBJDUMP = f"{__import__('os').environ.get('CROSS', 'riscv-none-elf-')}objdump"


def _objects() -> list[Path]:
    return [FW_OUT / f"cm_{unit}.o" for unit in UNITS]


pytestmark = pytest.mark.skipif(
    not all(o.is_file() for o in _objects()) or shutil.which(OBJDUMP) is None,
    reason=(f"no built CoreMark objects under {FW_OUT.relative_to(REPO_ROOT)} "
            f"(or no {OBJDUMP}) — run scripts/flow.sh --design xiangshan --to fw"),
)


def _instructions(obj: Path) -> int:
    done = subprocess.run([OBJDUMP, "-d", str(obj)],
                          capture_output=True, text=True, check=True)
    return len(ENCODED.findall(done.stdout))


def test_the_timed_region_is_the_instruction_count_con_same_001_states() -> None:
    """2,819 encodings across five units — the campaign's static witness, rebuilt.

    A mismatch here means the benchmark this repository builds is not the one the
    measurement was taken on, which invalidates CON-IPC-001's comparability
    rather than merely this test. The likely causes, in order: a compiler version
    change, a flag change in the Makefile (`-O2`, `-fno-tree-vectorize` and
    `-march` are all load-bearing), or a different CoreMark source.
    """
    clause = CLAUSES["CON-SAME-001"]
    stated = SURFACE.extract(clause, {"block": {"row": "established", "nth": 0}})
    counted = {obj.name: _instructions(obj) for obj in _objects()}
    total = sum(counted.values())
    assert total == stated, (
        f"CON-SAME-001 ({clause.path}) states {stated} instructions across the "
        f"five CoreMark translation units; this build has {total}: {counted}. "
        f"The flags are the first thing to check — designs/xiangshan/fw/coremark/"
        f"Makefile keeps -O2, -fno-tree-vectorize and -march=rv64gc for this "
        f"reason."
    )


def test_every_unit_contributed_instructions() -> None:
    """No unit may count zero, because a vacuous check is how this went wrong once.

    The campaign's first attempt at the identity check compared `objcopy
    --only-section=.text` output and reported five identical files. It was
    comparing five EMPTY ones: the port builds with `-ffunction-sections`, so
    there is no `.text` section to extract. Two empty extractions compare equal,
    and the check was green and meaningless.

    CON-SAME-001 carries that as a normative requirement — a re-run must confirm
    the compared instruction count is non-zero — so it is asserted here per unit
    rather than only in the total, where four zeros could hide behind one large
    count.
    """
    for obj in _objects():
        assert _instructions(obj) > 0, (
            f"{obj.name} disassembles to no instructions — the check is vacuous, "
            f"which is precisely what CON-SAME-001 warns a re-run about"
        )
