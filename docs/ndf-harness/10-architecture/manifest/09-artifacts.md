# `harness.yaml` — `artifacts:`

The `artifacts:` block, one clause per entry. Each clause below holds one chunk of `harness.yaml` verbatim:
the entry and the comments just above it. Concatenated in file and clause order,
the blocks under `10-architecture/manifest/` are the manifest, and
`scripts/ndf2manifest.py --check` holds them to it byte for byte ([[D-0006]]).

This file is written by `scripts/ndf2manifest.py --absorb`. Edit the entry here
and run `--write`, or edit `harness.yaml` and run `--absorb`; prose added outside
a block is not kept.

## The `artifacts:` section {#MAN-SECT-009}
<!-- ndf: kind=arch layer=L2 status=draft since=0.1 refines=STG-MAP-001 derived-from=harness.yaml -->

```text ndf:normative

# -------------------------------------------------------------- the artifacts

# Every file the flow makes, what it was made FROM and the stage that wrote it BY.
# Those two fields are the figure in `scripts/flow_report.py`: "the stage named
# above a box is the one that WROTE that file, and the arrows into it are what it
# read" is the report's own sentence about its own figure, and this is that
# sentence as data. A stage's outputs are every artifact whose `by` names it, so
# nothing is written down twice.
#
# THE SAME TWO FIELDS ANSWER A SECOND QUESTION, and it is worth knowing before
# editing a row here. Walked with the clock rather than a pen, `from` and `by`
# say whether what a stage last wrote is still CURRENT: every output present,
# and none of them older than anything it was made from. That is what
# `scripts/harness.py freshness` prints and what `scripts/flow.sh --reuse` acts
# on (TODO #104). So a `from:` left off a row is not only a missing arrow in a
# figure — it is a stage the check can no longer answer for, which it reports
# `unknown` and runs. Adding one is the cheaper of the two.
#
#   path     repo-relative, templated on the design
#   kind     clauses | pyloc | file | report | measured | dir | none — HOW to describe the box.
#            An artifact with no `kind` is not drawn: it is collected into the run
#            record and nothing more
#   title    the box's first line; `note` its second, unless the run measured
#            something better to say (`flow_report.py:graph_notes`)
#   from     what its stage read to produce it. Absent for an input to the flow
#   by       the stage that writes it. Absent for the same reason
#   at       col and row, an override. Without one, the column is this artifact's
#            depth in the `from` graph and the row its order within that column,
#            which is what lets a design whose flow has a shape nobody drew get a
#            figure anyway. The seventeen below carry theirs, so `fir`'s figure is
#            the one it has always been
#   collect  keep | stamp — kept in the run's own directory, or fingerprinted
#            there because it is large and regenerable
#   records  `stimulus` — this file is a stimulus tally, and the summary totals it
#   presence `optional` — the stage writes this only under a flag the flow does
#            not always pass, so its ABSENCE is not evidence of anything. Read
#            by the freshness check (`harness.py freshness`, TODO #104), which
#            would otherwise report the stage `absent` forever over a file no
#            run of this flow has ever written. Four rows carry it today, each
#            with its argument in `why:`: an artifact whose absence says nothing
#            is an artifact the graph is nearly not describing
#   vouches  `never` — an input that can make a stage STALE but can never on its
#            own make it CURRENT. The freshness check counts it when it is newer
#            than the outputs, and ignores it when asking whether anything on disk
#            can answer at all. `sdc` carries it: a constraint the stage is run
#            against, not the source it is made from
#   fingerprint  `make` | `keys <key>...` | `except <glob>...` — the part of
#            an input a stage reads, which is what its digest is taken over in the
#            stamp and the check (`harness.py fingerprint`). `make`: the make text
#            without its comments, blank lines and whitespace layout; `keys`: the
#            values of those top-level keys; `except`: a directory without the
#            files the globs match. Absent means the whole file's bytes.
#            `pnrcfg` and `vt` carry it, so a reworded comment leaves a stage
#            current and a changed value stales it (TODO #174). `make` and `keys`
#            are for a hand-written input; `except` may be on a generated
#            directory (`socpkg`, whose `doc/` no reader opens)
#   when     pycircuit | vendored — which KIND of design writes this file. Absent
#            means every design does, which is the common case and the one to
#            prefer. It exists because `synth` is one stage over two paths: a
#            design this repository generates RTL for is mapped by
#            `hdl/scripts/synth.sh`'s own yosys into `<build>/synth/`, and one
#            whose SystemVerilog is vendored is handed to ORFS's slang front-end
#            and comes back under `<build>/pnr/`. Same stage, same question, two
#            different files — and the discriminator is whether this design's
#            `rtl` stage RUNS, which its own `flow:` table states. Not whether
#            its pyCircuit source exists yet: `rv32i` declares the generator path
#            and has not written it, and `<build>/<top>.v` is still the file its
#            `synth` is going to map.
#
#            NOT a general per-design override, and it must not become one. A
#            stage that does not apply to a design is answered by that design's
#            own `flow:` row, and its artifacts drop out with it; this key is for
#            the narrower case where the stage DOES run and writes elsewhere.
#            `1_2_yosys.v` is the reason it cannot be a path template: that path
#            exists for `fir` too, where it is an ORFS intermediate belonging to
#            `pnr`, and attributing it to `synth` there would be a lie.
#   hdl      pycircuit | spire — which FRONT END writes this file, among designs
#            whose `rtl` runs. Absent means every one does. `ir` carries it:
#            `<top>.ir` is pyCircuit's linked design, and a design built from
#            its `rtl-spire:` block (`scripts/flow.sh --hdl spire`) elaborates
#            in Python and puts no IR on disk. The same narrow case as `when`
#            -- `rtl` runs and writes less -- and not an override: a stage only
#            one front end has is answered in `scripts/design.py`
#            (PYCIRCUIT_ONLY), and its artifacts drop out with it.
#   oracle   golden | firmware | differential — which KIND OF ORACLE writes this
#            file, for the `conform-*` legs' logs. A golden acceptance suite
#            leaves `pytest.log`, a design's own firmware leaves `run.log` and
#            the per-program logs under `fwsim/`. `scripts/design.py`
#            (`Design.oracle`) derives the kind from what the design carries and
#            `hdl/scripts/conform.sh` runs on the same answer, so the log a leg
#            writes and the log this graph looks for cannot disagree. It is not
#            `when:`: `mempool` is hand-written RTL (`when: vendored`) with a
#            golden suite, and a `when:` split held its legs `absent` against a
#            firmware log after every passing run (P-0025).
artifacts:
```

