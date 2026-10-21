# Classes — what conformance means

A design's class decides which roles it is owed and what kind of oracle it has.
The two classes differ in what an oracle even is.

## Every design declares one class {#HAR-CLASS-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-GOAL-001
     derived-from=harness.yaml -->

Every design MUST declare exactly one class, `dataflow` or `compute`, in its own
`design.yaml` as `class:`. It is a fact about that design, so it belongs beside
the design's other facts. Which roles each class requires MUST be stated once,
on each role in `harness.yaml` (`classes:`), and not again as a list on the
class.

## A dataflow design conforms by equality {#HAR-CLASS-002}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=HAR-CLASS-001
     derived-from=harness.yaml -->

A `dataflow` design is a block with no instruction stream. It MUST conform by
equality against a golden model, which is an executable transcription of the
design's behaviour clause that imports nothing from the implementation. The
harness generates the stimulus and the expected response comes from the model,
so a conforming run needs no recorded vectors.

The design's NDF tree MUST specify the oracle, the cycle reference and the
stimulus vocabulary before any test is written. It MUST also specify the
latency, in cycles from an accepted input to the result it produces. The flow
MUST measure that latency rather than read it back from the clause.

## A compute design conforms differentially, per event {#HAR-CLASS-003}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=HAR-CLASS-001
     derived-from=harness.yaml -->

A `compute` design runs a program. It MUST conform by a differential test: an
executable architecture model and the design run the same code, and their
ordered streams of architectural events MUST be compared event by event, never
only at the end. A test that compares only the final state cannot tell a correct
core from one whose `pc` sequence differs.

The design's NDF tree MUST specify three things:

- which architecture model is the authority, and how it is invoked;
- how the program corpus is produced, and what bounds its coverage;
- what the comparable event stream is at the design's interface.
