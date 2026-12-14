#!/usr/bin/env python3
"""Join a design's event stream to its architecture model's, as the design's tree says to.

The `stream-comparator` role's machinery (`harness.yaml`). What is a design's
own is a TABLE, written out of its tree by `scripts/ndf2comparator.py` into
`designs/<name>/sim/verif/verify_isa.py`: the stream's event shapes, each
field the tree's stream clause obliges a comparison of, which model field it
is, and whether the design's interface carries it. That file calls `main` here
with its table. Nothing in this module knows a design.

THE STREAMS. Two files of JSON lines, one from the design's runner and one
from the model, in the same shape:

    {"stream": "<program>", "event": "<shape>", "<field>": <value>, ...}
    {"stream": "<program>", "end": "halt" | "bound"}

one object per event in order, then one `end` line per stream: `halt` when the
stream reached its terminal event, `bound` when the run's step or cycle bound
came first. The model side carries every field the model's event type
declares; the design side carries exactly the fields the table marks
`observed`. A design event carrying a field the table says the interface
cannot reach is an error, not a bonus: the table and the runner disagree, and
one of them is stale.

THE JOIN (`ordered`, the only one written so far): event n of the design
against event n of the model, every observed field, from the first event; the
first difference ends that stream's comparison. Nothing is re-aligned,
windowed or resynchronised after a mismatch, since agreement resumed after a
hidden divergence is how a second defect goes unreported. A stream that ran
into its bound before the model's stream ended is still running: its tail is
reported as undetermined and never counted as a pass. A design stream that
goes on after the model's terminal event is a surplus, and a finding whatever
the bound.

WHAT THE INTERFACE CANNOT REACH is said in the report, field by field with the
tree's reason, and caps the verdict at PARTIAL. A green verdict over
obligations the interface never saw is the thing this role exists to refuse.

Exit status: 0 PASS (every obligation observed, every stream agrees and
ended), 1 FAIL (a nonconformity), 2 PARTIAL (agreement wherever the interface
reaches, and an obligation it cannot reach or a stream left undetermined),
3 ERROR (the inputs could not be read or disagree with the table).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

PASS, FAIL, PARTIAL, ERROR = 0, 1, 2, 3
NAMES = {PASS: "PASS", FAIL: "FAIL", PARTIAL: "PARTIAL", ERROR: "ERROR"}
ENDS = ("halt", "bound")
JOINS = ("ordered",)


class InputError(Exception):
    """A stream file this join cannot read, or one that contradicts the table."""


@dataclass
class Stream:
    events: list[dict] = field(default_factory=list)
    end: str | None = None


@dataclass
class Outcome:
    stream: str
    verdict: str                 # agrees | differs | surplus | undetermined | unmatched
    detail: str = ""
    compared: int = 0            # events joined


def observed_fields(table: dict) -> dict[str, list[str]]:
    """shape -> the model fields the interface carries, in the table's order."""
    out: dict[str, list[str]] = {}
    for row in table["obligations"]:
        out.setdefault(row["event"], [])
        if row["reach"] == "observed":
            out[row["event"]].append(row["model"])
    return out


def unreached(table: dict) -> list[dict]:
    return [r for r in table["obligations"] if r["reach"] != "observed"]