## Artifact `ndf` {#MAN-ART-001}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  ndf:
    title: <ndf>/
    path: <ndf>
    kind: clauses
    at: 0 0
```

## Artifact `src` {#MAN-ART-002}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  src:
    title: <src>/**.py
    path: <src>
    kind: pyloc
    note: the <hdl> DSL
    from: ndf
    by: impl
    at: 0 1
```

## Artifact `implgate` {#MAN-ART-003}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  implgate:
    title: ndf2rtl/gates.tsv
    path: <build>/ndf2rtl/gates.tsv
    kind: report
    note: five gates, source to golden
    from: [ndf, src]
    by: impl-gate
    collect: keep
    why: |
      The verdict the implementation was accepted by, re-measured. Two inputs for
      the reason `lecrep` has two: the gate is a claim about a PAIR -- these
      clauses and this pyCircuit source -- and an arrow from either one alone
      would read as a check of that file. The source side is what is being
      gated; the NDF side enters through the `golden` gate's suite, which is
      where a clause is held against the code.

      Not drawn from the emitted Verilog, though the middle three gates produce
      it: this stage runs before `rtl`, so an arrow from `<top>.v` would point
      backwards from a file that does not exist yet when the gate starts. What
      the gate makes on the way, `rtl` is the stage that owns.
```

## Artifact `lint` {#MAN-ART-004}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  lint:
    title: ndf-lint.txt
    path: <build>/ndf-lint.txt
    kind: report
    note: budget + coverage
    from: ndf
    by: spec
    collect: keep
    at: 1 0
```

