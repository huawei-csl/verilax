"""Simulate the emitted `aes128_top`, cycle by cycle, and judge the trace against the clauses.

    model = build()                      verilate designs/aes/build/aes128_top.v once
    samples = simulate(model, drives)    one Drive in, one Sample out, per clock cycle
    trace = check_ports(drives, samples) every port, every cycle, against IO-*/AES-LAT-001

Three things live here and nothing else:

* **the model build.** Verilator compiles the Verilog `hdl/scripts/gen-rtl.sh`
  emitted — the file the gate's `verilog` and `elab` stages produced and every
  downstream stage reads — with `sim/aes_sim.cpp` as its `main`. The model goes
  under `designs/aes/build/regen-tests/` and is rebuilt when the hash of the
  Verilog, the driver, the flags or the verilator version changes. No verilator
  is a failure, never a skip: a skipped golden test is a green gate over a hole.

* **the port reference.** `PortReference` says what every output port must be in
  every cycle, computed from the *inputs alone* by reading the interface clauses
  at the port: IO-IN-001 (`in_ready = idle AND (NOT out_valid OR out_ready)`,
  busy for the ten cycles after an acceptance per DEF-REQ-001), IO-OUT-001 and
  AES-LAT-001 (`out_valid` from `t + 11` until the first cycle with `out_ready`
  high, inclusive), IO-BP-001 (nothing accepted while a result waits) and
  ARCH-RESET-001 (a reset edge leaves the block idle with no result). It knows
  nothing of `round`, `state` or `rkey`, and it reads no output of the design —
  so a design that is wrong about when to say ready is caught by the reference
  disagreeing, not excused by it following along.

* **the golden comparison.** Every result the reference expects is the golden
  model's ciphertext of the request accepted 11 cycles earlier (VER-GOLD-001),
  and `ct` must hold it unchanged for as long as `out_valid` is high
  (IO-OUT-001). The ciphertext comes from `aes_model.golden`, which reads
  nothing of the implementation (VER-MODEL-001).

Written by `scripts/ndf2rtl.py`'s clean-room regeneration of `aes` from
`designs/aes/ndf/` alone. Committed source, not a build artifact: nothing in the
flow regenerates this file, and `designs/aes/build/` is where generated files go.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import aes_model

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
BUILD = REPO / "designs" / "aes" / "build"
VERILOG = BUILD / "aes128_top.v"
DRIVER = HERE / "sim" / "aes_sim.cpp"
MODEL_DIR = BUILD / "regen-tests" / "obj"

TOP = "aes128_top"          # design.yaml rtl.top, the wrapper gen-rtl.sh writes
LATENCY = 11                # AES-LAT-001: L = 11 cycles
BUSY = LATENCY - 1          # DEF-REQ-001: busy for the ten cycles after an acceptance
MASK128 = (1 << 128) - 1

VERILATOR_FLAGS = ["--cc", "--exe", "--build", "-j", "0", "-Wno-fatal", "-Wno-lint",
                   "-Wno-style", "--top-module", TOP, "-O3"]


@dataclass(frozen=True)
class Drive:
    """The inputs of one cycle (IO-SIG-001): what the requester and consumer drive."""

    rst: int = 0
    in_valid: int = 0
    out_ready: int = 0
    key: int = 0
    pt: int = 0


@dataclass(frozen=True)
class Sample:
    """The outputs of one cycle, sampled before the edge that ends it."""

    in_ready: int
    out_valid: int
    ct: int


# ── The model ─────────────────────────────────────────────────────────────

def _fingerprint(verilator: str) -> str:
    h = hashlib.sha256()
    for part in (VERILOG.read_bytes(), DRIVER.read_bytes(), " ".join(VERILATOR_FLAGS).encode(),
                 subprocess.run([verilator, "--version"], check=True, text=True,
                                capture_output=True).stdout.encode()):
        h.update(hashlib.sha256(part).digest())
    return h.hexdigest()


def build() -> Path:
    """The verilated model of the emitted Verilog; rebuilt only when an input changed."""
    verilator = shutil.which("verilator")
    if verilator is None:
        raise RuntimeError("verilator is not on PATH — the golden tests cannot simulate the RTL")
    if not VERILOG.is_file():
        raise RuntimeError(f"{VERILOG.relative_to(REPO)} does not exist — "
                           "run hdl/scripts/gen-rtl.sh --design aes first")
    binary = MODEL_DIR / "aes_sim"
    stamp = MODEL_DIR / "fingerprint"
    want = _fingerprint(verilator)
    if binary.is_file() and stamp.is_file() and stamp.read_text().strip() == want:
        return binary
    if MODEL_DIR.exists():
        shutil.rmtree(MODEL_DIR)
    MODEL_DIR.mkdir(parents=True)
    proc = subprocess.run([verilator, *VERILATOR_FLAGS, "-Mdir", str(MODEL_DIR),
                           "-o", "aes_sim", str(VERILOG), str(DRIVER)],
                          text=True, capture_output=True)
    if proc.returncode != 0 or not binary.is_file():
        raise RuntimeError("verilator failed:\n" + (proc.stdout + proc.stderr)[-4000:])
    stamp.write_text(want + "\n")
    return binary


def simulate(binary: Path, drives: list[Drive]) -> list[Sample]:
    """Run `drives` through the model, one line per cycle, and return every cycle's outputs."""
    text = "".join(f"{d.rst} {d.in_valid} {d.out_ready} {d.key:032x} {d.pt:032x}\n"
                   for d in drives)
    proc = subprocess.run([str(binary)], input=text, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"aes_sim exited {proc.returncode}: {proc.stderr[-2000:]}")
    samples = []
    for line in proc.stdout.splitlines():
        ready, valid, ct = line.split()
        samples.append(Sample(int(ready), int(valid), int(ct, 16)))
    if len(samples) != len(drives):
        raise RuntimeError(f"aes_sim returned {len(samples)} cycles for {len(drives)} driven")
    return samples


