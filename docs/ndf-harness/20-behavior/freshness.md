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
An input whose artifact has `fingerprint:` MUST carry that rule with it, as
`stage_io()`'s `fingerprint` map from path to rule, so that the stamp and the
check digest it the same way ([[STG-FRESH-003]], [[D-0033]]).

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
11  the stage has no stamp                   stale; outputs become doomed
12  otherwise                                current
```

An input whose artifact says `vouches: never` MUST NOT count for rule 8, and
MUST count for rules 9 and 10. Such an input, the design's SDC, can make a stage
stale but cannot by itself make it current. A vendored design's `synth` names
nothing else on disk, and its unchanged SDC says nothing about the
SystemVerilog the netlist was mapped from. When rule 8 applies and such an input
is on disk, the `why` MUST say that it is a constraint and not a source.

Rule 10 compares the newest input with the oldest output. An input that looks
newer but whose content digest equals the one the stage's stamp recorded is
**touched**, not changed. For an input with a `fingerprint:` the digest is the
fingerprint's, so an edit where no stage reads (a comment in `config.mk`)
counts as touched too. A stamp that records no digest for an input, one
written before that input was named, does not match it. It does not make the stage stale, and a `current`
row then says that it was touched.

Rule 11 makes the stamp ([[STG-FRESH-004]]) the record that the stage's last
run returned `ok` ([[D-0021]], closing [[Q-005]]). A stage that FAILed, was
PARTIAL or was stopped has no stamp, so the outputs it left on disk MUST NOT
make it `current`, and `--reuse` MUST NOT record it `reused`. A tree that no
run has stamped yet is therefore reused by nothing until each stage has
returned `ok` once.

Every `why` MUST be folded to one line, because it ends up in `run.tsv`, in the
shell block, and in a table column.

## Age and digest {#STG-FRESH-003}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-FRESH-002
     derived-from=scripts/harness.py -->

The **age** of a path MUST be the mtime of its newest regular file, the path
itself when it is a file. A directory with no files is absent.

Under a directory, Python's byte-code cache MUST NOT count as a file, for the
age or for the digest: a file whose suffix is `.pyc` or `.pyo`, or any file
below a `__pycache__` directory. Python writes it on import, so a stage that
imports a design's sources inside a run's frozen copy would otherwise make
that copy's next run find the stage's inputs changed (P-0012).

The **digest** of a file MUST be its sha256. The digest of a directory MUST be
the sha256 of one line per file, in sorted order:
`<relpath>\0<size>\0<sha256>\n`. A file that is added, removed, renamed or
edited anywhere under the directory changes the digest; a touch does not.

```text ndf:normative
DIGEST_CAP   64 MiB    a path larger than this gets no digest; the check falls back to mtime
```

An input whose artifact has `fingerprint:` ([[STG-ART-001]]) MUST instead be
digested over the part of the file a stage reads, as the sha256 of the lines
below, each ending in `\n`. A file that cannot be read as UTF-8 gets no digest.

```text ndf:normative
fingerprint   lines digested
make          the file with every backslash-newline replaced by a space, then per line:
              the text before the first `#` not preceded by a backslash, its runs of
              whitespace made one space, stripped; empty lines dropped
keys <k>...   per key, in order: `<k>\t<value>`, the value of the first line that starts
              with `<k>:`, cut at its first `#` and stripped; "" when there is none
except <g>... a directory's digest as above, over only the files whose path relative to
              the directory matches none of the globs (`fnmatch`, `*` crossing `/`)
