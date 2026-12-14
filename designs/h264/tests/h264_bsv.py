"""The vendored Bluespec decoder's tables, computed from its source.

VER-TAB-001 holds this tree's H.264 tables against a second transcription: the
one inside MIT CSAIL's decoder under designs/h264/hw/upstream/. That design
writes its CAVLC codes as functions over a bit buffer, not as tables, so this
module evaluates those functions — a small interpreter for the restricted
Bluespec they are written in — and walks the code tree each one implements.
The flat tables (coded block pattern, deblocking thresholds, QPC) are read with
regular expressions.

Stdlib only. Reads the vendored sources; imports nothing that implements this
design, and nothing of the golden model.
"""

from __future__ import annotations

import re
from pathlib import Path

RELEASE = Path(__file__).resolve().parents[1] / "hw" / "upstream" / "release"

_TOK = re.compile(
    r"\s*(begin\b|endcase\b|end\b|case\b|default\b|else\b|if\b|for\b|return\b|"
    r"tuple\d\b|Bit#\(\d+\)|Integer\b|Bufcount\b|inbuffer|buffersize|\d+'b[01]+|\d+|\w+|"
    r"==|!=|>=|<=|\|\||&&|[()\[\]:;,=+\-<>])")


def _tokenize(src: str) -> list[str]:
    src = re.sub(r"//.*", "", src)
    src = re.sub(r"\(\* noinline \*\)", "", src)
    pos, out = 0, []
    while src[pos:].strip():
        m = _TOK.match(src, pos)
        if not m:
            raise SyntaxError(src[pos:pos + 40])
        out.append(m.group(1))
        pos = m.end()
    return out


class _Return(Exception):
    def __init__(self, value):
        self.value = value


def _val(x):
    return x[0] if isinstance(x, tuple) else x


