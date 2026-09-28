# `designs/xiangshan/tests/data/`

One file: [`ndf_rtl_surface.yaml`](ndf_rtl_surface.yaml), the clause-to-source
surface map. `scripts/ndf_surface.py` reads it, `../test_ndf_surface.py` asserts
it, and `scripts/flow.sh`'s `params` stage runs that test.

## The rule that makes it worth having

**The map carries no NDF numbers**, and since [`D-0006`](../../ndf/decisions/D-0006.md)
its code side carries none either. Every row names an *extraction* — a regex, or
a row of a clause's ```` ```text ndf:normative ```` block — and the value is read
out of the clause when the test runs; the value it is compared against is parsed
out of the vendored Chisel when [`../../hw/xs_params.py`](../../hw/xs_params.py)
imports. Two transcriptions would agree forever. These two readings can disagree,
which is the only way a gate is worth running.

An extraction that stops matching is an **error**, not a silent zero, which is
why `test_extraction_matches_its_clause` runs before any comparison is trusted.

## Three sections

| Section | What it holds |
| --- | --- |
| `facts:` | 41 rows — 23 at the configuration of record, 15 on the defaults it overrides, 3 on the architectural surface |
| `clauses:` | all 108 clause IDs, bucketed, so "not compared" is visible rather than absent |
| `code_symbols:` | all 51 constants the reader exposes, bucketed, so a parsed value no clause owns is visible too |

Buckets, and what each claims:

- **`fact`** — compared by a row above.
- **`subsumed`** — states a number a row already compares, and names that row.
- **`hole`** — a `level=tbd` clause with nothing yet to compare
  (`MEM-DC-002`, `BE-EXU-001`, `BE-SNAP-001`).
- **`behavioral`** — states something no parameter can settle.
- **`meta`** — charter, glossary, configuration identity, decisions, questions.

On the code side, **`unowned` means the reader parses something no clause
states** — nine of them, each deliberate, listed in the file's own comment. The
one `derived` entry is `AVAILABLE`, the reader's "is the submodule here" flag,
which is a mechanism and not a design parameter.

## Every row is expected to agree

There are no recorded divergences and `test_no_row_is_a_recorded_divergence`
stops one being added quietly. The code side is the source these clauses were
read out of, so a disagreement is not a finding to file — it is a defect in the
clause, or a pin move nobody wrote down. `CHR-SCOPE-002` requires the latter to
reach `NDF_changes.md`, and this map is what notices.
