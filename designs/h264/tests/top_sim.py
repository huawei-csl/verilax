"""The decoder (hw-spire/h264_top.py; ARCH-TOP-002, ARCH-TOP-003) held to the golden model.

Run under Spire's interpreter (test_top_spire.py does). The bench is what lies
outside the block (IO-SIG-002): a producer offering the stream's bytes, a
memory behind the port and a consumer of the announcements, each at its own
random rate:

- the producer: each byte offered with `in_valid` at a random rate, the last
  with `in_last` (IO-IN-001);
- the memory: `mem_req_ready` at a random rate, now and then low for long; a
  write stores the bytes its mask names, a read returns its word 1 to 32 cycles
  after it is taken, in order (IO-MEM-001); 8 MiB words, six stores of 4 MiB;
- the consumer: `pic_ready` at a random rate, now and then low for long; when
  it takes an announcement it reads the frame out of the store it names.

It holds the block to the model's `decode` of the same stream:

- every announcement the model makes, in order: W, H, the crop, POC and the
  IDR flag, and the frame read from its store equal to the model's, luma and
  both chroma components, sample for sample (DEC-OUT-002, ARCH-FS-001);
- every refusal the model makes, in order, with its class (IO-ERR-001); none
  it does not;
- the port: a request held unchanged until taken, every address inside a
  store, every write of all eight bytes, no write to a store announced and not
  yet taken (IO-MEM-001, IO-PIC-001); a frame read when its announcement is
  taken holds every write of its picture, or it differs from the model's.

Two sources of streams: corpus streams by name, and `random:<n>`, sd_sim's
first n random streams of the seed (small random configurations, half of the
slices each given one fault), so the block refuses as the model does and goes
on after the refusal.

    top_sim.py <seed> <corpus stream name | random:<n>> ...     exit 1 on a mismatch
"""

from __future__ import annotations

import random
import sys
import time
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hw-spire"))
sys.path.insert(0, str(HERE.parents[2] / "hdl" / "scripts"))      # spire_hier

import h264_corpus as C                      # noqa: E402
import h264_gen as G                         # noqa: E402
import h264_model as M                       # noqa: E402
import sd_sim as SDS                         # noqa: E402
from h264_top import H264Top                 # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402

CHROMA = 0x220000
PORT = ("mem_req_we", "mem_req_addr", "mem_req_wdata", "mem_req_wmask")
PIC = ("pic_store", "pic_width", "pic_height", "pic_crop_left", "pic_crop_right", "pic_crop_top",
       "pic_crop_bottom", "pic_poc", "pic_idr")


class Memory:
    """The frame stores behind the port, a byte at a time."""

    def __init__(self):
        self.b: dict[int, int] = {}

    def write(self, word: int, data: int, mask: int):
        for i in range(8):
            if mask >> i & 1:
                self.b[8 * word + i] = data >> (8 * i) & 0xFF

    def read(self, word: int) -> int:
        return sum(self.b.get(8 * word + i, 0) << (8 * i) for i in range(8))

    def frame(self, s: int, W: int, H: int):
        base = s << 22
        y = bytes(self.b.get(base + 2048 * r + c, 0) for r in range(16 * H) for c in range(16 * W))
        cb = bytes(self.b.get(base + CHROMA + 2048 * r + 2 * c, 0) for r in range(8 * H) for c in range(8 * W))
        cr = bytes(self.b.get(base + CHROMA + 2048 * r + 2 * c + 1, 0) for r in range(8 * H) for c in range(8 * W))
        return y, cb, cr


def want_pic(a: M.Announce) -> tuple:
    return (a.width, a.height, *a.crop, a.poc & 0xFFFFFFFF, int(a.idr))


