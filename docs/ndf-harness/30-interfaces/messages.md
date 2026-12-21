# Messages — the words the checks print

The suite asserts on what `design.py check` and `harness.py check` say, not only
on whether they refuse, for example "soc: n/a with no why" or "is not one
of". These tables give every message each check can emit, as a template:
`{…}` holds the expression interpolated there, and `!r` means its `repr`.
`scripts/tests/test_harness_ndf_api.py` re-renders the messages from each
script's source and checks that the table matches them exactly ([[VER-API-001]]).

Each problem is one line. A check prints every one it finds, and exits 1 if
there are any ([[CLI-DES-001]], [[CLI-HAR-001]]).

The test reads each template from the source, so where it is written matters
as much as its words. A `design.py` row MUST be the first argument of an
`.append(...)` call written in the body of the function its `from` column
names: `problems`, `gaps` (the `gap` rows), `_check_signoff_drc`,
`_check_alt_rtl`, or the reader's `_scalar` and `_block`. A row whose `from` is
`parse_row`, `resolve_flow`, `stage_default` or `default_problems` is the same,
in that function of `scripts/manifest.py`, the one reader of both manifests
([[D-0046]]). A `harness.py` row MUST be the first argument of a `print(...)`
call written in the body of `cmd_check` itself, not in a helper it calls. That argument is a
string or an f-string, possibly `+`-joined or split across adjacent literals.
Each `{…}` holds the f-string's expression verbatim, with runs of whitespace
folded to one space. A template is listed once, however many calls emit it.

## `design.py`: problems, gaps and derived reasons {#CLI-MSG-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=DES-MAN-001
     derived-from=scripts/design.py -->

`problems()`, `_check_signoff_drc()`, `_check_alt_rtl()` and
`harness_key_problems()` MUST return these messages; `problems()` returns the reader's and the `flow:` table's too. `gaps()` MUST return the `gap` rows, for paths that are declared but
not yet on disk. `stage_verdict()` MUST give the two `derived` reasons for a
`params` or `unit` row that its field decides, and the `derived-hdl` reasons
for a pyCircuit-only stage of a view in another front end ([[DES-SYN-001]]),
with `{hdl}` that front end's name (`Spire HDL`):

