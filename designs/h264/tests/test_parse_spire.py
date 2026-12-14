"""The parser's Spire blocks: VER-CODES-001, VER-HIER-001, and the bit reader.

Each runs under Spire's own interpreter (Spire needs a venv of its own,
toolchains/README.md) and is skipped, with its reason, when Spire is not
installed at its pin:

- codes_check.py proves the three table decoders equal to circuits written from
  their clauses' tables, and holds the Exp-Golomb and level decoders to the
  golden model's functions (VER-CODES-001);
- bitreader_sim.py holds the bit reader to the model's view of the RBSP, on a
  synthetic stream and, when fetched, an archive one;
- spire_hier_eq.sh proves the front (h264_nal feeding h264_bitreader, two
  modules) equal to its flat emission from reset (VER-HIER-001).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from test_nal_spire import ARCHIVE, TOOL, _spire_ready, framing_stream

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def _yosys() -> str:
    env = REPO / "hdl" / "scripts" / "local.env"
    if os.environ.get("YOSYS_EXE"):
        return os.environ["YOSYS_EXE"]
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("export YOSYS_EXE="):
                return line.split("=", 1)[1].strip()
    return "yosys"


@pytest.fixture(scope="module", autouse=True)
def spire():
    why = _spire_ready()
    if why:
        pytest.skip(f"Spire is not installed at its pin: {why}")


def _run(*args, timeout=1800):
    return subprocess.run([str(TOOL), "python", *map(str, args)], capture_output=True, text=True,
                          timeout=timeout)


def test_the_code_decoders_against_their_tables(tmp_path):
    done = _run(HERE / "codes_check.py", _yosys(), tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.count("PROVEN equal to the table of its clause") == 3
    assert ", 0 differ" in done.stdout and done.stdout.count("differ") == 2


def test_the_bit_reader_against_the_models_rbsp(tmp_path):
    streams = [tmp_path / "framing.264"]
    streams[0].write_bytes(framing_stream())
    if (ARCHIVE / "x264foreman_qcif1-5.264").exists():
        streams.append(ARCHIVE / "x264foreman_qcif1-5.264")
    done = _run(HERE / "bitreader_sim.py", 1, *streams)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.count("0 errors") == len(streams)


def test_the_fronts_hierarchy_equals_its_flat_emission(tmp_path):
    done = subprocess.run([str(REPO / "hdl" / "scripts" / "spire_hier_eq.sh"),
                           "--root", str(HERE.parent / "hw-spire"),
                           "--entry", str(HERE.parent / "hw-spire" / "front.py"),
                           "--module", "Front", "--top", "h264_front", "--reset", "sync",
                           "--out", str(tmp_path)], capture_output=True, text=True, timeout=1800)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "(3 modules) is equivalent to the flat one" in done.stdout
