"""The residual block reader (hw-spire/blk.py, ARCH-BLK-001) held to the golden model.

Run under Spire's interpreter (test_parse_spire.py does). It drives a bench of
the front (h264_nal, h264_bitreader) and `h264_blk` with its four decoders.
The bench consumes the bits between blocks itself; for each block it starts
the reader at the bit the model's `read_block` starts at, with the same nC and
count, and holds it to what the model returns:

- a block the model reads: the coefficients the tokens name equal to the
  model's list (every other position 0), `done` with its TotalCoeff, and the
  bits consumed equal to the model's;
- one it refuses: one pulse on `err_valid` with the model's class, after
  which the bench drops the unit.

Two sources of blocks:

- generated units: blocks of random nC, count and coefficients written with
  the generator's `write_block`, junk bits between them, now and then a block
  with a bit flipped or a run of random bits, and some units cut short anywhere;
- the corpus streams of `h264_corpus`: blocks of 40 of each stream's slices
  (12 a slice, drawn at random) at the bit the model reads them at (the
  model's `read_block` is recorded as it decodes), the bits between skipped.

    blk_sim.py <seed> <units> [<corpus stream name> ...]      exit 1 on a mismatch
"""

from __future__ import annotations

import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hw-spire"))
sys.path.insert(0, str(HERE.parents[2] / "hdl" / "scripts"))      # spire_hier

import blk as BLK                            # noqa: E402
import h264_corpus as C                      # noqa: E402
import h264_gen as G                         # noqa: E402
import h264_model as M                       # noqa: E402
from blk import Block                        # noqa: E402
from front import Front                      # noqa: E402
from h264_stream import BitWriter, nal       # noqa: E402
from spire import Bool, Component, IORecord, Input, Output, Reset, UInt   # noqa: E402
from spire.expr import Const, mux                   # noqa: E402
from spire.simulator import Simulator        # noqa: E402
from spire_hier import block                 # noqa: E402


class Bench(Component):
    """The front and the block reader; the bench's own consume port is used
    while the reader is idle."""

    def __init__(self):
        self.io = IORecord(
            in_valid=Input(Bool()), in_ready=Output(Bool()), in_data=Input(UInt(8)), in_last=Input(Bool()),
            unit=Output(Bool()), avail=Output(UInt(7)), ended=Output(Bool()), left=Output(UInt(16)),
            b_take=Input(Bool()), b_n=Input(UInt(7)), drop=Input(Bool()), took=Output(UInt(7)),
            idle=Output(Bool()), start=Input(Bool()), nc=Input(UInt(5)), dc=Input(Bool()), ac=Input(Bool()),
            c_valid=Output(Bool()), c_ready=Input(Bool()), c_pos=Output(UInt(4)), c_level=Output(UInt(17)),
            done=Output(Bool()), tc=Output(UInt(5)), err_valid=Output(Bool()), err_code=Output(UInt(4)),
        )
        self.elaborate()

    def elaborate(self):
        io = self.io
        fr = block(Front, "h264_front")
        bk = block(Block, "h264_blk")
        fr.io.in_valid <<= io.in_valid
        fr.io.in_data <<= io.in_data
        fr.io.in_last <<= io.in_last
        io.in_ready <<= fr.io.in_ready
        fr.io.eos_ack <<= Const(0, Bool())         # no stream ends here: in_last is never set
        io.unit <<= fr.io.unit
        io.avail <<= fr.io.avail
        io.ended <<= fr.io.ended
        io.left <<= fr.io.left
        for k in ("win", "avail", "ended", "left"):
            port = getattr(bk.io, k)
            port <<= getattr(fr.io, k)
        take = mux(bk.io.idle, io.b_take, bk.io.take)
        n = mux(bk.io.idle, io.b_n, bk.io.n)
        fr.io.take <<= take
        fr.io.n <<= n
        fr.io.drop <<= io.drop
        io.took <<= mux(take, n, Const(0, UInt(7)))
        bk.io.abort <<= Const(0, Bool())
        for k in ("start", "nc", "dc", "ac", "c_ready"):
            port = getattr(bk.io, k)
            port <<= getattr(io, k)
        for k in ("idle", "c_valid", "c_pos", "c_level", "done", "tc", "err_valid", "err_code"):
            port = getattr(io, k)
            port <<= getattr(bk.io, k)


