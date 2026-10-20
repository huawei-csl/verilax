# fir10ghz — the iteration log

The record every architectural step on this design is written into, as the work
goes (TODO #130). The goal is a **100 ps** period at ASAP7, SLVT, TT setup with
hold at FF, with output latency **up to 25 cycles** — a ceiling, not a target
([D-0016](ndf/decisions/D-0016.md)). One row per iteration in the table, one
section per iteration below it. A step that did not help stays here as
`reverted`, with its numbers.

`F1`…`Fn` are `fir`'s own history before the fork, oldest first; `I0` is the
fork reproducing `fir`'s result; `I1`… are this design's steps.

| id | date | commit | change | target ps | achieved ps (WNS) | area µm² | flops | L | power mW / pJ per sample | route DRC | hold | verdict | record |
| --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: | --- | ---: | --- | --- | --- |
<!-- F-rows: fir's history, F1…Fn, oldest first, go here (TODO #130b) -->
| I0 | 2026-10-20 | TBD | the fork: `designs/fir/` at `1ecc3c5`, unchanged — `s2o`, one cut in every cell's tree + output register | 250 | TBD | TBD | TBD | 3 | TBD | TBD | TBD | kept | [D-0016](ndf/decisions/D-0016.md) |

<!-- F-sections: one section per F-row, oldest first, go here (TODO #130b) -->

## I0 — the fork reproduces `fir`

TBD
