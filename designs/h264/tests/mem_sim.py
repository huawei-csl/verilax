"""The memory unit (hw-spire/mem.py; ARCH-PORT-001, D-0015) held to IO-MEM-001.

Run under Spire's interpreter (test_mem_spire.py does). The bench plays the
three sides of `mem`:

- `inter`: reads of random words of a small address range, each held until
  taken (now and then while its next would be ready to go), never more than
  ARCH-INTER-001's 36 outstanding;
- `dbf`: writes of random words to the same range, each held until taken;
- the memory: `mem_req_ready` against a random rate, now and then low for long;
  a read's word returned 1 to 40 cycles after it is taken (160 in a phase of
  a slow memory, which fills inter's room), in order, from the
  bytes the writes taken before it stored.

Each phase draws its own rates, from both sources offering every cycle and the
port taking every request to all three sparse. It holds the unit to:

- IO-MEM-001 on the port: `mem_req_valid` the same with `mem_req_ready` low or
  high in a cycle; a request offered and not taken offered again, every field
  unchanged; a read with we 0 and wdata and wmask 0, a write with we 1 and
  wmask all ones;
- each source's requests on the port exactly once, in its order, its ready high
  exactly in the cycle the port takes its request;
- the choice: when both offer and none waits, the one not taken last; neither
  waits behind more than one request of the other's;
- every response to `inter` in the cycle it comes, with its data, equal to what
  the memory holds.

    mem_sim.py <seed> <phases>     exit 1 on a mismatch or an outcome not reached
"""

from __future__ import annotations

import random
import sys
from collections import Counter, deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hw-spire"))

from mem import Mem                          # noqa: E402
from spire import Reset                      # noqa: E402
from spire.simulator import Simulator        # noqa: E402

OUTSTANDING = 36                             # ARCH-INTER-001: at most 36 reads outstanding
WORDS = 64                                   # a small range, so reads meet earlier writes
PORT = ("mem_req_valid", "mem_req_we", "mem_req_addr", "mem_req_wdata", "mem_req_wmask")