```text ndf:normative
from | template
_check_signoff_drc | signoff-drc: {' '.join(decks)} is not the whole deck — either full/deep, or each deck of one split exactly once: {' | '.join(', '.join(sorted(s)) for s in SIGNOFF_DRC_SPLITS)}
_check_signoff_drc | signoff-drc: is set but the signoff row does not say run
_check_signoff_drc | signoff-drc: {spec!r} is not <deck>/<engine> with a deck of {', '.join(SIGNOFF_DRC_ENGINES)}
_check_signoff_drc | signoff-drc: {deck} runs on {'/'.join(sorted(SIGNOFF_DRC_ENGINES[deck]))}, not {engine!r} (hdl/scripts/signoff.sh says why)
harness_key_problems | harness: key {role!r} is malformed — a role is lower-case letters, digits and '-'
harness_key_problems | harness: {role!r} is not a role in harness.yaml
problems | no build: root — the design has nowhere to write
problems | no ndf: tree
problems | {', '.join(design.legacy)} — the flow is one `flow:` table now, a row per stage saying run, n/a or unserved (TODO #91)
problems | ndf: {design.ndf} does not exist
problems | no class: — nothing says which defaults from harness.yaml apply
problems | class: {design.harness_class!r} is not a class harness.yaml declares ({', '.join(M.classes(_HARNESS))})
_scalar | {where} is a {'map' if isinstance(value, dict) else 'list'}, where one value belongs
_block | {where} is not a block of `key: value` lines
problems | rtl.root is set but rtl.top is not — nothing names the top module
problems | rtl.root is set but rtl.entry is not — nothing names the file to run
problems | rtl.pycircuit is {design.pycircuit!r} — the flow knows pyCircuit 6 (toolchains/pycircuit6) only; pyCircuit 4 is retired (its last pin is the tag legacy/pyc4-pnr on huawei-csl/pyCircuit)
problems | rtl.in-reset is set but rtl.module is not — only the pyCircuit wrapper applies it
problems | rtl.in-reset entry {item!r} is not <port>=<non-negative integer>
problems | rtl.pycircuit is 6 but rtl.module is not set — nothing names the pyCircuit root module in rtl.entry
problems | build: {design.build} is also {other}'s build root — two designs would overwrite each other's artifacts
resolve_flow | flow: {stage!r} is not a stage (see scripts/flow.sh --list)
resolve_flow | flow: {stage} repeats the {klass} class's default from harness.yaml — delete the row
parse_row | {where}: {value.split(' ', 1)[0]!r} followed by prose is the old one-line form — write it as verdict: and why:
parse_row | {where}: {value!r} is not one of {', '.join(VERDICTS)}
parse_row | {where}: a row is `run`, or a map with verdict: and why:
parse_row | {where}: {key!r} is not a key a row takes (verdict, why)
parse_row | {where}: verdict {verdict!r} is not one of {', '.join(VERDICTS)}
parse_row | {where}: {verdict} with no why — an unexplained skip is a suppression
problems | flow: {stage} says run and {field_name} is empty — the stage has nothing to act on
problems | flow: {stage} says n/a and {field_name} names {value} — one of the two is wrong
_check_alt_rtl | {where} {hdl!r} is not a front end the flow knows ({', '.join(HDLS)})
_check_alt_rtl | {where} declares a second front end for a design with no rtl: root and top — it would have nothing to be a variant of
_check_alt_rtl | {where} {key!r} is not a key it takes ({', '.join(ALT_RTL_KEYS)}); the top module, tests and flow: table are the design's own
_check_alt_rtl | {where} {key} is not set
_check_alt_rtl | {where} root is rtl.root — the two sources would be one directory, and the impl stage would count both
_check_alt_rtl | {where} entry {entry} is not under its root {root_}
_check_alt_rtl | {where} reset {block['reset']!r} is not `sync|async [active-low] [port=<name>]`
gap | rtl.entry {design.entry} — the impl stage
gap | tests {design.tests} — the unit stage
gap | surface {design.surface} — the params stage
gap | surface test {design.surface_test} — the params stage
gap | rtl-{hdl}.entry {entry} — the impl stage under --hdl {hdl}
derived | no clause-to-code surface map is declared for this design
derived | no test root is declared for this design
derived-hdl | impl-gate: the acceptance gate drives pyCircuit's compile/link/emit (scripts/ndf2rtl.py); a {hdl} source is held to the NDF by the same oracle in conform-rtl instead
derived-hdl | backends: {hdl} emits Verilog and no C++ model; Verilator over that Verilog is the simulator (rtlsim), and no stage this design runs reads a C++ model
derived-hdl | check-pycc: a check of the pyCircuit toolchain, which a {hdl} build does not use
```

In the `_check_alt_rtl` rows, `where` is the block's key as the manifest spells
it, `rtl-<hdl>:`.

In the `parse_row` rows, `where` is `flow: <stage>` for a design's row and
`harness.yaml: stages.<stage>.default[.<class>]` for a stage's default, which
`harness.py check` prints. In the `_scalar` and `_block` rows it is the key as
the manifest spells it, `rtl.top` or `flow:`.

In the two `flow:` rows that name a field, `field_name` is the key as the
manifest spells it, colon included: `surface:` for `params`, `tests:` for
`unit`, and `value` is that field's value.

The signoff-drc check reads two constants, and `design.py` MUST define them
with these values. `SIGNOFF_DRC_ENGINES` is a `dict` from deck to a `set` of
engines, in the order shown, and `SIGNOFF_DRC_SPLITS` is a `tuple` of `set`s,
one per split, in the order shown ([[D-0013]]):

```text ndf:normative
SIGNOFF_DRC_ENGINES   full: deep · metal: deep, tiled · front: deep · near: deep, tiled · far: deep · lup: deep
SIGNOFF_DRC_SPLITS    metal, front, lup | metal, near, far, lup
```

