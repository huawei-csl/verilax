# `designs/h264/hw-spire/` — the decoder in Spire HDL

The implementation of [`../ndf/`](../ndf/README.md), written in
[Spire HDL](../../../toolchains/README.md#spire--spire-hdl-a-second-front-end)
([`D-0009`](../ndf/decisions/D-0009.md)), one unit of
[`ARCH-TOP-002`](../ndf/10-architecture/structure.md) at a time. Each unit is
held to the golden model in Spire's simulator before the next is written. The
top module `h264_top.py` (`H264Top`, `design.yaml`'s `rtl-spire:`) does not
exist yet, so the flow's `--hdl spire` run reports MISSING at `impl`.

| File | What it is | Clauses | Held by |
| --- | --- | --- | --- |
| [`nal.py`](nal.py) | `NalStage`: start codes, emulation prevention, the type filter, the held last byte; bytes in, tokens out | ARCH-NAL-001, IO-IN-001, DEF-NAL-001 | [`../tests/test_nal_spire.py`](../tests/test_nal_spire.py) |

The NAL stage synthesises (yosys `synth`, generic cells) to 300 cells, 40 of
them flip-flops.

Running a unit by hand:

```sh
hdl/scripts/spire-toolchain.sh python designs/h264/tests/nal_sim.py 1 <stream.264> ...
hdl/scripts/spire-toolchain.sh python hdl/scripts/spire_export.py --root designs/h264/hw-spire \
    --entry designs/h264/hw-spire/nal.py --module NalStage --top h264_nal --reset sync -o h264_nal.v
```