# ------------------------------------------------------------------ expectations

def expect(rbsp: bytes, jobs: list) -> list:
    """The model over the jobs: ('skip', k) or ('blk', nc, n) -> with the model's
    (list, tc, end bit) or ('err', code); jobs after a refusal are cut."""
    b = M.Bits(rbsp)
    out = []
    for job in jobs:
        if job[0] == "skip":
            k = min(job[1], b.stop - b.pos)          # a unit cut short ends inside the bits skipped
            b.pos += k
            if k:
                out.append(("skip", k))
            continue
        _, nc, n = job
        try:
            lst, tc = M.read_block(b, nc, n)
            out.append(("blk", nc, n, (lst, tc, b.pos)))
        except M.Refused as r:
            out.append(("blk", nc, n, ("err", r.code)))
            break
    return out


def _lst(r: random.Random, n: int) -> list[int]:
    """n coefficients: mostly zeros and small levels, some large, a few dense blocks."""
    dense = r.random() < 0.15
    out = []
    for _ in range(n):
        x = r.random()
        if not dense and x < 0.55:
            out.append(0)
        elif x < 0.8:
            out.append(r.choice((-1, 1)))
        elif x < 0.95:
            out.append(r.choice((-1, 1)) * r.randint(2, 20))
        else:
            out.append(r.choice((-1, 1)) * r.randint(21, 2000))
    if r.random() < 0.2:
        out = [0] * n
    return out


def random_unit(r: random.Random) -> tuple[bytes, bytes, list]:
    """A unit of blocks: (the NAL unit with its start code, its RBSP, the jobs)."""
    w = BitWriter()
    jobs = []
    for _ in range(r.randint(1, 8)):
        if r.random() < 0.5:
            k = r.randint(1, 40)
            for _ in range(k):
                w.bits.append(r.getrandbits(1))
            jobs.append(("skip", k))
        n = r.choice((4, 15, 16, 16))
        nc = -1 if n == 4 else r.choice((0, 1, 2, 3, 4, 5, 7, 8, 12, 16, r.randint(0, 16)))
        x = r.random()
        if x < 0.06:
            for _ in range(r.randint(1, 60)):          # random bits where a block should be
                w.bits.append(r.getrandbits(1))
        else:
            begin = len(w.bits)
            G.write_block(w, _lst(r, n), nc, n)
            if x < 0.12 and len(w.bits) > begin:        # one bit flipped
                k = r.randrange(begin, len(w.bits))
                w.bits[k] ^= 1
        jobs.append(("blk", nc, n))
    if r.random() < 0.15:                               # cut short anywhere
        del w.bits[r.randint(0, len(w.bits)):]
    if r.random() < 0.05:                               # 16 zeros (a level_prefix above 15), then a 1
        w.bits += [0] * 16 + [1]
        jobs.append(("blk", r.choice((0, 2, 4, 8)), 16))
    rbsp = w.trailing()
    return nal(0, 1, rbsp), rbsp, jobs


# ------------------------------------------------------------------ the rig

