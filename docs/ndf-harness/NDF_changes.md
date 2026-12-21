# NDF change log — `docs/ndf-harness/`

**One entry per landed change to [this tree](.), newest first.**

The protocol is the one [`../../designs/NDF.md`](../../designs/NDF.md) sets out
under **The change log**, and that file is the authority on it. In short: write
the entry in the same change as the clause edits; never edit an earlier entry
except to append a `Correction (YYYY-MM-DD):` line; name the `open/Q-*` or
`decisions/D-*` that records any divergence from a source; and treat `since=`
and any baseline bump as needing explicit human approval.

---

### 2026-12-21 — a conform leg's log is split by the oracle's kind

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/stages.md`, `30-interfaces/cli.md`, `decisions/` ·
  prefix `STG`, `CLI` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** `harness.yaml`, `scripts/design.py`, `scripts/harness.py` and
  `hdl/scripts/conform.sh` at this commit; the two hand-written-RTL designs whose
  `conform-rtl`/`conform-synth` read `absent` right after returning ok.
- **Clauses added:** `D-0057`.
- **Clauses modified:** `STG-ART-001` (an `oracle` row, and what it applies to);
  `CLI-ENV-001` (a `DESIGN_ORACLE` row); `CLI-FLOW-002` (a `design_oracle` row in
  `meta.tsv`, which the report's figure reads). No `since=` or baseline change.
- **Invalidates:** nothing. Every design but the two answers as before.

---

### 2026-12-21 — the governance API: problems a chore cannot own, problems left untouched, a stale snapshot

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/python-api.md` · prefix `CLI` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** `scripts/harness.py` and `scripts/inflight.py` at this commit.
- **Clauses added:** —
- **Clauses modified:** `CLI-API-001`: `problem_owner_problems` no longer takes a
  recurring item for an open problem's owner; `problem_touched`,
  `problem_stale_warnings`, `PROBLEM_STALE_DAYS` and `INFLIGHT_STALE_HOURS` listed;
  `print_todo` takes `touched` and says when its cached cluster and tmux rows are
  stale; `inflight_brief` also returns the idle interactive sessions. All
  governance, outside the flow's behaviour (CHR-SCOPE-001), so no behaviour clause
  moves. No `since=` or baseline change.
- **Invalidates:** nothing.

---

### 2026-12-21 — `problems-file`: a resolved problem files itself

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/cli.md`, `30-interfaces/python-api.md` · prefix `CLI` ·
  baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the weekly review's W2-P13, accepted by the user 2026-12-21:
  `wt.sh verify` went red on 2026-12-20 when a problem was resolved in place under
  *Open*. `scripts/harness.py`'s new `problems-file [<path>] [-n]` moves each
  PROBLEMS.md entry to the section its `Status:` names, and the private half's
  commit runs it before staging the file.
- **Clauses added:** none
- **Clauses modified:** `CLI-HAR-001` (a `problems-file` row, out of scope like
  `todo` under `CHR-SCOPE-001`); `CLI-API-001` (a `file_problems` row). No `since=`
  or baseline change.
- **Invalidates:** nothing. No stage, role or verdict reads either.

---

### 2026-12-21 — "out of sync" asks the stamp; a generated directory's docs are no input

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/freshness.md`, `30-interfaces/stages.md`, `10-architecture/manifest/09-artifacts.md`,
  `30-interfaces/messages.md`, `decisions/D-0056.md` · prefixes `STG` `D` ·
  baseline `spec-v0.1`
- **Kind:** refined, decision
- **Source:** `scripts/harness.py`, `scripts/flow_report.py` and `harness.yaml`
  at this commit; the boards of `rv32i` and `cva6-ara` ([[D-0056]]).
- **Clauses added:** `D-0056`
- **Clauses modified:** `STG-FRESH-003` (the `except <glob>...` fingerprint),
  `STG-FRESH-004` (a stamp row answers for an input under any spelling of its
  path), `STG-ART-001` (`fingerprint` takes `except`, which may sit on a
  generated artifact; `make` and `keys` still may not). No `since=` or baseline
  change.
- **Invalidates:** `cva6-ara`'s `synth`, `rtlsim` and `fw` stamps (stale once).

---

### 2026-12-21 — a noise sample for a design that reads its own SystemVerilog

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/noise.md`, `decisions/D-0055.md` · prefix `HAR` ·
  baseline `spec-v0.1`
- **Kind:** refined, decision
- **Source:** `hdl/scripts/pnr.sh` and `hdl/scripts/synth.sh` at this commit, and
  the cvfpu-fma runs [[D-0055]] records.
- **Clauses added:** `D-0055`
- **Clauses modified:** `HAR-NOISE-002` (a design whose sources ORFS reads
  through slang is permuted inside that read, after `proc`, public names kept
  public, instead of being refused; other designs without an emitted netlist are
  still refused). No `since=` or baseline change.
- **Invalidates:** nothing recorded. No `noise.yaml` existed for the four
  designs it opens to sampling.

---

### 2026-12-21 — the differential gate proves what `sat` leaves with ABC (D-0055)

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/07-stages.md`, `decisions/D-0055.md` (new) ·
  prefixes `MAN`, `D` · baseline `spec-v0.1`
- **Kind:** decision, manifest
- **Source:** the user's choice of 2026-12-21; `scripts/diff_equiv.py`'s `sat-timeout`,
  `abc-timeout`, `cap_sat` and `abc_prove`
- **Clauses added:** [`D-0055`](decisions/D-0055.md)
- **Clauses modified:** the `diff-equiv` stage's `why:` (both engines; PARTIAL is what
  neither closed). No `since=` or baseline change.
- **Invalidates:** nothing recorded: every PASS so far was `sat`'s, and stays so.

---

### 2026-12-21 — who chose a freedom, and an agent's choice predicted first (D-0054)

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/freedoms.md`, `50-verification/acceptance.md`,
  `decisions/D-0054.md` (new), `README.md` · prefixes `HAR`, `VER`, `D` ·
  baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** the proposal's alignment r3, milestone N11, agreed by the user
  2026-12-21; `scripts/freedoms.py`'s `Proposed-by:` trailer and `proposal` column
- **Clauses added:** `HAR-FREE-004`, [`D-0054`](decisions/D-0054.md)
- **Clauses modified:** `HAR-FREE-001` (the `Proposed-by:` trailer, and the two
  columns it adds to the ledger); `VER-FREE-001` (verifies `HAR-FREE-004` too,
  and says what the test shows of it). No `since=` or baseline change.
- **Invalidates:** nothing. Every row ledgered so far reads `—` in both new
  columns; a malformed `Proposed-by:` line now fails `freedoms.py check`.

---

### 2026-12-21 — the `constraints` role is `generated` (D-0053)

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/05-roles.md`, `10-architecture/manifest/06-generators.md`,
  `50-verification/acceptance.md`, `decisions/D-0053.md` · prefixes `MAN`, `VER`, `D` ·
  baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the user's decisions of 2026-12-21; `scripts/ndf2constraints.py --gate`
  reading every design `current` or `agrees`
- **Clauses added:** [`D-0053`](decisions/D-0053.md)
- **Clauses modified:** `MAN-ROLE-006` (`provenance: generated`, its `why:`);
  `MAN-GEN-004` (`reads:` the tree's `ndf.yaml`, and a note on the row forms, the
  PULP suite by reference and inherited clauses); `VER-GEN-001` (two generated roles,
  not one). No `since=` or baseline change.
- **Invalidates:** `harness.py report`'s survive line, 9 → 10 of 20 (README's headline
  moves with it). No stage's verdict or artifact changes.

---

### 2026-12-21 — the program corpus written by a loop: `ndf2programs` exists

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/06-generators.md`, `05-roles.md`
  (absorbed from `harness.yaml`), `decisions/D-0052.md` (new) · prefixes `MAN`
  `D` · baseline `spec-v0.1`
- **Kind:** manifest, decision
- **Source:** [[D-0052]], the user's choice of 2026-12-21;
  `scripts/ndf2programs.py` and its first run over `rv32i`.
- **Clauses added:** `D-0052`
- **Clauses modified:** `MAN-GEN-003` (`script: scripts/ndf2programs.py`,
  `provenance: agentic`, its gate and evidence; the note says what the tree
  states and what the first run found), `MAN-ROLE-015` (606 programs; the role
  stays `hand` and says why). No `since=` or baseline change.
- **Invalidates:** `harness.py report`'s generator count, 6 of 7 → 7 of 7, and
  the roles they own, 12 → 13 of 21. The roles that survive a new NDF are
  unchanged: `program-corpus` stays `hand`.

---

### 2026-12-21 — `todo-cap`, and claims that live outside the list

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/cli.md`, `30-interfaces/python-api.md` · prefix `CLI` ·
  baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the weekly review's W2-P10, accepted by the user 2026-12-21:
  `scripts/harness.py`'s new `todo-cap <old> <new>`, which refuses a list edit that
  grows an open item over 80 lines, and `meridian_agents()` reading the claims
  meridian now keeps in `.meridian/claims/` instead of the list.
- **Clauses added:** none
- **Clauses modified:** `CLI-HAR-001` (a `todo-cap` row, out of scope like `todo`
  under `CHR-SCOPE-001`); `CLI-API-001`'s `meridian_agents` row (a live claim marks
  its item). No `since=` or baseline change.
- **Invalidates:** nothing. No stage, role or verdict reads either.

---

### 2026-12-16 — `macro-views:`: a design's memory macros, bound from `rtl` to `lec`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/cli.md`, `30-interfaces/python-api.md` · prefix `CLI` ·
  baseline `spec-v0.1`
- **Kind:** modified
- **Source:** the user, 2026-12-16 (h264's Q-004, reading 1, as a route any
  design can take): `design.yaml`'s new `macro-views:`, read by
  `scripts/design.py`; h264's D-0017
- **Clauses added:** none.
- **Clauses modified:** `CLI-ENV-001` (`DESIGN_MACRO_VIEWS`) and `CLI-API-005`
  (`Design.macro_views`). No `since=` or baseline change.
- **Invalidates:** nothing counted; no stage was added (`gen-rtl.sh`,
  `lint.py`, `synth.sh` and `lec.sh` read the views when a design has them).

---

### 2026-12-15 — `diff-equiv`: a differential gate, ranked, and the ledger reads a design's own history

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/freedoms.md`, `10-architecture/manifest/` (regenerated),
  `decisions/` · prefixes `HAR` `MAN` `D` · baseline `spec-v0.1`
- **Kind:** added, modified
- **Source:** the user, 2026-12-15 (TODO #211, the proposal's bridgehead): the gate
  a stage of this repository, on the `equivalence` rung, and the ledger reading a
  design's own repository; [[D-0051]]
- **Clauses added:** `D-0051`; `MAN-STAGE-038` (stage `diff-equiv`) and
  `MAN-ART-048` (artifact `diffequiv`), written by `scripts/ndf2manifest.py
  --absorb` from `harness.yaml`
- **Clauses modified:** `HAR-FREE-002` (`diff-equiv` on the `equivalence` rung);
  `HAR-FREE-001` (the ledger also reads the trailers of a design another
  repository tracks, and says when the board cannot match its sources). No
  `since=` or baseline change.
- **Invalidates:** nothing counted. The flow has 38 stages, 24 of them
  verification; the README's counts moved with it. `freedoms.py ledger`'s rows on
  this repository's `main` are unchanged.

### 2026-12-15 — `inflight`: the work running anywhere, each with the item it serves

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/cli.md`, `30-interfaces/python-api.md` · prefixes `CLI` ·
  baseline `spec-v0.1`
- **Kind:** modified
- **Source:** the user, 2026-12-15: a mechanism to track the work going on in
  other workflows, its goal and its intermediate results; the shape (one
  `harness.py inflight` table; work linked by a launch tag, TODO text as the
  fallback) confirmed the same day.
- **Clauses added:** none
- **Clauses modified:** `CLI-HAR-001` (the governance subcommand `inflight`);
  `CLI-FLOW-002` (the `meta.tsv` key `item`); `CLI-API-001` (`print_todo` takes
  `inflight`; the governance row `inflight_brief`). No `since=` or baseline change.
- **Invalidates:** nothing counted. `harness.py report`'s figures are unchanged.

