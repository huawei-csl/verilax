"""Hierarchy for Spire designs: a sub-block emitted as a module of its own.

Spire 0.4.0 inlines every sub-component, so a design comes out as one flat
module, and `hdl/scripts/lec.sh` — which proves a design module by module,
each module against its own mapped netlist — has one module to prove. A large
design is then one equivalence problem that does not finish. This module keeps
the hierarchy:

    from spire_hier import block
    nal = block(NalStage, "h264_nal")        # in a parent's elaborate()
    nal.io.in_valid <<= ...                  # wired exactly like the component itself

What `block` returns depends on who is building the design:

- **Simulation and everything else (the default):** the component itself,
  inlined as Spire inlines any sub-component. Simulation needs no hierarchy.
- **Emission (`hdl/scripts/spire_export.py` calls `emitting()` first):** a
  black box with the component's IO — a `CustomVerilogComponent` whose outputs
  have no driver in the parent and whose Verilog is one instance line,
  `h264_nal u_h264_nal_<n> (.clk(clk), .rst(rst), .in_valid(...), ...)`. The
  module is registered in `REGISTRY`, and `emit_all` emits each registered
  module once, its own blocks as instances in turn, before the top. The
  component's logic is never part of the parent's netlist, so none of its nets
  can appear there. (Wrapping the logic itself does not work: Spire creates its
  shared-expression wires while emitting, and declares them in the parent.)
- **`SPIRE_HIER=flat` with emission:** the component itself again — the flat
  emission. Proving the flattened hierarchical emission equal to the flat one
  shows the black boxes changed nothing (designs/h264/tests/test_spire_hier.py).

A **technology macro** — a memory the flow binds to a generated macro — is
`macro(module, model)`: `model()` in simulation, and when emitting (flat or
hierarchical alike) an instance of `module` that the design never defines,
clocked by `clk` and with no reset. Its ports are `model()`'s IO, so the model
must have exactly the macro's pins. Every macro instantiated is in `MACROS`;
the exporter lists them for the flow, which supplies the views (design.yaml's
`macros:`).

Every module is emitted with a clock and the design's reset whether it uses
them or not, so an instance line never depends on what the module holds. A
sub-block's IO must be leaf ports, and one module name must always mean one
factory: a second registration with a different key is refused.

Runs under Spire's interpreter. Names no design.
"""

from __future__ import annotations

import itertools
import os
from typing import Callable

from spire import Component, IORecord, Input, Output
from spire.component import CustomVerilogComponent
from spire.expr import _SharedCache, reset_shared_cache
from spire.ir import emitting_netlist

REGISTRY: dict[str, Callable[[], Component]] = {}
MACROS: dict[str, list] = {}         # module -> [(port, kind, type)], every macro instantiated
_KEYS: dict[str, object] = {}
_SHAPES: dict[str, list] = {}
_SERIAL = itertools.count()
_EMITTING = False


def emitting(on: bool = True) -> None:
    """Build black boxes from now on (the exporter's mode)."""
    global _EMITTING
    _EMITTING = on


def hierarchical() -> bool:
    return _EMITTING and os.environ.get("SPIRE_HIER", "") != "flat"


def block(factory: Callable[[], Component], module: str, key: object = None) -> Component:
    """`factory()` as an instance of module `module` when emitting hierarchically,
    else `factory()` itself. `key` identifies the factory for the
    one-name-one-factory check; it defaults to the factory (a class), and a
    caller that builds closures passes something comparable, such as the
    parameters."""
    if not hierarchical():
        return factory()
    key = factory if key is None else key
    if module in _KEYS and _KEYS[module] != key:
        raise ValueError(f"spire_hier: module {module!r} registered twice with different factories")
    _KEYS[module] = key
    REGISTRY.setdefault(module, factory)
    if module not in _SHAPES:
        _SHAPES[module] = _shape(factory, module)
    return _Block(module)


def _shape(factory, module):
    """The port list, from a throwaway instance whose wires are then dropped
    from the global list every emission declares from."""
    before = len(_SharedCache.wires)
    shape = []
    for sig in factory().get_ios().to_list():
        if sig.kind not in ("input", "output"):
            raise ValueError(f"spire_hier: {module}: port {sig.name} is a {sig.kind}, not a leaf port")
        shape.append((sig.name, sig.kind, sig.typ))
    del _SharedCache.wires[before:]
    return shape


class _Block(CustomVerilogComponent):
    """A black box: the IO of `module`, its outputs driven by the instance line."""

    def __init__(self, module: str):
        self._module = module
        shape = _SHAPES[module]
        self.io = IORecord(**{n: (Input if k == "input" else Output)(t) for n, k, t in shape})
        self._ports = [(n, getattr(self.io, n)) for n, _, _ in shape]
        self._inst = f"u_{module}_{next(_SERIAL)}"
        self.elaborate()

    def elaborate(self):
        pass                                     # no logic here: the module holds it

    def custom_verilog(self) -> str:
        net = emitting_netlist()
        conns = []
        if net is not None and net.clk is not None:
            conns.append(f".clk({net.clk.name})")
        if net is not None and net.rst is not None:
            conns.append(f".{net.reset_style.port_name}({net.rst.name})")
        conns += [f".{port}({sig.name})" for port, sig in self._ports]
        body = ",\n    ".join(conns)
        return f"  {self._module} {self._inst} (\n    {body}\n  );\n"


def macro(module: str, model: Callable[[], Component], clock: str = "clk") -> Component:
    """A technology macro: `model()` in simulation, else a black-box instance of
    `module` (see the module docstring). One module name is one pin list."""
    if not _EMITTING:
        return model()
    shape = _shape(model, module)
    if MACROS.setdefault(module, shape) != shape:
        raise ValueError(f"spire_hier: macro {module!r} used with two different pin lists")
    return _Macro(module, shape, clock)


class _Macro(CustomVerilogComponent):
    """An instance of a macro the design does not define: its clock pin tied to
    the parent's clock, no reset, every other pin wired as the model's IO."""

    def __init__(self, module: str, shape: list, clock: str):
        self._module, self._clock = module, clock
        self.io = IORecord(**{n: (Input if k == "input" else Output)(t) for n, k, t in shape})
        self._ports = [(n, getattr(self.io, n)) for n, _, _ in shape]
        self._inst = f"u_{module}_{next(_SERIAL)}"
        self.elaborate()

    def elaborate(self):
        pass

    def custom_verilog(self) -> str:
        net = emitting_netlist()
        if net is None or net.clk is None:
            raise ValueError(f"spire_hier: macro {self._module} in a module with no clock")
        conns = [f".{self._clock}({net.clk.name})"]
        conns += [f".{port}({sig.name})" for port, sig in self._ports]
        body = ",\n    ".join(conns)
        return f"  {self._module} {self._inst} (\n    {body}\n  );\n"


def emit_all(top: Component, top_name: str, reset) -> str:
    """The top and every module its blocks register, transitively, as one text:
    the modules first (in registration order), the top last."""
    text_top = top.to_verilog(name=top_name, with_clock=True, with_reset=reset)
    done: dict[str, str] = {}
    while True:
        todo = [m for m in REGISTRY if m not in done]
        if not todo:
            break
        for m in todo:
            reset_shared_cache()                 # no wire of one module in another's text
            done[m] = REGISTRY[m]().to_verilog(name=m, with_clock=True, with_reset=reset)
    return "".join(done[m] + "\n" for m in done) + text_top