A `signoff-drc:` value is a space-separated list of `<deck>/<engine>`. It MUST
be either `full/deep` alone, or each deck of one of the splits exactly once, and
it is allowed only when the design's `signoff` row says `run`. `near` and `far`
are `front` in two: `far` is its two rules that reach 1 mm, `near` the rest.

## `harness.py check` {#CLI-MSG-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-HAR-001
     derived-from=scripts/harness.py -->

`harness.py check` MUST print these messages, one per problem, then `ok: 0
problem(s)` or `FAIL: <n> problem(s)`. For a stage's `default:` it prints the
`stage_default` and `default_problems` rows, and a malformed default's
`parse_row` rows from [[CLI-MSG-001]]:

```text ndf:normative
from | template
cmd_check | role {name}: generator {gen!r} is not declared under generators:
cmd_check | role {name}: provenance {role.get('provenance')!r} is not declared
stage_default | {where} is missing — every stage answers for a design that does not list it
stage_default | {where} gives no answer for the {klass!r} class
default_problems | harness.yaml: stages.{stage}.default.{key} is not a class ({', '.join(classes(h))})
cmd_check | stage {name}: no map: — the stage table has a column for who owns it
cmd_check | stage {name}: reuse: {stage['reuse']} and no reuse-why: — --freshness prints that line as the verdict's reason
cmd_check | stage {name}: reuse-why: with no reuse: — it explains nothing
cmd_check | artifact {name}: no path:
cmd_check | artifact {name}: written by {art['by']!r}, which is not a stage
cmd_check | artifact {name}: drawn (it has a kind) and has no title
cmd_check | artifact {name}: at {at!r} is not a column and a row
cmd_check | artifact {name}: collected, and nothing says which stage wrote it
cmd_check | artifact {name}: presence: optional and no why: — say what writes it
cmd_check | artifact {name}: vouches {art['vouches']!r} — only `never` means anything
cmd_check | artifact {name}: vouches: never and no why: — say what it cannot answer for
cmd_check | artifact {name}: fingerprint {how!r} is not one of {', '.join(FINGERPRINTS)}
cmd_check | artifact {name}: fingerprint {how!r} — `keys` names the keys and `except` the globs, and nothing else takes arguments
cmd_check | artifact {name}: fingerprint on a file a stage writes — it is for a hand-written input
cmd_check | {name}: no `class:` — nothing says which harness this design needs
cmd_check | {name}: class {klass!r} is not one of {', '.join(manifest['classes'])}
cmd_check | role {name}: class {klass!r} is not declared under classes:
cmd_check | role {name}: {stage!r} is not a flow.sh stage (see scripts/design.py STAGES)
cmd_check | role {name}: binding kind {kind!r} is not declared under bindings:
cmd_check | stage {name}: requires: needs both a command and the missing: body to report when the path is not there
cmd_check | stage {name}: names {how + ['missing'] * bool(stage.get('missing')) or 'none'} of owner/body/missing — a stage runs a command, or has a body here, or reports a gap
cmd_check | stage {name}: {field} {value!r} is not one of {allowed}
cmd_check | stage {name}: needs-stage {need_stage!r} is not a stage in this file
cmd_check | stage {name}: owed {role!r} is not a role in this file
cmd_check | artifact {name}: made from {src!r}, which is not an artifact
cmd_check | artifact {name}: {field} {value!r} is not one of {allowed}
cmd_check | artifact {name}: is made, transitively, from itself
cmd_check | generator {gen}: writes {role!r}, which is not a role
cmd_check | {name}: harness.{role} is not a role in harness.yaml
cmd_check | {name}: {r['role']} resolves to {r['path']} via {r['via']} and also to {', '.join(r['conflicts'])} — two addresses for one artifact
cmd_check | stage {name}: admits-partial without a needs-stage it could relax
cmd_check | stage {name}: needs-stage {need_stage!r} does not run before it
cmd_check | stage {name}: <{left}> is not a template key ({', '.join(SHELL_VARS)})
cmd_check | generator {gen}: claims {role!r}, which names {manifest['roles'][role].get('generator')!r} instead
cmd_check | {name}: harness.{role} belongs to {'/'.join(role_classes(manifest['roles'][role]))}, not to {klass}
```