def run(sim: Simulator, name: str, stream: bytes, events: list, rnd: random.Random,
        p_in: float, p_mem: float, p_pic: float) -> tuple[list[str], int]:
    errors: list[str] = []
    want_ann = [e for e in events if isinstance(e, M.Announce)]
    want_err = [e.code for e in events if isinstance(e, M.Refusal)]
    got_ann, got_err = 0, []
    mem = Memory()
    sim.reset(True); sim.step(); sim.reset(False)
    pos, cyc, quiet = 0, 0, 0
    rsp: deque = deque()                      # (due cycle, word)
    held = None                               # the port's request not taken last cycle
    stall_m = stall_p = 0
    t0 = time.time()
    while quiet < 3000 and len(errors) < 6:
        cyc += 1
        offer = pos < len(stream) and rnd.random() < p_in
        sim.set("in_valid", int(offer))
        sim.set("in_data", stream[pos] if offer else 0)
        sim.set("in_last", int(offer and pos == len(stream) - 1))
        stall_m = stall_m - 1 if stall_m else (rnd.randrange(20, 200) if rnd.random() < 0.002 else 0)
        stall_p = stall_p - 1 if stall_p else (rnd.randrange(50, 1000) if rnd.random() < 0.001 else 0)
        m_ready = int(not stall_m and rnd.random() < p_mem)
        p_ready = int(not stall_p and rnd.random() < p_pic)
        sim.set("mem_req_ready", m_ready)
        sim.set("pic_ready", p_ready)
        due = bool(rsp) and rsp[0][0] <= cyc
        sim.set("mem_rsp_valid", int(due))
        sim.set("mem_rsp_data", rsp.popleft()[1] if due else 0)
        busy = offer or due

        if offer and sim.get("in_ready"):
            pos += 1
        pending = sim.get("pic_store") if sim.get("pic_valid") else None
        if sim.get("mem_req_valid"):
            busy = True
            req = tuple(sim.get(k) for k in PORT)
            if held is not None and req != held:
                errors.append(f"{name} cycle {cyc}: a request changed before it was taken: {held} -> {req}")
            we, addr, data, mask = req
            if addr >> 19 > 5:
                errors.append(f"{name} cycle {cyc}: a request outside the stores: {addr:#x}")
            if m_ready:
                held = None
                if we:
                    if mask != 0xFF:
                        errors.append(f"{name} cycle {cyc}: a write with mask {mask:#x}")
                    mem.write(addr, data, mask)
                    if pending is not None and addr >> 19 == pending:
                        errors.append(f"{name} cycle {cyc}: a write to store {pending}, announced and not taken")
                else:
                    rsp.append((max(cyc + 1 + rnd.randrange(32), rsp[-1][0] + 1 if rsp else 0), mem.read(addr)))
            else:
                held = req
        else:
            if held is not None:
                errors.append(f"{name} cycle {cyc}: a request withdrawn before it was taken")
            held = None
        if sim.get("err_valid"):
            busy = True
            got_err.append(sim.get("err_code"))
            k = len(got_err) - 1
            if k >= len(want_err) or got_err[k] != want_err[k]:
                errors.append(f"{name} cycle {cyc}: refusal {k} class {got_err[k]}, the model's "
                              f"{want_err[k] if k < len(want_err) else 'none'}")
        if sim.get("pic_valid") and p_ready:
            busy = True
            got = tuple(sim.get(k) for k in PIC)
            if got_ann >= len(want_ann):
                errors.append(f"{name} cycle {cyc}: an announcement the model does not make: {got}")
            else:
                a = want_ann[got_ann]
                if got[1:] != want_pic(a):
                    errors.append(f"{name} cycle {cyc}: announcement {got_ann} is {got[1:]}, "
                                  f"the model's {want_pic(a)}")
                elif mem.frame(got[0], a.width, a.height) != (a.y, a.cb, a.cr):
                    y, cb, cr = mem.frame(got[0], a.width, a.height)
                    bad = next(i for i, (u, v) in enumerate(zip(y + cb + cr, a.y + a.cb + a.cr)) if u != v)
                    errors.append(f"{name} cycle {cyc}: frame {got_ann} (store {got[0]}) differs from the "
                                  f"model's, first at sample {bad} of luma {len(y)}, chroma 2 x {len(cb)}")
            got_ann += 1
        sim.step()
        quiet = 0 if busy else quiet + 1
        if cyc % 2000 == 0:
            print(f"  {name}: {cyc} cycles, byte {pos}/{len(stream)}, {got_ann}/{len(want_ann)} frames, "
                  f"{cyc / (time.time() - t0):.0f} cycles/s", flush=True)
    if got_ann != len(want_ann):
        errors.append(f"{name}: {got_ann} announcements, the model makes {len(want_ann)}")
    if len(got_err) < len(want_err):
        errors.append(f"{name}: {len(got_err)} refusals, the model makes {len(want_err)}: {want_err}")
    if pos < len(stream):
        errors.append(f"{name}: byte {pos} of {len(stream)} never taken")
    print(f"{name} in {p_in} mem {p_mem} pic {p_pic}: {cyc - quiet} cycles, {got_ann} frames, "
          f"{len(got_err)} refusals, {len(errors)} errors ({cyc / (time.time() - t0):.0f} cycles/s)", flush=True)
    return errors, cyc - quiet


def main(argv):
    seed = int(argv[1])
    rnd = random.Random(seed)
    sim = Simulator(H264Top(), with_reset=Reset.sync())
    errors, cycles = [], 0
    todo = []
    for arg in argv[2:]:
        if arg.startswith("random:"):
            for name, units in SDS.streams(seed, int(arg.split(":")[1])):
                todo.append((name, b"".join(b"\0\0\0\1" + u for u in units)))
        else:
            cfg, s = C.STREAMS[arg]
            todo.append((arg, G.generate(cfg, s)[0]))
    for name, stream in todo:
        events = M.Model().decode(stream)
        rates = rnd.choice([(1.0, 1.0, 1.0), (0.5, 0.7, 0.3), (1.0, 0.4, 1.0)])
        e, c = run(sim, name, stream, events, rnd, *rates)
        errors += e
        cycles += c
        if len(errors) > 5:
            break
    print(f"{len(todo)} streams, {cycles} cycles: {len(errors)} errors", *errors[:8], sep="\n  ")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
