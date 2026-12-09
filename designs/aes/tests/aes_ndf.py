"""Read a clause of designs/aes/ndf/ by its ID, so a test quotes the number the
clause states instead of a copy of it (`designs/NDF.md`: never a second
authority).

`clause(ID)` is the clause's text, from its heading to the next heading that
carries an anchor; `normative(ID)` is the text of its ```` ```text ndf:normative ````
blocks. Stdlib only.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

NDF = Path(__file__).resolve().parent.parent / "ndf"
_ANCHORED = re.compile(r"^#{1,6} .*\{#([A-Za-z0-9-]+)\}\s*$", re.M)
_BLOCK = re.compile(r"```text ndf:normative\n(.*?)```", re.S)


@lru_cache(maxsize=None)
def _index() -> dict[str, str]:
    out: dict[str, str] = {}
    for path in sorted(NDF.rglob("*.md")):
        text = path.read_text()
        heads = list(_ANCHORED.finditer(text))
        for i, h in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            out.setdefault(h.group(1), text[h.start():end])
    return out


def clause(cid: str) -> str:
    try:
        return _index()[cid]
    except KeyError:
        raise KeyError(f"{cid} is not a clause of {NDF}") from None


def normative(cid: str) -> str:
    blocks = _BLOCK.findall(clause(cid))
    if not blocks:
        raise ValueError(f"{cid} has no ndf:normative block")
    return "\n".join(blocks)


def number(cid: str, pattern: str) -> int:
    """The integer the first group of `pattern` matches in the clause; digits
    may be grouped with spaces ("10 000")."""
    m = re.search(pattern, clause(cid), re.S)
    if m is None:
        raise ValueError(f"{cid}: /{pattern}/ no longer matches the clause")
    return int(m.group(1).replace(" ", ""))