def run(seed: int, phases: int) -> int:
    rnd = random.Random(seed)
    sim = Simulator(Mem(), with_reset=Reset.sync())
    cover: Counter = Counter()
    errors: list[str] = []
    cycles = 0

    def err(msg: str):
        errors.append(f"cycle {cycles}: {msg}")

    for phase in range(phases):
        sim.reset(True); sim.step(); sim.reset(False)
        rates = rnd.choice([(1.0, 1.0, 1.0), (1.0, 1.0, 0.5), (0.5, 0.5, 1.0), (0.3, 0.3, 0.3),
                            (0.9, 0.1, 0.7), (0.1, 0.9, 0.7), (rnd.random(), rnd.random(), rnd.random())])
        p_r, p_w, p_ready = rates
        late = rnd.choice([40, 40, 160])                   # a slow memory fills inter's room
        store = {}                                         # byte address -> value
        rsp = deque()                                      # (due cycle, word) of reads taken
        out = 0
        r_off = w_off = None                               # the request each source offers
        r_sent, w_sent = deque(), deque()                  # requests offered, not yet seen on the port
        last_port = None                                   # the port's fields in a cycle not taken
        last_taken_w = False
        wait_r = wait_w = 0                                # requests of the other's taken while waiting
        stall = 0
        n = rnd.randrange(200, 1200)
        for _ in range(n):
            cycles += 1
            if r_off is None and out < OUTSTANDING and rnd.random() < p_r:
                r_off = rnd.randrange(WORDS) + rnd.randrange(6) * (1 << 19)
                r_sent.append(r_off)
                wait_r = 0
            if w_off is None and rnd.random() < p_w:
                w_off = (rnd.randrange(WORDS) + rnd.randrange(6) * (1 << 19), rnd.getrandbits(64))
                w_sent.append(w_off)
                wait_w = 0
            if stall:
                stall -= 1
            elif rnd.random() < 0.01:
                stall = rnd.randrange(10, 60)
            ready = int(not stall and rnd.random() < p_ready)
            due = rsp and rsp[0][0] <= cycles
            if due:
                cover["response"] += 1
            sim.set("r_valid", int(r_off is not None))
            sim.set("r_addr", r_off if r_off is not None else rnd.getrandbits(22))
            sim.set("w_valid", int(w_off is not None))
            sim.set("w_addr", w_off[0] if w_off else rnd.getrandbits(22))
            sim.set("w_data", w_off[1] if w_off else rnd.getrandbits(64))
            sim.set("mem_rsp_valid", int(bool(due)))
            sim.set("mem_rsp_data", rsp[0][1] if due else rnd.getrandbits(64))

            # mem_req_valid and every field the same whatever mem_req_ready is
            sim.set("mem_req_ready", 1 - ready)
            other = tuple(sim.get(k) for k in PORT)
            sim.set("mem_req_ready", ready)
            port = tuple(sim.get(k) for k in PORT)
            if port != other:
                err(f"the port's request depends on mem_req_ready: {port} / {other}")
            valid, we, addr, wdata, wmask = port
            if last_port is not None and port != last_port:
                err(f"a request not taken changed: {last_port} -> {port}")

            # the responses
            if sim.get("q_valid") != int(bool(due)) or (due and sim.get("q_data") != rsp[0][1]):
                err("a response not passed on to inter")
            if due:
                rsp.popleft()
                out -= 1

            # the choice
            both = r_off is not None and w_off is not None
            if valid:
                if not both and we != int(w_off is not None):
                    err(f"the port carries {'a write' if we else 'a read'} with only the other offered")
                if both and last_port is None:
                    cover["both offer", "after a write" if last_taken_w else "after a read"] += 1
                    if we == int(last_taken_w):
                        err("both offered and the one taken last went again")
                if both and last_port is not None:
                    cover["both offer", "one waiting"] += 1
            elif r_off is not None or w_off is not None:
                err("a request offered and none on the port")

            if valid and we:
                if (wmask, addr, wdata) != (0xFF, w_off[0], w_off[1]):
                    err(f"write fields {addr:#x} {wdata:#x} {wmask:#x}, want {w_off}")
            elif valid:
                if (wmask, wdata, addr) != (0, 0, r_off):
                    err(f"read fields {addr:#x} {wdata:#x} {wmask:#x}, want {r_off:#x}")
            r_rdy, w_rdy = sim.get("r_ready"), sim.get("w_ready")
            took = valid and ready
            if (r_off is not None and r_rdy != int(took and not we)) or \
                    (w_off is not None and w_rdy != int(took and we)):
                err(f"ready to inter {r_rdy} / dbf {w_rdy} with the port taking {'a write' if we else 'a read'}: {took}")

            if took:
                cover["taken", "write" if we else "read"] += 1
                if both:
                    cover["taken", "with the other waiting"] += 1
                if we:
                    if w_sent.popleft() != w_off:
                        err("a write out of order")
                    for i in range(8):
                        store[8 * addr + i] = (wdata >> (8 * i)) & 0xFF
                    w_off, wait_r = None, wait_r + (r_off is not None)
                else:
                    if r_sent.popleft() != r_off:
                        err("a read out of order")
                    word = sum(store.get(8 * addr + i, 0) << (8 * i) for i in range(8))
                    rsp.append((max(cycles + 1 + rnd.randrange(late), rsp[-1][0] + 1 if rsp else 0), word))
                    out += 1
                    r_off, wait_w = None, wait_w + (w_off is not None)
                last_taken_w = bool(we)
                last_port = None
            elif valid:
                cover["held", "write" if we else "read"] += 1
                last_port = port
            if wait_r > 1 or wait_w > 1:
                err(f"a request waited behind {max(wait_r, wait_w)} of the other's")
            if out == OUTSTANDING:
                cover["reads outstanding", OUTSTANDING] += 1
            sim.step()
            if len(errors) > 5:
                break
        if len(errors) > 5:
            break

    print("what the requests reached:")
    for key, count in sorted(cover.items(), key=str):
        print(f"  {key} {count}")
    want = {("taken", "read"), ("taken", "write"), ("held", "read"), ("held", "write"),
            ("both offer", "after a write"), ("both offer", "after a read"), ("both offer", "one waiting"),
            ("taken", "with the other waiting"), ("response",), ("reads outstanding", OUTSTANDING)}
    want = {k[0] if len(k) == 1 else k for k in want}
    missed = sorted(want - set(cover), key=str)
    print(f"{phases} phases, {cycles} cycles: {len(errors)} errors, {len(missed)} outcomes not reached",
          *errors[:6], *missed, sep="\n  ")
    return 1 if errors or missed else 0


if __name__ == "__main__":
    sys.exit(run(int(sys.argv[1]), int(sys.argv[2])))
