"""What a DiffTest run log is judged to say, held to the exit codes `emu.sh run` promises.

`designs/xiangshan/hw/sim/emu.sh classify` is the one reading of an `emu` log
that `conform-rtl` and `isa` share (TODO #120i): good trap, bad trap or divergence,
cycle limit, or a model that died. The emu build behind it is 45 GiB and runs
after GDS, so the reading is proven here on logs shaped like upstream's — the
lines are `difftest/src/test/csrc/emu/emu.cpp`'s, colour escapes included.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

EMU_SH = Path(__file__).resolve().parents[1] / "hw" / "sim" / "emu.sh"

GREEN, RED, YELLOW, RESET = "\x1b[1;32m", "\x1b[1;31m", "\x1b[1;33m", "\x1b[0m"


@pytest.mark.parametrize(
    ("body", "verdict", "code"),
    [
        (f"Core 0: {GREEN}HIT GOOD TRAP at pc = 0x80001234\n{RESET}"
         "instrCnt = 333,603, cycleCnt = 239,295, IPC = 1.394\n", "good", 0),
        (f"Core 0: {RED}HIT BAD TRAP at pc = 0x80001234\n{RESET}", "bad", 1),
        # A divergence: DiffTest reports the mismatch, then the trap code is ABORT.
        ("pc different at pc = 0x0080000104, right = 0x0080000108, wrong = 0x008000010c\n"
         f"Core 0: {RED}ABORT at pc = 0x80000104\n{RESET}", "bad", 1),
        (f"Core 0: {YELLOW}EXCEEDING CYCLE/INSTR LIMIT at pc = 0x80000400\n{RESET}", "limit", 2),
        ("Segmentation fault (core dumped)\n", "died", 3),
        ("", "died", 3),
    ],
)
def test_classify(tmp_path: Path, body: str, verdict: str, code: int) -> None:
    log = tmp_path / "run.log"
    log.write_text(body)
    r = subprocess.run([str(EMU_SH), "classify", str(log)], capture_output=True, text=True)
    assert (r.stdout.strip(), r.returncode) == (verdict, code)


def test_absent_log_is_a_dead_model(tmp_path: Path) -> None:
    r = subprocess.run([str(EMU_SH), "classify", str(tmp_path / "nope.log")],
                       capture_output=True, text=True)
    assert (r.stdout.strip(), r.returncode) == ("died", 3)