def read_streams(path: Path, side: str, table: dict) -> dict[str, Stream]:
    """`side` is "design" or "model"; each is held to its half of the table."""
    model_fields = {k: list(v) for k, v in table["model"]["events"].items()}
    seen = observed_fields(table)
    every = {r["model"] for r in table["obligations"]}
    streams: dict[str, Stream] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise InputError(f"{side} stream: {e}") from None
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        where = f"{path}:{n}"
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as e:
            raise InputError(f"{where}: not JSON ({e})") from None
        name = rec.get("stream")
        if not isinstance(name, str) or not name:
            raise InputError(f"{where}: no `stream` name")
        s = streams.setdefault(name, Stream())
        if s.end is not None:
            raise InputError(f"{where}: `{name}` goes on after its `end` line")
        if "end" in rec:
            if rec["end"] not in ENDS:
                raise InputError(f"{where}: `end` is {rec['end']!r}, not one of {ENDS}")
            s.end = rec["end"]
            continue
        shape = rec.get("event")
        if shape not in model_fields:
            raise InputError(f"{where}: event shape {shape!r} is none of the table's "
                             f"{sorted(model_fields)}")
        carried = set(rec) - {"stream", "event"}
        if side == "model":
            want = set(model_fields[shape])
            if carried != want:
                raise InputError(f"{where}: a model `{shape}` carries {sorted(carried)}, and "
                                 f"the model's event type declares {sorted(want)}")
        else:
            want = set(seen.get(shape, []))
            beyond = (carried - want) & every
            if beyond:
                raise InputError(
                    f"{where}: the design's `{shape}` carries {sorted(beyond)}, which the "
                    f"tree's {table['observation_clause']} says the interface cannot reach; "
                    f"the table or the runner is stale")
            if carried != want:
                raise InputError(f"{where}: a design `{shape}` carries {sorted(carried)}, and "
                                 f"{table['observation_clause']} says it carries {sorted(want)}")
        s.events.append(rec)
    for name, s in streams.items():
        if s.end is None:
            raise InputError(f"{path}: `{name}` has no `end` line; a stream cut off "
                             f"mid-write is not a stream")
    return streams


def _show(rec: dict, fields: list[str]) -> str:
    def v(x):
        return f"0x{x:08x}" if isinstance(x, int) and not isinstance(x, bool) else repr(x)
    return f"{rec['event']}(" + ", ".join(f"{f}={v(rec[f])}" for f in fields if f in rec) + ")"


def join_ordered(name: str, d: Stream, m: Stream, seen: dict[str, list[str]]) -> Outcome:
    n = min(len(d.events), len(m.events))
    for i in range(n):
        de, me = d.events[i], m.events[i]
        fields = seen.get(me["event"], [])
        if de["event"] != me["event"]:
            return Outcome(name, "differs", f"event {i}: the design's is a `{de['event']}`, "
                           f"the model's a `{me['event']}`: design {_show(de, fields)}, "
                           f"model {_show(me, fields)}", i)
        bad = [f for f in fields if de[f] != me[f]]
        if bad:
            return Outcome(name, "differs", f"event {i}, {', '.join(bad)}: design "
                           f"{_show(de, fields)}, model {_show(me, fields)}", i)
    if len(d.events) > len(m.events):
        if m.end == "halt":
            return Outcome(name, "surplus", f"{len(d.events) - n} design event(s) after the "
                           f"model's terminal event {n - 1}", n)
        return Outcome(name, "undetermined", f"the model ran into its bound after {n} "
                       f"event(s) and the design went on", n)
    if len(d.events) < len(m.events):
        if d.end == "bound":
            return Outcome(name, "undetermined", f"still running: the design reached its "
                           f"bound after {n} of the model's {len(m.events)} event(s)", n)
        return Outcome(name, "differs", f"the design's stream ended at {n} event(s) without "
                       f"reaching its bound; the model's has {len(m.events)}", n)
    if d.end == "bound" or m.end == "bound":
        who = "both" if d.end == m.end else ("the design" if d.end == "bound" else "the model")
        return Outcome(name, "undetermined", f"{who} reached the bound after {n} event(s); "
                       f"the rest of the stream is unknown", n)
    return Outcome(name, "agrees", "", n)


@dataclass
class Result:
    code: int
    report: str


