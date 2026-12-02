# `designs/cva6-ara/hw/` — the hardware this tree projects

Hand-crafted and vendored hardware source for the CVA6 + Ara vector complex.
Generated files never land here; `designs/cva6-ara/build/` is where a flow stage
writes. This directory holds what a person — or an upstream project — wrote.

| Path | What it is | Whose |
| --- | --- | --- |
| `ara/` | Git submodule for [`pulp-platform/ara`][ara] at **`ab4158ae`** (`v3.0-372-gab4158ae`) — the same commit the SoC workspace pins | upstream |
| [`ara-patches/`](ara-patches/README.md) | The fixups that turn that checkout into the RTL the clauses describe: two patches, three apply scripts, and [`apply.sh`](ara-patches/apply.sh) to put them on | the SoC workspace + ours |
| `opentitan/` | Git submodule for [`lowRISC/opentitan`][ot] at **`cfe85e7a`**, the SoC workspace's pin — **declared, not fetched**. Only `util/regtool.py` and the `prim`/`tlul` RTL are used; see below | upstream |
| `soc/` | The SoC itself: `cva6ara_soc.sv` (top, CVA6 config overrides, memory map), `cva6ara_system.sv` (the CPU complex — CVA6 + Ara + AXI glue), `cva6ara_csr.sv`, `cva6ara_uart.sv`, `cva6ara_axi_sram.sv`, `cva6ara_axi_to_tlul.sv`, and the two file lists that order them | the SoC workspace |
| `spec/` | The **hand-crafted source of truth**: `variants/baseline_cva6.hjson` is the memory map, `blocks/{csr,uart}.hjson` the register blocks | the SoC workspace |
| `tb/tb_cva6ara_soc/` | The Verilator testbench for this variant — see [its README](tb/tb_cva6ara_soc/README.md) for what it needs that is not here | the SoC workspace |
| `tools/` | `gen-soc.sh` (the spec flow), `topgen-lite.py` and `regtool.sh` (the two generators it drives) | the SoC workspace |

Two things are deliberately absent. CVA6 is **not** here and is not a submodule:
it is a Bender dependency of Ara, pinned by Ara's own `Bender.lock` (below). And
nothing generated is here: `cva6ara_soc_pkg.sv` and the register blocks are
outputs, and they land in `designs/cva6-ara/build/soc/`.

## The spec flow — what is written and what is generated

`spec/` is the source and the rest follows from it. The SoC workspace commits these
outputs into its source tree; here they are build artifacts, because a file a
script writes from a spec is not source:

```sh
designs/cva6-ara/hw/tools/gen-soc.sh           # writes build/soc/, nothing else
designs/cva6-ara/hw/tools/gen-soc.sh --check   # what is missing or stale; writes nothing
```

| From | Generated, into `build/soc/` |
| --- | --- |
| `spec/blocks/<b>.hjson` | `blocks/<b>_reg_{top,pkg}.sv`, `sw/<b>.h`, `doc/<b>.md` |
| `spec/variants/baseline_cva6.hjson` | `variants/baseline_cva6/cva6ara_soc_pkg.sv`, `sw/variants/…/memory_map.h`, `doc/variants/…/{memory-map.md,schematic.md,schematic.dot}` |

`cva6ara_soc_pkg.sv` is the one to notice: it carries the memory map the SoC top
is compiled against, which is why the **hjson** is the NDF's authoritative source
for the map and the package is listed only as `reference:` — it cannot disagree
with its own input.

Both generators are host-dependent and `gen-soc.sh` reports rather than guesses:
`regtool` needs the opentitan checkout, and both need Python `hjson`, `mako`,
`tabulate`, `semantic_version`, `yaml` and `mistletoe`. Neither is in this
repository. Fetch opentitan sparsely — the full tree is large and four paths are
used:

```sh
git submodule update --init designs/cva6-ara/hw/opentitan
git -C designs/cva6-ara/hw/opentitan sparse-checkout set \
    util hw/ip/prim/rtl hw/ip/prim_generic/rtl hw/ip/tlul/rtl hw/top_earlgrey/rtl
.githooks/protect-submodule.sh designs/cva6-ara/hw/opentitan
```

That is the SoC workspace's own sparse set: `util/` for `regtool.py`, and the `prim`/
`tlul`/`top_earlgrey` RTL because the generated register blocks instantiate it.

## Setting it up