class _Interp:
    """Executes one function body over `env`. Values are ints or (int, width)."""

    def __init__(self, toks, env):
        self.t, self.i, self.env = toks, 0, env

    def peek(self):
        return self.t[self.i]

    def eat(self, want=None):
        tok = self.t[self.i]
        if want is not None and tok != want:
            raise SyntaxError(f"wanted {want!r}, got {self.t[self.i:self.i + 8]}")
        self.i += 1
        return tok

    def block(self, run):
        start = self.i
        self.stmt(run)
        return start

    def stmt(self, run):
        tok = self.peek()
        if tok == "begin":
            self.eat()
            while self.peek() != "end":
                self.stmt(run)
            self.eat("end")
        elif tok == "if":
            self.eat(); self.eat("(")
            cond = self.expr(run); self.eat(")")
            self.stmt(run and bool(cond))
            if self.peek() == "else":
                self.eat(); self.stmt(run and not cond)
        elif tok == "case":
            self.eat(); self.eat("(")
            v = _val(self.expr(run)); self.eat(")")
            done = False
            while self.peek() != "endcase":
                if self.peek() == "default":
                    self.eat(); self.eat(":"); hit = not done
                else:
                    n = int(self.eat()); self.eat(":"); hit = (not done) and v == n
                self.stmt(run and hit)
                done = done or hit
            self.eat("endcase")
        elif tok == "for":
            # for(Integer ii=A; ii>=B; ii=ii-1)  or with > / < / <= and +1
            self.eat(); self.eat("("); self.eat("Integer")
            var = self.eat(); self.eat("="); a = _val(self.expr(run)); self.eat(";")
            self.eat(var); op = self.eat(); b = _val(self.expr(run)); self.eat(";")
            self.eat(var); self.eat("="); self.eat(var); sign = self.eat()
            step = _val(self.expr(run)); self.eat(")")
            step = step if sign == "+" else -step
            body = self.i
            test = {">=": lambda x: x >= b, ">": lambda x: x > b,
                    "<=": lambda x: x <= b, "<": lambda x: x < b}[op]
            x, ran = a, False
            while run and test(x):
                self.env[var] = x
                self.i = body
                self.stmt(True)
                ran = True
                x += step
            if not ran or not run:
                self.i = body
                self.stmt(False)
        elif tok == "return":
            self.eat(); self.eat(); self.eat("(")
            vals = [_val(self.expr(run))]
            while self.peek() == ",":
                self.eat(); vals.append(_val(self.expr(run)))
            self.eat(")"); self.eat(";")
            if run:
                raise _Return(tuple(vals))
        elif tok.startswith("Bit#") or tok == "Bufcount":
            width = int(re.match(r"Bit#\((\d+)\)", tok).group(1)) if tok.startswith("Bit#") else 7
            self.eat()
            name = self.eat(); self.eat("=")
            v = self.expr(run); self.eat(";")
            if run:
                self.env[name] = (_val(v) & ((1 << width) - 1), width)
        elif re.fullmatch(r"\w+", tok) and self.t[self.i + 1] == "=":
            name = self.eat(); self.eat("=")
            v = self.expr(run); self.eat(";")
            if run:
                old = self.env.get(name)
                w = old[1] if isinstance(old, tuple) else 64
                self.env[name] = (_val(v) & ((1 << w) - 1), w)
        else:
            raise SyntaxError(self.t[self.i:self.i + 10])

    def expr(self, run):
        v = self.cmp(run)
        while self.peek() in ("||", "&&"):
            op = self.eat(); r = self.cmp(run)
            v = (bool(v) or bool(r)) if op == "||" else (bool(v) and bool(r))
        return v

    def cmp(self, run):
        a = self.arith(run)
        if self.peek() in ("==", "!="):
            op = self.eat(); b = self.arith(run)
            return (_val(a) == _val(b)) if op == "==" else (_val(a) != _val(b))
        return a

    def arith(self, run):
        a = self.atom(run)
        while self.peek() in ("+", "-"):
            op = self.eat(); b = self.atom(run)
            w = a[1] if isinstance(a, tuple) else (b[1] if isinstance(b, tuple) else 64)
            r = _val(a) + _val(b) if op == "+" else _val(a) - _val(b)
            a = (r & ((1 << w) - 1), w)
        return a

    def atom(self, run):
        tok = self.eat()
        if tok == "(":
            v = self.expr(run); self.eat(")")
            return v
        if tok in ("zeroExtend", "fromInteger", "truncate"):
            self.eat("("); v = self.expr(run); self.eat(")")
            return _val(v)
        if tok == "inbuffer":
            self.eat("["); hi = self.index(run)
            if self.peek() == ":":
                self.eat(); lo = self.index(run); self.eat("]")
                return ((self.env["__buf"] >> lo) & ((1 << (hi - lo + 1)) - 1), hi - lo + 1)
            self.eat("]")
            return ((self.env["__buf"] >> hi) & 1, 1)
        if "'b" in tok:
            width, bits = tok.split("'b")
            return (int(bits, 2), int(width))
        if tok.isdigit():
            return int(tok)
        if tok in self.env:
            v = self.env[tok]
            if self.peek() == "[":
                self.eat("["); hi = int(self.eat()); lo = hi
                if self.peek() == ":":
                    self.eat(); lo = int(self.eat())
                self.eat("]")
                return ((_val(v) >> lo) & ((1 << (hi - lo + 1)) - 1), hi - lo + 1)
            return v
        if not run:
            # a name assigned only in a branch not taken: its value is never used
            if self.peek() == "[":
                while self.eat() != "]":
                    pass
            return (0, 1)
        raise SyntaxError(f"unknown name {tok!r}")

    def index(self, run):
        if self.peek() == "buffersize":
            self.eat(); self.eat("-")
            return 64 - _val(self.atom(run))
        return _val(self.atom(run))


def _function(src: str, name: str) -> str:
    at = src.index(name + "(")
    start = src.rindex("function", 0, at)
    end = src.index("endfunction", start)
    return src[start:end]


_TOKENS: dict[str, list[str]] = {}


def _call(fn: str, args: dict, bits: str):
    if fn not in _TOKENS:
        _TOKENS[fn] = _tokenize(fn[fn.index(");") + 2:])
    env = dict(args)
    env["__buf"] = int(bits, 2) << (64 - len(bits)) if bits else 0
    try:
        it = _Interp(_TOKENS[fn], env)
        while it.i < len(it.t):
            it.stmt(True)
    except _Return as r:
        return r.value
    raise RuntimeError("the function returned nothing")


NO_CODE = 100   # the length the vendored functions return for "no match"


