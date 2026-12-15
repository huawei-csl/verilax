#!/usr/bin/env python3
"""Register correspondence for lec.sh: the yosys commands that pair a mapped
netlist's flops with the RTL's registers.

    lec_regs.py gate   --mapped <top>.mapped.v --module M --lib a.lib [--lib b.lib ...]
    lec_regs.py lemmas --regmap <top>.regs.json --module M

Why (P-0016). `equiv_make` pairs gold and gate signals by NAME, and a flat
netlist keeps none of its register names: ASAP7's flops have only a QN output,
so `dfflibmap` puts an inverter behind each one, and `abc` absorbs that
inverter -- together with the one net that carried the register's name. With
no state paired, `equiv_induct` has nothing to stand on. pyCircuit hid this by
putting every register in a primitive module whose port name survives.

synth.sh therefore names each flop cell after the register bit it holds
(`rename -wire -suffix _reg`, before mapping) and writes `<top>.regs.json`:
per register bit, the flop that holds it or the constant that replaced it.

`gate` prints, for module M of the gate side (after `flatten`, which inlines
each liberty cell's function, so a flop `y_q[3]_reg` leaves the wires
`y_q[3]_reg.IQN` and `y_q[3]_reg.IQNN`): a `keep` on each flop's
TRUE-polarity state wire, and a `rename` of it to the register bit's name, so
`equiv_make` pairs it with the gold side's `y_q[3]` (lec.sh `splitnets` the
gold registers). Which of the two state variables is true is read from the
liberty `ff (A, B)` group: A is next_state, so B is true when next_state
inverts D. A rename whose target already exists in the module is skipped.

`lemmas` prints, for module M, one `equiv_add -try` per register bit that
synthesis did NOT keep as its own flop: one it folded to a constant, or one
it merged into another register's flop. Without them those RTL flops have no
partner, are free in `equiv_induct`, and every cone that reads them stays
unproven (fir's Spire netlist: 207 such flops, 33 unproven register pairs).

These are HINTS, not assumptions. Every `$equiv` a lemma adds is a proof
obligation like any other: a wrong map cannot make lec pass, only fail.
"""
import argparse
import json
import re
import sys

ID = r'(\\\S+|[A-Za-z_][A-Za-z0-9_$]*)'


def lib_true_pins(paths):
    """{cell type: name of its true-polarity state variable}, flip-flops only."""
    out = {}
    for path in paths:
        cell = ff = None
        with open(path, errors='replace') as fh:
            for line in fh:
                m = re.match(r'\s*cell\s*\(\s*"?([^")\s]+)"?\s*\)', line)
                if m:
                    cell, ff = m.group(1), None
                    continue
                m = re.match(r'\s*ff\s*\(\s*"?(\w+)"?\s*,\s*"?(\w+)"?\s*\)', line)
                if m and cell:
                    ff = (m.group(1), m.group(2))
                    continue
                m = re.match(r'\s*next_state\s*:\s*"([^"]*)"', line)
                if m and cell and ff:
                    inv = evaluates_inverted(m.group(1))
                    if inv is not None:
                        out[cell] = ff[1] if inv else ff[0]
                    ff = None
    return out


def evaluates_inverted(expr):
    """True if next_state is !D with every other input low (scan off), False if
    it is D, None if the expression is not one this can read."""
    if not re.fullmatch(r"[\w\s!*+&|^()']*", expr):
        return None
    py = expr.replace('!', ' not ').replace('*', ' and ').replace('&', ' and ')
    py = py.replace('+', ' or ').replace('|', ' or ')
    if '^' in py or "'" in py:
        return None
    names = set(re.findall(r'[A-Za-z_]\w*', py)) - {'not', 'and', 'or'}
    if 'D' not in names:
        return None
    try:
        hi = eval(py, {'__builtins__': {}}, {n: n == 'D' for n in names})
        lo = eval(py, {'__builtins__': {}}, {n: False for n in names})
    except Exception:
        return None
    if bool(hi) == bool(lo):
        return None
    return not bool(hi)


