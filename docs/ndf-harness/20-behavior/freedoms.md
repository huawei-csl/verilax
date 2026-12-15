# Freedoms — what a change took of the room a specification leaves, and what cleared it

[[CHR-GOAL-002]] applied to the room a specification leaves on purpose. A
`kind=option` clause names a default and the values it may explore; a
`level=may` clause permits without requiring. An agent iterating on a design
takes those freedoms as it goes, and each one is discharged by some check,
which may be a proof, a simulation against an oracle, or nothing at all.
Before this file nothing tied the three together per change: the option taken,
the stage whose verdict stood behind it, and how much that verdict is worth
([[D-0040]]).

## Every use of a freedom is declared by the change that takes it {#HAR-FREE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002 -->

A commit that takes a freedom a design's tree leaves (a value of a
`kind=option` clause other than the one the tree held, or a permission of a
`level=may` clause) MUST say so in its message, one trailer line per use:

```text ndf:normative
Uses: <design>:<CLAUSE-ID>=<value>    the freedom and the value taken; the design
                                      may be left out when the commit touches one
Cleared-by: <stage>[, <stage>…]       optional: the stages whose verdict clears it
```

The record of uses is generated from these trailers and is never a tracked
file: `scripts/freedoms.py ledger` prints one row per use on `main`, and per use
in the history of each design under `designs/` that another repository tracks
(read there, since none of its commits is on `main`; [[D-0051]]), with the
commit, the design, the clause and its kind, the value, the stages named, the
rung of the strongest of them on the ladder of [[HAR-FREE-002]], the evidence
the main checkout's board holds for those stages, and the decisions the commit
cites. Evidence counts only when the board's run of a stage was made on the
same design sources as the commit (the `designs/<d>` tree object is equal, and
the run was not of a dirty tree); otherwise the row says that no run on these
sources is on the board. For a design another repository tracks, the board
records no commit of its sources; only a stage whose own record names the
commit it read (`diff-equiv`'s gate side) can be matched, and every other stage
is shown as not recorded. A `Uses:` line that does not parse is printed as
malformed.

A use with no `Cleared-by:` is on rung `review` when the commit cites a
decision of the clause's own tree, and on rung `none` otherwise.

## The strength ladder {#HAR-FREE-002}
<!-- ndf: kind=def layer=L2 status=draft since=0.1 refines=HAR-FREE-001 -->

A check's strength is its rung, strongest first. A rung no stage provides is
listed with no stage, never left out:

```text ndf:normative
proof        — no stage proves a property of a design today
equivalence  lec diff-equiv
bounded      — no stage runs a bounded model check today
simulation   conform-rtl conform-synth conform-pnr isa check-backends sweep
unit         unit params impl-gate spec model
review       — no stage: a decision of the clause's own tree, cited by the change
none         — nothing named and no decision cited
```

A stage the ladder does not name (a physical check such as `signoff` or
`ir-em`, `coverage`, `perf`) is `unranked` when a change names it. The ledger
prints, below its rows, how many rows sit on each rung, every rung included,
with the stages that provide it, and the `unranked` and `undeclared` rows
beside them. The ladder is read out of this clause at run time; no script
carries a second copy.

## An option value that moves without its trailer is refused {#HAR-FREE-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-002 depends-on=HAR-FREE-001 -->

`scripts/wt.sh verify`, and so `land`, MUST refuse a branch that, against the
point where it left `main`, moves an option value no `Uses:` trailer on the
branch names (the design and the clause, or the clause alone when the trailer
leaves the design out). An option value moves when:

```text ndf:normative
ndf    a kind=option clause of a design's tree changes its default= key,
       or a normative row of it that states a default=
code   a constant the design's surface map binds to a kind=option clause
       (a `symbol` row, or a constant an `expr` row reads) is assigned
       another value in the map's code module
```

A malformed `Uses:` line on the branch MUST also fail the gate. Uses that a
diff cannot show, a `level=may` clause taken up in prose, a `kind=option`
clause newly written, a value a surface map reads from a model's JSON, are not
refused; they are left to review, and the ledger shows the declared ones. The
ledger also runs the same detection over `main`'s recent history and prints
every move that its own commit did not declare as `undeclared`, so a move made
before the gate existed is reported, not hidden.
