#!/usr/bin/env python3
"""Register correspondence for lec.sh: the yosys commands that pair a mapped
netlist's flops with the RTL's registers.

    lec_regs.py gate   --mapped <top>.mapped.v --module M --lib a.lib [--lib b.lib ...]
                       [--regmap <top>.regs.json]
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
inverts D. A rename whose target is a port is skipped; one whose target is a
net the netlist already names (a true-Q flop drives it directly) moves that
net to `<name>_netlist` first.

With `--regmap`, `gate` also gives every register bit synthesis FOLDED to a
constant a gate-side wire of its own name, driven by that constant, so
`equiv_make` pairs it with the gold register like any kept flop. `lemmas`
prints, for module M, one `equiv_add -try` per register bit synthesis MERGED
into another register's flop. Without either, those RTL flops have no
partner, are free in `equiv_induct`, and every cone that reads them stays
unproven (fir's Spire netlist: 207 such flops, 33 unproven register pairs).

A folded bit is never an `equiv_add` against a constant. `equiv_add`
substitutes its new `$equiv` output for BOTH signals at every cell input in
the module, so `equiv_add -try r_gold 1'b0` turned every `1'b0` of the
equivalence module into that one cut point: reset values, comparison
constants, and the folded flop's own D input, which then held its value
forever. h264's `h264_inter` row (TODO #167g) failed every register its
reset or a constant reaches, 2 758 of them, until the constant became a wire.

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
    names, ports = set(), set()
    flops = []
    for line in body:
        m = re.match(r'\s*(wire|input|output|inout|reg)\b(?:\s*\[[^\]]*\])?\s*(.*);', line)
        if m:
            for n in m.group(2).split(','):
                n = n.strip()
                if n:
                    names.add(n.lstrip('\\').strip())
                    if m.group(1) in ('input', 'output', 'inout'):
                        ports.add(n.lstrip('\\').strip())
            continue
        m = re.match(r'\s*' + ID + r'\s+' + ID + r'\s*\(', line)
        if m:
            ctype, inst = m.group(1), m.group(2).lstrip('\\').strip()
            if ctype in pins and inst.endswith('_reg'):
                flops.append((ctype, inst))
    used = set()
    lines = []
    for ctype, inst in flops:
        base = inst[:-len('_reg')]
        if not base or base in ports or base in used:
            continue
        if base in names:
            # The netlist already names a net after this register bit: a flop
            # with a true Q output (DFFHQx4) drives it directly. Pairing by that
            # name does not work: the flop's readers read its state wire, which
            # `keep` makes the net's canonical name, and equiv_make rewires
            # only readers of the name it paired -- so the gate side's hold path
            # kept a state of its own, free beside gold's, and every register
            # with a hold failed (h264_inter, TODO #167g). Move the alias aside.
            alias = f'{base}_netlist'
            if alias in names:
                continue
            lines.append(f'rename {base} {alias}')
        used.add(base)
        lines.append(f'rename {inst}.{pins[ctype]} {base}')
    consts = []
    for nm, bit in folded_bits(args.regmap, args.module) if args.regmap else []:
        if nm in names or nm in used:
            continue
        used.add(nm)
        consts += [f'add -wire {nm} 1', f"connect -set {nm} 1'b{bit}"]
    if not lines and not consts:
        return 0
    for pin in sorted({pins[c] for c, _ in flops}):
        print(f'setattr -set keep 1 w:*_reg.{pin}')
    print(f'cd {args.module}')
    print('\n'.join(lines + consts))
    print('cd ..')
    n_named = sum(1 for ln in lines if '_reg.' in ln)
    print(f'# lec_regs: {n_named} of {len(flops)} flops named after their register, '
          f'{len(consts) // 2} folded register bits given their constant', file=sys.stderr)
    return 0


def bit_names(name, net):
    bits = net['bits']
    off = int(net.get('offset', 0))
    upto = int(net.get('upto', 0))
    if len(bits) == 1 and off == 0:
        return [name]
    n = len(bits)
    return [f'{name}[{(off + n - 1 - i) if upto else off + i}]' for i in range(n)]


def regmap_module(path, module):
    """Module `module` of synth.sh's register map, or None."""
    try:
        with open(path) as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f'# lec_regs: no register map ({exc})', file=sys.stderr)
        return None
    return doc.get('modules', {}).get(module) or None


def register_bits(mod):
    """(bit name, netlist bit) for every bit of every register in `mod`."""
    for name, net in mod.get('netnames', {}).items():
        if 'vlx_reg' in net.get('attributes', {}):
            yield from ((nm, bit) for bit, nm in zip(net['bits'], bit_names(name, net)))


def folded_bits(path, module):
    """(bit name, '0' or '1') for each register bit synthesis folded to a constant."""
    mod = regmap_module(path, module)
    return [(nm, bit) for nm, bit in register_bits(mod) if bit in ('0', '1')] if mod else []


def lemmas(args):
    mod = regmap_module(args.regmap, args.module)
    if not mod:
        return 0
    holder = {}
    for cname, cell in mod.get('cells', {}).items():
        q = cell.get('connections', {}).get('Q', [])
        if len(q) == 1 and isinstance(q[0], int) and cname.endswith('_reg'):
            holder[q[0]] = cname[:-len('_reg')]
    n_moved = 0
    for nm, bit in register_bits(mod):
        if isinstance(bit, int) and bit in holder and holder[bit] != nm:
            print(f'equiv_add -try {nm}_gold {holder[bit]}_gate')
            n_moved += 1
    print(f'# lec_regs: {n_moved} register bits merged into another flop', file=sys.stderr)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('gate')
    g.add_argument('--mapped', required=True)
    g.add_argument('--module', required=True)
    g.add_argument('--lib', action='append', default=[])
    g.add_argument('--regmap', help="synth.sh's <top>.regs.json: give folded bits their constant")
    l_ = sub.add_parser('lemmas')
    l_.add_argument('--regmap', required=True)
    l_.add_argument('--module', required=True)
    args = ap.parse_args()
    return gate(args) if args.cmd == 'gate' else lemmas(args)


if __name__ == '__main__':
    sys.exit(main())
