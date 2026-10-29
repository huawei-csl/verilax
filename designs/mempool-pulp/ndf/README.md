# NDF — MemPool-PULP

The second of two MemPool reproductions. [`../../mempool/ndf/`](../../mempool/ndf/README.md)
rebuilds MemPool from its TC 2023 paper **alone**; this tree rebuilds the same
design with three more sources admitted — the papers and manual the MemPool
paper cites for its core, its DMA engine and its ISA extension — so that the two
can be compared and the price of the clean room measured ([[D-0001]]).

## Authority

1. **The RISC-V Unprivileged ISA** (`riscv-unpriv`), as in the mempool tree.
2. **The MemPool paper** (`tc23`). Where an admitted source disagrees with it,
   the paper wins: it describes MemPool, the others describe the parts before
   MemPool changed them.
3. **The admitted sources**, papers and documentation only:
   `snitch` — Zaruba et al., IEEE TC 70(11), 2021, arXiv:2002.10143;
   `idma` — Benz et al., arXiv:2305.05240;
   `cv32e40p` — the CV32E40P user manual's custom-extension chapter.
   **No repository** is admitted, and the mempool tree's ban on any repository
   named *mempool* holds here unchanged ([[D-0001]]).
4. **The mempool tree** (`../../mempool/ndf`), for every clause this tree does
   not replace.
5. **This tree**, for what none of them states.

## Layout

```text
ndf/
  ndf.yaml              manifest; registers only the prefixes it replaces
  NDF_changes.md        change log
  20-behavior/
    core.md             CORE-*   replaces mempool's CORE-OPEN-001
    dma.md              DMA-*    replaces mempool's DMA-SW-001, DMA-BE-001
  30-interfaces/
    isa.md              ISA-*    replaces mempool's ISA-XPULP-001
  decisions/            D-*      this tree's own decisions, numbered from D-0001
  open/                 Q-*      this tree's own questions, numbered from Q-001
```

## Conventions

Identical to the mempool tree's, except:

- **Deltas only.** A clause here with a mempool ID carries
  `tracks=ndf://mempool/<ID>` and **replaces** that clause; every other mempool
  clause is inherited unchanged. A reference to an inherited clause is written
  `mempool:<ID>` in code, not `[[…]]`, because this tree's linter resolves
  only its own IDs.
- **Inherited parents as stubs.** `ndf.py` resolves no edge across trees, so
  each replacing clause's parent is restated here as a `kind=info` stub that
  `tracks=` its mempool twin and says nothing of its own.
- **Own numbering.** `D-*` and `Q-*` here are this tree's; `D-0001` here is not
  the mempool tree's `D-0001`.
- **Citation shapes** `origin=snitch#<section>`, `origin=idma#<section>`,
  `origin=cv32e40p#<group>`, beside the mempool tree's `tc23#…`.
- **One direction only.** Facts flow from the mempool tree to this one, never
  back. A session that has read this tree may not write the mempool tree;
  `.agents/hooks/clean-room.py` refuses it for Edit and Write, and a shell
  command that writes there is the one case it cannot see.

## Status

Created 2026-10-27 (TODO #141b) with the three decisions the admitted sources
change: the core ([[D-0002]]), the Xpulpimg subset and its encodings
([[D-0003]]), and the DMA ([[D-0004]]). Open: which subset of the PULP
extensions Xpulpimg is ([[Q-001]]) — the thesis that defines it is not
admitted. The implementation was forked from the mempool tree's at `803e48b`
(TODO #148a): `../design.yaml`, `../hw/`, `../sw/`, `../tests/`, `../pnr/`, the
same tests passing unchanged. Each delta lands with the clause it implements
(#148b–d).