### 2026-12-15 — TT decides setup again; the slow corner is reported beside it

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/noise.md`, `20-behavior/flow-stages.md`,
  `30-interfaces/python-api.md`, `decisions/` · prefixes `HAR` `STG` `CLI` `D` ·
  baseline `spec-v0.1`
- **Kind:** modified, added
- **Source:** the user, 2026-12-15; [[D-0050]], which supersedes point 1 of
  [[D-0049]]
- **Clauses added:** `D-0050`
- **Clauses modified:** `HAR-NOISE-006` (the deciding corner is the typical one;
  the slow corner is reported (`REPORT_CORNERS`) and decides nothing; a reported
  corner's slack has its own floor); `STG-BODY-009` (`corner-sta.tcl` widens
  `CORNERS` by `REPORT_CORNERS`; the `reported_corners` row); `CLI-API-004`
  (`corner_row` marks a reported corner); `D-0049` (a superseded-in-part
  banner). No `since=` or baseline change.
- **Invalidates:** the SS-optimised `pnr` runs made under D-0049 point 1 (fir
  and fir10ghz on 2026-12-15). Every NDF period stands.

### 2026-12-15 — The slow corner decides setup; a closure clears the noise floor at that corner

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/noise.md`, `20-behavior/flow-stages.md`,
  `30-interfaces/python-api.md`, `decisions/` · prefixes `HAR` `STG` `CLI` `D` ·
  baseline `spec-v0.1`
- **Kind:** added, modified
- **Source:** the weekly review W1 (W1-P6), accepted by the user 2026-12-14;
  [[D-0049]]
- **Clauses added:** `HAR-NOISE-006`; `D-0049`
- **Clauses modified:** `STG-BODY-009` (a slack inside the noise floor at the
  deciding corner is an unmet `setup`; the per-corner rows `corner-sta.tcl`
  adds to `pnr.txt`); `CLI-API-004` (the row `corner_row`). No `since=` or
  baseline change.
- **Invalidates:** every routed figure of the nine designs that now declare
  `wc` (`aes`, `cv32e40p`, `cvfpu-fma`, `fir`, `fir10ghz`, `ibex`, `jpegdec`,
  `rv32i`, `serial-link`). Their `pnr` is stale until re-run, and their periods
  are expected to rise. fir10ghz's 113 ps closure is inside its floor.

### 2026-12-15 — `todo` marks the items meridian has an agent on

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/python-api.md` · prefixes `CLI` · baseline `spec-v0.1`
- **Kind:** modified
- **Source:** the user, 2026-12-15: recurring items read OVERDUE while meridian
  was already running them.
- **Clauses added:** none
- **Clauses modified:** `CLI-API-001` (`print_todo` takes `agents`, defaulting to
  `meridian_agents()`; the new governance row `meridian_agents`). No `since=` or
  baseline change.
- **Invalidates:** nothing counted. `harness.py report`'s figures are unchanged.

### 2026-12-15 — The tree catches up with two weeks of code: stage verdict rules, flow contracts, the API tables

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/flow-stages.md`, `20-behavior/verdicts.md`,
  `30-interfaces/cli.md`, `stages.md`, `design-manifest.md`, `messages.md`,
  `outputs.md`, `python-api.md`, `source-anchors.md`,
  `50-verification/acceptance.md`, the `unit` and `lec` stage entries ·
  prefixes `STG` `HAR` `CLI` `DES` `VER` `MAN` `D` · baseline `spec-v0.1`
- **Kind:** added, refined
- **Source:** the weekly walk of the 105 commits from e9da6d33 to 10c489f3 that
  touched `harness.yaml`, `scripts/`, `hdl/`, `toolchains/` or `Makefile`. 29
  edited this tree themselves; of the other 76, those out of scope by
  [[CHR-SCOPE-001]] (a design's own files, worktrees, TODO, hooks, skills,
  clean-room and cluster tooling) or with no behaviour change were left. The rest
  are recorded here, with the why in [[D-0048]]. The commits are 684b7b98,
  6665cda8 and 65b231c9 (pnr gate); 1d88997c, b072f571, 088a29ef and d4b28b61
  (lec); 676956c9 (split DRC); 65b231c9 and 1b8ad364 (verdict library);
  b47e31e8 and fdda9dad (exit 42 and unserved); bad59607 (unit); 02e2fc40
  (rounding); e8907a37 (power `--driver`); 276d26c0 (`FLOW_BUILD_ROOT`);
  77793e5e (dry-run `deps`); 025fe11e (`eval` of stdout); 575181cf (tracked
  designs); a402f55a (`harness:` keys); 60a13d46 (ndf2rtl `--note`/`--deny`);
  f0002072 (ndf2constraints); a4cf5838 (surface `expr`); 6d68c800, 14a546f0,
  3d70e024 and 05505036 (Spire); 90d4a53a (pyCircuit pin); ec8f7c96, 06915bf6
  and feb2d6b9 (`tools.tsv`, tech rows, `vt_from`); 19668b83 (flow_report's
  names); 4bba5971 (the stdlib-only sentences D-0046 made false).
