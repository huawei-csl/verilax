# Verification — acceptance criteria

## The fetched package is the pinned one {#VER-PIN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CHR-INTENT-001
     model=designs/serial-link/tests/test_serial_link.py -->

`hdl/scripts/pulp-suite.sh check serial-link` MUST pass before any other check
reads the sources: the archive was checked against its SHA-256 when fetched, and
the extracted `serial_link/` tree and the package's shared files are checked
against their content digests every time. A changed, added or missing file fails
it ([[D-0002]]).

## The synthesis file list elaborates to the stated configuration {#VER-ELAB-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=PRM-CFG-001
     depends-on=VER-PIN-001,PRM-DER-001 model=designs/serial-link/tests/test_serial_link.py -->

The variant's `filelist.f` MUST elaborate with `serial_link_synth` as top under
Verilator without an error, and every value of [[PRM-CFG-001]]'s and
[[PRM-DER-001]]'s normative blocks MUST equal the value of the parameter of that name in the elaborated
design. The test reads the expected values out of the clause, never a copy.

## Two links back to back carry random traffic {#VER-TB-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=PROT-XFER-001
     depends-on=VER-PIN-001 model=designs/serial-link/tests/test_serial_link.py -->

The upstream testbench `tb_axi_slink` MUST pass all 16 of the suite's
one-channel cases (`r{0,100}_w{0,100}_r{0,100}_w{0,100}`): two links joined
lane to lane, a random AXI manager and a random AXI subordinate at each end,
`axi_chan_compare` checking that every beat issued at one end arrives unchanged
at the other, and the design's own assertions (credit bounds, stream stability,
committer state) live. Built and run by `hdl/scripts/pulp-suite.sh testbench
serial-link` with the suite's pinned Verilator `ea338be9` and Z3 4.13.3; the
test runs it when `PULP_SUITE_TESTBENCH=1`. The cases with reads take up to an
hour each ([[Q-001]]).

## The register reset values {#VER-REG-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=REG-MAP-001
     depends-on=VER-PIN-001 model=designs/serial-link/tests/test_serial_link.py -->

Every reset value in [[REG-MAP-001]]'s normative block MUST be the value the
register file's source assigns that field under reset, and every offset MUST be
one the source decodes. The test reads both out of the clause and out of
`slink_reg.sv`.

## The top level's ports {#VER-PORT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=IO-PORT-001
     depends-on=VER-ELAB-001 model=designs/serial-link/tests/test_serial_link.py -->

The elaborated `serial_link_synth` MUST have exactly the ports [[IO-PORT-001]]'s
normative block names, no more and no fewer, each in the direction its name's
suffix gives (`_i`, `_ni` in; `_o`, `_no` out).

## The layers that are, and the one that is not {#VER-STRUCT-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=ARCH-LAYER-001
     depends-on=VER-ELAB-001 model=designs/serial-link/tests/test_serial_link.py -->

Every module [[ARCH-LAYER-001]]'s normative block names MUST be a module of the
elaborated design, except the one whose row says `absent`, which MUST NOT be.

## The routed design against the suite's constraints {#VER-TIME-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=none verifies=CON-CLK-001
     depends-on=VER-PIN-001 -->

`scripts/flow.sh --design serial-link synth pnr` MUST report `pnr` as closed: the
suite's SDC read from the fetched package (`pnr/constraint.sdc`), ASAP7 RVT,
setup at TT and hold at FF, every setup and hold slack non-negative and no DRC
violation in `build/pnr/pnr.txt`. The flow's own verdict is the check; it runs
on demand, not on every test run. On 2026-12-09 it did not close ([[Q-004]]).
