# The Python interface the tests hold each script to

The tests under `scripts/tests` load the harness scripts as modules and call into
them. A rebuilt script is accepted when those tests pass ([[VER-CLI-001]]), so the
names they use are as much an interface as the command line. These tables list
every module-level name that any test reads from outside the module, traced on
2026-10-26 and again on 2026-12-15 by running the suite with `scripts/tests/apitrace.py`, together with its
kind and signature, or its value for a string constant. Columns are separated
by ` | `; a signature may itself contain one, so it is whatever lies between
the kind and the last column. `scripts/tests/test_harness_ndf_api.py` holds each table to
its module ([[VER-API-001]]).

Names marked *governance* serve `report`'s TODO and worktree sections. They are
listed because the suite reads them, but this tree does not specify their
behaviour ([[CHR-SCOPE-001]]).

To refresh the tables after the suite changes:

```sh
APITRACE_OUT=/tmp/api.json PYTHONPATH=scripts/tests .venv/bin/python -m pytest -q -p apitrace scripts/tests
```

This writes the names to `/tmp/api.json` and the source anchors of
[[CLI-SRC-001]] to `/tmp/api.anchors.json`. While it is loaded, the tracer's
wrapped `str` makes two tests fail, so read the tables it writes, not its pass
count.

## `scripts/harness.py` {#CLI-API-001}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-HAR-001
     derived-from=scripts/harness.py -->

`scripts/harness.py` MUST define each of these module-level names, with the kind and
signature given:

```text ndf:normative
name | kind | signature or value | meaning
ABSENT | str | 'absent' | freshness verdict string 'absent'
ALWAYS | str | 'always' | freshness verdict string 'always'
CURRENT | str | 'current' | freshness verdict string 'current'
DM | module | — | scripts/design.py, loaded by path (harness.py imports it; never the reverse)
FRESHNESS | dict | — | freshness verdict -> the one-line claim it makes (STG-FRESH-002)
LIFECYCLE | tuple | — | governance: the worktree verdicts in the order of a task's life, how the worktree table is sorted and its summary counted
MANIFEST | Path | — | the path <repo>/harness.yaml
MISSING | str | 'MISSING' | role and stage verdict string 'MISSING'
NA | str | 'n/a' | verdict string 'n/a'
NOT_OWED | str | 'optional: admissible for this class, not owed, and nothing binds it' | the detail sentence report prints for an optional role nothing binds
PRESENT | str | 'present' | role verdict string 'present' (HAR-VRD-001)
SHELL_VARS | dict | — | <key> -> shell variable, the table of STG-STAGE-003
STAMP_DIR | str | '.flow-stamps' | the directory under the build root that holds each stage's stamp (STG-FRESH-004)
STALE | str | 'stale' | freshness verdict string 'stale'
UNBOUND | str | 'unbound' | role verdict string 'unbound'
UNKNOWN | str | 'unknown' | freshness verdict string 'unknown'
VERDICTS | tuple | — | governance: every worktree verdict, in precedence order: the first that holds of a tree is its verdict
age | function | (path: Path) -> dict | None | When a path was last written, and by which file — or None if it is not there.
artifacts | function | (manifest: dict) -> dict[str, dict] | the manifest's artifacts: block, name -> entry
cmd_check | function | (args) -> int | Does the manifest describe this repository, or does it describe a wish?
cmd_classes | function | (args) -> int | the classes subcommand
cmd_report | function | (args) -> int | The gap list: what stands between a new NDF and a generated design.
cmd_roles | function | (args) -> int | the roles subcommand (CLI-OUT-002)
cmd_show | function | (args) -> int | the show subcommand (CLI-OUT-003)
cmd_stages | function | (args) -> int | The stage map — what `scripts/flow.sh --list` prints.
command_of | function | (stage: dict) -> list[str] | A stage's command lines, each prefixed by how it is run.
derived | function | (design, template: str) -> str | A path that is a function of the design's name, or "" if it is not one yet.
digest | function | (path: Path, cap: int = 67108864, skip: tuple[str, ...] = ()) -> str | A fingerprint of a path's CONTENT, or "" when it is too big to be worth one.
fill | function | (design, text: str, build: str = '', variant: str = 'base') -> str | `<key>` templates resolved to a path that can be stat'd (STG-STAGE-003): unlike `shell()`, values are substituted, not left as `${…}`
fingerprint | function | (path: Path, how: str = '') -> str | `digest()`, unless the artifact says which part of the file a stage reads.
freshness | function | (manifest: dict, design, build: str = '', variant: str = 'base') -> dict[str, dict] | Every stage of one design: is what it last wrote still current?
goals_problems | function | (data: dict) -> list[str] | governance: Is the Goals section still the map of the items? Silent when there is none.
graph | function | (manifest: dict) -> tuple[dict[str, tuple[int, int]], list[tuple[str, str, str]]] | Every drawn artifact's place, and the edges between them.
implemented | function | (stage: dict) -> bool | (i) in the stage map: something here runs it, rather than reporting a gap.
input_digest | function | (io: dict, where: str) -> str | The digest the stamp records for one of a stage's inputs, and the one the
is_optional | function | (role: dict) -> bool | `optional: true` — admissible for the role's classes, not owed by them.
item_for | function | (fact: dict, by_id: dict[str, dict]) -> tuple[dict | governance: None, bool] | The TODO item a worktree is for, and whether the worktree is NAMED for it.
lines_of | function | (spec: dict, field: str) -> list[str] | A `|` block as the lines it holds, blank ones dropped.
listed | function | (spec: dict, field: str) -> list[str] | A field that may be one name or a list of them — `from`, `owed`, `classes`.
load | function | () -> dict | harness.yaml through scripts/manifest.py, exiting with a message when the file is absent
load_todo | function | (path: Path = <repo>/TODO.md) -> dict | governance: TODO.md as data
inflight_brief | function | () -> tuple[list[dict], float, list[dict]] | governance: the work in flight `todo` opens with: this host's live flow runs, the remote rows `inflight` last cached, with the time it cached them, and the interactive agent sessions here silent for over a day
meridian_agents | function | (checkout: Path | None = None, sessions: dict[str, float] | None = None, now: float | None = None, read_socket: bool = True) -> dict[str, dict] | governance: the items meridian has an agent on, from its `mer-<project>-<id>` tmux sessions and the agents' beacons, and the items whose claim in `.meridian/claims/` has a live holder
ndf_feed | function | (manifest: dict, role: dict) -> str | How a role comes out of a design's NDF, or "" when nothing ties it to one.
ndf_feeds | function | (manifest: dict) -> dict[str, list[tuple[str, str]]] | stage -> [(how, what)], in stage order, for the stage map.
print_todo | function | (data: dict, problems: list[dict] | None = None, agents: dict[str, dict] | None = None, inflight: tuple[list[dict], float] | None = None, touched: dict[str, _dt.date] | None = None) -> None | governance: the burn-down report prints, after what waits on the user and with every unowned problem; a row meridian has an agent on is marked ▶ (`agents`, `meridian_agents()` unless given); `inflight`, when given, is printed after what waits on the user as the short list of work in flight, marked STALE when its cluster and tmux rows are over `INFLIGHT_STALE_HOURS` old and followed by a count of the idle sessions; `touched` (`problem_touched()`) flags `~` an open problem untouched for `PROBLEM_STALE_DAYS`
print_worktrees | function | (primary: Path, by_id: dict[str, dict]) -> None | governance: the worktree list report prints
read_stamp | function | (path: Path) -> dict | A stage's own record of what it read and wrote, as `{meta, in, out}`.
stamp_input | function | (stamp: dict, where: str) -> dict | What a stamp recorded for one input, however either side spells its path (STG-FRESH-004).
read_yaml | function | (text: str) -> dict | `harness.yaml`'s text, parsed by `scripts/manifest.py` (TODO #197).
resolve | function | (design, name: str, role: dict) -> dict | One role of one design: verdict, path, and which binding produced it.
role_classes | function | (role: dict) -> list[str] | a role's classes: as a list, a single name becoming a one-item list
shell | function | (text: str) -> str | `<...>` to the shell variable it names. An unknown key is left alone so
stage_io | function | (manifest: dict, design, stage: str, build: str = '', variant: str = 'base') -> dict[str, list[str] | dict[str, str]] | The paths one stage writes and the paths it was made from, for this design.
stages | function | (manifest: dict) -> dict[str, dict] | Every stage, in run order — the key order of the manifest's own block.
stages_of | function | (role: dict) -> list[str] | a role's stages: as a list
todo_items | function | (text: str) -> dict | governance: `TODO.md` as data: every checkbox item, with its state, id, section and tail.
todo_problems | function | (data: dict) -> list[str] | governance: What the list says about itself that is not true — the `check` of this reader.
todo_tally | function | (items: list[dict]) -> dict[str, int] | governance: items counted by state
worktree_facts | function | (primary: Path) -> list[dict] | governance: Every worktree of the clone at `primary`, measured — nothing judged yet.
worktree_verdict | function | (f: dict, item: dict | governance: None, named: bool = False) -> tuple[str, str] | One word for the tree's state, and the sentence that says what to do.
write_stamp | function | (design, stage: str, io: dict[str, list[str]], meta: dict, build: str = '') -> Path | What this stage read and wrote, fingerprinted, for the next run to read.
ARCHIVE_SUBS | str | 'Sub-items of items still in TODO.md' | governance: the archive section that holds a closed sub-item of an open item
ITEM_COLUMNS | int | — | governance: the width todo's item column is cut to
PROBLEMS | Path | — | governance: the path <repo>/PROBLEMS.md
README | Path | — | the path <repo>/README.md, whose quoted headline report keeps true (HAR-VRD-003)
README_REGION | Pattern | — | the README's region between its harness-report markers
REMAINING | tuple | — | governance: the TODO states that count as still open
REPO_ROOT | Path | — | the repository root
TODO | Path | — | governance: the path <repo>/TODO.md
_ID | str | 'R?\\d+(?:[a-z]\\d*)?' | governance: the regex of a TODO id
_dt | module | — | the datetime module, which tests replace to fix today's date
archive_plan | function | (text: str, archived: dict[str, dict]) -> tuple[str, dict, dict] | governance: what todo-archive would do to the list
archive_text | function | (old: str, month: str, gained: list[tuple[str, str, str]]) -> str | governance: a month's archive file with the moved items filed
close_commit_problems | function | (data: dict, on_main=_on_main) -> list[str] | governance: every recent close names a commit main has
days_overdue | function | (item: dict, today: _dt.date | None = None) -> int | None | governance: days a recurring item is past its cadence
decision_problems | function | (data: dict) -> list[str] | governance: what waits on the user is one list
decision_since | function | (d: dict) -> _dt.datetime | None | governance: when a decision line started waiting
file_problems | function | (text: str) -> tuple[str, list[str]] | governance: PROBLEMS.md with each entry filed where its `Status:` says, and the ids moved
headline | function | (manifest: dict) -> tuple[str, str] | the two numbers of HAR-VRD-003, as the two lines report ends with
load_problems | function | (path: Path = PROBLEMS) -> list[dict] | governance: PROBLEMS.md's entries
print_decisions | function | (data: dict, now: _dt.datetime | None = None) -> None | governance: what waits on the user, oldest first
problem_entries | function | (text: str) -> list[dict] | governance: PROBLEMS.md's entries from its text
problem_owner_problems | function | (problems: list[dict], data: dict) -> list[str] | governance: every open problem cites an open item, and a recurring chore (`#R*`) is never that item
problem_touched | function | (path: Path = PROBLEMS) -> dict[str, _dt.date] | governance: when each PROBLEMS.md entry last changed, the newest blame date among its lines
problem_stale_warnings | function | (problems: list[dict], touched: dict[str, _dt.date], today: _dt.date | None = None) -> list[str] | governance: the open problems untouched for `PROBLEM_STALE_DAYS`, as warnings
PROBLEM_STALE_DAYS | int | 21 | governance: how long an open problem may sit untouched before `todo` flags it
INFLIGHT_STALE_HOURS | int | 6 | governance: how old `todo`'s cached cluster and tmux rows may be before it calls them STALE
readme_region | function | (lines: tuple[str, ...]) -> str | what the README holds between its harness-report markers
ref_state | function | (data: dict, ref: str) -> str | None | governance: an id's state, from the list or its archive
stamp_path | function | (design, stage: str, build: str = '') -> Path | where a stage's fingerprint stamp lives (STG-FRESH-004)
sync_readme | function | (lines: tuple[str, ...], path: Path = README) -> str | rewrite the README's quoted headline when it is not lines
todo_warnings | function | (data: dict) -> list[str] | governance: what the list should not be, without failing
waiting_problems | function | (data: dict) -> list[str] | governance: every waiting field is one the dispatcher can read
```

## `scripts/design.py` {#CLI-API-002}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-DES-001
     derived-from=scripts/design.py -->

`scripts/design.py` MUST define each of these module-level names, with the kind and
signature given:

```text ndf:normative
name | kind | signature or value | meaning
ALT_RTL_KEYS | tuple | ('root', 'entry', 'module', 'reset') | the keys a rtl-<hdl>: block may set (DES-SYN-001)
Design | class | — | One `design.yaml`, resolved. Every path field is repo-relative.
M | module | — | scripts/manifest.py, the one reader of both manifests (CLI-API-006)
HDLS | dict | — | front end -> its name in a reason: the rtl-<hdl>: blocks a design may declare ({'spire': 'Spire HDL'})
MANIFEST | str | 'design.yaml' | the file name 'design.yaml'
NA | str | 'n/a' | verdict string 'n/a'
PYCIRCUIT_ONLY | dict | — | stage -> the reason a view in another front end skips it (CLI-MSG-001's derived-hdl rows)
RUN | str | 'run' | verdict string 'run'
STAGES | list | — | the stage names in manifest order, read from harness.yaml's stages: block
UNSERVED | str | 'unserved' | verdict string 'unserved'
VERDICTS | tuple | (run, n/a, unserved) | ('run', 'n/a', 'unserved') in that order
_HARNESS | dict | — | harness.yaml, parsed once by M.harness
_check_alt_rtl | function | (design: Design, hdl: str, block: dict[str, str], base: Path) -> list[str] | problems with one rtl-<hdl>: block
_check_signoff_drc | function | (design: Design) -> list[str] | problems with a signoff-drc: split (a deck/engine list that is the whole deck)
gaps | function | (design: Design, root: Path | None = None) -> list[str] | Declared but not yet on disk — a work item, not a defect in the manifest.
known_designs | function | (root: Path | None = None) -> list[str] | Every tracked `designs/*/design.yaml` — what a loop over the designs visits; `--design` accepts any on disk (CLI-DES-002).
load | function | (name: str, root: Path | None = None, *, hdl: str | None = None) -> Design | read designs/<name>/design.yaml (under root), exiting with the list of designs when absent; viewed in the front end hdl names, or FLOW_HDL's when hdl is None and the design declares it; hdl='' is the manifest as declared
parse_reset | function | (text: str) -> tuple[str, bool, str] | None | a reset: value as (kind, active_low, port), or None when it is not sync|async [active-low] [port=<name>]
problems | function | (design: Design, root: Path | None = None) -> list[str] | What the manifest claims that the tree does not bear out.
read_manifest | function | (text: str, name: str) -> Design | Read `design.yaml` — YAML, through `scripts/manifest.py`.
select_hdl | function | (design: Design, hdl: str) -> Design | the design as its rtl-<hdl>: block writes it; '' and 'pycircuit' return it unchanged; exits when no such block is declared
SIGNOFF_DRC_ENGINES | dict | — | deck -> the engines signoff.sh runs it on (DES-MAN-001's signoff-drc:)
SIGNOFF_DRC_SPLITS | tuple | — | the deck splits signoff-drc: may name, each a set of decks
main | function | (argv=None) -> int | the CLI
run_build | function | (design: Design) -> str | where this run builds: FLOW_BUILD_ROOT, else the manifest's build: (CLI-FLOW-001)
tracked_designs | function | (root: Path | None = None, marker: str = 'design.yaml') -> list[str] | the names of the designs whose <marker> is tracked (CLI-DES-002)
tracked_paths | function | (root: Path | None = None, pattern: str = 'design.yaml') -> list[Path] | every tracked designs/*/<pattern>, absolute and sorted; the disk outside a repository (CLI-DES-002)
```

## `scripts/manifest.py` {#CLI-API-006}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=DES-SYN-001
     derived-from=scripts/manifest.py -->

`scripts/manifest.py`, the one reader of `harness.yaml` and every `design.yaml`
([[D-0046]]), MUST define each of these module-level names, with the kind and
signature given. `design.py` imports it as `M` and holds the parsed
`harness.yaml` as `_HARNESS`:

```text ndf:normative
name | kind | signature or value | meaning
INHERITED | str | '[inherited]' | what an inherited reason is printed with
ManifestError | class | — | a manifest that is not the YAML this module reads (a SystemExit)
RUN | str | 'run' | verdict string 'run'
NA | str | 'n/a' | verdict string 'n/a'
UNSERVED | str | 'unserved' | verdict string 'unserved'
VERDICTS | tuple | ('run', 'n/a', 'unserved') | what a row or a default may say
Row | class | — | one stage's answer for one design: verdict, why, inherited
classes | function | (h: dict) -> list[str] | the classes harness.yaml declares, in order
default_problems | function | (h: dict) -> list[str] | every stage has a default, and it answers for every class
harness | function | (path: Path | None = None) -> dict | harness.yaml, parsed, cached per file and modification time
parse_row | function | (value, where: str) -> tuple[Row | None, list[str]] | a flow: row, or a default for one class, as a Row, or its problems
read | function | (text: str, where: str = '<manifest>') -> dict | one manifest's text as nested dicts, lists and strings
read_file | function | (path: Path) -> dict | read() over a file, named by its repository-relative path
resolve_flow | function | (h: dict, klass: str, table: dict) -> tuple[dict[str, Row], set[str], list[str]] | a design's flow: table over its class's defaults: every stage's Row, the stages it lists, its problems
roles | function | (h: dict) -> frozenset[str] | the role names under roles:
stage_default | function | (h: dict, stage: str, klass: str) -> tuple[Row | None, list[str]] | a stage's default for one class, marked inherited
stages | function | (h: dict) -> list[str] | the stages, in run order
```

## `scripts/ndf2manifest.py` {#CLI-API-003}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-MAP-004
     derived-from=scripts/ndf2manifest.py -->

`scripts/ndf2manifest.py` MUST define each of these module-level names, with the kind and
signature given:

```text ndf:normative
name | kind | signature or value | meaning
Chunk | class | — | one harness.yaml chunk: section, key, text
Clause | class | — | one catalogue clause: id, title, meta, text, file
MANIFEST | Path | — | the path <repo>/harness.yaml
SECTIONS | dict | — | section -> (file, area, noun, refines, layer) for the catalogue
TOP_FILE | str | '00-top.md' | the catalogue file that holds the top-level scalars, which belong to no section
absorb | function | (manifest: str, root: Path = <repo>/docs/ndf-harness/10-architecture/manifest) -> list[str] | Rewrite the catalogue from `manifest`, keeping every ID a name already has.
build | function | (root: Path = <repo>/docs/ndf-harness/10-architecture/manifest) -> str | The manifest the tree states: every live block, in file then clause order.
main | function | (argv: list[str] | None = None) -> int | the CLI: --check / --write / --absorb [--manifest P] [--catalogue P]
read_catalogue | function | (root: Path = <repo>/docs/ndf-harness/10-architecture/manifest) -> list[Clause] | every MAN-* clause under the catalogue, in file then clause order
split | function | (manifest: str) -> list[Chunk] | `harness.yaml` as chunks whose concatenation is the file, byte for byte.
```

## `scripts/flow_report.py` {#CLI-API-004}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-REP-001
     derived-from=scripts/flow_report.py -->

`scripts/flow_report.py` MUST define each of these module-level names, with the kind and
signature given:

```text ndf:normative
name | kind | signature or value | meaning
GDS_PATH | dict | — | synthesis path ('pycircuit', 'vendored') -> the caption's one sentence on where the GDS box came from
GUIDE_DOC | Path | — | docs/reading-status-reports.md, the reading guide every board links once
COLOUR | dict | — | verdict -> its colour on the board and in the figure
CPITCH | int | 244 | figure column pitch, px
DETAIL_MAX | int | 3 | most detail lines under a box
DETAIL_SIZE | float | 9.5 | detail text size, px
DETAIL_W | int | 170 | detail text width, px
GRAPH_EDGES | list | — | (from, to, stage) per edge, from harness.py graph()
GRAPH_NODES | dict | — | drawn artifact -> (col, row, title, path, kind, note), from harness.py graph()
MARGIN | int | 24 | figure margin, px
NH | int | 46 | figure box height, px
NW | int | 186 | figure box width, px
RPITCH | int | 82 | figure row pitch, px
_coverage | function | (facts: dict[str, str]) -> tuple[float, int, int, float | None] | None | (percent, seeded pins, total pins, floor) from a power.txt, or None.
_tw | function | (text: str, size: float, mono: bool = False) -> float | How wide `text` comes out, in px, at `size`.
_wrap | function | (text: str, width: float, size: float, maxlines: int) -> list[str] | `text` as the lines it will be drawn on: greedy, broken on spaces.
artifact_graph | function | (statuses: dict, repo: Path, meta: dict | None = None, notes: dict | None = None, sync: dict | None = None) -> str | None | `notes` overrides a node's static note with something measured this run.
graph_for | function | (meta: dict, statuses: dict) -> tuple[dict, list] | This design's nodes and edges: templates filled, `n/a` stages removed.
graph_notes | function | (run_dir: Path, statuses: dict | None = None, meta: dict | None = None) -> dict[str, str] | Node notes measured from this run, not hardcoded.
moved_paths_cell | function | (meta: dict, budget: int = 88) -> str | What the working tree changed into, as one line of Markdown.
pnr_block | function | (pnr: Path, noise: str = '') -> tuple[str, list[str]] | (headline, markdown lines) for the `pnr` stage, from pnr.txt; `noise` is the table's Noise floor row ([[HAR-NOISE-003]]).
power_block | function | (power: Path) -> tuple[str, list[str]] | (headline, markdown lines) for the `power` stage, from power.txt.
read_ndf_lint | function | (path: Path) -> tuple[list[dict], list[dict], list[str]] | `ndf-lint.txt` as (per-rule budget rows, findings, coverage lines).
signoff_block | function | (path: Path) -> tuple[str, list[str]] | (headline, markdown lines) for the `signoff` stage, from signoff.txt.
spec_block | function | (path: Path) -> tuple[str, list[str]] | (headline, markdown lines) for the `spec` stage, from ndf-lint.txt.
synth_block | function | (area: Path, noise: str = '') -> tuple[str, list[str]] | (headline, markdown lines) for the `synth` stage, from area.txt; `noise` is the table's Noise floor row ([[HAR-NOISE-003]]).
thin | function | (n: int) -> str | A grouped integer, thin-space separated.
TOOL_COLS | tuple | — | tools.tsv's column names (CLI-FLOW-002)
bound_rows | function | (rows: dict[str, dict], broken: dict[str, list]) -> bool | fail each row whose stage wrote a figure outside its physical bound
corner_said | function | (corner: str, voltage: str = '', temperature: str = '', orfs: bool = True) -> str | the liberty's corner, ORFS's, and the conditions, as one phrase
corner_row | function | (facts: dict) -> str | the pnr table's Per corner row: each corner's setup slack, TNS and hold, the deciding one marked and a reported one said to decide nothing, with its slack floor ([[HAR-NOISE-006]])
derive | function | (ld) -> SimpleNamespace | what the board says, computed from a load; reads no file
fmax_note | function | (s: dict, p: dict) -> str | a note when the mapped and routed fmax differ by 1.5x or more
library_row | function | (t: dict) -> str | a stage table's Library cell: cells, Vt, corner
load | function | (run_dir: Path, out_dir: Path | None = None, repo: Path | None = None) | everything a board is made of, read from disk
noise_row | function | (noise: dict, stage: str, design: str) -> str | the Noise floor row of a stage's table (HAR-NOISE-003)
render | function | (ld, dv) -> tuple[list[str], dict[str, str]] | the board's Markdown lines and the files beside it
tech_mismatch | function | (tech: dict) -> str | a loud line when synth, P&R and power did not use one library
tech_of | function | (facts: dict, notes: list[str] | None = None) -> dict | the technology a stage record states (STG-BODY-014), normalised
tech_short | function | (t: dict) -> str | the technology in one line
tech_tag | function | (t: dict) -> str | corner/Vt, the short form a row of numbers carries
write_board | function | (out_dir: Path, status_name: str, lines: list[str], assets: dict[str, str], build_html: bool = True) -> int | write what render made: its files, the Markdown, the HTML
```

## `scripts/verdict.py` {#CLI-API-007}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=HAR-VRD-004
     derived-from=scripts/verdict.py -->

`scripts/verdict.py`, the Python half of [[HAR-VRD-004]], MUST define each of
these module-level names, with the kind and signature given:

```text ndf:normative
name | kind | signature or value | meaning
FAIL | int | — | 1
MISSING | int | — | 42
OK | int | — | 0
PARTIAL | int | — | 2
code | function | (verdict: str) -> int | the exit code for a verdict
exit | function | (verdict: str) -> None | end the stage with that verdict's exit code
of_counts | function | (passed: int, failed: int, unanswered: int = 0) -> str | HAR-VRD-004's counts reading
of_rc | function | (rc: int, speaks_2: bool = False, speaks_42: bool = False) -> str | HAR-VRD-004's exit-code reading
of_record | function | (rc: int, record: Path, started: float) -> str | HAR-VRD-004's record reading: fresh, reused, died, stale or none
run_rc | function | (failed: int, missing: int, unserved: int, partial: int, allow_missing: bool = False) -> int | a flow run's own exit code from its counts
worst | function | (*verdicts: str) -> str | one verdict for a stage made of several legs
```

## The shapes the functions return {#CLI-API-005}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=CLI-API-001
     derived-from=scripts/harness.py -->

The tests index into what these functions return, so a rebuild MUST return
exactly these shapes. Each `shape` row gives a name, then its keys or fields in
order:

```text ndf:normative
shape | Design | name title ndf rtl_root top entry module pycircuit in_reset hdl reset alt_rtl build tests surface clock_ns vt lec_timeout_s signoff_drc ir_limit macro_views harness_class harness flow rows declared legacy shape not_applicable unserved path
shape | Design properties | dir budget experiments surface_test
shape | resolve() | role verdict path via detail conflicts
shape | freshness() row | stage outputs inputs out_time in_time witness stamp verdict why
shape | stage_io() | out in optional fingerprint
shape | read_stamp() | meta in out
shape | age() | mtime witness files bytes
shape | Design methods | stage_verdict applicable
shape | Chunk | section key text
shape | Clause | id title meta text file
```

The value types follow from the code's own reading of each file:

- **`Design`** is a dataclass. Its string fields default to `""`. `harness`,
  `flow`, `not_applicable` and `unserved` are `dict[str, str]`: role to
  path, stage to verdict, and stage to reason for the last two. `flow` holds
  every stage, the design's own row or its class's default ([[DES-FLOW-001]]);
  a reason in the last two is as printed, an inherited one led by
  `[inherited] `. `rows` maps every stage to its `manifest.Row` (`verdict`,
  `why`, `inherited`), and `declared` is the `set` of stages the manifest
  lists itself. `shape` is `list[str]`, what the reader found wrong in the
  YAML's shape, reported by `problems()`. `hdl` is `""`
  for the `rtl:` block's view and the front end's name for a selected one;
  `reset` is that block's `reset:`; `alt_rtl` is `dict[str, dict[str, str]]`,
  every declared `rtl-<hdl>:` block, front end to its keys. `legacy` is
  `list[str]` and `path` is a `Path` or `None`. `stage_verdict(stage)` returns
  `(run|n/a, reason)`, and an `unserved` row returns `n/a` there
  ([[CLI-ENV-001]]). `applicable()` returns the stages, in `STAGES` order,
  whose `stage_verdict` is `run`.
- **`resolve()`.** `verdict` is one of [[HAR-VRD-001]]'s four. `path` is
  repository-relative, or `""`. `via` names the binding that hit, such as
  `design.yaml <field>`, `ndf <clause> <key>=`, `derived` or `repository`, or
  is `""`. `conflicts` is a sorted list of the other paths.
  It decides in this order, and `detail` follows the branch taken:
  1. **Derived `n/a`.** The role names stages, and every one is `n/a` for the
     design and none of them is `unserved`. The verdict is `n/a`, and
     `detail` is `<stage>: <reason>` for the role's *first* stage, with the
     design's own reason from `stage_verdict` ([[HAR-VRD-002]]).
  2. **Bindings.** Each `bound-by:` entry is tried in order and each one that
     resolves is a hit. `ndf-meta:<key>` gives one hit per `<key>=<path>` in
     the design's NDF, with `via` `ndf <clause> <key>=` and `detail` the
     clause ID. `manifest:<field>` gives a hit when the field is non-empty.
     `derived:<template>` gives a hit when `derived()` returns an address.
     `repository:<path>` gives a hit only when the role names no stages, or at
     least one of them is `run` for the design. A repository script cannot
     serve a design whose stages are all unserved.
  3. **No hit, optional role.** The verdict is `n/a`, with `NOT_OWED` as `detail`.
  4. **No hit.** The verdict is `unbound`, and `detail` is `nothing names this
     artifact — not a clause, not the manifest`. When one of the role's stages
     is unserved, it is followed by `; <stage> is unserved: <reason>` for the
     first such stage.
  5. **A hit.** The first hit wins: `present` if its path exists under the
     repository, `MISSING` if not. `detail` is the clause ID for an
     `ndf-meta` hit and `""` for every other kind.
- **`freshness()`** returns stage name to row, in manifest order. `out_time` and
  `in_time` are epoch floats or `None`. `stamp` is `read_stamp()`'s result.
  `verdict` is one of [[STG-FRESH-002]]'s, and `why` is one line.
- **`stage_io()`** returns three lists of repository-relative path strings,
  and a map. `optional` is a subset of `out`. `fingerprint` maps each input
  whose artifact has `fingerprint:` to that rule ([[STG-FRESH-003]]).
- **`read_stamp()`** returns `{}` for a stamp that is missing or malformed.
  Otherwise `meta` maps key to value, and `in` and `out` map each path to
  `{mtime, bytes, sha256}`, all strings as written.
- **`read_yaml()`** returns nested `dict`s, through `scripts/manifest.py`
  ([[DES-SYN-001]]). Every scalar is a `str`, a flow list is a `list[str]`,
  and a block scalar is one `str` with leading and trailing newlines stripped.
  Text that is not YAML exits with its line.
- **`stage_verdict(stage)`** checks, in order: a `n/a` row, an `unserved` row
  (`n/a` with its reason), either one the design's own or its class's default, `params` with no `surface:`, and `unit` with no
  `tests:` (each `n/a` with the derived reason of [[CLI-MSG-001]]). Otherwise
  it returns `("run", "")`.
- **`Chunk`** and **`Clause`** are dataclasses. A `Chunk`'s `section` is `""`
  for a top-level scalar, and otherwise the mapping section it sits in. Its
  `key` is the scalar's key, the section's own name for the section line, or
  the entry's name, and its `text` is verbatim, ending in a newline. A section
  line is therefore the chunk whose `section` equals its `key`, and every
  section has one. A `Clause`'s `title` is the heading text without its
  `{#ID}`. `meta` is the inside of its `<!-- ndf: … -->` comment, `text` is
  its normative block, and `file` is its file's name. It is deprecated when
  `meta` holds `status=deprecated`.

`SECTIONS` MUST hold exactly the nine mapping sections, in this order, each to
`(file, area, noun, refines, layer)`. `area` is the middle part of the clause ID
`MAN-<area>-NNN`, and the top-level scalars go to `TOP_FILE`:

```text ndf:normative
section      file                area   noun          refines        layer
provenance   01-provenance.md    PROV   Provenance    HAR-PROV-001   L2
verdicts     02-verdicts.md      VRD    Verdict       HAR-VRD-001    L2
bindings     03-bindings.md      BIND   Binding kind  HAR-BIND-001   L3
classes      04-classes.md       CLASS  Class         HAR-CLASS-001  L2
roles        05-roles.md         ROLE   Role          HAR-ROLE-001   L3
generators   06-generators.md    GEN    Generator     HAR-GEN-001    L3
stages       07-stages.md        STAGE  Stage         STG-STAGE-001  L3
stage-notes  08-stage-notes.md   NOTE   Stage note    STG-MAP-001    L2
artifacts    09-artifacts.md     ART    Artifact      STG-ART-001    L3
```

Each chunk becomes one clause, whose heading and metadata follow from where the
chunk sits:

```text ndf:normative
chunk               file       area   heading                       refines      layer
top-level scalar    TOP_FILE   TOP    Top-level `<key>:`            STG-MAP-001  L2
section line        its file   SECT   The `<key>:` section          STG-MAP-001  L2
entry               its file   area   <noun> `<key>`                refines      layer
```

The metadata is `kind=arch layer=<layer> status=draft since=0.1
refines=<refines> derived-from=harness.yaml`. `absorb()` matches each chunk to an
existing clause by its file and the first backticked name in its heading, with a
trailing `:` dropped, and keeps that clause's ID. A new chunk takes the highest
number already used in its area plus one, as three digits, and adds the note
`new  <id>  <heading>`. An old clause that no chunk matches is kept, set to
`status=deprecated`, with the note
`gone <id>  <heading> — kept as status=deprecated; confirm it`, unless it was
already deprecated.