class Rig:
    def __init__(self, sim, rnd: random.Random):
        self.sim, self.rnd = sim, rnd
        sim.reset(True); sim.step(); sim.reset(False)
        for k in ("in_valid", "in_last", "b_take", "b_n", "drop", "start", "nc", "dc", "ac", "c_ready"):
            sim.set(k, 0)
        self.cycles = 0

    def unit(self, data: bytes, rbsp: bytes, jobs: list, cover: Counter, tag: str) -> list[str]:
        """Feed one unit (and the start code after it); run its jobs; what differed."""
        sim, rnd = self.sim, self.rnd
        stream = data + b"\0\0\0\1"
        stop = M.Bits(rbsp).stop
        exp = expect(rbsp, jobs)
        errors = []
        st = {"j": 0, "pos": 0, "started": False, "coef": None, "skip": 0, "dropped": False,
              "seen_unit": False}

        def job():
            return exp[st["j"]] if st["j"] < len(exp) else None

        def control():
            """The bench's inputs for this cycle, from the outputs it sees."""
            for k in ("b_take", "b_n", "drop", "start", "c_ready"):
                sim.set(k, 0)
            if not sim.get("unit") or st["dropped"]:
                return None
            st["seen_unit"] = True
            jb = job()
            if jb is None:
                sim.set("drop", 1)
                return "drop"
            if jb[0] == "skip":
                want = jb[1] - st["skip"]
                k = min(want, sim.get("avail"))
                if k and rnd.random() < 0.8:
                    k = rnd.randint(1, k)
                    sim.set("b_take", 1); sim.set("b_n", k)
                    return ("skip", k)
                return None
            _, nc, n, res = jb
            if not st["started"]:
                if sim.get("idle") and rnd.random() < 0.8:
                    sim.set("start", 1)
                    sim.set("nc", max(nc, 0)); sim.set("dc", int(n == 4)); sim.set("ac", int(n == 15))
                    return "start"
                return None
            ready = rnd.random() < 0.7
            sim.set("c_ready", int(ready))
            return ("ready", ready)

        def observe(act):
            """After the inputs are set: what the outputs say, before the step."""
            took = sim.get("took")
            st["pos"] += took
            if act == "drop":
                st["dropped"] = True
                return
            if isinstance(act, tuple) and act[0] == "skip":
                st["skip"] += act[1]
                if st["skip"] == job()[1]:
                    st["j"] += 1; st["skip"] = 0
                return
            if act == "start":
                st["started"] = True
                st["coef"] = {}
                return
            if not (isinstance(act, tuple) and act[0] == "ready"):
                return
            _, nc, n, res = job()
            if sim.get("c_valid") and act[1]:
                p = sim.get("c_pos")
                if p in st["coef"]:
                    errors.append(f"{tag}: block {st['j']}: position {p} sent twice")
                v = sim.get("c_level")
                st["coef"][p] = v - (1 << 17) if v >> 16 else v
            if sim.get("err_valid"):
                code = sim.get("err_code")
                if res[0] != "err":
                    errors.append(f"{tag}: block {st['j']} (nC {nc}, n {n}): refused {code}, the model reads it")
                elif code != res[1]:
                    errors.append(f"{tag}: block {st['j']} (nC {nc}, n {n}): class {code}, want {res[1]}")
                cover["refused", res[1] if res[0] == "err" else code, f"n{n}"] += 1
                cover["refused at", BLK.NAMES[sim.peek("blk_state")]] += 1
                st["j"] = len(exp)                     # the bench drops the unit
                st["started"] = False
                return
            if sim.get("done"):
                tc = sim.get("tc")
                if res[0] == "err":
                    errors.append(f"{tag}: block {st['j']} (nC {nc}, n {n}): read, the model refuses {res[1]}")
                else:
                    lst, want_tc, end = res
                    got = [st["coef"].get(k, 0) for k in range(n)]
                    if any(k >= n for k in st["coef"]):
                        errors.append(f"{tag}: block {st['j']}: a position past {n - 1}")
                    if got != lst or tc != want_tc:
                        errors.append(f"{tag}: block {st['j']} (nC {nc}, n {n}): {got} tc {tc}, "
                                      f"want {lst} tc {want_tc}")
                    if st["pos"] != end:
                        errors.append(f"{tag}: block {st['j']}: ended at bit {st['pos']}, want {end}")
                    cover["read", f"n{n}", "tc" + str(min(want_tc, 11) if want_tc < 11 else "11+")] += 1
                st["j"] += 1
                st["started"] = False

        pos = 0
        for _ in range(4000 + 40 * len(stream)):
            offer = pos < len(stream) and rnd.random() < 0.8
            sim.set("in_valid", int(offer))
            if offer:
                sim.set("in_data", stream[pos]); sim.set("in_last", 0)
            act = control()
            took = offer and sim.get("in_ready")
            observe(act)
            sim.step(); self.cycles += 1
            pos += bool(took)
            if pos >= len(stream) and st["dropped"] and not sim.get("unit"):
                break
            if len(errors) > 3:
                break
        else:
            errors.append(f"{tag}: did not finish (job {st['j']} of {len(exp)}, bit {st['pos']} of {stop})")
        sim.set("in_valid", 0)
        for k in ("b_take", "drop", "start", "c_ready"):
            sim.set(k, 0)
        if st["j"] < len(exp) and not errors:
            errors.append(f"{tag}: job {st['j']} of {len(exp)} not reached")
        return errors