def module_body(path, module):
    """The text of one module of a write_verilog netlist."""
    body, inside = [], False
    with open(path, errors='replace') as fh:
        for line in fh:
            if not inside:
                m = re.match(r'module\s+' + ID + r'\s*[(;]', line)
                if m and m.group(1).lstrip('\\') == module:
                    inside = True
                continue
            if line.startswith('endmodule'):
                break
            body.append(line)
    return body


def gate(args):
    pins = lib_true_pins(args.lib)
    body = module_body(args.mapped, args.module)
    names = set()
    flops = []
    for line in body:
        m = re.match(r'\s*(wire|input|output|inout|reg)\b(?:\s*\[[^\]]*\])?\s*(.*);', line)
        if m:
            for n in m.group(2).split(','):
                n = n.strip()
                if n:
                    names.add(n.lstrip('\\').strip())
            continue
        m = re.match(r'\s*' + ID + r'\s+' + ID + r'\s*\(', line)
        if m:
            ctype, inst = m.group(1), m.group(2).lstrip('\\').strip()
            if ctype in pins and inst.endswith('_reg'):
                flops.append((ctype, inst))
    if not flops:
        return 0
    used = set()
    lines = []
    for ctype, inst in flops:
        base = inst[:-len('_reg')]
        if not base or base in names or base in used:
            continue
        used.add(base)
        lines.append(f'rename {inst}.{pins[ctype]} {base}')
    for pin in sorted({pins[c] for c, _ in flops}):
        print(f'setattr -set keep 1 w:*_reg.{pin}')
    print(f'cd {args.module}')
    print('\n'.join(lines))
    print('cd ..')
    print(f'# lec_regs: {len(lines)} of {len(flops)} flops named after their register',
          file=sys.stderr)
    return 0


def bit_names(name, net):
    bits = net['bits']
    off = int(net.get('offset', 0))
    upto = int(net.get('upto', 0))
    if len(bits) == 1 and off == 0:
        return [name]
    n = len(bits)
    return [f'{name}[{(off + n - 1 - i) if upto else off + i}]' for i in range(n)]


def lemmas(args):
    try:
        with open(args.regmap) as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f'# lec_regs: no register map ({exc})', file=sys.stderr)
        return 0
    mod = doc.get('modules', {}).get(args.module)
    if not mod:
        return 0
    holder = {}
    for cname, cell in mod.get('cells', {}).items():
        q = cell.get('connections', {}).get('Q', [])
        if len(q) == 1 and isinstance(q[0], int) and cname.endswith('_reg'):
            holder[q[0]] = cname[:-len('_reg')]
    n_const = n_moved = 0
    for name, net in mod.get('netnames', {}).items():
        if 'vlx_reg' not in net.get('attributes', {}):
            continue
        for bit, nm in zip(net['bits'], bit_names(name, net)):
            if bit in ('0', '1'):
                print(f"equiv_add -try {nm}_gold 1'b{bit}")
                n_const += 1
            elif isinstance(bit, int) and bit in holder and holder[bit] != nm:
                print(f'equiv_add -try {nm}_gold {holder[bit]}_gate')
                n_moved += 1
    print(f'# lec_regs: {n_const} register bits folded to constants, '
          f'{n_moved} merged into another flop', file=sys.stderr)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('gate')
    g.add_argument('--mapped', required=True)
    g.add_argument('--module', required=True)
    g.add_argument('--lib', action='append', default=[])
    l_ = sub.add_parser('lemmas')
    l_.add_argument('--regmap', required=True)
    l_.add_argument('--module', required=True)
    args = ap.parse_args()
    return gate(args) if args.cmd == 'gate' else lemmas(args)


if __name__ == '__main__':
    sys.exit(main())
