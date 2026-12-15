# Before a heavy job: estimate its memory, offload what does not fit

Reference for the `how-to-work-here` skill. Read it before launching any stage
that can grow large: synth, pnr, signoff/DRC, a GDS merge, a model build.

## Why the rule is strict

This host (91 GiB) is also the user's desktop. On 2026-10-19 it hung so hard that
not even a console login got through (#127): a KLayout deck ran under
`klayout-capped.sh` at `KLAYOUT_MEM_MAX=76G` inside a user slice whose
`memory.high` is **72G** with swap uncapped (182 GB). Crossing `memory.high` never
kills anything: it throttles the *whole slice* and swaps every neighbour out — the
desktop, ssh, the login. A runaway is paged, not killed, so `MemAvailable` never
falls below `--mem-floor` either (a full-deck DRC reached 260 GB that way). **A
per-job cap above the slice's `memory.high` is no protection.** KLayout is capped
by `klayout-capped.sh`; OpenROAD is not — `--cores` and the floor are all it has.

## The rule

1. **Estimate the peak** from the best evidence there is: the same stage's last log
   (KLayout prints `Memory: NNNNN.00M` per step; DRT-0267 prints MiB), a
   `[klayout-capped] done … peak_bytes=` line, a cluster run's `MaxRSS`, a design's
   hw README, or the cluster skill's stage table. A route's peak comes from
   `build/pnr/harden-*.tsv` or the route log, never from a KLayout `peak_bytes`.
2. **≤ 48 GiB: run it here only if the design is a flagship**, through the host
   lease and under a cap below the slice's `memory.high` (`cat
   /sys/fs/cgroup/user.slice/user-$(id -u).slice/memory.high`; 80G, `memory.max`
   86G, `memory.swap.max` 4G as read on 2026-12-15 — 72G with unlimited swap when
   the rule was set). 48 GiB is what is left once the desktop and the agent fleet
   are paid for. A free lease
   means nothing else heavy is running, not that the job fits. `TODO.md`'s G3 names
   one flagship per starting point; their stages get this host and go first. Any
   other design's heavy stage is offloaded even when it would fit. Re-check
   `ps --sort=-rss` and `free -g` before each design: peers start large routes
   mid-run.
3. **> 48 GiB, or unknown for a SoC-size job: offload** to the cluster (its own
   skill; `scripts/slurm/`, and for a block's route or finish
   `designs/xiangshan/hw/pnr/offload-route.sh`) or to the big-memory host (its own
   skill). Never run it here, even with the lease free. An unknown peak for a
   full-SoC DRC deck, GDS merge, route or placement counts as too big.
4. **If the stage cannot run on the cluster yet** (signoff: KLayout is absent there),
   use the big-memory host, or make the job smaller (split or tiled deck, metal
   subset — the `signoff` skill). Never fall back to a local run over 48 GiB;
   otherwise stop and ask the user.

5. **Say what it is for when you launch it**, so `scripts/harness.py inflight` (every
   flow run, cluster job, big-memory-host tmux session and agent, with its item, goal
   and latest result) can name it: `FLOW_ITEM=#<id> scripts/flow.sh …`,
   `scripts/slurm/submit.sh --item <id> …`, a tmux session named `verilax-<id>-<what>`.
   Untagged work is matched only by its job id or session name in `TODO.md`'s text.

A stage that ran locally reports its measured peak, so the next estimate is a
number. If the auto-mode classifier refuses a cluster sync or submit, do not run
the job locally instead: hand the user the exact commands.

## Stopping and pausing

Stop a driver script by its process group (`kill -- -<pgid>`): a plain TERM to a
bash loop waiting on a child is ignored. A long OpenROAD step can be checkpointed
and resumed under DMTCP (the `flow` skill, `LONGRUN_DMTCP`).