# ------------------------------------------------------------------ the two runs

def run_generated(rig: Rig, rnd: random.Random, n: int, cover: Counter) -> list[str]:
    errors = []
    for k in range(n):
        data, rbsp, jobs = random_unit(rnd)
        errors += rig.unit(data, rbsp, jobs, cover, f"unit {k}")
        if len(errors) > 5:
            break
    return errors


def corpus_jobs(name: str, limit: int, per_slice: int, rnd: random.Random):
    """(the NAL unit, its RBSP, the jobs) for `limit` slices of a corpus stream:
    of the blocks the model reads in each, `per_slice` drawn at random are read
    by the hardware at the bit the model reads them at, the rest skipped."""
    cfg, seed = C.STREAMS[name]
    stream, _ = G.generate(cfg, seed)
    log: list = []
    orig = M.read_block

    def rec(b, nc, n):
        log.append((id(b), b.pos, nc, n))
        return orig(b, nc, n)

    model = M.Model()
    M.read_block = rec
    out = []
    try:
        M._cv = model.cover
        for u in M.nal_units(stream):
            log.clear()
            try:
                model._nal(u)
            except M.Refused as r:
                model._refuse(r)
            if not log:
                continue
            keep = set(rnd.sample(range(len(log)), min(per_slice, len(log))))
            jobs, at = [], 0
            for _, p, nc, n in (x for k, x in enumerate(log) if k in keep):
                if p > at:
                    jobs.append(("skip", p - at))
                jobs.append(("blk", nc, n))
                b = M.Bits(M.rbsp(u))
                b.pos = p
                orig(b, nc, n)                 # where the block ends, so the next skip starts there
                at = b.pos
            out.append((b"\0\0\0\1" + u, M.rbsp(u), jobs))
    finally:
        M.read_block = orig
    if len(out) > limit:
        out = [out[i] for i in sorted(rnd.sample(range(len(out)), limit))]
    return out


def run_stream(rig: Rig, name: str, limit: int, rnd: random.Random, cover: Counter) -> list[str]:
    errors = []
    for k, (data, rbsp, jobs) in enumerate(corpus_jobs(name, limit, 12, rnd)):
        cover["stream blocks"] += sum(1 for j in jobs if j[0] == "blk")
        errors += rig.unit(data, rbsp, jobs, cover, f"{name} slice {k}")
        if len(errors) > 5:
            break
    return errors


def main(argv):
    seed, n = int(argv[1]), int(argv[2])
    rnd = random.Random(seed)
    rig = Rig(Simulator(Bench(), with_reset=Reset.sync()), rnd)
    cover: Counter = Counter()
    errors = run_generated(rig, rnd, n, cover)
    for name in argv[3:]:
        errors += run_stream(rig, name, 40, rnd, cover)
    print("blocks by outcome:")
    for key, count in sorted(cover.items(), key=str):
        print(f"  {key} {count}")
    reached = set(cover)
    want = {("refused", 4, "n16"), ("refused", 4, "n15"), ("refused", 4, "n4"),
            ("refused", 10, "n16"), ("refused", 10, "n4")}
    want |= {("refused at", s) for s in ("CT", "T1", "LVL", "TZ", "RUN")}
    want |= {("read", f"n{k}", f"tc{t}") for k in (15, 16) for t in range(0, 11)}
    want |= {("read", "n16", "tc11+"), ("read", "n4", "tc0"), ("read", "n4", "tc4")}
    missed = sorted(want - reached, key=str)
    print(f"{n} generated units{', streams ' + ' '.join(argv[3:]) if argv[3:] else ''}, {rig.cycles} cycles: "
          f"{len(errors)} errors, {len(missed)} outcomes not reached", *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