## Artifact `surfacemap` {#MAN-ART-005}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  surfacemap:
    title: params/surface.tsv
    path: <build>/params/surface.tsv
    kind: report
    note: clause vs code, per fact
    from: [ndf, src]
    by: params
    collect: keep
    why: |
      Every fact the surface map compares, one row each with both values and the
      verdict -- `scripts/ndf_surface.py --tsv`, the whole table and not only the
      four-line summary the stage prints. It is the only stage that holds a
      design's clauses against the code implementing them, and until this file
      it wrote nothing: no box in the figure, no stamp for `--reuse`, and no
      record from one run to the next of HOW MUCH it compared -- the doctrine
      every stage with an independent oracle already follows with its
      `stimulus.tsv` (TODO #112). `spec`'s `ndf-lint.txt` is the same shape of
      stage and was always drawn.

      Two inputs for `implgate`'s reason: the verdict is a claim about a pair.
      `src` is the design's code root, the directory the map's own `code:` block
      imports from; a design with no pyCircuit source reaches the freshness
      check with only `ndf` behind it, and the map's own file is an input the
      manifest does not draw.

      No `at:`, checked rather than assumed. The derived slot is (2, 4), under
      `implgate`, the other box that reads the same pair, and in `fir`'s figure
      it lands there with its two arrows sharing `implgate`'s gutter. The
      only thing it displaces is `fwrun` and `confsynfw` one row down, and in
      `cva6-ara`'s figure, where `params` is n/a, the renderer compacts the row
      it would have held, so nothing visible moves.
```

## Artifact `ir` {#MAN-ART-041}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  ir:
    title: <top>.ir
    path: <build>/<top>.ir
    kind: file
    note: one IR, both backends
    from: src
    by: rtl
    hdl: pycircuit
    collect: stamp
    at: 1 1
```

## Artifact `verilog` {#MAN-ART-007}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  verilog:
    title: <top>.v
    path: <build>/<top>.v
    kind: file
    from: ir
    by: rtl
    collect: stamp
    at: 2 0
```

## Artifact `elab` {#MAN-ART-008}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  elab:
    title: <top>.elab.log
    path: <build>/<top>.elab.log
    kind: file
    note: yosys + driver gate
    from: verilog
    by: rtl
    collect: stamp
    at: 2 1
```

## Artifact `fwelf` {#MAN-ART-009}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  fwelf:
    title: fw/*.elf
    path: <build>/fw
    kind: dir
    note: the compiled test programs
    from: [ndf, socpkg]
    by: fw
    collect: stamp
    why: |
      The programs a `compute` design is verified WITH, drawn from the clauses
      rather than from the RTL: what a program has to exercise is a statement
      the NDF's verification layer makes, and the hardware it runs on is not an
      input to compiling it. The directory is the artifact because the count is
      the design's, not this file's -- one box whatever a design carries.

      `collect: stamp` rather than `keep`: an ELF is large, regenerable from
      source this repository holds, and what a report needs from it is that it
      existed and which bytes it was.
```

## Artifact `socpkg` {#MAN-ART-010}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  socpkg:
    title: soc/cva6ara_soc_pkg.sv
    path: <build>/soc
    kind: dir
    note: generated from hw/spec
    by: soc
    collect: stamp
    fingerprint: except doc/*
    why: |
      `fingerprint: except doc/*`: `gen-soc.sh` writes the register blocks'
      documentation into `doc/` beside the package, and no stage that reads this
      directory -- `synth`, `rtlsim`, `fw` -- opens it. A reworded `doc/uart.md`
      left `cva6-ara`'s synthesis stale on its board.

      The head of the SoC chain, and it has no `from:` because what it is
      generated from — `designs/<name>/hw/spec/` — is hand-written source, and
      the only hand-written source this figure has a node for is the NDF. Drawing
      an arrow from the clauses would be a different claim: the clauses say what
      the design must be, and this file says where its registers live, which the
      spec says and the NDF does not.
```

## Artifact `simmodel` {#MAN-ART-011}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  simmodel:
    title: sim/V<top>
    path: <build>/sim
    kind: dir
    note: the design, verilated
    from: socpkg
    by: rtlsim
    collect: stamp
    why: |
      A root box with no `from:`, and that is the honest shape rather than an
      omission: this model is built from the design's vendored SystemVerilog and
      its file lists, and no artifact in this manifest stands for those. The
      pyCircuit path has `src` because this repository writes it; a design whose
      RTL it only projects has no such node, and inventing one would draw an
      edge from a file no stage here produces.

      Since TODO #131c the directory holds every design's model, not only an
      SoC's: `hdl/scripts/rtlsim.py` builds a design without `hw/soc` into the
      same `<build>/sim` (its simulator module chooses the subdirectory). The
      edge from `socpkg` is the SoC's; a design without one has no `socpkg` box
      for it to start from.
```

## Artifact `fwrun` {#MAN-ART-012}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  fwrun:
    title: fwsim/*.run.log
    path: <build>/fwsim
    kind: dir
    note: each program's own verdict
    from: [simmodel, fwelf]
    by: conform-rtl
    oracle: firmware
    collect: keep
    why: |
      Two inputs, for the reason `lecrep` and `implgate` have two: the claim is
      about a PAIR — this model and this program — and an arrow from either
      alone would read as a property of that file. The model on its own executes
      nothing; the ELF on its own is a file that compiled.
```

## Artifact `cpp` {#MAN-ART-013}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  cpp:
    title: cpp/
    path: <build>/backends/cpp
    kind: dir
    note: backends/
    from: ir
    by: backends
    at: 2 2
```

## Artifact `sdc` {#MAN-ART-038}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  sdc:
    path: designs/<name>/pnr/constraint.sdc
    vouches: never
    why: |
      The timing constraints, as a flow INPUT and nothing more: no `by:` because
      it is written by hand, and no `kind:` because the figure has no box for it.
      Every row that reads it names it in `from:`, which is what makes it count:
      `synth` maps against its clock (yosys's abc and ORFS's front-end both take
      the period from it) and `pnr` places, routes and times against it. Without
      it, a changed clock left both stages `current` and `--reuse` skipped them
      over a constraint they had never seen (TODO #144a). The stages below them
      need no arrow of their own: `stale` propagates.

      `vouches: never`, because a constraint is not a source. A vendored design's
      `synth` names no other input on disk (its SystemVerilog has no node here),
      and an SDC older than the netlist would have reported that stage `current`
      where it was `unknown`, and run, before. A changed SDC stales; an unchanged
      one proves nothing.

      The design's own file, not the one `pnr.sh --clock-ns` derives under
      `<build>/pnr/sdc/`. That one is written FROM this one inside the stage, so
      it is not an input to it; and the design's file is the one the
      `constraints` role binds.
```

## Artifact `pnrcfg` {#MAN-ART-042}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  pnrcfg:
    path: designs/<name>/pnr/config.mk
    vouches: never
    fingerprint: make
    why: |
      The design's ORFS configuration, as a flow INPUT, for the reason `sdc` is
      one: ORFS reads every value in it -- the corner set, the Vt flavour, the
      utilisation, the density, the macro placement hooks -- and a manifest that
      did not name it left `pnr` current, and `--reuse` skipped it, over a Vt or
      corner change it had never seen (TODO #174). An input of `synthv` too,
      because a vendored design's `synth` is `pnr.sh --to synth` over this same
      file; not of `mapped`, which `synth.sh` maps with its own yosys and does
      not read it.

      `vouches: never`, because a configuration is not a source: an unchanged
      one says nothing about the netlist it was applied to. `fingerprint: make`,
      because most of the file is the comments that say why each value is what it
      is, and a reworded one must not cost a place and route. The make text is
      fingerprinted unexpanded rather than as the values make resolves: a
      resolved `$(WORK_HOME)` differs between checkouts and frozen copies, and
      restating a default ORFS already supplies is a change to the file, which
      the stage then answers for once.
```

## Artifact `vt` {#MAN-ART-043}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  vt:
    path: designs/<name>/design.yaml
    vouches: never
    fingerprint: keys vt
    why: |
      The threshold flavour the design states (`vt:`), and only that of its
      `design.yaml`: `hdl/scripts/synth.sh` maps the pyCircuit path's netlist
      against that flavour's liberties, so a changed `vt:` must stale `synth`
      (TODO #174). The rest of the file -- the flow table, its reasons, the
      title -- is not read by any stage this row is an input of, and a whole-file
      digest would stale synthesis over a reworded `n/a` reason.

      An input of `mapped` alone. ORFS reads its Vt from `pnr/config.mk`, which
      `pnrcfg` covers, and `scripts/design-consistency.py` holds the two to the
      same flavour; drawing this file into `pnr` as well would be an arrow from a
      file the stage does not open.
```

## Artifact `gds` {#MAN-ART-014}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  gds:
    title: 6_final.gds
    path: <build>/pnr/results/asap7/<top>/<variant>/6_final.gds
    kind: measured
    note: <gdsnote>
    from: [verilog, synthv, sdc, pnrcfg]
    by: pnr
    at: 5 0
    why: |
      Two sources, and unlike `lec`'s two they are ALTERNATIVES rather than a pair:
      `when:` makes `verilog` and `synthv` mutually exclusive, so exactly one of
      them is ever drawn and this artifact takes whichever one its design has. No
      new machinery — an edge whose source is not drawn is already dropped.

      `from: verilog`, not `from: mapped`, on the pyCircuit path. The design's own
      pnr/config.mk points ORFS at the emitted RTL and ORFS runs its own yosys over
      it, so the GDS does not descend from synth.sh's netlist — which is also why
      the two report different areas and why neither stage waits on the other.

      On the vendored path that separation does not exist and the arrow must not
      pretend it does: `synth` there IS `pnr.sh --to synth`, so the layout continues
      from the very netlist the synth stage stood behind.
```

## Artifact `mapped` {#MAN-ART-015}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  mapped:
    title: <top>.mapped.v
    path: <build>/synth/<top>.mapped.v
    kind: measured
    note: ASAP7 cells
    from: [verilog, sdc, vt]
    by: synth
    when: pycircuit
    collect: stamp
    at: 5 1
    why: |
      Below the GDS and beside it, not between the RTL and it. Both descend from
      the emitted Verilog and neither reads the other, so they are two boxes in one
      column rather than a chain, and the row-0 spine that ends at the GDS stays
      the path that actually reaches it.

      `when: pycircuit` because this is the netlist `hdl/scripts/synth.sh` maps
      itself, out of the `<top>.v` the `rtl` stage emitted. A design whose RTL is
      vendored has no such file and never will: its `synth` delegates to ORFS,
      and what it produces is `synthv` below.
```

## Artifact `synthv` {#MAN-ART-016}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  synthv:
    title: 1_2_yosys.v
    path: <build>/pnr/results/asap7/<top>/<variant>/1_2_yosys.v
    kind: measured
    note: ASAP7 cells, ORFS front-end
    from: [socpkg, sdc, pnrcfg]
    by: synth
    when: vendored
    collect: stamp
    why: |
      The same claim `mapped` makes — this design, mapped to cells — for the
      designs whose RTL this repository does not generate. `hdl/scripts/synth.sh`
      hands those to `pnr.sh --to synth`, so the gate netlist comes back in ORFS's
      own results tree rather than in `<build>/synth/`, and a figure that drew only
      `mapped` showed a green four-thousand-second stage with no output at all.

      `from: socpkg`, and it is the honest arrow rather than a convenient one. ORFS
      reads the source set `hw/syn/gen-sources.sh` assembles, and what makes that
      set a function of this repository is the generated register blocks and the
      memory-map package — `synth.sh` regenerates it first for exactly that reason.
      The hundreds of vendored SystemVerilog files it also names have no node here,
      because nothing in this repository writes them.
```

## Artifact `synthstat` {#MAN-ART-017}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  synthstat:
    path: <build>/pnr/reports/asap7/<top>/<variant>/synth_stat.txt
    by: synth
    when: vendored
    collect: keep
    why: |
      `area.txt`'s counterpart on the vendored path — yosys's own `stat` over the
      netlist beside it, which is where the cell count and the chip area come from
      when `synth.sh` did not do the mapping itself.
```

## Artifact `diffequiv` {#MAN-ART-048}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  diffequiv:
    title: diff-equiv/diff-equiv.tsv
    path: <build>/diff-equiv/diff-equiv.tsv
    kind: report
    note: now vs base, per check
    from: src
    by: diff-equiv
    collect: keep
    why: |
      One row per declared check: the module, the base commit resolved to its full
      id, the cut-points, the partitions proved, failed and left unknown, and the
      verdict. Drawn from `src` alone: both sides of the pair are built from the
      source by the stage itself, the reference from the base commit's tree, so the
      emitted `<top>.v` is not an input. The base commit is not a file and draws no
      arrow; it is in the row.
```

## Artifact `rtllint` {#MAN-ART-049}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  rtllint:
    title: lint/lint.tsv
    path: <build>/lint/lint.tsv
    kind: report
    note: findings per rule vs budget
    from: [verilog, pnrcfg, lintbudget]
    by: lint
    collect: keep
    why: |
      One row per rule: the count this run found, the design's budget for it and
      whether the count is over, at or under it; then the two inventories, the
      FSMs and the `vlx_` attributes read back. The findings themselves, one per
      line with where each is, are `findings.tsv` beside it, and the attributes,
      each with its instance and source line, `vlx.tsv`. Drawn from `verilog`: for
      a design whose RTL is its own SystemVerilog the read is the one ORFS makes
      from `pnrcfg`, which is why that is an input too, and the budget the counts
      are held to is the third.
```

## Artifact `lintbudget` {#MAN-ART-050}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  lintbudget:
    path: designs/<name>/lint-budget.tsv
    vouches: never
    why: |
      The counts `lint` holds a design's findings to, as a flow INPUT, for `sdc`'s
      reason: written by hand (or by `scripts/lint.py --update`), no `by:`, no box.
      Named so that a raised or lowered budget leaves `lint` stale and `--reuse`
      re-runs it, rather than keeping a verdict given against the old numbers.
      `vouches: never`: an unchanged budget says nothing about the RTL.
```

## Artifact `lecrep` {#MAN-ART-018}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  lecrep:
    title: lec/lec.tsv
    path: <build>/lec/lec.tsv
    kind: report
    from: [verilog, mapped]
    by: lec
    collect: keep
    at: 6 1
    why: |
      Both inputs, because `lec` is the one stage in the flow that reads two files
      and compares them — the gold side is the emitted Verilog, the gate side the
      mapped netlist, and the whole point is that they agree.
```

## Artifact `finalv` {#MAN-ART-019}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  finalv:
    title: 6_final.v
    path: <build>/pnr/results/asap7/<top>/<variant>/6_final.v
    kind: file
    note: the routed netlist
    from: [verilog, synthv, sdc, pnrcfg]
    by: pnr
    at: 6 0
    why: |
      `conform-pnr` reads this and not the GDS beside it. A figure of what each
      stage reads has to name the file the simulator opens, and nothing in this
      flow simulates a GDS. Both come out of ORFS in the same step, which is why
      they share a producer and neither descends from the other — and why the two
      alternative sources the GDS box explains are this box's as well.
```

## Artifact `confrtl` {#MAN-ART-020}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  confrtl:
    title: conform/rtl/pytest.log
    path: <build>/conform/rtl/pytest.log
    kind: report
    note: the oracle vs the RTL
    from: [verilog, hwrtl]
    by: conform-rtl
    oracle: golden
    at: 3 6
    why: |
      Two inputs that are alternatives, not a pair: the RTL a golden suite is
      pointed at is the `<top>.v` `rtl` emitted, or, for a design whose RTL is
      written by hand (`mempool`), its own sources (`hwrtl`). Each design keeps
      the one it has; the other drops out with its stage or its absence.
```

## Artifact `hwrtl` {#MAN-ART-051}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  hwrtl:
    path: designs/<name>/hw/rtl
    why: |
      Hand-written RTL, as a flow INPUT: no `by:` because no stage writes it, and
      no `kind:` because the figure draws only what this repository generates.
      `hdl/scripts/conform.sh` points the rtl leg of a golden suite at its
      filelist when `rtl` is n/a and `pnr/config.mk` names `VERILOG_FILES`; a
      directory, because the filelist's bytes are names and the sources it
      names are what that verdict is about. A design without one has no such
      path and nothing is compared.
```

## Artifact `confsyn` {#MAN-ART-021}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  confsyn:
    title: conform/synth/pytest.log
    path: <build>/conform/synth/pytest.log
    kind: report
    note: the same oracle, mapped
    from: [mapped, synthv]
    by: conform-synth
    oracle: golden
    at: 6 6
    why: |
      `mapped` or `synthv`, whichever this design's `synth` writes (`when:`
      splits them): a golden suite over hand-written RTL is pointed at ORFS's
      netlist, as a firmware run is (`confsynfw`).
```

## Artifact `confsynfw` {#MAN-ART-022}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  confsynfw:
    title: conform/synth/run.log
    path: <build>/conform/synth/run.log
    kind: report
    note: the firmware, on the netlist
    from: [synthv, fwelf]
    by: conform-synth
    oracle: firmware
    collect: keep
    why: |
      `confsyn`'s counterpart for a design whose oracle is its own firmware rather
      than an acceptance suite against a golden model. Same stage, same question —
      does this description of the design still do what the design is for — and a
      different log because a different thing was run: `hdl/scripts/rtlsim.sh
      --leg synth` builds a model out of the gate netlist and executes the very
      ELFs `conform-rtl` ran against the RTL.

      TWO INPUTS, and the second was missing until the freshness check asked for
      it (TODO #104). The sentence above says this log is what happened when
      THESE programs ran on THAT netlist — the same pair `fwrun` draws both
      edges for — and a graph that named only the netlist let `--reuse` report
      the stage current over firmware a `fw` re-run was about to rebuild. The
      arrow is what the paragraph above already claimed; it just was not drawn.

      What it does NOT carry is a `compared`/`matched` tally. Those count
      comparisons against an INDEPENDENT oracle, and these programs check
      themselves; a number there would make a self-check read as a differential
      test. A differential stage is what would earn those columns, and this
      design's manifest says why nothing here can serve it yet.
```

## Artifact `confpnr` {#MAN-ART-023}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  confpnr:
    title: conform/pnr/pytest.log
    path: <build>/conform/pnr/pytest.log
    kind: report
    note: the same oracle, routed
    from: finalv
    by: conform-pnr
    oracle: golden
    at: 7 6
```

## Artifact `confpnrfw` {#MAN-ART-024}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  confpnrfw:
    title: conform/pnr/run.log
    path: <build>/conform/pnr/run.log
    kind: report
    note: the firmware, on the routed netlist
    from: [finalv, fwelf]
    by: conform-pnr
    oracle: firmware
    collect: keep
    at: 7 7
    why: |
      `confsynfw`'s counterpart one stage on, and missing for the same reason
      `confsyn` once had no partner: `confpnr` names `pytest.log`, which only an
      acceptance suite writes. A vendored design's `conform-pnr` runs its own
      firmware on the routed `6_final.v` through `hdl/scripts/conform.sh
      --against pnr`, and writes `run.log`, never `pytest.log`; so the freshness
      check called cva6-ara's `conform-pnr` `absent` while the board showed it
      passing (TODO #122). `when:` splits the two exactly as it splits `confsyn`
      from `confsynfw`. `at: 7 7`, under `confpnr` (the two never apply to the
      same design): the derived slot drew `finalv`'s arrow backwards.
```

## Artifact `signoff` {#MAN-ART-025}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  signoff:
    title: signoff/signoff.txt
    path: <build>/<signoffdir>/signoff.txt
    kind: report
    note: three legs, three verdicts
    from: [gds, finalv]
    by: signoff
    at: 7 0
    why: |
      Two inputs for the reason `lec` has two — one question asked of two different
      files. DRC reads the drawn shapes in the GDS; the gate-level leg simulates the
      routed netlist. Showing only the GDS arrow would say signoff is a geometry
      check, and only the netlist arrow would say it is a simulation. It is the
      conjunction, and its box is where "would this survive a mask shop" is
      answered.
```

## Artifact `power` {#MAN-ART-026}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  power:
    title: power/power.txt
    path: <build>/power/power.txt
    kind: report
    note: watts, and their coverage
    from: finalv
    by: power
    collect: keep
    at: 7 1
    why: |
      `from: finalv` and not the GDS beside it: what this stage simulates is the
      routed netlist, the same file `conform-pnr` opens. It also reads the routed
      database for the parasitics, which no artifact row models — the figure names
      it in its own provenance line instead.

      The file carries `activity_coverage_pct` beside the watts because "annotated
      from a trace" is a range and not an answer: a trace that reached 12 % of the
      pins and one that reached all of them produce figures that print identically
      (TODO #108). Read the watts and the coverage together or neither.

      `at: 7 1` IS THE EXCEPTION THE OTHER COORDINATES ARE NOT, and it is here
      because the derivation gets this box wrong rather than because the figure
      was hand-tuned. Depth put it at column 5 — one column LEFT of the `finalv`
      it reads, which states `at: 6 0` — so `finalv -> power` ran backwards for
      186 px straight through the `gds` box and shared 29 px of line with
      `gds -> signoff`. Every box was honest and the picture was wrong, which is
      the defect class TODO #71 was about; TODO #103 is this one.

      Depth and a stated column cannot disagree without one of them losing. The
      spine `gds`, `finalv` and `signoff` sit on is stated, and a derived box
      whose source is on it is placed by a rule that never read those
      coordinates — so a stage arriving downstream of the spine needs a stated
      slot of its own or it lands behind its own input. Row 1 rather than a new
      column 8: row 1 is already what row 0's spine was measured into — `mapped`
      beside the GDS, `lecrep` beside the routed netlist — and this is the watts
      beside them. `signoff` stays the last box on the top row, which the reading
      guide (`docs/reading-status-reports.md`) says outright, and the figure
      does not grow.
```

## Artifact `ir-em-txt` {#MAN-ART-044}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  ir-em-txt:
    path: <build>/ir-em/ir-em.txt
    from: gds
    by: ir-em
    collect: keep
    why: |
      Collected and not drawn. `from: gds` because the IR report ORFS writes
      (`6_report.log`) is made in the same final step as the layout, and no
      artifact row models a log; the GDS is the file that moves with it. An
      exploration's record is `<build>/ir-em/<variant>/ir-em.txt`, as
      `power`'s is.
```

## Artifact `antenna-txt` {#MAN-ART-045}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  antenna-txt:
    path: <build>/antenna/antenna.txt
    from: gds
    by: antenna
    collect: keep
    why: |
      Collected and not drawn, for `ir-em-txt`'s reason: the route log it reads
      is not an artifact row, and the GDS is made from the same routed database.
```

## Artifact `check-pycc-stimulus` {#MAN-ART-027}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  # ---- collected, not drawn -------------------------------------------------
  # Each of these is a claim the report makes or a fingerprint it keeps, and none
  # of them is a box: a figure with a row per TSV would say nothing the stage
  # table does not. `flow.sh` used to carry this list twice, as `keep` and
  # `stamp` arrays tagged with the writing stage.

  check-pycc-stimulus:
    path: <build>/check-pycc/stimulus.tsv
    by: check-pycc
    collect: keep
    records: stimulus
```

## Artifact `conform-rtl-stimulus` {#MAN-ART-028}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-rtl-stimulus:
    path: <build>/conform/rtl/stimulus.tsv
    by: conform-rtl
    collect: keep
    records: stimulus
    presence: optional
    why: |
      Optional because a golden suite that keeps no tally writes none, and
      `hdl/scripts/conform.sh` then leaves `compared`/`matched` empty rather
      than writing a zero (`mempool`'s legs leave none). A suite that tallies
      (`fir`'s) and every firmware run write it; where it is on disk it is
      compared like any output, and the leg's required record is `verdict.tsv`
      beside it.
```

## Artifact `conform-rtl-verdict` {#MAN-ART-029}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-rtl-verdict:
    path: <build>/conform/rtl/verdict.tsv
    by: conform-rtl
    collect: keep
```

## Artifact `conform-synth-stimulus` {#MAN-ART-030}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-synth-stimulus:
    path: <build>/conform/synth/stimulus.tsv
    by: conform-synth
    collect: keep
    records: stimulus
    presence: optional
    why: |
      Optional for `conform-rtl-stimulus`'s reason.
```

## Artifact `conform-synth-verdict` {#MAN-ART-031}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-synth-verdict:
    path: <build>/conform/synth/verdict.tsv
    by: conform-synth
    collect: keep
```

## Artifact `conform-pnr-stimulus` {#MAN-ART-032}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-pnr-stimulus:
    path: <build>/conform/pnr/stimulus.tsv
    by: conform-pnr
    collect: keep
    records: stimulus
    presence: optional
    why: |
      Optional for `conform-rtl-stimulus`'s reason.
```

## Artifact `conform-pnr-verdict` {#MAN-ART-033}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  conform-pnr-verdict:
    path: <build>/conform/pnr/verdict.tsv
    by: conform-pnr
    collect: keep
```

## Artifact `drift-txt` {#MAN-ART-046}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  drift-txt:
    path: <build>/drift/drift.txt
    from: [area-txt, synthstat, finalv]
    by: drift
    collect: keep
    why: |
      One row per figure: the synthesised value, the routed one, their ratio, the
      clause whose band it is held to and the verdict. `from: finalv` stands for the
      routed record `pnr.txt`, which `pnr` writes in the same step and no artifact row
      models; `area-txt` and `synthstat` are the two alternative early ends, one per
      synthesis path, and the one a design does not have is dropped.
```

## Artifact `drift-stimulus` {#MAN-ART-047}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  drift-stimulus:
    path: <build>/drift/stimulus.tsv
    by: drift
    collect: keep
    records: stimulus
```

## Artifact `perf-stimulus` {#MAN-ART-039}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  perf-stimulus:
    path: <build>/perf/stimulus.tsv
    by: perf
    collect: keep
    records: stimulus
```

## Artifact `perf-table` {#MAN-ART-040}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  perf-table:
    path: <build>/perf/perf.tsv
    by: perf
    collect: keep
```

## Artifact `multidriven` {#MAN-ART-034}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  multidriven:
    path: <build>/<top>.multidriven.txt
    by: rtl
    collect: keep
```

## Artifact `compile-stats` {#MAN-ART-035}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  compile-stats:
    path: <build>/<top>.split/compile_stats.json
    by: rtl
    collect: keep
    presence: optional
    why: |
      `pycc` drops this beside the per-module Verilog, and only under
      `gen-rtl.sh --split` -- the flow's `rtl` stage emits one file and does not
      pass it. So the path is real, it is worth collecting when a split run left
      one, and its absence says nothing about the stage: `presence: optional` is
      what stops the freshness check reporting every `rtl` ABSENT forever over a
      file no run of this flow has ever written.
```

## Artifact `area-txt` {#MAN-ART-036}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  area-txt:
    path: <build>/synth/area.txt
    by: synth
    when: pycircuit
    collect: keep
```

## Artifact `synth-log` {#MAN-ART-037}
<!-- ndf: kind=arch layer=L3 status=draft since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  synth-log:
    path: <build>/synth/synth.log
    by: synth
    when: pycircuit
    collect: stamp
```

## Artifact `mlir` {#MAN-ART-006}
<!-- ndf: kind=arch layer=L3 status=deprecated since=0.1 refines=STG-ART-001 derived-from=harness.yaml -->

```text ndf:normative

  mlir:
    title: <top>.mlir
    path: <build>/<top>.mlir
    kind: file
    note: one file, both backends
    from: src
    by: rtl
    collect: stamp
    at: 1 1
```
