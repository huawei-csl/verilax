"""The parser's Spire blocks: VER-CODES-001, VER-HIER-001, and the bit reader.

Each runs under Spire's own interpreter (Spire needs a venv of its own,
toolchains/README.md) and is skipped, with its reason, when Spire is not
installed at its pin:

- codes_check.py proves the three table decoders equal to circuits written from
  their clauses' tables, and holds the Exp-Golomb and level decoders to the
  golden model's functions (VER-CODES-001);
- bitreader_sim.py holds the bit reader to the model's view of the RBSP, on a
  synthetic stream and, when fetched, an archive one;
- ps_sim.py holds the parameter-set sequencer, behind the front and
  h264_expg, to the model's parse_sps / parse_pps on generated units that end
  at every read, usable, unusable or skipped (ARCH-PS-002);
- sh_sim.py holds the slice-header sequencer to the model's
  read_slice_header on generated headers refused at every read, and on corpus
  streams decoded by the model alongside (ARCH-SH-001);
- blk_sim.py holds the residual block reader to the model's read_block on
  generated blocks, corrupted and cut short among them, and on the blocks of
  corpus slices; spire_hier_eq.sh proves its hierarchy (h264_blk and its four
  decoders) equal to its flat emission (ARCH-BLK-001);
- sd_sim.py holds the slice-data sequencer, inside the parser, to what the
  model reads of each slice's data as it decodes random streams (slices
  corrupted among them) and corpus streams; spire_hier_eq.sh proves its
  hierarchy (h264_sd, h264_blk and its four decoders) equal to its flat
  emission (ARCH-SD-001);
- spire_hier_eq.sh proves the parser as written (h264_parse: the front, with
  h264_nal and h264_bitreader, h264_expg, h264_ps, h264_sh and h264_sd with
  its block reader) equal to its flat emission from reset (VER-HIER-001).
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


def test_the_parameter_set_sequencer_against_the_model():
    streams = [ARCHIVE / "x264foreman_qcif1-5.264"]
    done = _run(HERE / "ps_sim.py", 1, 1500, *(s for s in streams if s.exists()))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout


def test_the_slice_header_sequencer_against_the_model():
    done = _run(HERE / "sh_sim.py", 2, 3000, "refs-3x2", "column-1x6", "slices-4x3")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout


def test_the_block_reader_against_the_model():
    done = _run(HERE / "blk_sim.py", 1, 1500, "dense-4x4", "intra-6x4", "lowqp-5x4")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout


def test_the_block_readers_hierarchy_equals_its_flat_emission(tmp_path):
    done = subprocess.run([str(REPO / "hdl" / "scripts" / "spire_hier_eq.sh"),
                           "--root", str(HERE.parent / "hw-spire"),
                           "--entry", str(HERE.parent / "hw-spire" / "blk.py"),
                           "--module", "Block", "--top", "h264_blk", "--reset", "sync",
                           "--out", str(tmp_path)], capture_output=True, text=True, timeout=1800)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "(5 modules) is equivalent to the flat one" in done.stdout


def test_the_slice_data_sequencer_against_the_model():
    # seed 3's 40 random streams aim every fault at its read (sd_sim.py); the two
    # corpus streams add whole P pictures with intra macroblocks among them
    done = _run(HERE / "sd_sim.py", 3, 40, "tiny-1x1", "wrap-2x2", timeout=3600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "0 errors, 0 outcomes not reached" in done.stdout


def test_the_slice_data_sequencers_hierarchy_equals_its_flat_emission(tmp_path):
    done = subprocess.run([str(REPO / "hdl" / "scripts" / "spire_hier_eq.sh"),
                           "--root", str(HERE.parent / "hw-spire"),
                           "--entry", str(HERE.parent / "hw-spire" / "sd.py"),
                           "--module", "SliceData", "--top", "h264_sd", "--reset", "sync",
                           "--out", str(tmp_path)], capture_output=True, text=True, timeout=1800)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "(6 modules) is equivalent to the flat one" in done.stdout


def test_the_parsers_hierarchy_equals_its_flat_emission(tmp_path):
    done = subprocess.run([str(REPO / "hdl" / "scripts" / "spire_hier_eq.sh"),
                           "--root", str(HERE.parent / "hw-spire"),
                           "--entry", str(HERE.parent / "hw-spire" / "parse.py"),
                           "--module", "Parse", "--top", "h264_parse", "--reset", "sync",
                           "--out", str(tmp_path)], capture_output=True, text=True, timeout=1800)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "(14 modules) is equivalent to the flat one" in done.stdout