def prefix_code(fn: str, args: dict, max_len: int = 16) -> dict[str, tuple]:
    """{code: symbol} of the prefix code `fn` decodes, found by walking its tree:
    a prefix is a leaf when every completion of it decodes to one symbol of a
    length no longer than the prefix."""
    found: dict[str, tuple] = {}

    def walk(p: str):
        if len(p) >= max_len and _call(fn, args, p + "0" * 4)[-1] == NO_CODE:
            return
        if len(p) > max_len:
            raise RuntimeError(f"code longer than {max_len}: {p}")
        outs = {_call(fn, args, p + c * (max_len + 2 - len(p))) for c in "01"}
        if p and len(outs) == 1:
            *sym, length = next(iter(outs))
            if length <= len(p):
                if length != NO_CODE:
                    found[p[:length]] = tuple(sym)
                return
        walk(p + "0")
        walk(p + "1")

    walk("")
    return found


def _source(name: str) -> str:
    return (RELEASE / name).read_text()


def coeff_token() -> dict[str, dict[str, tuple[int, int]]]:
    """Per column ('0', '2', '4', '8', '-1'): {code: (TrailingOnes, TotalCoeff)}."""
    fn = _function(_source("CAVLC.bsv"), "cavlc_coeff_token")
    cols = {"0": 0, "2": 2, "4": 4, "8": 8, "-1": 63}     # nC as the 6-bit value it reads
    return {k: prefix_code(fn, {"nC": (v, 6)}) for k, v in cols.items()}


def total_zeros() -> dict[tuple[int, int], dict[str, int]]:
    """{(maxNumCoeff, TotalCoeff): {code: total_zeros}}, maxNumCoeff 16 or 4."""
    fn = _function(_source("CAVLC.bsv"), "cavlc_total_zeros")
    out = {}
    for tc in range(1, 16):
        out[(16, tc)] = {c: s[0] for c, s in prefix_code(
            fn, {"inTotalCoeff": (tc, 4), "inMaxNumCoeff": (16, 5)}, 10).items()}
    for tc in range(1, 4):
        out[(4, tc)] = {c: s[0] for c, s in prefix_code(
            fn, {"inTotalCoeff": (tc, 4), "inMaxNumCoeff": (4, 5)}, 4).items()}
    return out


def run_before() -> dict[int, dict[str, int]]:
    """{zerosLeft: {code: run_before}} for zerosLeft 1 .. 14."""
    fn = _function(_source("CAVLC.bsv"), "cavlc_run_before")
    return {zl: {c: s[0] for c, s in prefix_code(fn, {"inZerosLeft": (zl, 4)}, 12).items()}
            for zl in range(1, 15)}


def coded_block_pattern() -> dict[str, list[int]]:
    """{'intra': [cbp by codeNum 0..47], 'inter': [...]}."""
    fn = _function(_source("ExpGolomb.bsv"), "expgolomb_coded_block_pattern")
    intra, inter = fn.split("else", 1)
    def table(part):
        pairs = re.findall(r"(\d+)\s*:\s*return\s+(\d+)\s*;", part)
        values = dict((int(a), int(b)) for a, b in pairs)
        return [values[k] for k in range(48)]
    return {"intra": table(intra), "inter": table(inter)}


def _array(src: str, name: str) -> list[int]:
    m = re.search(name + r"\[52\](?:\[3\])?\s*=\s*\{(.*?)\};", src, re.S)
    return [int(x) for x in re.findall(r"\d+", m.group(1))]


def deblocking_tables() -> tuple[list[int], list[int], list[tuple[int, int, int]]]:
    """(alpha', beta', tC0) by index 0..51, tC0 as (bS 1, bS 2, bS 3)."""
    src = _source("mkDeblockFilter.bsv")
    alpha, beta, tc0 = _array(src, "alpha_table"), _array(src, "beta_table"), _array(src, "tc0_table")
    return alpha, beta, [tuple(tc0[3 * i:3 * i + 3]) for i in range(52)]


def qpc() -> list[int]:
    """QPC by qPI 0..51."""
    fn = _function(_source("mkInverseTrans.bsv"), "qpi_to_qpc")
    pairs = dict((int(a), int(b)) for a, b in re.findall(r"(\d+)\s*:\s*return\s+(\d+)\s*;", fn))
    return [pairs.get(q, q) for q in range(52)]