## `flow.sh`: what it refuses and warns about {#CLI-MSG-003}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-FLOW-001
     derived-from=scripts/flow.sh -->

`flow.sh` reports through two functions. `die <msg>` MUST print
`[flow] error: <msg>` to stderr and exit 1, and `warn <msg>` MUST print
`[flow] warn: <msg>` to stderr. The prefix, colon included, is wrapped in
`\033[31m` … `\033[0m` for an error and `\033[33m` … `\033[0m` for a warning.
The suite
asserts on the words. Every `die` and `warn` call in `flow.sh` MUST pass one of
these messages, given as the source spells the first line of its double-quoted
argument. A `die \` whose argument starts on the next line counts, and comment
lines do not. `${…}` and `$(…)` stay unexpanded, and a row ends where the source
line ends or at the first unescaped `"`, even one inside `$(…)`. A message may
continue on further lines, which this table does not show:

```text ndf:normative
call | first line
warn | $1 is not on PATH — $2
warn | could not fingerprint ${1}'s inputs — the next --reuse runs it again
warn | deps: a real run stops here until the above is in place; the dry run goes on
die | no pyCircuit checkout at ${PYCIRCUIT_ROOT}. Populate the pin with
warn | pycircuit not built at ${PYCIRCUIT_BIN} — build it from this checkout (toolchains/README.md):
warn |   LLVM_CONFIG=\$MLIR_PREFIX/bin/llvm-config PYC_BUILD_TESTING=OFF bash ${PYCIRCUIT_ROOT}/tools/pyc build
warn | sv2v not on PATH — rtl cannot flatten pyCircuit's SystemVerilog (toolchains/README.md)
warn | the Spire toolchain is not usable — hdl/scripts/spire-toolchain.sh install (toolchains/README.md § Spire)
warn | toolchains/openroad is not initialised here or in the main checkout (pnr and signoff cannot run)
die | stage ${s}: harness.yaml gives it no command and no missing body
warn | --relax-clock has no target to start from: no \`set clk_period\` in ${DESIGN_SDC}
warn | attempt ${n} did not produce a judgeable run (pnr.sh exit ${rc}) — the search stops here
warn | ${DESIGN_TOP} does NOT meet its ${CLOCK_TARGET_PS} ps target — it closes at ${winner_ps} ps
warn |   the layout this run stands behind is variant ${winner};
warn |   conform-pnr measures IT; signoff and power wait for a layout that closes at the target,
warn |   so they are not-run, and base keeps the target's own evidence.
warn |   ${DESIGN_SDC} is unchanged: moving the target means moving its NDF clause first.
warn | ${DESIGN_TOP} closed at NONE of the ${RELAX_ATTEMPTS} clocks tried, ${RELAX_FLOOR_NS} ns included
warn |   that is a finding about the design, not a failed search — relax.tsv lists every attempt
die | --design was given an empty name — a stray comma in '${DESIGNS[*]}'
die | --design names '${d}' twice, and the second run would overwrite the
die | no design manifest for '${d}' — scripts/flow.sh --designs
warn | ${d} was signalled (exit ${rc}) — stopping the sequence here
warn | stopped by SIG${SEQ_STOPPED} after ${d} — the sequence ends here; ${d}'s own run finished
die | unknown option: $1
die | --cores / PNR_CORES was given '${PNR_CORES}', which is not a positive thread count
die | --build names ONE root and --design names ${#DESIGNS[@]} runs.
die | --hdl selects one design's rtl-${HDL}: block and --design names ${#DESIGNS[@]} runs.
die | --hdl ${HDL}: name a front end a design declares as rtl-<name>: (e.g. spire); pyCircuit is what no --hdl means
die | --hdl ${HDL}: ${DESIGN} cannot be read in that front end (above)
die | --build ${BUILD_ROOT}: that directory cannot be created
die | --build ${BUILD_ABS} contains this repository.
die | --build ${BUILD_ABS}: cannot be expressed relative to ${REPO_DIR}
die | no design manifest for '${DESIGN}' — scripts/flow.sh --designs
die | harness.yaml does not describe the flow — scripts/harness.py check
die | harness.yaml gives ${s} a shell body and stage_${s//-/_}() is not in this file
die | could not take the frozen copy of ${CHECKOUT} this run reads (scripts/src_copy.sh)
die | could not link this run's output roots into ${SRC_DIR}
die | the frozen copy has no manifest for '${DESIGN}': ${DESIGN_ENV}
die | harness.yaml in the frozen copy does not describe the flow: ${STAGE_ENV}
die | ${DESIGN}'s build root moved from ${_build_was} to ${DESIGN_BUILD} while this run started; run again
die | --clock-ns wants a number of nanoseconds, got '${CLOCK_NS}'
die | --clock-ns ${CLOCK_NS} rounds to ${CLOCK_PS} ps — pick a period ORFS can use
die | --clock-ns has nothing to swap: ${DESIGN_SDC} does not exist.
die | --clock-ns has nothing to swap: no \`set clk_period\` in ${DESIGN_SDC}
die | --clock-ns and --relax-clock ask different questions:
warn | --artifacts says how to print --freshness and this run was not asked for one
die | --reuse and --relax-clock ask incompatible things of the same directory:
warn | freshness could not be measured — nothing is reused and nothing is vouched for
die | --mem-floor was given '${MEM_FLOOR_GIB}', which is not a size in GiB
die | another flow run (pid ${OTHER}) is measuring ${BUILD_SHOWN} right now.
warn | stale lock ${LOCK#
die | an experiment (pid ${OTHER}) is measuring ${BUILD_SHOWN} right now.
warn | stale lock ${EXP_LOCK#
die | unknown stage: $s (see --list)
warn | --exclude ${x}: this run was not going to run it
die | --exclude left no stages to run
warn | this run skips ${#STALE_SKIPPED[@]} stage(s) whose artifacts are NOT current:
warn |   ${s} — $(fresh_why 
warn |   The stages below them will read what is on disk. Nothing here refuses
warn |   that — it is what --from and --exclude are for — but the numbers this
warn |   run produces describe those files and not the tree they came from.
warn |   scripts/flow.sh --design ${DESIGN} --freshness is the whole picture.
warn | EXPLORATORY clock ${CLOCK_NS} ns (${CLOCK_PS} ps), not ${DESIGN_SDC}'s ${CLOCK_TARGET_PS} ps target
warn |   pnr and signoff measure variant ${PNR_VARIANT}; base is left untouched
warn |   synth still maps against the SDC — its area.txt has no variant to write into
warn | mem-floor: ${KILLED_WHY} — stopped ${s} after ${SECS[$s]}s
warn |   The run stopped ITSELF. Nothing was OOM-killed and no neighbouring process
warn |   was touched, which is the whole difference this makes: run.tsv, meta.tsv and
warn |   every stage log are intact and name the cause. Like any stopped run it
warn |   still writes a report, and it leads with this stop — what the run had
warn |   measured before the floor fired is exactly what the floor exists to save.
warn |   --mem-floor 0 disarms it, and a host that then runs out is left to
warn |   systemd-oomd, which kills on pressure across the whole user slice and not
warn |   only this run — that is how one run took three of another project's
warn |   shells with it (TODO #100).
warn | stopped by ${STOP_WHY}
warn |   the report covers what the run established BEFORE the stop — it is not a complete flow
warn |   the partial record and its reason are ${RUN_DIR#
warn | a stage wrote into this run's own sources (${#SRC_WRITTEN[@]} path(s)) -- a stage must write only under its build root:
warn |   $(printf '%s ' 
warn | status report could not be written
warn | the candidate results ledger could not be written
```

A row MUST NOT be reworded without its call, and a call MUST NOT be added
without its row. `scripts/tests/test_harness_ndf_api.py` extracts the calls
with the rule above and compares the two lists ([[VER-API-001]]).