```

A comment, a blank line or a re-aligned column does not move a `make`
fingerprint; an assignment changed, added or removed does. A file under an
`except` glob does not move an `except` fingerprint; any other file does
([[D-0056]]). The text is not
expanded, because an expanded path differs between checkouts ([[D-0033]]).

## The stamp {#STG-FRESH-004}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=STG-FRESH-002
     derived-from=scripts/harness.py -->

Before a stage runs, `flow.sh` MUST remove `<build>/.flow-stamps/<stage>.tsv`.
After it returns `ok`, and never otherwise, `flow.sh` MUST call
`harness.py stamp <design> <stage> [--build B] [--variant V] [--run R] [--commit C]`.
That writes `<build>/.flow-stamps/<stage>.tsv`:

```text ndf:normative
# <comment lines>
# <meta-key><TAB><value>        run, commit, and the like
# role<TAB>path<TAB>mtime<TAB>bytes<TAB>sha256
in<TAB><path><TAB><mtime, 6 decimals><TAB><bytes><TAB><digest, or ->
out<TAB><path><TAB><mtime><TAB><bytes><TAB>-
```

Inputs carry a digest where one is affordable, and an input with a
`fingerprint:` carries its fingerprint ([[STG-FRESH-003]]). Outputs carry none, because the
run's own `MANIFEST.tsv` already hashes them. A stamp row MUST answer for an input
however either side spells its path: repository-relative or absolute, or
through a link to the same file, as a frozen copy's build root is
([[D-0056]]). A stamp that is missing, or that
has any data line not of this shape, MUST be read as absent. A broken stamp
must never be able to make a stale stage look current, and an absent one makes
the stage stale under rule 11 of [[STG-FRESH-002]].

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

## The words of each verdict, and its witness {#STG-FRESH-006}
<!-- ndf: kind=req level=must layer=L3 status=draft since=0.1 refines=STG-FRESH-002
     derived-from=scripts/harness.py -->

The suite reads a row's `why` for the fact that decided it, for example "after
rtl" on a stage made stale from above. Each rule of [[STG-FRESH-002]] MUST give
its `why` from this table. `{…}` is the expression interpolated there, as in
[[CLI-MSG-001]]. `name` is the stage, `io` is its `stage_io()`, `present` its
inputs on disk, `doomed` maps a doomed path to the stage that will rewrite it,
and `_short(p)` is `p` after its first `/build/`, or `p` when it has none:

```text ndf:normative
rule | template
1    | {design.stage_verdict(name)[1] or FRESHNESS.get(NA, "")}
2    | {(lines_of(stage, "missing") or [FRESHNESS[MISSING]])[0]}
3    | {(stage.get("reuse-why") or FRESHNESS[ALWAYS]).strip()}
4    | {name} declares no artifact; nothing on disk can answer for it
5    | {io['out'][0]} is written by no input this manifest names, so nothing can say whether it still holds
6    | {_short(gone[0])} was never written, and {len(gone) - 1} more
7    | {name} wrote none of its optional artifacts; nothing can answer for it
8    | none of the {len(io['in'])} input(s) {name} is made from is on disk, so nothing can say whether its output still holds
8    | only {_short(present[0])} is on disk of what {name} is made from, and it is a constraint rather than a source: it can stale the stage but never say it still holds
8    | only {_short(present[0])} and {len(present) - 1} more are on disk of what {name} is made from, and they are constraints rather than sources: they can stale the stage but never say it still holds
9    | after {doomed[upstream[0]]}, which will rewrite {_short(upstream[0])}
10   | {_short(row['witness'])} changed since {_short(io['out'][0])}
11   | {name} has no stamp: its last run did not return ok, or no run of this flow has stamped it
12   | {len(io['out'])} output(s) newer than {len(present)} input(s)
12   | {_short(touched[0])} was touched and its bytes did not change (+{len(touched) - 1} more)
12   | {_short(touched[0])} was edited only where no stage reads it (+{len(touched) - 1} more)
```

Rule 6 drops `, and … more` when one output is gone, and the touched forms of
rule 12 drop ` (+… more)` when one input was touched. Rule 12's third form is
the one whose first touched input has a `fingerprint:`. Rule 8's second form is
the one for a lone `vouches: never` input on disk, and its third the one for
several. Rule 9 names the first
doomed input in `io['in']` order, and rule 10 the first newer input whose
digest does not match the stamp.

The `FRESHNESS` constant maps each verdict to the claim it makes, and is also
the fallback in rules 1 to 3:

```text ndf:normative
current   every output is present and no input is newer — `--reuse` skips it
stale     an input changed, a stage above it will rewrite one, or its last run was not ok
absent    an output the manifest declares was never written
unknown   the manifest names nothing on disk that could answer — it runs
always    the stage writes nothing of its own, so there is nothing to reuse
n/a       this design has no need of what the stage does
MISSING   this repository does not implement the stage
```

A row's `witness` MUST be `""`, except under rule 10, where it is the newest
file of the changed input, from `age()`, repository-relative when it lies in the
repository and absolute otherwise. `age(path)` MUST return `None` for an absent
path, else `{mtime, witness, files, bytes}`: the newest file's mtime, that
file as a `Path`, the number of regular files, and their total size.
