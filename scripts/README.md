# scripts/

The flow and the tools that read the specification trees under
[`../designs/`](../designs/README.md). Everything here is stdlib-only Python or
plain bash: the shell stages call these before anything has been installed.

| Script | What it does |
|--------|--------------|
| [`flow.sh`](flow.sh) | Run the whole flow for one design, NDF specification → GDS: every stage calls the script that owns it, verification stages included, and unimplemented stages are reported rather than skipped. `--design` picks the design; each one owns its own build tree. |
| [`design.py`](design.py) | The **implementation** manifest for a design — top module, pyCircuit source root, build root, test root, per-stage applicability. `list`, `show`, `env`, `stages`, `check`. Stdlib-only, and what makes `--design` possible everywhere else. |
| [`ndf.py`](ndf.py) | The NDF linter and query CLI — `check`, `coverage`, `trace`, `status`, `options`, `new-id`, `diff`, `designs`. Any tree under `designs/` via `--design`. Stdlib-only, real exit codes. |
| [`ndf-check.sh`](ndf-check.sh) | The `spec` stage: `ndf.py check` against a per-design budget, plus the coverage report `VER-COV-001` asks for. `--strict` (what the flow runs) refuses any error at all. The budget is the tree's own `designs/<name>/ndf-lint-budget.tsv` — one per tree, gating regression rather than demanding cleanliness, so standing debt stays visible and countable. |
| [`ndf_surface.py`](ndf_surface.py) | Compare every mapped NDF clause fact against the code that implements it — the `params` stage's measurement. Per design: `--map` names the map and the map names the code root. |
| [`flow_report.py`](flow_report.py) | Render one run record into the design's own `reports/status/` — the stage table, the figure, and the evidence each verdict rests on. |
| [`build_report.py`](build_report.py) | Markdown → one self-contained HTML file through pandoc, with [`report_theme.css`](report_theme.css) inlined. Used by `flow_report.py`; usable on any Markdown. |
| [`status_archive.py`](status_archive.py) | Keep the newest report per design *and clock* at the top of that design's `reports/status/`, and move older runs into `archive/`. Run by `flow.sh` after every report; deletes nothing. |

## The flow

```sh
scripts/flow.sh --design fir          # every stage in order, gaps reported
scripts/flow.sh --designs             # what --design accepts, and what each can run
scripts/flow.sh --list                # the stage map
scripts/flow.sh --design fir --to rtl # stop early
scripts/flow.sh --design fir --dry-run
```

One design per run, and **one build root per design**: everything a run
generates lands under `designs/<name>/build/`, and the run's own record under
`designs/<name>/reports/status/`. Both are gitignored — a run's record is an
artifact of the tree, not a change to it.

A stage a design does not have is `n/a` with the reason its manifest gives; a
stage this repository has not implemented is `MISSING` and says what it would
take. The two are different claims and the flow never collapses them: `n/a`
means the design does not need the stage, `MISSING` means the repository owes
it. See [`../harness.yaml`](../harness.yaml) for which artifacts a design of
each class is owed, and which of them anything here can generate.

## Not here yet

Referenced by the trees and by `harness.yaml`, and not yet in this repository:

| Script | What it would be |
|--------|------------------|
| `harness.py` | The reader for [`../harness.yaml`](../harness.yaml): `classes`, `roles`, `show`, `report`, `check`. `design.py` says where a design's things live; this says which of them a script here can write. |
| `ndf2rtl.py` | Drive a design's NDF to a pyCircuit implementation against a fixed acceptance gate — the loop that wrote `designs/fir/rtl/`. |
| `ndf2harness.py` | The same loop for a `dataflow` design's verification harness — the oracle, its satellites and its self-check, from `50-verification/` alone. |
| `design-consistency.py` | The designs against **one** canonical shape, every path derived from the design's name. `design.py` reads one manifest; this asks whether the manifests agree with each other. |

`flow.sh` names `ndf2rtl.py` in the `impl` stage's MISSING message, which is
the one place a reader meets one of these before it exists.