def judge(table: dict, design_path: Path, model_path: Path, bound: str = "") -> Result:
    lines: list[str] = []
    say = lines.append
    clause = table["join"]["clause"]
    say(f"# Event stream of `{table['design']}` against its architecture model — {clause}")
    say("")
    if table["join"]["kind"] not in JOINS:
        return Result(ERROR, f"[stream-join] ERROR — a `{table['join']['kind']}` join, and "
                             f"this module writes only {JOINS}\n")
    try:
        dstreams = read_streams(design_path, "design", table)
        mstreams = read_streams(model_path, "model", table)
    except InputError as e:
        return Result(ERROR, "\n".join(lines) + f"\n[stream-join] ERROR — {e}\n")

    seen = observed_fields(table)
    say(f"design stream : {design_path}  ({len(dstreams)} stream(s), "
        f"{sum(len(s.events) for s in dstreams.values())} events)")
    say(f"model stream  : {model_path}  ({len(mstreams)} stream(s), "
        f"{sum(len(s.events) for s in mstreams.values())} events)")
    say(f"model         : {table['model']['path']}  ({table['model']['clause']})")
    if bound:
        say(f"bound         : {bound}")
    say(f"join          : {table['join']['kind']} — {table['join']['text']}")
    say("")
    say(f"## The obligations, and what the interface carries ({table['observation_clause']})")
    say("")
    width = max(len(f"{r['event']} {r['field']}") for r in table["obligations"])
    for r in table["obligations"]:
        mark = "joined " if r["reach"] == "observed" else "NOT REACHED"
        say(f"  {r['event'] + ' ' + r['field']:<{width}}  {mark:<11}  {r['how']}")
    say("")

    outcomes: list[Outcome] = []
    for name in sorted(set(dstreams) | set(mstreams)):
        if name not in dstreams:
            outcomes.append(Outcome(name, "unmatched", "the model has this stream and the "
                                    "design's runner produced none"))
        elif name not in mstreams:
            outcomes.append(Outcome(name, "unmatched", "the design produced a stream the "
                                    "model has none for"))
        else:
            outcomes.append(join_ordered(name, dstreams[name], mstreams[name], seen))
    tally = Counter(o.verdict for o in outcomes)
    say(f"## The join: {len(outcomes)} stream(s), "
        f"{sum(o.compared for o in outcomes)} event(s) compared")
    say("")
    for v in ("agrees", "differs", "surplus", "unmatched", "undetermined"):
        if tally[v]:
            say(f"  {v:<13}{tally[v]:>6}")
    failing = [o for o in outcomes if o.verdict in ("differs", "surplus", "unmatched")]
    open_ = [o for o in outcomes if o.verdict == "undetermined"]
    for title, group in (("Nonconformities", failing), ("Undetermined", open_)):
        if group:
            say("")
            say(f"{title} (the first 20):")
            for o in group[:20]:
                say(f"  {o.stream}: {o.verdict}: {o.detail}")
            if len(group) > 20:
                say(f"  ... and {len(group) - 20} more")
    say("")

    missing = unreached(table)
    say("## Not established at this interface")
    say("")
    if missing:
        for r in missing:
            say(f"  {r['event']} {r['field']}: {r['how']}")
        say("")
        say(f"{clause} obliges these, and the comparison above did not make them: they are")
        say("out of reach, not passing. A claim quoted from this report carries that limit.")
    else:
        say("  nothing: every field the stream clause obliges is carried and joined.")
    say("")

    if failing:
        code = FAIL
        verdict = (f"FAIL — {len(failing)} of {len(outcomes)} stream(s) differ from the model; "
                   f"first: {failing[0].stream}: {failing[0].detail}")
    elif open_ or missing:
        code = PARTIAL
        parts = [f"{tally['agrees']} of {len(outcomes)} stream(s) agree with the model"]
        if open_:
            parts.append(f"{len(open_)} undetermined (still running at the bound)")
        if missing:
            parts.append("not reached: " + ", ".join(f"{r['event']} {r['field']}" for r in missing))
        verdict = "PARTIAL — " + "; ".join(parts)
    else:
        code = PASS
        verdict = f"PASS — all {len(outcomes)} stream(s) agree with the model in every obligation"
    if not outcomes:
        code, verdict = ERROR, "ERROR — no streams on either side; nothing was compared"
    say(f"[stream-join] {verdict}")
    return Result(code, "\n".join(lines) + "\n")


def main(table: dict, argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=f"join {table['design']}'s event stream to its architecture model's "
                    f"({table['join']['clause']})")
    ap.add_argument("--design-stream", required=True, type=Path)
    ap.add_argument("--model-stream", required=True, type=Path)
    ap.add_argument("--bound", default="", help="the run's bound, quoted in the report")
    ap.add_argument("--out", type=Path, help="also write the report here")
    args = ap.parse_args(argv)
    res = judge(table, args.design_stream, args.model_stream, args.bound)
    sys.stdout.write(res.report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(res.report, encoding="utf-8")
    return res.code


if __name__ == "__main__":
    sys.exit("stream_join.py is called by a generated designs/<name>/sim/verif/verify_isa.py, "
             "which carries the design's table (scripts/ndf2comparator.py writes it)")
