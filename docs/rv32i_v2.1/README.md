# RV32I Base Integer Instruction Set, Version 2.1 — archived copy

A verbatim copy of the chapter that is the external normative authority for the
[`rv32i`](../../designs/rv32i/ndf/README.md) design. The NDF tree for that
design MUST NOT redefine anything in here; where the core makes a choice the
ISA leaves open, its clause cites the licence for the choice, and where it
departs from the ISA, the clause declares a deviation. This copy exists so
those citations resolve to something in the repository.

## Provenance

| | |
|---|---|
| Document | RISC-V Instruction Set Manual, Volume I: Unprivileged Architecture |
| Chapter | 1.1, *RV32I Base Integer Instruction Set, Version 2.1* (ratified) |
| Published version | `v20260120` |
| Retrieved | 2026-09-02 |
| Source | <https://docs.riscv.org/reference/isa/v20260120/unpriv/rv32.html> |
| Also copied | ch. 1, *Introduction* — the chapter that defines EEI, hart, IALIGN, memory and UNSPECIFIED; and ch. 35.1, *RV32/64G Instruction Set Listings*, the `RV32I Base Instruction Set` encoding table only |
| Licence | Creative Commons Attribution 4.0 International (`CC-BY-4.0`), © RISC-V International |
| Upstream | <https://github.com/riscv/riscv-isa-manual> |

The RV32I chapter does not define the terms it is built on — `XLEN`, hart,
*execution environment interface*, `IALIGN`, `UNSPECIFIED`, the base
instruction-length encoding — so the Introduction chapter is copied with it.
Between the two, every fact the rv32i NDF cites is in this directory.

## Contents

```text
rv32i.md            ch. 1.1 as text — the chapter itself
intro.md            ch. 1 as text — the terms ch. 1.1 builds on
rv32i-opcodes.md    the RV32I rows of the ch. 35.1 encoding listing
source/             the pages exactly as served, plus their 24 figure SVGs
tools/              the fetch-and-convert scripts that produced the three .md files
```

## How the NDF cites this copy

`designs/rv32i/ndf/` writes `origin=rv32i-v2.1#<target>`, where the target is
one of three shapes:

| Shape | Means | Example |
|---|---|---|
| `1.1.4`, `1.1.5.2` | a numbered section of `rv32i.md` | `origin=rv32i-v2.1#1.1.4` |
| `intro:<slug>` | a section of `intro.md`, which the manual leaves unnumbered | `origin=rv32i-v2.1#intro:harts` |
| `norm:<id>` | one normative sentence, by the manual's own anchor | `origin=rv32i-v2.1#norm:lui_op` |

Clauses that lift a specific passage also carry
`derived-from=docs/rv32i_v2.1/<file>#<target>`, which the NDF linter resolves as
a path — so a citation into a file that stops existing is a lint finding rather
than a dead reference.

`rv32i.md`, `intro.md` and `rv32i-opcodes.md` are generated, and are checked in as published
documentation artifacts rather than as build output: they are what the NDF
audit reads and what a reviewer diffs when the pinned version moves.
Do not edit them by hand — edit `tools/` and rebuild.

### What the conversion does to the text

Nothing, other than to the markup around it. Every sentence is the manual's own.

- **Figures.** The instruction-format diagrams are kroki-rendered SVGs, so the
  bit fields are unreachable to `grep` in the original. `tools/bitfield_svg.py`
  reads each SVG's text nodes back out — rows are the distinct *y*
  coordinates, columns the field centres — and prints a Markdown table with the
  bit range, field name, width, and each encoding row. The SVGs stay in
  `source/_images/` and every table names the file it came from.
- **Normative ids.** The manual anchors its normative sentences (`id="norm:x0eq0"`).
  Those survive as inline `` `[norm:x0eq0]` `` tags, so an NDF clause can cite
  one sentence rather than a section.
- **Notes.** The manual's commentary boxes — non-normative, and the source of
  most of its rationale — become blockquotes headed **Note**.
- **The HINT table** keeps its original HTML: it uses `rowspan`, which GitHub
  Markdown tables cannot express.

## Rebuilding

```sh
python3 docs/rv32i_v2.1/tools/build.py            # regenerate the .md from source/
python3 docs/rv32i_v2.1/tools/build.py --fetch    # re-download source/ first
```

`--fetch` overwrites `source/`. Use it only to move to a different published
version of the manual, and change the version and date in the table above in
the same commit — the point of the pin is that a reader knows which text the
clauses were checked against. `pandoc` is required.