```sh
git submodule update --init designs/cva6-ara/hw/ara   # no --recursive, see below
.githooks/protect-submodule.sh designs/cva6-ara/hw/ara
designs/cva6-ara/hw/ara-patches/apply.sh              # the vendored RTL's fixups
designs/cva6-ara/hw/tools/gen-soc.sh                  # the SoC's generated half
```

The second is not optional — read
[**Never commit in the submodule**](#never-commit-in-the-submodule) before
skipping it. The fourth needs opentitan and six Python modules, and says so if
it cannot run; the first three are enough to read the RTL the clauses cite.

Do **not** add `--recursive` to the first. Ara keeps its RISC-V toolchain, Spike
and Verilator as nested submodules (some marked `update = none` upstream), they
are multi-gigabyte, and no stage in this repository reads them — the same policy
[`../../../toolchains/README.md`](../../../toolchains/README.md) applies to ORFS.
They are deliberately left uninitialized.

## What the patched tree is, and how close it is to the SoC workspace's

With `apply.sh` run, this tree **is** the SoC workspace's simulation RTL. Verified
2026-09-11 against their checkout at the same pin: `masku.sv` and
`masku_operands.sv` byte-identical, and all five patch markers present on both
sides (`op == VID`, `vfirst_found_q`, `fpnew_pkg::THMULTI`, `np2-loopbreak
applied`, `np2-loopbreak top-level default`). Since 2026-12-02 the comments
`0002` adds to `masku.sv` write the item as `#H87`; the code is the same.

The residual difference is **the SoC workspace's synthesis-compatibility rewriting**, not
a missing fixup: `.next()` / `.prev()` on enums rewritten to explicit casts
(`vew_e'(x + 1)`) in `ara_dispatcher.sv`, `NrLanes` renamed to `NrLanesArg` in
three function signatures, and the two patches under
[`ara-patches/syn/`](ara-patches/) and `ara-patches/syn-cva6/`. Their synth
scripts apply those so sv2v and slang can read the sources; `apply.sh` does not,
because this repository has no synthesis path for this design —
[`../design.yaml`](../design.yaml) marks `synth`, `lec`, `pnr` and `signoff`
`n/a`, the SoC workspace owns them (`Q-002`). The patches are carried here so that a
synthesis path added later has them, and so the delta is documented rather than
discovered.

The SoC top **is** here now, which is what makes the configuration clauses
checkable against something: `cv64a6_imafdcv_sv39`, `NrLanes = 2`, `VLEN = 2048`
and the accelerator-port coupling that is **not** CVXIF (`D-0001`) are set where
the complex is instantiated — `soc/cva6ara_soc.sv` and `soc/cva6ara_system.sv` —
and the memory map is in `spec/variants/baseline_cva6.hjson`. Those three are
the tree's `sources: authoritative:` entries, and they name files in this
repository now rather than paths in another one.

What is still not here, deliberately:

- **The other variants.** `cva6ara_soc_boom.sv`, `cva6ara_soc_boom_ara.sv`, the
  systolic SoC and their packages, plus `cvxif_rocc_adapter.sv` and
  `cva6ara_axi_to_hwpe.sv`. This design is one configuration, not a family
  ([`../ndf/README.md`](../ndf/README.md)), and those would pull in chipyard and
  redmule for a design no clause here describes.
- **the SoC workspace's simulation and synthesis infrastructure** — `hw/sim` (the
  Verilator full-system flow the testbench Makefile expects) and `hw/syn`. The
  testbench source is here; what drives it is not, and
  [`tb/tb_cva6ara_soc/README.md`](tb/tb_cva6ara_soc/README.md) says so rather than
  leaving someone to discover it from a broken `make`.

Where this tree and the SoC workspace's integrated RTL disagree, the SoC workspace's is the
authority ([`../ndf/README.md`](../ndf/README.md) § Authority, `D-0004`).

## CVA6 comes from Ara's Bender lock

`ara/Bender.yml` names it (`https://github.com/pulp-platform/cva6.git`,
`rev: pulp-v2`) and `ara/Bender.lock` pins the exact revision **`99eac9a6`**, so
Ara already fixes which CVA6 this is. To materialise it:

```sh
cd designs/cva6-ara/hw/ara/hardware && bender checkout
designs/cva6-ara/hw/ara-patches/apply.sh      # the CVA6-side fixups, now that they can apply
```

- **`checkout`, never `update`.** `bender update` re-solves the dependency graph
  and moves pins the lock file fixed; `checkout` honours the lock.