- **Clauses added:** `STG-BODY-009` (pnr.sh's six-axis gate), `STG-BODY-010`
  (lec.sh's rows, ABC after-reset check, exit), `STG-BODY-011` (a split DRC
  deck's record), `STG-BODY-012` (rtl's pyCircuit pin check), `STG-BODY-013`
  (the Spire route of `rtl`), `STG-BODY-014` (the technology rows),
  `STG-BODY-015` (a surface map's `expr`), `HAR-VRD-004` (the verdict library),
  `CLI-DES-002` (designs listed from git), `CLI-GEN-002` (ndf2constraints),
  `CLI-API-007` (`scripts/verdict.py`), `VER-VRD-001`
  (`test_stage_verdict.py`), `D-0048`.
- **Clauses modified:** `STG-BODY-001` (Spire check details, the tool table,
  the dry-run probe); `STG-BODY-005` (pnr.sh reads `--clock-ns` back by the
  same rounding); `STG-BODY-008` (`--driver`, `activity_driver`);
  `STG-STAGE-005` (the red line for a 42 that is a failure); `CLI-HAR-001`
  and `CLI-DES-001` (read through `manifest.py`, no longer stdlib-only, no
  cross-check of two readers: [[D-0046]]); `CLI-STG-001` (`FLOW_MISSING_42`);
  `CLI-FLOW-001` (`--dry-run` row, ns-to-ps rounding, `FLOW_BUILD_ROOT` and
  `run_build`, `eval` of stdout only, the Spire variables); `CLI-FLOW-002`
  (`tools.tsv`'s format); `CLI-REP-001` (reads `tools.tsv`; what a run's
  record holds); `CLI-GEN-001` (ndf2rtl `--deny`, `--note`); `CLI-OUT-007`
  (tracked designs); `CLI-MSG-001` (`harness_key_problems`'s two messages, and
  the test now scans that function); `DES-HAR-001` (key form, `env` refuses);
  `CLI-API-001` to `CLI-API-004` (48 traced names added; `known_designs`'
  meaning); `CLI-SRC-001` (21 traced flow.sh anchors); `VER-CLI-001` (the exit
  order is now tested); `VER-API-001` (through `CLI-API-007`); `VER-FMT-001`
  (what `wt.sh verify` lints); `MAN-STAGE-004` and `MAN-STAGE-019` via
  `harness.yaml`'s `why:` and `ndf2manifest --absorb` (pytest's interrupt is
  FAIL; a top not proven transitively is PARTIAL). `scripts/tests/apitrace.py`
  now also traces `scripts/verdict.py`, and `test_harness_ndf_api.py` knows the
  `Pattern` kind and the new table. No `since=` or baseline change.
- **Invalidates:** nothing counted. Every clause states what `main` already
  does; no verdict, figure or manifest row moves.

### 2026-12-15 — `gate=`: a verif clause's strength, in the ladder's rungs

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/ndf-format.md`, `decisions/` · prefixes `FMT` `D` ·
  baseline `spec-v0.1`
- **Kind:** refined
- **Source:** the user's choice of 2026-12-14 to put a gate-strength key on
  verif clauses, valued from [[HAR-FREE-002]]; recorded in [[D-0047]].
- **Clauses added:** `D-0047`
- **Clauses modified:** `FMT-META-001` (the `gate` row: on `kind=verif` only, a
  rung of `HAR-FREE-002`; the paragraph saying it describes today's check and
  that an absent key is not a finding). No `since=` or baseline change.
- **Invalidates:** nothing counted. `scripts/ndf.py` accepts the key, refuses a
  value off the ladder or on another kind, and `coverage` prints the per-rung
  split; `scripts/freedoms.py` reads the ladder through the same reader.
  `fir` and `fir10ghz` carry it on every verif clause.

### 2026-12-15 — The manifests are YAML with one reader, and stages default per class

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/design-manifest.md`, `30-interfaces/stages.md`,
  `30-interfaces/messages.md`, `30-interfaces/python-api.md`, the
  `10-architecture/manifest/` catalogue · prefixes `DES` `STG` `CLI` `D` ·
  baseline `spec-v0.1`
- **Kind:** modified
- **Source:** the weekly review of 2026-12-14 (manifests that are YAML, one
  reader, stage defaults per design class), accepted by the user, and the
  user's choices of 2026-12-15 recorded in [[D-0046]].
- **Clauses added:** `DES-FLOW-002` (each stage has a default per class; a
  design lists only its deviations; an inherited reason is marked);
  `CLI-API-006` (`scripts/manifest.py`'s names); `D-0046`.
- **Clauses modified:** `DES-MAN-001` (`flow:` optional, `class:` chooses the
  defaults, an inherited `run` is not a claim); `DES-SYN-001` (YAML through
  `scripts/manifest.py`, every scalar a string, a repeated key refused);
  `DES-FLOW-001` (a skip row is a `verdict:`/`why:` map, the one-line form
  refused by name, a row repeating its default refused); `STG-STAGE-001` (the
  `default` field); `CLI-MSG-001` and `CLI-MSG-002` (the reader's and the
  defaults' messages; the stage-list cross-check between two readers is gone
  with the second reader); `CLI-API-002` (`M`, `_HARNESS`); `CLI-API-005`
  (`Design.rows`, `declared`, `shape`); every stage clause of
  `07-stages.md`, regenerated with its `default:`; `STG-MAP-002` (a design
  answers by its own row or its class's default, so a new stage edits
  `harness.yaml`); `VER-DES-001` (what `check` refuses now). No `since=` or
  baseline change.
- **Invalidates:** nothing counted. Every design resolves to the same verdict
  for every stage as before; one reason (a design's `rtlsim`) regains the
  sentence the old reader dropped.

### 2026-12-15 — every run writes a candidate results ledger

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/messages.md` · prefixes `CLI` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** `scripts/results_ledger.py`, which `flow.sh` now calls after the
  status report so that every headline figure has a row naming its run, commit
  and command (`designs/<d>/RESULTS.tsv` once recorded).
- **Clauses added:** none
- **Clauses modified:** `CLI-MSG-003` (one `warn` line added, for a candidate
  ledger that could not be written). No `since=` or baseline change.
- **Invalidates:** nothing counted.

### 2026-12-15 — `todo` prints what waits on the user first, and names unowned problems

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/python-api.md` · prefixes `CLI` · baseline `spec-v0.1`
- **Kind:** modified
- **Source:** the weekly review's proposal on what waits on the user, accepted by
  the user 2026-12-14: one list of waiting decisions, and every open problem owned.
- **Clauses added:** none
- **Clauses modified:** `CLI-API-001` (`print_todo` takes PROBLEMS.md's entries as
  `problems`, defaulting to none, and prints the NEEDS USER INPUT list before the
  burn-down). No `since=` or baseline change.
- **Invalidates:** nothing counted. `harness.py report`'s figures are unchanged.

### 2026-12-15 — `harness.py` gains `todo-archive`, a governance subcommand

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/cli.md` · prefixes `CLI` · baseline `spec-v0.1`
- **Kind:** refined
- **Source:** `scripts/harness.py`'s new `todo-archive [-n]`, which moves closed
  items out of the private TODO list into its monthly archive.
- **Clauses added:** none
- **Clauses modified:** `CLI-HAR-001` (a `todo-archive` row, out of scope like
  `todo` and `worktrees` under `CHR-SCOPE-001`). No `since=` or baseline change.
- **Invalidates:** nothing. No stage, role or verdict reads it.

### 2026-12-14 — `report` keeps the README's quoted headline true

- **Author:** agent · **Commit:** this entry's
- **Scope:** `30-interfaces/outputs.md`, `decisions/D-0045.md` (new) · prefixes
  `CLI` `D` · baseline `spec-v0.1`
- **Kind:** refined, decision
- **Source:** [[D-0045]]; the user's direction of 2026-12-14.
- **Clauses added:** `D-0045`
- **Clauses modified:** `CLI-OUT-004` (every run holds `README.md`'s
  `harness-report` region to the two lines of `HAR-VRD-003`, rewriting it only
  when it differs). No `since=` or baseline change.
- **Invalidates:** nothing counted. `harness.py report`'s figures are unchanged;
  the README's region already agreed with them.

### 2026-12-14 — `impl` regenerated once from a tree alone: aes

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/05-roles.md` (absorbed from
  `harness.yaml`) · prefixes `MAN` · baseline `spec-v0.1`
- **Kind:** manifest
- **Source:** the clean-room regeneration of `aes` on 2026-12-14,
  `designs/aes/hw/regen/README.md`: `scripts/ndf2rtl.py` with the original
  source, tests and history out of reach, its transcript audited.
- **Clauses added:** none
- **Clauses modified:** `MAN-ROLE-003` (the `impl` role's `why:` names the run
  as the first demonstrated regeneration). `provenance: agentic` was already
  the role's class; no `since=` or baseline change.
- **Invalidates:** nothing counted. `harness.py report`'s figures are unchanged.

### 2026-12-14 — the stream comparator written from the tree: `ndf2comparator` exists

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/06-generators.md`, `05-roles.md`,
  `07-stages.md` (absorbed from `harness.yaml`), `decisions/D-0044.md` (new) ·
  prefixes `MAN` `D` · baseline `spec-v0.1`
- **Kind:** manifest, decision
- **Source:** [[D-0044]]; `scripts/ndf2comparator.py`, `scripts/stream_join.py`
  and the first run of `rv32i`'s `isa` stage.
- **Clauses added:** `MAN-GEN-007` (the generator), `D-0044`
- **Clauses modified:** `MAN-ROLE-017` (`generator: ndf2comparator`; the `why:`
  says the generator exists and why the role stays `hand`), `MAN-STAGE-017`
  (the `why:` says what a design with no backend driver judges). No `since=` or
  baseline change.
- **Invalidates:** `harness.py report`'s generator count, 5 of 6 → 6 of 7, and
  the roles they own, 11 → 12 of 21. The roles that survive a new NDF are
  unchanged. `rv32i`'s `isa` row moves from `unserved` to `run`.

### 2026-12-14 — the SDC generated from a tree's constraint clauses: `ndf2constraints` exists

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/06-generators.md`, `05-roles.md`
  (absorbed from `harness.yaml`), `decisions/D-0043.md` (new) · prefixes `MAN`
  `D` · baseline `spec-v0.1`
- **Kind:** manifest, decision
- **Source:** [[D-0043]]; `scripts/ndf2constraints.py` and its first `--gate` run.
- **Clauses added:** `D-0043`
- **Clauses modified:** `MAN-GEN-004` (`script`, `provenance: generated`,
  `reads`, `gate`, `evidence`, `reproduce`, the note), `MAN-ROLE-006` (the
  `why:` says the generator exists and why the role stays `hand`). No `since=`
  or baseline change.
- **Invalidates:** `harness.py report`'s generator count, 4 of 6 → 5 of 6, and
  the roles they own, 10 → 11 of 21. The roles that survive a new NDF are
  unchanged. `designs/fir/pnr/constraint.sdc` is now generated.

### 2026-12-10 — what a figure is worth in another: the objective kind

- **Author:** andri · **Commit:** this entry's
- **Scope:** `30-interfaces/ndf-format.md`, `20-behavior/objective.md` (new),
  `50-verification/acceptance.md`, `decisions/D-0042.md` (new), `README.md`
  (layout) · prefixes `FMT` `HAR` `VER` `D` · baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** [[D-0042]]; a request for interest on AI for chip design, whose
  open problem (an area target with no power term) came from this material.
- **Clauses added:** `FMT-OBJ-001`, `HAR-OBJ-001`, `HAR-OBJ-002`,
  `VER-OBJ-001`, `D-0042`
- **Clauses modified:** `FMT-META-001` (the `objective` kind, `rates=`,
  `reference=`), `FMT-KW-001` (an objective carries a keyword). A format change,
  approved by the user in D-0042. No `since=` or baseline change; `since=0.1` on
  the new clauses.
- **Invalidates:** nothing measured. `ndf.py check` warns on `cva6-ara`
  (`CON-AREA-001` with `CON-POWER-001`, no objective) and on `mempool`
  (`CON-AREA-001` with `CON-POW-001`); each budget carries the one warning.
  `fir10ghz`'s report gains a score row.

### 2026-12-10 — early estimates held to the routed result: drift as an error with a limit

- **Author:** andri · **Commit:** this entry's
- **Scope:** `20-behavior/drift.md` (new), `10-architecture/manifest/07-stages.md`,
  `09-artifacts.md` (absorbed from `harness.yaml`), `decisions/D-0041.md` (new),
  `README.md` · prefixes `HAR` `MAN` `D` · baseline `spec-v0.1`
- **Kind:** added, decision, manifest
- **Source:** [[D-0041]]
- **Clauses added:** `HAR-DRIFT-001`…`005`; `D-0041`; `MAN-STAGE-037` (`drift`),
  `MAN-ART-046` (`drift-txt`), `MAN-ART-047` (`drift-stimulus`) by
  `ndf2manifest.py --absorb`
- **Clauses modified:** `MAN-STAGE-027` (`perf`): `on-exit-2: partial`, and its band
  per drained trace in place of report-only with no band. No `since=` or baseline
  change; `since=0.1` on the new clauses is tentative, pending the human approval the
  protocol requires.
- **Invalidates:** every board's `perf` row (PARTIAL where a trace is outside the
  band) and a new `drift` row on every design that runs `synth` and `pnr`: `aes`
  (area 1.88) and `jpegdec` (fmax 14.5) read PARTIAL.

### 2026-12-10 — each freedom a change used, the check that cleared it, and how strong that check is

- **Author:** agent · **Commit:** this entry's
- **Scope:** `20-behavior/freedoms.md` (new), `50-verification/acceptance.md`,
  `decisions/D-0040.md` (new), `README.md` (layout) · prefixes `HAR` `VER` `D` ·
  baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** [[D-0040]]; a request for interest on AI for chip design, which asks
  how the freedom a specification opens and the cost of discharging it are scored.
- **Clauses added:** `HAR-FREE-001` (the `Uses:` / `Cleared-by:` trailers, and
  the ledger `scripts/freedoms.py` generates from them), `HAR-FREE-002` (the
  strength ladder, read out of the clause at run time), `HAR-FREE-003` (the
  `wt.sh verify` gate on a moved option value), `VER-FREE-001`
  (`scripts/tests/test_freedoms.py`), `D-0040`. Tentative `since=0.1` on each.
- **Clauses modified:** none.
- **Invalidates:** nothing measured. Every branch that moves an option value now
  needs a `Uses:` trailer to land; the three moves already on `main` show in the
  ledger as `undeclared`.

### 2026-12-09 — a design hardened by block answers `ir-em` and `antenna` block by block

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/07-stages.md` (absorbed from `harness.yaml`),
  `decisions/D-0039.md` (new) · prefixes `MAN` `D` · baseline `spec-v0.1`
- **Kind:** decision, manifest
- **Source:** [[D-0039]]
- **Clauses added:** `D-0039`
- **Clauses modified:** `MAN-STAGE-032` (`ir-em`) and `MAN-STAGE-033` (`antenna`):
  `admits-partial: by-block`, and the block-by-block reading; the stage-key
  legend and `STG-STAGE-001`'s fields gain `admits-partial`; `CLI-MSG-002` its check;
  `CLI-SPAN-002` (the gate's admission) and
  `CLI-STG-001` (`FLOW_ADMITS_<s>`). No `since=` or baseline change.
- **Invalidates:** xiangshan's `ir-em` and `antenna` rows, `unserved` → `run`.

### 2026-12-09 — `ir-limit:` names an inherited clause as `<project>:<ID>`

- **Author:** agent · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/07-stages.md` (absorbed from `harness.yaml`) ·
  prefix `MAN` · baseline `spec-v0.1`
- **Kind:** manifest, refined
- **Source:** [[D-0038]]; the mempool-pulp tree's convention for a clause it inherits
  unchanged (`mempool:<ID>`, its README § Conventions).
- **Clauses added:** none
- **Clauses modified:** `MAN-STAGE-032` (`ir-em`): a deltas-only tree names the limit
  clause it inherits as `<project>:<ID>`, resolved through its `ndf.yaml`'s sources
  (`design.py ir_limit_tree`). No `since=` or baseline change.
- **Invalidates:** mempool-pulp's `ir-em` and `antenna` rows, `unserved` → `run`.

### 2026-12-09 — `ir-em` and `antenna` read what ORFS already measures

- **Author:** andri · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/07-stages.md`, `09-artifacts.md` (absorbed
  from `harness.yaml`), `30-interfaces/cli.md`, `30-interfaces/python-api.md`,
  `decisions/D-0038.md` (new) · prefixes `MAN` `CLI` `D` · baseline `spec-v0.1`
- **Kind:** decision, manifest, added
- **Source:** [[D-0038]]
- **Clauses added:** `D-0038`; `MAN-ART-044` (`ir-em-txt`), `MAN-ART-045`
  (`antenna-txt`) by `ndf2manifest.py --absorb`
- **Clauses modified:** `MAN-STAGE-032` (`ir-em`) and `MAN-STAGE-033` (`antenna`):
  a command each (`hdl/scripts/orfs_checks.py`) where there was a `missing:`
  body; `CLI-ENV-001` (`DESIGN_IR_LIMIT`, from `design.yaml`'s new `ir-limit:`)
  and `CLI-API-005` (`Design.ir_limit`). No `since=` or baseline change.
- **Invalidates:** every board's `ir-em` and `antenna` rows, for the designs that
  now answer `run`. `fir10ghz`'s `ir-em` FAILs at 5.11 % against 5 %.

### 2026-12-09 — the industrial tasks no stage does are stages every design answers

- **Author:** andri · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/07-stages.md` (absorbed from
  `harness.yaml`), `decisions/D-0037.md` (new) · prefixes `MAN` `D` · baseline
  `spec-v0.1`
- **Kind:** decision, manifest, added
- **Source:** [[D-0037]]
- **Clauses added:** `D-0037`; `MAN-STAGE-028`…`036` (`cdc`, `upf`, `dft`,
  `sta-si`, `ir-em`, `antenna`, `eco`, `dfm-fill`, `tapeout`, each with a
  `missing:` body and no command) by `ndf2manifest.py --absorb`
- **Clauses modified:** none. No `since=` or baseline change.
- **Invalidates:** nothing measured. Stage counts go from 27 to 36 (14 + 22).
  Every design's run / applicable figure gains its `unserved` rows (`fir`:
  19 / 19 to 19 / 26), and a run without `--allow-missing` now exits 2.

### 2026-12-09 — the pnr noise sample is permuted after `proc`; fir10ghz's floor measured

- **Author:** andri · **Commit:** this entry's
- **Scope:** `20-behavior/noise.md`, `50-verification/acceptance.md`,
  `decisions/D-0036.md` · prefixes `HAR` `VER` `D` · baseline `spec-v0.1`
- **Kind:** corrected
- **Source:** [[D-0036]]
- **Clauses added:** none
- **Clauses modified:** `HAR-NOISE-001` (a `pnr` sample that routes but misses
  timing is kept); `HAR-NOISE-002` (the `pnr` sample is the emitted RTL permuted
  after `proc` and handed to ORFS as its source, not ORFS's canonicalize hook,
  which was measured to reach nothing); `VER-NOISE-001` (pins that);
  `D-0036` (what the hook cost). No `since=` or baseline change.
- **Invalidates:** the `pnr` samples taken through the hook; none was recorded.

### 2026-12-09 — each design's measured noise floor; a delta within it is noise

- **Author:** andri · **Commit:** this entry's
- **Scope:** `20-behavior/noise.md` (new), `50-verification/acceptance.md`,
  `30-interfaces/python-api.md`, `decisions/D-0036.md` (new) · prefixes `HAR`
  `VER` `CLI` `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** [[D-0036]]
- **Clauses added:** `HAR-NOISE-001`…`005` (a floor per design from name
  permutations at `synth` and `pnr`, recorded in its `noise.yaml`; the sample
  differs in names only; the board shows the floor or `unmeasured`; a delta
  within it is reported as noise; an A/B before a long run); `VER-NOISE-001`;
  `D-0036`.
- **Clauses modified:** `CLI-API-004` (`synth_block` and `pnr_block` take the
  table's Noise floor row as `noise`, defaulting to none). No `since=` or
  baseline change.
- **Invalidates:** nothing measured. Every design but fir10ghz reads
  `unmeasured` until its floor is measured.

### 2026-12-09 — every stage that runs records what it cost

- **Author:** andri · **Commit:** this entry's
- **Scope:** `30-interfaces/stages.md`, `30-interfaces/cli.md`,
  `30-interfaces/source-anchors.md`, `decisions/D-0035.md` (new) · prefixes
  `STG` `CLI` `D` · baseline `spec-v0.1`
- **Kind:** refined, decision
- **Source:** [[D-0035]]
- **Clauses added:** `D-0035`
- **Clauses modified:** `STG-STAGE-004` (a stage that ran carries `cpu_s` and
  `peak_rss_kib` after an empty reason column in `run.tsv`); `CLI-REP-001` (the
  state file gains `cpu_s rss_kib`; the board shows each row's cost and the
  bottom line totals the run's); `CLI-SRC-001` (the `run.tsv` row literal
  changes, and the cost capture's anchors are added). No `since=` or baseline
  change.
- **Invalidates:** nothing measured. Rows recorded before this change have no
  cost and read `—`.

### 2026-12-09 — physical bounds on every quoted figure; a branch may not measure less

- **Author:** andri · **Commit:** this entry's
- **Scope:** `20-behavior/bounds.md` (new), `50-verification/acceptance.md`,
  `decisions/D-0034.md` (new) · prefixes `HAR` `VER` `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** [[D-0034]]
- **Clauses added:** `HAR-BND-001`…`006` (the board checks every figure it quotes
  against its bound, and a broken bound fails the stage that wrote it);
  `HAR-MEAS-001` `HAR-MEAS-002` (`wt.sh verify` refuses a branch that drops
  performance counters, tests or corpus files unless a decision names the
  path); `VER-BND-001` `VER-MEAS-001`; `D-0034`
- **Clauses modified:** none. `CLI-REP-001`'s board gains a section and a
  stage may now be FAIL for a figure outside its bound; its state rules are
  unchanged.
- **Invalidates:** nothing measured. Every figure on the boards in the tree
  holds every bound.

### 2026-12-09 — a stage's configuration is one of its inputs

- **Author:** andri · **Commit:** this entry's
- **Scope:** `10-architecture/manifest/09-artifacts.md`, `20-behavior/freshness.md`,
  `30-interfaces/stages.md`, `decisions/` · prefixes `MAN` `STG` `D` · baseline `spec-v0.1`
- **Kind:** added, refined, decision
- **Source:** [[D-0033]]; `pnr.sh` reads `designs/<name>/pnr/config.mk`, `synth.sh`
  reads `design.yaml`'s `vt:`, and neither was an input of the stage that reads it
- **Clauses added:** `D-0033`, `MAN-ART-042` (artifact `pnrcfg`), `MAN-ART-043`
  (artifact `vt`)
- **Clauses modified:** `MAN-SECT-009` (the header documents `fingerprint`);
  `MAN-ART-015` (`mapped`), `MAN-ART-016` (`synthv`), `MAN-ART-014` (`gds`) and
  `MAN-ART-019` (`finalv`) gain their new `from:`
  entries; `STG-ART-001` (new optional field `fingerprint`, and its two rules);
  `STG-FRESH-001` (an input carries its fingerprint rule); `STG-FRESH-002`
  (rule 10 compares fingerprints; a stamp with no digest of an input is no
  match); `STG-FRESH-003` (the `make` and `keys` fingerprints); `STG-FRESH-004`
  (the stamp records them); `STG-FRESH-006` (a third form each for rules 8 and
  12). No `since=` or baseline change.
- **Invalidates:** no number. `synth` and `pnr` of fir, fir10ghz and rv32i,
  current until now, read stale once, because their stamps hold no digest of the
  config; `--reuse` re-runs them and the next stamps record it.

### 2026-12-09 — ORFS gets ASAP7's corner temperatures from the liberties

- **Author:** andri · **Commit:** this entry's
- **Scope:** `20-behavior/flow-stages.md`, `decisions/` · prefixes `STG` `D` · baseline `spec-v0.1`
- **Kind:** refined, decision
- **Source:** [[D-0032]]; ORFS's `platforms/asap7/config.mk` (TC 0C, BC 25C)
  against the ASAP7 liberties (TT 25 °C, FF 0 °C)
- **Clauses added:** `D-0032`
- **Clauses modified:** `STG-BODY-006` (a fourth behaviour: `pnr.sh`, and
  `signoff.sh` likewise, pass `TC_`/`BC_`/`WC_TEMPERATURE` from the liberties
  on ORFS's command line; title and "Three" → "Four"). No `since=` or baseline
  change.
- **Invalidates:** no number. Nothing in the pinned ORFS reads the
  temperature variables. `pnr.txt`'s `orfs_temperature` changes from `0C` to
  `25C` at TT on the next P&R run; fir's existing record keeps `0C` and the
  report flags it as a run from before the override.

### 2026-12-09 — `meta.tsv` records the Yosys the measuring stages run

- **Author:** andri · **Commit:** this entry's
- **Scope:** `30-interfaces/cli.md`, `decisions/` · prefixes `CLI` `D` · baseline `spec-v0.1`
- **Kind:** refined, decision
- **Source:** [[D-0031]]; a run record saying Yosys 0.51 (PATH) over synthesis,
  equivalence and P&R run by a 0.63 `YOSYS_EXE`
- **Clauses added:** `D-0031`
- **Clauses modified:** `CLI-FLOW-002` (new key `yosys_flow`, copied from
  `tools.tsv`'s Yosys row; `yosys` stays the one on PATH, its row now says what
  runs it; the run directory's `tools.tsv` is named). No `since=` or baseline
  change.
- **Invalidates:** nothing measured. Records from before have no `yosys_flow`;
  the report renders them as before.

### 2026-12-08 — the status board's shared explanations move to one reading guide

- **Author:** andri · **Commit:** this entry's
- **Scope:** `30-interfaces/python-api.md`, `10-architecture/manifest/09-artifacts.md`
  (and its source in `harness.yaml`) · prefixes `CLI` `MAN` · baseline `spec-v0.1`
- **Kind:** modified
- **Source:** `docs/reading-status-reports.md` (new, outside this tree): what every
  board shares — the verdicts, the columns, each figure box — written once and
  linked from the top of each board, which now carries only its design's facts
- **Clauses modified:** `CLI-API-004` (`BOX_CAPTION` is gone; `GDS_PATH`, the
  caption's one design-dependent sentence, and `GUIDE_DOC` take its row);
  `MAN-ART-026` (an explanatory comment: the reading guide, not the figure's
  caption, says `signoff` is the last box on the top row). No `since=` or
  baseline change.
- **Invalidates:** nothing measured. The board's presentation is outside this
  tree ([[D-0012]]); `CLI-REP-001`'s state rules are unchanged.

### 2026-12-08 — the report figure draws a Spire run as Spire

- **Author:** andri · **Commit:** this entry's
- **Scope:** `30-interfaces/stages.md`, `10-architecture/manifest/09-artifacts.md`
  (and its source in `harness.yaml`) · prefixes `STG` `MAN` · baseline `spec-v0.1`
- **Kind:** modified
- **Source:** [[D-0030]]; the first `--hdl spire` report, whose figure called the
  Spire source "the pyCircuit DSL" and drew a `<top>.ir` box the run never wrote
- **Clauses modified:** `STG-STAGE-003` (a `note:` may use `<hdl>`, the run's
  front end; the figure drops an artifact whose `hdl:` names another front end
  and draws its inputs straight to its outputs); `MAN-ART-002` (`src`'s note is
  `the <hdl> DSL`). No `since=` or baseline change.
- **Invalidates:** nothing. A pyCircuit run's figure is unchanged.

### 2026-12-08 — a design may declare a second front end; `flow.sh --hdl` selects it

- **Author:** andri · **Commit:** this entry's
- **Scope:** `30-interfaces/design-manifest.md`, `stages.md`, `cli.md`,
  `messages.md`, `outputs.md`, `python-api.md`, `20-behavior/flow-stages.md`,
  `10-architecture/manifest/09-artifacts.md` (and its source in
  `harness.yaml`), `decisions/D-0030.md` (new) · prefixes `DES` `STG` `CLI`
  `MAN` `D` · baseline `spec-v0.1`
- **Kind:** modified, decision
- **Source:** [[D-0030]]
- **Clauses added:** `D-0030`
- **Clauses modified:** `DES-MAN-001` (the `rtl-<hdl>` row; a view builds under
  `<build>/<hdl>`); `DES-SYN-001` (the `rtl-<hdl>:` section, `load`/`select_hdl`
  and the derived `n/a` stages); `STG-ART-001` (the `hdl` key); `STG-BODY-001`
  (`deps` probes Spire for a Spire view); `STG-BODY-006` (the provenance line
  names Spire for one); `CLI-ENV-001` (`DESIGN_HDL`, `DESIGN_RESET`, and
  `FLOW_HDL`'s view); `CLI-STG-001` (collect lists drop an `hdl:`-excluded
  artifact); `CLI-FLOW-001` (`--hdl`); `CLI-FLOW-002` (`design_hdl`,
  `design_reset`, `spire_*`); `CLI-RUN-001` (`_<hdl>` in the run's name; and
  a fix found on the first `--hdl` run: an in-tree `--build` root the checkout
  ignores is no longer excluded from the snapshot by pathspec, because in the
  frozen copy a design's `build/` is a symlink, git refused the exclude, staged
  nothing, and every such run — every `--build designs/<name>/build/<x>` run
  before this change — was recorded clean over a dirty tree);
  `CLI-MSG-001` (`_check_alt_rtl`, the `rtl-<hdl>.entry` gap, the
  `derived-hdl` reasons); `CLI-MSG-003` (the `--hdl` refusals, the Spire
  `deps` warning); `CLI-OUT-008` (`show`'s `hdl` and `reset` lines);
  `CLI-API-002` (`load`'s `hdl`, and `ALT_RTL_KEYS`, `HDLS`, `PYCIRCUIT_ONLY`,
  `_check_alt_rtl`, `parse_reset`, `select_hdl`); `CLI-API-005` (`Design`'s
  `hdl`, `reset`, `alt_rtl`); `MAN-ART-041` (`ir` carries `hdl: pycircuit`);
  `MAN-SECT-009` (the artifacts header documents `hdl`). No `since=` or baseline change.
- **Invalidates:** the `dirty` field (and the missing `_dirty<id>` in the name)
  of any earlier record a `--build` run under a design's `build/` wrote: it may
  say clean over a dirty tree. Nothing published. Without `--hdl` every design's view, env
  block (apart from the two new variables), record and artifacts are what they
  were.

### 2026-12-08 — pyCircuit 4 is retired, and the version switch with it

- **Author:** andri · **Commit:** this entry's
- **Scope:** `20-behavior/flow-stages.md`, `30-interfaces/cli.md`, `messages.md`,
  `outputs.md`, `design-manifest.md`, `10-architecture/manifest/07-stages.md`
  (and its source in `harness.yaml`), `decisions/D-0029.md` (new) · prefixes
  `STG` `CLI` `DES` `MAN` `D` · baseline `spec-v0.1`
- **Kind:** modified, decision
- **Source:** [[D-0029]]
- **Clauses added:** `D-0029`
- **Clauses modified:** `STG-BODY-001` (`deps` probes pyCircuit 6 for a design
  naming an `rtl.module`, and nothing for one that does not; the `pycc` item is
  gone); `STG-BODY-006` (the provenance line is `pyCircuit 6 <commit>` of
  `PYCIRCUIT_ROOT`); `CLI-ENV-001` (no `DESIGN_PYCIRCUIT`); `CLI-FLOW-001`
  (`PYCIRCUIT_ROOT`/`PYCIRCUIT_BIN` are pyCircuit 6's, `PYCC` gone);
  `CLI-FLOW-002` (no `pycircuit_version`; `pycircuit_*` and `pycc` describe the
  one pyCircuit); `CLI-MSG-001` (`rtl.pycircuit` may only be 6; `in-reset`
  needs `module`); `CLI-MSG-003` (the `deps` lines under the plain names, the
  pyCircuit 4 lines gone); `CLI-OUT-008` (`show` no longer prints `pycircuit`);
  `DES-SYN-001` (`pycircuit` optional and only `6`); `MAN-STAGE-001` (the `deps`
  entry's `why`). No `since=` or baseline change.
- **Invalidates:** nothing published. A run record from before this change
  carries `pycircuit_version`; the report shows it when present.

### 2026-12-02 — a dry run lists every stage where `deps` would stop a real run

- **Author:** andri · **Commit:** this entry's
- **Scope:** `30-interfaces/messages.md` · prefixes `CLI` · baseline `spec-v0.1`
- **Kind:** modified
- **Source:** the release's fresh-clone test: `scripts/flow.sh --design fir --dry-run`,
  which `CLI-FLOW-001` says prints each stage's command and runs nothing, ended
  at `deps` in a clone without the design's pyCircuit checkout
- **Clauses modified:** `CLI-MSG-003` (one `warn` line added, the first of the
  `deps` messages: under `--dry-run` the probe reports what is absent and the
  listing goes on). No `since=` or baseline change.
- **Invalidates:** nothing. A real run stops at `deps` as before.

### 2026-12-02 — a skip, an unread axis and a stray 42 are gaps, not passes

- **Author:** andri · **Commit:** 0518585c
- **Scope:** `30-interfaces/stages.md`, `30-interfaces/cli.md`,
  `00-charter/glossary.md`, `10-architecture/manifest/07-stages.md` (absorbed),
  `decisions/D-0028.md` (new) · prefixes `STG` `CLI` `DEF` `D` · baseline `spec-v0.1`
- **Kind:** modified, decision
- **Source:** the pre-release correctness review; [[D-0028]]
- **Clauses added:** `D-0028`
- **Clauses modified:** `STG-STAGE-001` (the `on-exit-42` row); `STG-STAGE-005`
  (an owner's 42 is 1 unless `on-exit-42: missing`); `STG-STAGE-004` (which 42
  is MISSING); `CLI-FLOW-001` (`unserved` exits 2, `--allow-missing` waives it);
  `DEF-VERDICT-001` (FAIL). The `unit` and `on-exit-42` stage entries were
  absorbed from `harness.yaml`. No `since=` or baseline change.
- **Invalidates:** a caller that read exit 0 from a run with `unserved` stages
  now reads 2.

### 2026-12-01 — the agent an `agentic` generator runs

- **Author:** andri · **Commit:** a88831a1
- **Scope:** `30-interfaces/cli.md`, `decisions/D-0027.md` (new) ·
  prefixes `CLI` `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** the weekly walk of `harness.yaml scripts/ hdl/ toolchains/
  .agents/ Makefile` since 2026-11-24 (3 commits): e9da6d3 (`AGENT_CMD`);
  7fbb66e already carried its own `STG-FRESH-003` edit; 9014a3d moves a pin
  the tree does not name. [[D-0027]]
- **Clauses added:** `CLI-GEN-001` (a round runs `AGENT_CMD`, default `agent`,
  with `-p`, `stream-json`, the permission mode and the tool lists, in order);
  `D-0027`. No `since=` or baseline change.
- **Invalidates:** nothing; the clause states what `main` already does.

### 2026-11-26 — Python's byte-code cache is not a file of a path

- **Author:** andri · **Commit:** 7fbb66e2
- **Scope:** `20-behavior/freshness.md` · prefix `STG` · baseline `spec-v0.1`
- **Kind:** modified
- **Source:** `PROBLEMS.md` P-0012; `scripts/harness.py` `_files()`
- **Clauses modified:** `STG-FRESH-003` (under a directory, `__pycache__/` and
  `*.pyc`/`*.pyo` count for neither the age nor the digest). No `since=` change.
- **Invalidates:** nothing published. A stamp whose digest included byte-code is
  only consulted when an input looks newer than the outputs, so at most one
  extra rerun of a stage whose real sources changed anyway.

### 2026-11-24 — a power-only macro liberty view

- **Author:** agent · **Commit:** c2dcd39a
- **Scope:** `20-behavior/flow-stages.md`, `decisions/D-0026.md` (new) ·
  prefixes `STG` `D` · baseline `spec-v0.1`
- **Kind:** modified, decision
- **Source:** `mempool`'s D-0043 (CACTI energies for its SRAM macros); [[D-0026]]
- **Clauses added:** `D-0026`
- **Clauses modified:** `STG-BODY-008` (`pnr/lib-power/<name>.lib` read in place
  of `pnr/lib/<name>.lib`; the `macro_liberty` rows). No `since=` change.
- **Invalidates:** nothing. A design without `pnr/lib-power/` reads what it did.

### 2026-11-24 — `power.sh`'s design-owned activity driver

- **Author:** andri · **Commit:** 63d0233b
- **Scope:** `20-behavior/flow-stages.md`, `decisions/D-0025.md` (new) ·
  prefixes `STG` `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** the weekly walk of `harness.yaml scripts/ hdl/ toolchains/
  .agents/ Makefile` since 2026-11-17 (2 commits): 5e18bfe, ce3ebb0 (#141q).
  [[D-0025]]
- **Clauses added:** `STG-BODY-008` (`power.sh` runs a design's
  `power_driver.py`, with `--workload`, the driver's VCD scope, the routed SPEF
  and the design's macro liberty, and adds `parasitics`, `activity_window`,
  `activity_workload`, `activity_scope` and `instances.json`); `D-0025`. No
  `since=` or baseline change.
- **Invalidates:** nothing; the clause states what `main` already does.

### 2026-11-17 — `pnr.sh`'s disk guard, DMTCP route and provenance line; the wrapper's scalar ports

- **Author:** andri · **Commit:** 7e627c42
- **Scope:** `20-behavior/flow-stages.md`, `decisions/D-0024.md` (new) ·
  prefixes `STG` `D` · baseline `spec-v0.1`
- **Kind:** added, decision
- **Source:** the weekly walk of `harness.yaml scripts/ hdl/ toolchains/
  .agents/ Makefile` since 2026-11-10 (11 commits): 8b79fc1, d4e327f (#157),
  918d71f, 572ff61 (#159). [[D-0024]]
- **Clauses added:** `STG-BODY-006` (`pnr.sh` refuses below
  `PNR_MIN_FREE_GB`, may run OpenROAD under DMTCP with `LONGRUN_DMTCP`, and
  names the design's own pyCircuit in `pnr.txt`'s provenance line);
  `STG-BODY-007` (the pyCircuit 6 wrapper declares 1-bit ports as scalars);
  `D-0024`. No `since=` or baseline change.
- **Invalidates:** nothing; the clauses state what `main` already does.

### 2026-11-13 — `rtl.in-reset`: ports the pyCircuit 6 wrapper holds while `rst` is high

- **Author:** andri · **Commit:** 1159a18a
- **Scope:** `30-interfaces/design-manifest.md`, `cli.md`, `outputs.md`,
  `python-api.md`, `messages.md` · prefixes `DES` `CLI` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** `scripts/design.py`, `hdl/scripts/pyc_export.py`,
  `hdl/scripts/gen-rtl.sh`. pyCircuit 6 source cannot read its reset, so
  `rv32i`'s EXEC-RESET-001 (no access, no halt shown while reset is asserted)
  could not be met in the design; the user chose on 2026-11-13 to hold those
  ports in the generated wrapper, declared per design.
- **Clauses modified:** `DES-SYN-001` (`rtl:` also reads `in-reset`, a `6`
  design's only); `DES-MAN-001` (the `rtl` row names it); `CLI-ENV-001`
  (`DESIGN_IN_RESET`); `CLI-OUT-008` (`show` prints `in reset` when set);
  `CLI-API-005` (`Design.in_reset`); `CLI-MSG-001` (two `rtl.in-reset`
  problems). No `since=` or baseline change.

### 2026-11-10 — Four names the suite reads join the Python-interface table

- **Author:** andri · **Commit:** ecc355ff
- **Scope:** `30-interfaces/python-api.md`, `decisions/D-0023.md` (new) ·
  prefixes `CLI` `D` · baseline `spec-v0.1`
- **Kind:** decision, clarification
- **Source:** the weekly walk of `harness.yaml scripts/ hdl/ toolchains/
  .agents/ Makefile` since 2026-11-03 (9 commits): 5d8a548 (#156), 9acc9f7
  (#132i), bc5ea8e. [[D-0023]]
- **Clauses added:** `D-0023`
- **Clauses modified:** `CLI-API-001` (rows `LIFECYCLE`, `STAMP_DIR`,
  `VERDICTS`, `goals_problems`). No `since=` bumped.
- **Invalidates:** nothing published. The code already defined these names;
  the tree now lists them.

### 2026-11-04 — Q-004 and Q-005 closed: a relaxed pnr is not signed off; no stamp, no `current`

- **Author:** andri · **Commit:** 9acc9f77
- **Scope:** `20-behavior/freshness.md`, `flow-stages.md`,
  `30-interfaces/messages.md`, `open/Q-004.md`, `open/Q-005.md`,
  `decisions/D-0021.md`, `D-0022.md` (new), README · prefixes `STG` `CLI` `D` `Q` ·
  baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the user's choice on 2026-11-04: Q-004 reading 1, Q-005 reading 2.
  [[D-0021]], [[D-0022]]
- **Clauses added:** `D-0021`, `D-0022`
- **Clauses modified:** `STG-FRESH-002` (rule 11: no stamp is `stale`, and the
  old rule 11 is rule 12); `STG-FRESH-004` (`flow.sh` removes the stamp before
  the stage runs); `STG-FRESH-006` (rule 11's why, and `FRESHNESS["stale"]`);
  `STG-BODY-005` (a relaxed winner MUST NOT be signed off, and the message says
  so); `CLI-MSG-003` (the relax message's new lines, and `stamp_stage`'s warning);
  `Q-004`, `Q-005` closed. No `since=` bumped.
- **Invalidates:** the first `--reuse` on a build root no run has stamped
  reruns every stage once. No published number.

### 2026-11-03 — A run reads a frozen copy of the tree; `_moved_` is retired

- **Author:** andri · **Commit:** 5d8a548e
- **Scope:** `30-interfaces/cli.md`, `lifted-spans.md`, `source-anchors.md`,
  `messages.md`, `decisions/D-0020.md` (new) · prefixes `CLI` `D` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** commit 5d8a548e. [[D-0020]]
- **Clauses added:** `D-0020`
- **Clauses modified:** `CLI-RUN-001` (the frozen copy; the name never changes;
  `run_inputs` and the `_moved_` rename removed; `src_written` when a stage
  writes its own sources); `CLI-FLOW-002` (reads the copy; `.flow-src/` is a
  place a run writes; `meta.tsv` gains `src`, `src_written_n`, `src_written` and
  loses `commit_end`, `moved_*`, `tree_moved`, `dirty_end`, `patchid_end`,
  `patch_end`); `CLI-SPAN-004` (gitlinks skip-worktree in the snapshot's
  index); `CLI-SRC-001` (anchors follow); `CLI-MSG-003` (five `_moved_`
  warnings out; the copy's five refusals and the `src_written` warning in). No
  `since=` bumped.
- **Invalidates:** nothing published. Existing `_moved_` records keep rendering.

### 2026-11-03 — `ndf2perfsim` writes the performance model's code

- **Author:** andri · **Commit:** 7c636d98
- **Scope:** `10-architecture/manifest/05-roles.md`, `06-generators.md` (absorbed
  from `harness.yaml`), `decisions/D-0019.md` (new) · prefixes `MAN` `D` ·
  baseline `spec-v0.1`
- **Kind:** decision, manifest
- **Source:** commit 7c636d98; the user, 2026-11-02, chose the proof run's scope (all
  of the model's C++ deleted) and its cap (3 rounds × 3 h). [[D-0019]]
- **Clauses added:** `D-0019`
- **Clauses modified:** `MAN-GEN-006` (`ndf2perfsim` is `scripts/ndf2perfsim.py`,
  `agentic`, five gates, with its proof run); `MAN-ROLE-020` (`perf-model`'s
  generator is written; the design still runs its hand-written model). No
  `since=` bumped.
- **Invalidates:** nothing published. `harness.py stages` now lists `perf-model`
  as "generated by ndf2perfsim" under `esl` and `model`.

### 2026-11-03 — Two pyCircuits, one per design

- **Author:** andri · **Commit:** 8fa27c4d
- **Scope:** `30-interfaces/design-manifest.md`, `cli.md`, `outputs.md`,
  `messages.md`, `python-api.md`; `10-architecture/manifest/06-generators.md`,
  `07-stages.md`, `09-artifacts.md` (absorbed from `harness.yaml`) · prefixes
  `DES` `CLI` `MAN` · baseline `spec-v0.1`
- **Kind:** added, clarification
- **Source:** the pyCircuit 6 port (`toolchains/pycircuit6` beside
  `toolchains/pycircuit`, chosen by the user on 2026-11-03): `scripts/design.py`,
  `scripts/flow.sh`, `hdl/scripts/gen-rtl.sh`, `harness.yaml`.
- **Clauses added:** `MAN-ART-041` (artifact `ir`, `<build>/<top>.ir`: a link
  to `<top>.ac` under pyCircuit 6 or `<top>.mlir` under 4).
- **Clauses modified:** `DES-SYN-001` (`rtl:` also reads `module` and
  `pycircuit`; `pycircuit` is 4 when absent, and a 6 design must name
  `module`); `DES-MAN-001` (the `rtl` row names them); `CLI-ENV-001`'s
  `design.py env` table (`DESIGN_MODULE`, `DESIGN_PYCIRCUIT`); `CLI-OUT-008`
  (`show` prints `module` and `pycircuit`); `CLI-API-005` (`Design` gains the
  two fields); `CLI-MSG-003` (`deps`'s pyCircuit 6 die/warn lines);
  `CLI-MSG-001` (two `rtl.pycircuit` problems);
  `CLI-FLOW-002` (`meta.tsv` gains `pycircuit_version`, and
  `pycircuit_root`/`_rev`/`_pin`/`pycc` describe the design's own
  pyCircuit); `MAN-ART-*` `verilog` and `cpp` (`from: ir`; `cpp` is the
  `backends/cpp/` directory under both); the `deps`, `rtl`, `backends`,
  `check-pycc`, `check-backends` stage titles and `ndf2rtl`'s gate (`ir` for
  `mlir`). `MAN-ART-006` (artifact `mlir`) is kept as `status=deprecated`. No
  `since=` bumped.
- **Invalidates:** nothing published. A run record from before this change
  has no `pycircuit_version`; the report reads it as absent.

### 2026-11-03 — Three landed changes the tree did not state

- **Author:** andri · **Commit:** f606d629
- **Scope:** `30-interfaces/cli.md`, `30-interfaces/ndf-format.md`,
  `10-architecture/manifest/07-stages.md` (with `harness.yaml`),
  `decisions/D-0018.md` (new) · prefixes `CLI` `FMT` `MAN` `D` · baseline `spec-v0.1`
- **Kind:** decision, clarification
- **Source:** the first weekly walk of `harness.yaml scripts/ hdl/ toolchains/
  .agents/ Makefile` since 2026-10-26 (41 commits): 591c7dc (#144d), 7ba5fd5,
  b47eb45 (#148a). [[D-0018]]
- **Clauses added:** none
- **Clauses modified:** `CLI-FLOW-002` (a skipped stage is recorded with its
  `flow:` row's own verdict, never `unserved` as `n/a`; the summary counts the
  two apart); `CLI-REP-001` (drops "flow.sh records an unserved stage as n/a";
  an old `n/a` row carrying the manifest's exact `unserved` reason renders as
  `unserved`); `MAN-SECT-007` (`needs-stage` accepts `unserved`, comment only,
  `harness.yaml` rebuilt to match); `FMT-CLAUSE-001` (a line inside a fenced
  block is never a heading); `FMT-LAYOUT-001` (a delta tree inherits the areas
  it omits from the sibling tree its `sources:` names). No `since=` bumped.
- **Invalidates:** nothing published. The code already behaved this way; the
  tree now says so.

### 2026-11-02 — A design binds `perf-params`

- **Author:** andri · **Commit:** 72055b73
- **Scope:** `10-architecture/manifest/05-roles.md`, `06-generators.md` (absorbed
  from `harness.yaml`), `50-verification/acceptance.md` · prefixes `MAN` `VER` ·
  baseline `spec-v0.1`
- **Kind:** manifest, editorial
- **Source:** commit 72055b73. The one design with a performance model, in its own
  clone, gave the model a depth per issue-queue class and a ROB of any depth;
  `ndf2model` is then green on all five gates, and the design names
  `harness.perf-params`
- **Clauses added:** none
- **Clauses modified:** `MAN-ROLE-021` (`why:` says one design binds it and that
  `esl` still replays on the defaults); `MAN-GEN-005` (`note:` records the green
  run); `VER-GEN-001` (one design binds the role, not carried here). No rule
  changed, no `since=` bumped.
- **Invalidates:** nothing published. `test_generated_reproduces.py` now runs
  `perf-params` for that design in a checkout that has it.

### 2026-11-02 — `ndf2model` writes the performance model's parameters

- **Author:** andri · **Commit:** a7d22e45
- **Scope:** `10-architecture/manifest/05-roles.md`, `06-generators.md` (absorbed
  from `harness.yaml`), `50-verification/acceptance.md`, `decisions/D-0017.md` (new)
  · prefixes `MAN` `VER` `D` ·
  baseline `spec-v0.1`
- **Kind:** decision, manifest
- **Source:** the user, 2026-11-02, choosing to generate the parameters now and the code later
- **Clauses added:** `D-0017`; `MAN-ROLE-021` (role `perf-params`, generated);
  `MAN-GEN-006` (generator `ndf2perfsim`, owed)
- **Clauses modified:** `MAN-GEN-005` (`ndf2model` is `scripts/ndf2model.py`,
  `generated`, five gates, writes `perf-params`); `MAN-ROLE-020` (`perf-model`'s
  generator is `ndf2perfsim`); `VER-GEN-001` (a design that resolves a generated
  role `n/a` is not run). No `since=` bumped.
- **Invalidates:** nothing published. `harness.py stages` lists `esl`/`model` as
  "generated by ndf2model: perf-params" and "owed ndf2perfsim: perf-model".
  Changes what [[D-0014]] named as `perf-model`'s generator.

### 2026-11-02 — The performance model's parameters, held to the clauses

- **Author:** andri · **Commit:** c0184e12
- **Scope:** `10-architecture/manifest/05-roles.md`, `06-generators.md`,
  `07-stages.md` (absorbed from `harness.yaml`), `decisions/D-0016.md` (new)
  · prefixes `MAN` `D` · baseline `spec-v0.1`
- **Kind:** decision, manifest
- **Source:** the user, 2026-11-02, choosing how the model exposes its parameters
- **Clauses added:** `D-0016`
- **Clauses modified:** `MAN-STAGE-026` (`model` runs the parameter dump and
  `ndf_surface.py` before its tests); `MAN-ROLE-020` and `MAN-GEN-005` say the
  check exists. No `since=` bumped.
- **Invalidates:** nothing published. `harness.py stages` lists `model` as
  reading the clauses. Closes the gap [[D-0014]] names under "Nothing is checked yet".

### 2026-10-30 — Two L1 contracts get a criterion, and SDC a definition

- **Author:** andri · **Commit:** a93069b7
- **Scope:** `50-verification/acceptance.md`, `00-charter/glossary.md`, `README.md`
  · prefixes `VER` `DEF` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** `coverage --list` (3 of 18 L1 musts unverified) and `check`'s one
  `glossary-drift` warning
- **Clauses added:** `VER-CONTRACT-001`, bound to the new
  `scripts/tests/test_harness_ndf_contracts.py`, verifies `HAR-PROV-003` (every
  `agentic` role's generator has a tracked script, a gate and evidence, and its
  `gate:` chain is what `gates_for()` runs) and `HAR-CLASS-002` (a dataflow
  design's oracle, cycle reference and stimulus vocabulary are bound by its own
  tree, and its oracle passes the `independent` gate); `DEF-SDC-001`
- **Clauses modified:** none. No `since=` bumped.
- **Invalidates:** nothing published. Coverage goes from 15 to 17 of 18 L1
  musts; `HAR-CLASS-003` stays unverified, for the reason the README gives.

### 2026-10-30 — `perf`: the ESL model against the RTL, report-only

- **Author:** andri · **Commit:** b6c32c6a
- **Scope:** `20-behavior/flow-stages.md`, `10-architecture/manifest/07-stages.md`,
  `10-architecture/manifest/09-artifacts.md` (absorbed from `harness.yaml`),
  `decisions/D-0015.md` (new) · prefixes `STG` `MAN` `D` · baseline `spec-v0.1`
- **Kind:** decision, manifest, refined
- **Source:** the user, 2026-10-29: report-only first, and then a stage of its own
  (commit b6c32c6a)
- **Clauses added:** `D-0015`; `MAN-STAGE-027` (`perf`), `MAN-ART-039`
  (`perf-stimulus`), `MAN-ART-040` (`perf-table`) by `ndf2manifest.py --absorb`
- **Clauses modified:** `STG-TALLY-001` adds a third oracle kind, `unbanded`. Its
  tally has no `matched`, its summary line has no percentage, and it is in no
  total. `MAN-STAGE-025` and `MAN-STAGE-026` (`esl`, `model`) say the comparison
  now exists. No `since=` bumped.
- **Invalidates:** nothing published. Stage counts go from 26 to 27 (10 + 17), and
  every `N / 26` becomes `N / 27`.

### 2026-10-30 — The performance model is a role

- **Author:** andri · **Commit:** 8ab1bb47
- **Scope:** `10-architecture/manifest/03-bindings.md`, `05-roles.md`,
  `06-generators.md`, `07-stages.md` (absorbed from `harness.yaml`),
  `30-interfaces/ndf-format.md`, `decisions/D-0014.md` (new) · prefixes `MAN`
  `FMT` `D` · baseline `spec-v0.1`
- **Kind:** decision, added
- **Source:** the user, 2026-10-30, choosing among three links (commit 8ab1bb47)
- **Clauses added:** `MAN-ROLE-020` (`perf-model`), `MAN-GEN-005` (`ndf2model`),
  `D-0014`
- **Clauses modified:** `MAN-BIND-001` (the `ndf-meta` binding names `perf-model=`
  as the first role-tagged key) and `MAN-STAGE-025`, `esl` (its side path is now
  an optional role, not owed to none); `FMT-META-001` admits `perf-model=`;
  no `since=` bumped
- **Invalidates:** nothing published. `harness.py stages` moves `esl` and
  `model` out of "Nothing in the NDF feeds". The NDF metadata vocabulary gains
  `perf-model=` (`scripts/ndf.py` `META_KEYS`, `designs/NDF.md`).

### 2026-10-29 — The front-end DRC deck splits again, near and far

- **Author:** andri · **Commit:** ed966171
- **Scope:** `30-interfaces/messages.md`, `decisions/D-0013.md` (new) · prefixes
  `CLI` `D` · baseline `spec-v0.1`
- **Kind:** decision, modified
- **Source:** the user, 2026-10-29, choosing a way through P-0007
- **Clauses added:** `D-0013`
- **Clauses modified:** `CLI-MSG-001`. `SIGNOFF_DRC_ENGINES` gains `near: deep,
  tiled` and `far: deep`. `SIGNOFF_DRC_SPLIT` becomes `SIGNOFF_DRC_SPLITS`, the
  two accepted splits. The incomplete-split message lists both. No `since=`
  bumped
- **Invalidates:** a rebuild that defines `SIGNOFF_DRC_SPLIT` as one set

### 2026-10-29 — The board's words stay presentation

- **Author:** andri · **Commit:** 15087e56
- **Scope:** `30-interfaces/cli.md`, `decisions/D-0012.md` (new), `README.md`
  · prefixes `CLI` `D` · baseline `spec-v0.1`
- **Kind:** decision, refined
- **Source:** the user, 2026-10-29, closing what the 2026-10-28 entry below left
  open
- **Clauses added:** `D-0012`
- **Clauses modified:** `CLI-REP-001` cites D-0012 and names the parsed log
  formats as presentation as well; no `since=` bumped
- **Invalidates:** nothing. The ~70 `flow_report.py` rendering tests stay
  outside what a rebuild from this tree is held to.

### 2026-10-28 — What the eleventh clean-room rebuild still had to guess

- **Author:** andri · **Commit:** b0d8a3e5
- **Scope:** `20-behavior/freshness.md`, `30-interfaces/messages.md`,
  `30-interfaces/python-api.md`, `30-interfaces/cli.md`,
  `30-interfaces/outputs.md`, `30-interfaces/design-manifest.md` · prefixes
  `STG` `CLI` `DES` · baseline `spec-v0.1`
- **Kind:** added, refined
- **Source:** the eleventh clean-room rebuild (2026-10-28), scored with the real
  suite: `harness.yaml` byte-identical, 677 of the 799 tests that the real
  scripts pass. Of the 122 failures, 18 are the governance functions that
  CHR-SCOPE-001 leaves out, and about 70 are `flow_report.py`'s rendering,
  which CLI-REP-001 calls presentation. This entry closes the other 34. Each one
  was checked against `scripts/harness.py` (`age`, `freshness`, `resolve`,
  `cmd_freshness`, `cmd_check`), `scripts/design.py` (`stage_verdict`,
  `applicable`, `read_manifest`), `scripts/ndf2manifest.py` (`SECTIONS`,
  `where`, `absorb`) and `scripts/flow.sh` (`die`, `warn`, `meta`, the locks,
  `--help`).
- **Clauses added:** `STG-FRESH-006` (each rule's `why` as a template, the
  `FRESHNESS` claims, `witness`, and `age()`'s keys); `CLI-MSG-003` (all 73
  messages `flow.sh` passes to `die` and `warn`, and their prefixes)
- **Clauses modified:**
  - `CLI-MSG-001`, `CLI-MSG-002`: where a template must be written for the test
    to read it; the `from` column says `cmd_check`, as CLI-API-001 does; the
    types of the two signoff-drc constants; what `field_name` holds;
  - `CLI-API-001`: `fill`, which the #144a tests read after the 2026-10-26
    trace; `CLI-API-003`: `TOP_FILE`;
  - `CLI-API-005`: shapes for `age()`, `Design`'s methods, `Chunk` and
    `Clause`; the order `resolve()` decides in and its `detail` on each
    branch; `stage_verdict`'s order; `SECTIONS`' values; each chunk's heading
    and metadata; how `absorb()` numbers and deprecates;
  - `CLI-FLOW-001`: the layout of `--help`;
  - `CLI-FLOW-002`: the experiment lock; every `meta.tsv` key, as a table;
  - `CLI-OUT-006`: the title's sources, and the two lines after the table;
  - `DES-SYN-001`: the words `read_manifest` puts in `Design.legacy`.
  No `since=` was bumped.
- **Tests:** `test_harness_ndf_api.py` holds the new shapes, `SECTIONS`, every
  `why` that `freshness()` assigns, `FRESHNESS`, and the `flow.sh` message
  table, the last by the extraction rule CLI-MSG-003 states.
  `test_harness_ndf_cli.py` holds the `meta.tsv` keys to the `meta` calls.
- **Invalidates:** nothing. Rewording a `flow.sh` message or adding a
  `meta.tsv` key now fails until its row follows.

### 2026-10-28 — The stage map says what the NDF feeds

- **Author:** andri · **Commit:** c12ddbd1
- **Scope:** `30-interfaces/outputs.md`, `30-interfaces/python-api.md`,
  `decisions/D-0011.md` (new) · prefixes `CLI` `D` · baseline `spec-v0.1`
- **Kind:** refined, decision
- **Source:** the user, 2026-10-28; `scripts/harness.py` `ndf_feed`, `ndf_feeds`,
  `cmd_stages`
- **Clauses added:** `D-0011`
- **Clauses modified:** `CLI-OUT-005` (the second section, its line grammar and
  its last line; no `since=` bumped); `CLI-API-001` (rows for `ndf_feed` and
  `ndf_feeds`, which the suite now reads)
- **Invalidates:** anything that parsed `harness.py stages` or `flow.sh --list`
  up to the stage notes. Nothing in the repository does.

### 2026-10-27 — The NDF format as clauses

- **Author:** andri · **Commit:** 3b2df891
- **Scope:** `30-interfaces/ndf-format.md` (new), `50-verification/acceptance.md`,
  `00-charter/charter.md`, `00-charter/glossary.md`, `decisions/D-0010.md` (new),
  `ndf.yaml`, `README.md`; outside the tree, `designs/NDF.md`'s opening and the
  `ndf` skill's authority table · prefixes `FMT` (new) `VER` `CHR` `DEF` `D` ·
  baseline `spec-v0.1`
- **Kind:** added, manifest, decision
- **Source:** `designs/NDF.md`; `scripts/ndf.py` (`META_KEYS`, `KINDS`, `LEVELS`,
  `STATUSES`, `QUESTION_STATUSES`, `AUTHORITIES`, `EDGE_KEYS`, `DIALECT_*`,
  `read_manifest`); the user's choice of "contracts and a schema test",
  2026-10-27
- **Clauses added:** `FMT-TREE-001` `FMT-CLAUSE-001` `FMT-ID-001` `FMT-REF-001`
  `FMT-KW-001` `FMT-META-001` `FMT-SPELL-001` `FMT-LADDER-001` `FMT-AUTH-001`
  `FMT-AUTH-002` `FMT-PROV-001` `FMT-HOLE-001` `FMT-LAYOUT-001` `FMT-MAN-001`
  `FMT-LOG-001`; `VER-FMT-001` (bound to `scripts/ndf.py`), `VER-FMT-002` (bound to
  the new `scripts/tests/test_ndf_format_schema.py`); `DEF-README-001`
  `DEF-YAML-001`; `D-0010`
- **Clauses modified:** `CHR-SCOPE-001`: the format moves into scope. No `since=`
  was bumped.
- **Manifest:** the `FMT` prefix is registered.
- **Invalidates:** `designs/NDF.md` is no longer the authority on the format. It
  explains the `FMT-*` clauses, which win a disagreement. Its metadata table
  omits `domain=`, `superseded-by=`, `expected=`, and the statuses `deprecated`,
  `superseded-by=ID` and `closed`. FMT-META-001 and FMT-SPELL-001 state them
  (D-0010). Coverage goes to 3 of 18 L1 musts unverified.

### 2026-10-27 — The SDC is an input of `synth` and `pnr`, and cannot vouch alone

- **Author:** andri · **Commit:** 0bf5f6bf
- **Scope:** `20-behavior/freshness.md`, `30-interfaces/stages.md`, `10-architecture/manifest/09-artifacts.md`,
  `30-interfaces/messages.md`, the catalogue (through `harness.yaml`'s
  `artifacts:` block and its header) · prefixes `STG` `CLI` `MAN` · baseline
  `spec-v0.1`
- **Kind:** added, modified
- **Source:** commit 0bf5f6bf, reproduced on `main`: fir's `synth` and `pnr` named only
  `fir6_top.v` as input, so a changed clock left both `current`; mempool's
  `pnr` read `current` under an SDC newer than its layout. The user chose
  `vouches: never` over a plain `from:` (2026-10-27), because
  a plain one would have turned xiangshan's `synth` (no other named input) from
  `unknown` into `current` on the SDC alone.
- **Clauses added:** `MAN-ART-038` (artifact `sdc`)
- **Clauses modified:**
  - `MAN-ART-014`, `MAN-ART-015`, `MAN-ART-016`, `MAN-ART-019`: `sdc` in `from:`;
  - `MAN-SECT-009`: the header documents `vouches`;
  - `STG-ART-001`: the `vouches` field, and its `why` obligation;
  - `STG-FRESH-002`: rule 8 counts only vouching inputs, and its `why` says so;
  - `CLI-MSG-002`: two `check` messages for `vouches`.
  No `since=` was bumped.
- **Invalidates:** every `synth` and `pnr` stamp whose SDC is newer than its
  outputs now reads `stale` (mempool's `pnr` on `main` today); a vendored
  `synth` with only its SDC on disk stays `unknown`, as before.

### 2026-10-26 — Q-001 closed: a generated role is run twice

- **Author:** andri · **Commit:** 921c34ec
- **Scope:** `20-behavior/provenance.md`, `30-interfaces/roles.md`,
  `50-verification/acceptance.md`, `open/Q-001.md`, `decisions/D-0009.md` (new),
  `README.md`, the catalogue (through `harness.yaml`'s generators header) ·
  prefixes `HAR` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** decision, question, added
- **Source:** the user's answer to Q-001 (reading 2), 2026-10-26
- **Clauses added:** `VER-GEN-001`, `D-0009`
- **Clauses modified:**
  - `HAR-GEN-001`: a `reproduce:` row, required on a generator of a `generated` role;
  - `HAR-PROV-002`: names its check instead of Q-001;
  - `Q-001`: closed.
  No `since=` was bumped.
- **Invalidates:** nothing. No role is `generated`, so no generator's entry changes.
  Coverage moves from 4/14 to 3/14 unverified L1 musts.

### 2026-10-26 — Q-002 and Q-003 closed: `optional` is read, vendored is not a gap

- **Author:** andri · **Commit:** b186ac2c
- **Scope:** `20-behavior/verdicts.md`, `30-interfaces/roles.md`,
  `30-interfaces/design-manifest.md`, `30-interfaces/outputs.md`,
  `50-verification/acceptance.md`, `open/Q-002.md`, `open/Q-003.md`,
  `decisions/` (new D-0007, D-0008), `README.md`, the catalogue (through
  `harness.yaml`'s roles header) · prefixes `HAR` `DES` `CLI` `VER` `D` `Q` ·
  baseline `spec-v0.1`
- **Kind:** decision, question, refined
- **Source:** the user's answers to Q-002 (reading 2) and Q-003 (reading 1),
2026-10-26; `scripts/harness.py` (`resolve`, `cmd_report`) and
  `scripts/ndf2harness.py` (`_gate_bound`, `build_brief`)
- **Clauses added:** `D-0007`, `D-0008`
- **Clauses modified:**
  - `HAR-VRD-001`: a second `n/a`, for an optional role that nothing binds;
  - `HAR-VRD-002`: names that `n/a` as the one not derived from stages;
  - `HAR-VRD-003`: the count is out of the roles that are not vendored, and the line
    is a normative block;
  - `HAR-ROLE-001`, `DES-HAR-001`, `CLI-OUT-003`: *requires or admits*;
  - `VER-REP-001`: also verifies `HAR-PROV-005`'s count half and holds the printed line;
  - `Q-002`, `Q-003`: closed.
  No `since=` was bumped.
- **Invalidates:** the README's headline "8 of 19 … the other 11", now "8 of 18 …
  the other 10 …; 1 is vendored". Coverage moves from 5/14 to 4/14 unverified L1 musts.

### 2026-10-26 — The check order, `--clock-ns`, the environment, `design.yaml` syntax

- **Author:** andri · **Commit:** 15a5de5a
- **Scope:** `30-interfaces/stages.md`, `30-interfaces/cli.md`,
  `30-interfaces/design-manifest.md`, `20-behavior/flow-stages.md` · prefixes `STG` `CLI`
  `DES` · baseline `spec-v0.1`
- **Kind:** added, refined
- **Source:** the fourth clean-room rebuild's items 4–9. Checked against
  `scripts/flow.sh` (`run_stage`, `needs_source`, the `--clock-ns` block, the
  environment defaults), `hdl/scripts/toolchains.sh` (`toolchain_dir`) and
  `scripts/design.py` (`read_manifest`, `has_rtl`).
- **Clauses added:** `STG-STAGE-005` (six steps once a stage runs, with
  `needs-impl` defaulting to `required`); `DES-SYN-001` (how `design.yaml` is
  read: sections, the first-space split of a `flow:` row, continuation by
  indent, the old form refused)
- **Clauses modified:**
  - `CLI-FLOW-001`: `--clock-ns` is a variant, not a second measurement; it is
    validated before stage 1; adds the environment table.
  - `CLI-ENV-001`: the test behind `DESIGN_HAS_RTL`.
  - `STG-BODY-005`: the SDC period is in ps, and slack is read from
    `pnr[-<variant>].txt` in ns; how periods are truncated and passed on.
- **Invalidates:** nothing

### 2026-10-26 — Freshness, the stamp, and Q-004 (fourth clean-room rebuild)

- **Author:** andri · **Commit:** 853db46b
- **Scope:** `20-behavior/freshness.md` (new), `open/Q-004.md`,
  `20-behavior/flow-stages.md`, `30-interfaces/stages.md`, `30-interfaces/outputs.md`,
  `10-architecture/stage-map.md`, `README.md` · prefixes `STG` `Q` · baseline `spec-v0.1`
- **Kind:** added, refined, question
- **Source:** the fourth clean-room rebuild (2026-10-26). It reached about 75 % by
  interface and about 35 % by function, and ranked the freshness and stamp contract
  as the most important gap. Checked against `scripts/harness.py` (`stage_io`,
  `freshness`, `age`, `digest`, `write_stamp`, `read_stamp`, `cmd_freshness`) and
  `scripts/flow.sh` (`pnr_relax` and the `needs-stage` gate).
- **Clauses added:** `STG-FRESH-001`…`005` (the inputs and outputs, the eleven
  ordered rules, age and digest with the 64 MiB cap, the stamp file, the `--shell`
  variables); `Q-004`
- **Clauses modified:**
  - `STG-BODY-005`: it no longer says `signoff` measures a relaxed winner;
    see `Q-004`.
  - `STG-STAGE-003`: an unknown `<key>` is left as written and `check`
    refuses it. The clause had said both that the key MUST be in the table and
    that it MUST be left as written.
  - `STG-MAP-001`: `design.py` reads the stage list directly.
  - `CLI-OUT-006`: the full verdict set.
- **Invalidates:** nothing. `test_harness_ndf_cli.py` now also holds
  `freshness --shell` to `STG-FRESH-005`.

### 2026-10-26 — What the reporting commands print

- **Author:** andri · **Commit:** 0f0fabfe
- **Scope:** `30-interfaces/outputs.md` (new), `30-interfaces/cli.md`,
  `50-verification/acceptance.md`, `README.md` · prefix `CLI` · baseline `spec-v0.1`
- **Kind:** added, refined
- **Source:** the live output of `harness.py roles|show|report|stages|freshness` and
  `design.py list|show|stages`, and `harness.py:table`. The third clean-room rebuild
  ranked the output formats third.
- **Clauses added:** `CLI-OUT-001`…`008`
- **Clauses modified:**
  - `CLI-DES-001`: `stages` is padded columns and a count line, not
    `stage<TAB>verdict<TAB>reason`;
  - `VER-CLI-001`: it now also checks the five table headers.
- **Invalidates:** nothing

### 2026-10-26 — The four shell-body stages, the tally, two lookups

- **Author:** andri · **Commit:** 7a4c1b7e
- **Scope:** `20-behavior/flow-stages.md` (new), `00-charter/glossary.md`, `README.md` ·
  prefixes `STG` `HAR` `CLI` `DEF` · baseline `spec-v0.1`
- **Kind:** added
- **Source:** `scripts/flow.sh` (`stage_deps`, `stage_impl`, `stage_pnr`, `pnr_relax`,
  `stage_signoff`, `stimulus_*`, `HERE`/`REPO_DIR`), `hdl/scripts/conform.sh`'s header,
  `scripts/harness.py` (`ndf_meta_paths`, `REPO_ROOT`). The third clean-room rebuild
  ranked these 4th, 6th, 7th and 9th among the decisions it had to guess.
- **Clauses added:** `STG-BODY-001`…`005` (deps, impl, pnr, signoff, the relax
  search with its constants and `relax.tsv`); `STG-TALLY-001` (the `stimulus.tsv`
  keys, the summary line, per-kind totals); `HAR-BIND-004` (which clause an
  `ndf-meta` hit belongs to); `CLI-ROOT-001` (the root is the parent of `scripts/`,
  via `FLOW_ORIGIN` for the copy `flow.sh` runs); `DEF-RTL-001` `DEF-GDS-001`
  `DEF-ORFS-001` `DEF-MISSING-001`
- **Clauses modified:** none
- **Invalidates:** nothing

### 2026-10-26 — What the third clean-room rebuild still had to guess

- **Author:** andri · **Commit:** 0f3882ac
- **Scope:** `30-interfaces/stages.md`, `10-architecture/stage-map.md`, `README.md`,
  the catalogue (through `harness.yaml`) · prefixes `STG` `MAN` · baseline `spec-v0.1`
- **Kind:** refined, added
- **Source:** the third clean-room rebuild (2026-10-26). It rebuilt the manifest in full
  and an interface-compatible skeleton of the three scripts, about 65 % by interface.
  It found 61 decisions underdetermined and 13 contradictions. Checked against
  `scripts/harness.py` (`SHELL_VARS`, `RUNNERS`, `fill`, `read_yaml`) and
  `scripts/flow.sh` (the stage loop).
- **Clauses added:** `STG-MAP-004`: the join rule, the chunk rule, the YAML
  subset, and no duplicate keys.
- **Clauses modified:**
  - `STG-STAGE-003`: the runner prefixes, the placeholder-to-variable table, the
    quoting rule, and the artifact-path keys `<signoffdir>` and `<gdsnote>`.
  - `STG-STAGE-004`: the verdict before a run (`n/a`, `not-run`, `reused`) and
    the exit map. It said any non-zero exit was FAIL, but 42 is MISSING. Also the
    `run.tsv` line.
  - `README.md`: it said the tree never transcribes `harness.yaml`.
- **Catalogue (via `harness.yaml`):**
  - the `spec` role stated `why:` twice, and the second copy, the `spec`
    stage's rationale, was the one readers kept. It moved to the stage.
  - The stage legend gained `needs-stage`, `reuse`, `reuse-why` and `why`. The
    artifact legend gained `kind: dir | none` and says seventeen `at:` overrides,
    not fifteen.
  - `test_ndf2manifest.py` now refuses a key stated twice.
- **Invalidates:** `harness.py roles`/`show` now print the `spec` role's own `why:`.

### 2026-10-26 — The command-line contracts

- **Author:** andri · **Commit:** 00ba072c
- **Scope:** `30-interfaces/cli.md` (new), `50-verification/acceptance.md`, `README.md`,
  `ndf.yaml` · prefixes `CLI` `VER` · baseline `spec-v0.1`
- **Kind:** added, manifest
- **Source:** `scripts/harness.py` (argparse, `cmd_stage_env`, `command_of`),
  `scripts/design.py` (`cmd_env`, `stage_verdict`), `scripts/flow.sh` (`--help`, the
  exit block, `meta`, `na_stage`)
- **Clauses added:** `CLI-HAR-001` `CLI-DES-001` `CLI-ENV-001` `CLI-STG-001`
  `CLI-FLOW-001` `CLI-FLOW-002`; `VER-CLI-001`
- **Clauses modified:** none
- **Manifest:** prefix `CLI` registered.
- **Invalidates:** nothing. A new subcommand, `env` or `stage-env` variable or
  `flow.sh` option now fails `test_harness_ndf_cli.py` until its row is added here.

### 2026-10-26 — The catalogue moves into the tree; harness.yaml is rebuilt from it

- **Author:** andri · **Commit:** cb7be08a
- **Scope:** `10-architecture/manifest/` (new, written by `scripts/ndf2manifest.py
  --absorb`), `decisions/D-0006.md`, `decisions/D-0004.md`, `00-charter/charter.md`,
  `10-architecture/stage-map.md`, `README.md`, `ndf.yaml` · prefixes `MAN` `D` ·
  baseline `spec-v0.1`
- **Kind:** added, decision, superseded (in part), manifest
- **Source:** the user's instruction of 2026-10-26, "fix the harness ndf-harness, so
  that you could rebuild the harness just from the ndf", and `harness.yaml` itself
- **Clauses added:** 114 `MAN-*` clauses (top 2, sections 9, provenance 4, verdicts 4,
  bindings 4, classes 2, roles 19, generators 4, stages 26, stage notes 2, artifacts 38),
  each holding one chunk of `harness.yaml` verbatim; `D-0006`
- **Correction (2026-10-26):** the count is 113 `MAN-*` clauses, not 114, and 37
  artifacts, not 38 (`ART-001`…`037`). The first, discarded split had folded the
  verdicts together, and those numbers came from it. The third clean-room
  rebuild found the discrepancy.
- **Clauses modified:** `CHR-SCOPE-002` and `STG-MAP-001` (the catalogue is in the tree
  now, and `harness.yaml` is rebuilt from it); `D-0004` (a partial-supersession note
  pointing to `D-0006`; its placement and scope rules stand). No `since=` moved.
- **Manifest:** prefix `MAN` registered; `harness.yaml`'s `reference:` comment now says
  it is generated.
- **Invalidates:** nothing published. Every later edit to `harness.yaml` now needs
  `scripts/ndf2manifest.py --absorb` in the same commit (`test_ndf2manifest.py`).
  `scripts/ndf.py` no longer reads a `#` line inside a fenced block as a heading; all
  seven trees' check output is unchanged by that.

### 2026-10-21 — The L2 shape of every manifest entry, after a clean-room rebuild

- **Author:** andri · **Commit:** 5b35c750
- **Scope:** `30-interfaces/` (new), `00-charter/charter.md`, `20-behavior/provenance.md`,
  `50-verification/acceptance.md`, `decisions/D-0005.md`, `open/Q-002.md`, `ndf.yaml` ·
  prefixes `HAR` `STG` `DES` `VER` `D` `Q` · baseline `spec-v0.1`
- **Kind:** added, refined, decision, question, manifest
- **Source:** a clean-room rebuild of the harness from this tree alone. It found 38
  facts reproduced, 52 underdetermined and 45 dangling, which [[D-0005]] records.
  Also the field legends in `harness.yaml` (`stages:` and `artifacts:` headers),
  `bindings:`, `scripts/harness.py` (`SHELL_VARS`, `RUNNERS`, `KINDS`, `WHENS`, `check`),
  and `scripts/design.py` (`problems`).
- **Clauses added:** `HAR-ROLE-001` `HAR-BIND-001`…`003` `HAR-GEN-001`;
  `STG-STAGE-001`…`004` `STG-ART-001` `STG-ART-002`; `DES-MAN-001` `DES-FLOW-001`
  `DES-HAR-001`; `VER-SCHEMA-001`; `D-0005`; `Q-002` `Q-003`
- **Clauses modified:** `CHR-GOAL-001` (the body now says it is an unmet L0 intent and
  points to the measure; still `level=must`, per [[D-0005]]); `HAR-PROV-005` (it named
  ASAP7 as an example of a vendored role and `arch-model` as the only one; ASAP7 is now
  named as vendored but not a role). Neither `since=` moved.
- **Second rebuild:** run again over this change, the clean-room test found 52
  facts reproduced (up from 38), 71 decisions underdetermined (up from 52: more
  shape surfaced more choices) and 40 references dangling (down from 45). It
  also listed 11 contradictions. Fixed in this change: `STG-MAP-003`'s "skips
  silently" against `CHR-GOAL-002`; "exactly these fields" over tables with
  `optional` rows (`HAR-ROLE-001` `HAR-GEN-001` `STG-STAGE-001` `STG-ART-001`);
  `HAR-BIND-001`'s "first wins" next to `HAR-BIND-002`; a TODO number;
  "all three" over four criteria; and whether naming an entry counts as
  listing it (`CHR-SCOPE-002`). Recorded as questions: `classes:` against
  `optional:` (folded into [[Q-002]]), and `report` counting a vendored role as
  a gap ([[Q-003]]), which is a real disagreement between `HAR-PROV-005` and
  `scripts/harness.py`.
- **Manifest:** prefix `DES` registered.
- **Invalidates:** nothing published. The new test
  `scripts/tests/test_harness_ndf_schema.py` now fails on a `harness.yaml` key that no
  clause names, so adding a field means adding its row to a table here.

### 2026-10-21 — The tree starts: charter, L1 contracts, three checks

- **Author:** andri · **Commit:** f2f78a0a
- **Scope:** the whole tree · prefixes `CHR` `DEF` `HAR` `STG` `VER` `D` `Q` ·
  baseline `spec-v0.1`
- **Kind:** added
- **Source:** `harness.yaml` (the header, `provenance:`, `verdicts:`,
  `classes:`), the README's opening, and commits 7677c817 and 92e0651d
- **Clauses added:** `CHR-GOAL-001` `CHR-GOAL-002` `CHR-SCOPE-001`
  `CHR-SCOPE-002`; `DEF-ROLE-001` `DEF-STAGE-001` `DEF-CLASS-001` `DEF-GEN-001`;
  `HAR-PROV-001`…`005`; `HAR-VRD-001`…`003`; `HAR-CLASS-001`…`003`;
  `STG-MAP-001`…`003`; `VER-MAN-001` `VER-DES-001` `VER-REP-001`;
  `D-0001`…`D-0004`; `Q-001`
- **Clauses modified:** none. `since=0.1` on every clause is tentative, pending
  the human approval the protocol requires.
- **Invalidates:** nothing. The tree states contracts that `harness.yaml`
  already implements. Its one new finding is [[Q-001]]. Writing
  `HAR-PROV-005` also showed that `harness.yaml` has no structured owner or pin
  field for a `vendored` role. The clause asks only for what the prose already
  gives.
