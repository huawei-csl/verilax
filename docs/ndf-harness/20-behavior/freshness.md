# Freshness — whether what a stage last wrote still holds

`scripts/flow.sh --reuse` skips a stage that is current, so the definition of
"current" decides which work a run does not redo. [[STG-ART-002]] states the
contract. These clauses state the algorithm, the fingerprint and the hand-off
to `flow.sh`, closely enough that a rebuilt `harness.py freshness` gives the
same verdicts.

The rules are strict because of a known failure. On 2026-09-01 ORFS's `make`
reported routed artifacts as up to date over a netlist with 142 ports against
the RTL's 96.

## What a stage reads and writes {#STG-FRESH-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-ART-002
     derived-from=scripts/harness.py -->

For one design, a stage's **outputs** MUST be the `path:` of every artifact
whose `by:` names it, except an artifact whose `when:` excludes this design.
Its **inputs** MUST be the `from:` artifacts of those outputs, with three
exclusions:

- an artifact whose `when:` excludes this design. `pycircuit` applies when the
  design's `rtl` stage runs, and `vendored` when it does not;
- an input whose own `by:` stage does not run for this design, because
  alternatives such as `verilog` and `synthv` are not a pair;
- any of the stage's own outputs.

Paths are resolved with the run's build root and pnr variant (STG-STAGE-003).

## The verdict, rule by rule {#STG-FRESH-002}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-ART-002
     derived-from=scripts/harness.py -->

Stages MUST be judged in manifest order, which is also a topological order of
the artifact graph. A set of **doomed** paths, the outputs a stage judged
earlier will rewrite, carries staleness downward. For each stage, the first of
these rules that applies gives the verdict:

```text ndf:normative
1   the design's flow: row skips it          n/a, with the row's reason (unserved rows too)
2   it has no owner and no body              MISSING, with the first missing: line
3   reuse: never                             always, with reuse-why
4   it has no outputs                        unknown: "declares no artifact"
5   it has no inputs                         unknown: "written by no input this manifest names"
6   a non-optional output is absent          absent; its outputs become doomed
7   every output is optional and absent      unknown
8   no vouching input is on disk, none doomed unknown: comparing against nothing proves nothing
9   an input is doomed                       stale, naming the stage that will rewrite it; outputs become doomed
10  an input is newer than the oldest output stale, unless its digest equals the stamp's; outputs become doomed
11  otherwise                                current
```

An input whose artifact says `vouches: never` MUST NOT count for rule 8, and
MUST count for rules 9 and 10. Such an input, the design's SDC, can make a stage
stale but cannot by itself make it current. A vendored design's `synth` names
nothing else on disk, and its unchanged SDC says nothing about the
SystemVerilog the netlist was mapped from. When rule 8 applies and such an input
is on disk, the `why` MUST say that it is a constraint and not a source.

Rule 10 compares the newest input with the oldest output. An input that looks
newer but whose content digest equals the one the stage's stamp recorded is
**touched**, not changed. It does not make the stage stale, and a `current`
row then says that it was touched.

Every `why` MUST be folded to one line, because it ends up in `run.tsv`, in the
shell block, and in a table column.

## Age and digest {#STG-FRESH-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-FRESH-002
     derived-from=scripts/harness.py -->

The **age** of a path MUST be the mtime of its newest regular file, the path
itself when it is a file. A directory with no files is absent.

The **digest** of a file MUST be its sha256. The digest of a directory MUST be
the sha256 of one line per file, in sorted order:
`<relpath>\0<size>\0<sha256>\n`. A file that is added, removed, renamed or
edited anywhere under the directory changes the digest; a touch does not.

```text ndf:normative
DIGEST_CAP   64 MiB    a path larger than this gets no digest; the check falls back to mtime
```

## The stamp {#STG-FRESH-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-FRESH-002
     derived-from=scripts/harness.py -->

After a stage returns `ok`, and never otherwise, `flow.sh` MUST call
`harness.py stamp <design> <stage> [--build B] [--variant V] [--run R] [--commit C]`.
That writes `<build>/.flow-stamps/<stage>.tsv`:

```text ndf:normative
# <comment lines>
# <meta-key><TAB><value>        run, commit, and the like
# role<TAB>path<TAB>mtime<TAB>bytes<TAB>sha256
in<TAB><path><TAB><mtime, 6 decimals><TAB><bytes><TAB><digest, or ->
out<TAB><path><TAB><mtime><TAB><bytes><TAB>-
```

Inputs carry a digest where one is affordable. Outputs carry none, because the
run's own `MANIFEST.tsv` already hashes them. A stamp that is missing, or that
has any data line not of this shape, MUST be read as absent. A broken stamp
must never be able to make a stale stage look current.

## `freshness --shell` {#STG-FRESH-005}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-FRESH-002
     derived-from=scripts/harness.py -->

`harness.py freshness <design> --shell` MUST print these single-quoted
assignments, which `flow.sh --reuse` evaluates:

```text ndf:normative
variable             value
FLOW_CURRENT         the current stages, space-separated, in order
FLOW_FRESH_<s>       the stage's verdict
FLOW_FRESHWHY_<s>    its one-line why
FLOW_FRESHAT_<s>     its oldest output's time, YYYY-MM-DD HH:MM, or —
```

A stage in `FLOW_CURRENT` is recorded `reused`, with `FLOW_FRESHWHY_<s>` as its
reason. The build root is `--build`, else `$FLOW_BUILD_ROOT`, else the
manifest's.