- **It writes into `ara/hardware/deps/`, and that path is ignored by Ara's own
  `hardware/.gitignore`** — so a `bender checkout` does not make the submodule
  dirty, and `git status` here stays readable. (An earlier version of this file
  claimed the opposite. It was wrong.)
- **A `bender checkout` reverts the CVA6-side fixups**, because it re-checks-out
  those trees. `apply.sh` is idempotent and marker-guarded, so re-running it is
  the whole recovery.
- **`bender` is a host prerequisite**, like `pycc` and the OpenROAD binaries. It
  is not in this repository; `hdl/scripts/local.env` is where a host records its
  own tool paths.

Until it is checked out, `apply.sh` reports the CVA6-side steps as **skipped**
and says why — a step that cannot run is not a step that passed.

## Never commit in the submodule

`ara/` is somebody else's repository, pinned. Its working tree is modified on
purpose — that is what `apply.sh` does — and that diff has to stay a **patch**.
A commit inside the submodule turns a reviewable patch set into a fork that no
rebase can carry and no upstream can take, and the superproject would then pin a
commit that exists in exactly one clone.

`.githooks/protect-submodule.sh` makes that mistake hard: it points the push URL
at a transport that does not exist and installs a `pre-commit` hook in the
submodule's own git directory that refuses. Both are per-clone, like
`core.hooksPath` for this repository's own hooks, so **every clone runs it
once**; neither survives a fresh clone on its own. Fetch is deliberately left
working, because moving the pin needs it.

### When upstream moves

Rebase the patches. Do not merge, and do not commit in the submodule:

```sh
cd designs/cva6-ara/hw/ara
git fetch origin                                  # fetch still works, push does not
git checkout <new-upstream-commit>                # the submodule is now clean at the new pin
cd - && designs/cva6-ara/hw/ara-patches/apply.sh  # re-apply; conflicts surface here
```

A patch that no longer applies is the point at which a decision gets made, and
there are only three honest outcomes:

1. **Upstream took it.** The fix is in the new base — delete the patch, and say
   so in the same change.
2. **It still applies, elsewhere.** Regenerate the patch against the new base:
   apply by hand, `git -C ara diff > ara-patches/<n>-<name>.patch`, revert the
   working tree, re-run `apply.sh` to prove the rewritten patch applies clean.
3. **The conflict is a real upstream change.** Write a new patch for the new
   code and record why in [`ara-patches/README.md`](ara-patches/README.md) —
   that file, not a commit message inside the submodule, is where a fixup's
   rationale lives.

Then commit the **gitlink** (`git add designs/cva6-ara/hw/ara`) plus whatever
changed under `ara-patches/`, in the superproject. The pin and the patches move
together or the pair is a lie.

## What the flow does with this

Two stages, and neither of them is the one that matters yet.

`spec` lints the NDF that projects this RTL, and **`fw`** builds the programs in
[`../fw/`](../fw/README.md) against the headers `gen-soc.sh` generates from
`spec/` — so a `scripts/flow.sh --design cva6-ara` run now compiles
`hello_world.elf` from this design's own memory map. That is the first half of
"test the RTL against the programs" and it is honest about being only the half:
a compiled program has been checked for compiling.

The other half now runs too. **`rtlsim`** verilates this SoC —
[`soc/lint.f`](soc/lint.f), the Bender flist for Ara and CVA6, and
[`soc/cva6ara_rtl.f`](soc/cva6ara_rtl.f), in that order — and **`conform-rtl`** executes
the programs on the result. `hello_world` boots, prints over this SoC's UART,
runs an RVV kernel on Ara and reports `Core Test *** SUCCESS *** (exit code = 0)`
in 11 236 cycles. The model build is lease-class (~9 GiB, minutes); the script
caps parallelism at half the host's cores.

What is still owed is an independent reference: these programs check themselves
(oracle level `self`), so nothing yet compares this design against a model that is
not itself.

The generation half stays `n/a` and always will: [`../design.yaml`](../design.yaml)
marks `impl`, `rtl`, `backends` and `impl-gate` `n/a` because this repository
does not generate this design's RTL, and `impl-gate` is pyCircuit's own gate,
which cannot act on SystemVerilog. What would close *that* gap is a gate holding
this RTL against the clauses — the `params`-shaped check, whose surface map
cva6-ara does not have yet, and whose extractor would have to read SystemVerilog
parameters rather than Python constants.

[ara]: https://github.com/pulp-platform/ara
[ot]: https://github.com/lowRISC/opentitan
