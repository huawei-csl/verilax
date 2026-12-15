# Source anchors — what the suite looks for inside a script's text

Some tests do not call a script. They read its source and lift a span out of it,
by a literal or a regex, and then run or inspect that span. Two examples are the
sequencer between `rc_word() {` and `exit "${worst}"`, and the `needs-stage` gate
starting at `need_var="FLOW_AFTER_${s//-/_}"`. A rebuilt script has to keep those
anchors too, or the test fails at the lift before it tests anything. Each table
lists every anchor the suite looked for, traced on 2026-10-26 with
`scripts/tests/apitrace.py`. Each anchor is JSON-encoded, so its exact
whitespace survives. `scripts/tests/test_harness_ndf_api.py` checks that each
one is still in its file ([[VER-API-001]]).

The anchors constrain only where code sits and how it is written. What the code
does is in the behaviour clauses: [[CLI-FLOW-001]] for the sequencer,
[[STG-STAGE-004]] for the `needs-stage` gate and `--reuse`, [[CLI-FLOW-002]] for
the self-copy and the run record, and [[CLI-REP-001]] for the live report. The
stage scripts have anchors of their own: 44 in `hdl/scripts/`, and one each in
`fw.sh`, `ndf-check.sh` and `wt.sh`. Those scripts are not rebuild targets of
this tree, so their anchors are not listed.

## `scripts/flow.sh` {#CLI-SRC-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-FLOW-001
     derived-from=scripts/flow.sh -->

`scripts/flow.sh` MUST contain each literal below, and each regex below MUST match its
text with `re.S | re.M`:

```text ndf:normative
how | anchor | read by
literal | "# ---------------------------------------------------------------- report" | test_status_board.py
literal | "scripts/src_copy.sh \"${CHECKOUT}\"" | test_moved_paths.py
literal | "DESIGN=\"${DESIGNS[0]}\"" | test_design_sequence.py
literal | "[ \"${#DESIGNS[@]}\" -gt 1 ] && run_sequence" | test_design_sequence.py
literal | "[ \"${STATUS[$need_stage]}\" != reused ]" | test_freshness.py
literal | "cp -f \"${FLOW_SELF}\" \"${RUN_DIR}/flow.sh\"" | test_self_copy.py
literal | "for f in run.tsv meta.tsv flow.sh; do" | test_self_copy.py
literal | "git diff-tree -r --name-only" | test_moved_paths.py
literal | "if [ \"${REUSE}\" = 1 ] && [ \"$(fresh_of \"$s\")\" = current ]; then" | test_freshness.py
literal | "live_report \"$s\"" | test_live_report.py
literal | "live_report() {" | test_live_report.py
literal | "meta src_written " | test_moved_paths.py
literal | "meta src_written_n" | test_moved_paths.py
literal | "meta running \"\"" | test_live_report.py
literal | "need_var=\"FLOW_AFTER_${s//-/_}\"" | test_freshness.py
literal | "printf '%s\\t%s\\t%s%s\\n' \"$s\" \"${STATUS[$s]}\" \"${SECS[$s]}\" \"${COST}\" >> \"${RUN_DIR}/run.tsv\"\n" | test_status_board.py, test_stage_cost.py
literal | "printf '%s' \"$?\" > \"${RUN_DIR}/.stage-rc\"; cost_rusage_exec; }" | test_stage_cost.py
literal | "COST=\"$(cost_cols)\"" | test_stage_cost.py
regex | "^cost_rusage_exec\\(\\) \\{[^\\n]*\\n.*?^\\}\\n" | test_stage_cost.py
regex | "^cost_cols\\(\\) \\{[^\\n]*\\n.*?^\\}\\n" | test_stage_cost.py
regex | "^cost_say\\(\\) \\{[^\\n]*\\n.*?^\\}\\n" | test_stage_cost.py
literal | "stage_deps() {" | test_stage_manifest.py
literal | "stage_impl() {" | test_stage_manifest.py
literal | "stage_pnr() {" | test_stage_manifest.py
literal | "stage_signoff() {" | test_signoff_gate.py, test_stage_manifest.py
literal | "{ ( set -e; run_stage \"$s\" ); " | test_freshness.py
regex | "^    need_var=\"FLOW_AFTER_\\$\\{s//-/_\\}\"$.*?^    fi$" | test_needs_stage.py
regex | "^([A-Z_]+)=" | test_stage_manifest.py
regex | "^FLOW_SELF=\"\\$\\{FLOW_SELF:-\\}\"$.*?^trap flow_self_rm EXIT$" | test_self_copy.py
regex | "^TREE_EXCLUDE=\\(.*?^esac" | test_build_root.py
regex | "^\\s*([A-Z_]+)=" | test_stage_manifest.py
regex | "^\\s*head1 \"\\$s\"\\s*$" | test_live_report.py
regex | "^rc_word\\(\\) \\{.*?^    exit \"\\$\\{worst\\}\"\\n\\}$" | test_design_sequence.py
regex | "^snapshot_tree\\(\\) \\{.*?^\\}" | test_moved_paths.py
regex | "^stage_([a-z_]+)\\(\\)" | test_stage_manifest.py
literal | "\nexit \"$(verdict_run_rc " | test_unserved_verdict.py
literal | "\n}\n" | test_relax_gate.py, test_stage_manifest.py
literal | "\"$s\" \"${skip}\" \"0\" \"$(na_reason \"$s\")\" >> \"${RUN_DIR}/run.tsv\"" | test_unserved_verdict.py
literal | "\"${root}/.flow-stamps/$1.tsv\"" | test_freshness.py
literal | ". hdl/scripts/verdict.sh" | test_stage_verdict.py
literal | "if [ -n \"${STOPPED}\" ]; then\n    case \"${STOPPED}\"" | test_unserved_verdict.py
literal | "meta yosys_flow " | test_report_tech_tools.py
literal | "no tools.tsv')\"\n" | test_report_tech_tools.py
literal | "ns_to_ps " | test_clock_ns_to_ps.py
literal | "pnr_relax() {" | test_relax_gate.py
literal | "run_stage \"$s\"" | test_freshness.py
literal | "run_stage() {" | test_stage_manifest.py
literal | "skip=\"unserved\"" | test_unserved_verdict.py
literal | "unserved_stage() { case \" ${DESIGN_UNSERVED:-} \"" | test_unserved_verdict.py
literal | "unstamp_stage \"$s\"" | test_freshness.py
literal | "unstamp_stage() {" | test_freshness.py
regex | "(?<![\\w-])meta ([a-z_]+) " | test_harness_ndf_cli.py
regex | "^\\. .*clock\\.sh" | test_clock_ns_to_ps.py
regex | "^cost_cols\\(\\) {[^\\n]*\\n.*?^}\\n" | test_stage_cost.py
regex | "^cost_rusage_exec\\(\\) {[^\\n]*\\n.*?^}\\n" | test_stage_cost.py
regex | "^cost_say\\(\\) {[^\\n]*\\n.*?^}\\n" | test_stage_cost.py
```

## `scripts/flow_report.py` {#CLI-SRC-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-REP-001
     derived-from=scripts/flow_report.py -->

`scripts/flow_report.py` MUST contain each literal below, and each regex below MUST match its
text with `re.S | re.M`:

```text ndf:normative
how | anchor | read by
literal | "PARTIAL_WHY" | test_pnr_gate.py
literal | "STOOD_BEHIND = " | test_pnr_gate.py
literal | "get(\"pnr\") in (*STOOD_BEHIND, \"PARTIAL\")" | test_pnr_gate.py
literal | "routed the design and did not close it" | test_pnr_gate.py
```