# ── The port reference ────────────────────────────────────────────────────

@dataclass
class Request:
    """One accepted request and what became of it."""

    accepted: int                       # the cycle in which in_valid & in_ready
    key: int
    pt: int
    presented: int | None = None        # first cycle with out_valid high for it
    taken: int | None = None            # the cycle out_ready was high over it
    ct_seen: list[int] = field(default_factory=list)   # ct in cycles accepted+1 ..


@dataclass
class Trace:
    """What `check_ports` established, for the tests to assert on further."""

    requests: list[Request]
    acceptances: list[int]
    reset_edges: list[int]


class PortMismatch(AssertionError):
    pass


def check_ports(drives: list[Drive], samples: list[Sample], *, golden=aes_model.golden,
                record_ct: int = LATENCY, skip_first: int = 1) -> Trace:
    """Compare every output in every cycle with what the interface clauses require.

    The reference state is the clauses' own vocabulary: the last busy cycle of
    the request in progress (DEF-REQ-001), and the request whose result is due
    or waiting. Cycles before `skip_first` are not compared: before the first
    reset edge the block's state is undefined, which ARCH-RESET-001 allows.

    `record_ct` cycles of `ct` after each acceptance are kept on its Request, for
    VER-RES-001's round states; `ct` is otherwise only compared while
    `out_valid` is high, because IO-OUT-001 lets it hold any value elsewhere.
    """
    busy_until = -1                     # last cycle of the busy span, DEF-REQ-001
    due: Request | None = None          # the request whose result comes next
    requests: list[Request] = []
    acceptances: list[int] = []
    reset_edges: list[int] = []
    recording: list[Request] = []
    known = False                       # True once a reset edge has defined the state

    for t, (d, s) in enumerate(zip(drives, samples)):
        idle = t > busy_until
        presenting = due is not None and t >= due.accepted + LATENCY
        exp_out_valid = 1 if presenting else 0
        # IO-IN-001: in_ready = idle AND (NOT out_valid OR out_ready).
        exp_in_ready = 1 if (idle and (not presenting or d.out_ready)) else 0

        for req in list(recording):
            req.ct_seen.append(s.ct)
            if len(req.ct_seen) == record_ct:
                recording.remove(req)

        if known and t >= skip_first:
            where = f"cycle {t}"
            if s.out_valid != exp_out_valid:
                raise PortMismatch(f"{where}: out_valid is {s.out_valid}, the clauses say "
                                   f"{exp_out_valid} (IO-OUT-001, AES-LAT-001)")
            if s.in_ready != exp_in_ready:
                raise PortMismatch(f"{where}: in_ready is {s.in_ready}, the clauses say "
                                   f"{exp_in_ready} (IO-IN-001: idle={idle}, "
                                   f"out_valid={exp_out_valid}, out_ready={d.out_ready})")
            if presenting:
                want = golden(due.key, due.pt)
                if s.ct != want:
                    raise PortMismatch(
                        f"{where}: ct is {s.ct:032x}, golden(key={due.key:032x}, "
                        f"pt={due.pt:032x}) is {want:032x} — the request accepted in cycle "
                        f"{due.accepted} (VER-GOLD-001, IO-OUT-001)")
                if due.presented is None:
                    due.presented = t

        if d.rst:
            # ARCH-RESET-001: the edge leaves the block idle with no result, and a
            # block in progress produces none. Q-004: no stimulus here offers a
            # request or takes a result in a reset cycle, so neither is judged.
            assert not d.in_valid, "stimulus defect: in_valid high in a reset cycle (Q-004)"
            busy_until = t
            due = None
            recording.clear()
            reset_edges.append(t)
            known = True
            continue
        if not known:
            continue

        accept = d.in_valid and exp_in_ready
        take = presenting and d.out_ready
        if take:
            due.taken = t
            due = None
        if accept:
            req = Request(accepted=t, key=d.key, pt=d.pt)
            requests.append(req)
            acceptances.append(t)
            recording.append(req)
            busy_until = t + BUSY
            due = req
    return Trace(requests=requests, acceptances=acceptances, reset_edges=reset_edges)


# ── Stimulus helpers ──────────────────────────────────────────────────────

def reset_cycles(n: int = 1) -> list[Drive]:
    """`n` cycles of `rst` with nothing offered; one is sufficient (IO-SIG-001)."""
    return [Drive(rst=1) for _ in range(n)]


def back_to_back(pairs: list[tuple[int, int]], *, tail: int = LATENCY + 2) -> list[Drive]:
    """A reset, then every (key, pt) offered with in_valid and out_ready held high.

    Each request is held on the ports until the cycle it is accepted, as a
    requester following the handshake would: the drive for the next cycle is
    not known in advance, so the stimulus is produced by a requester that waits
    for an acceptance, which with out_ready high is every eleventh cycle
    (CON-RATE-001). The waiting cycles are part of the stimulus and are counted
    from the clauses, not from the design's in_ready: the port check then
    confirms the design agrees.
    """
    drives = reset_cycles()
    for i, (key, pt) in enumerate(pairs):
        # Accepted in the cycle its predecessor's result is taken, so it is
        # offered for LATENCY cycles (1 for the first, right after reset).
        hold = 1 if i == 0 else LATENCY
        drives += [Drive(in_valid=1, out_ready=1, key=key, pt=pt)] * hold
    drives += [Drive(out_ready=1)] * tail
    return drives
