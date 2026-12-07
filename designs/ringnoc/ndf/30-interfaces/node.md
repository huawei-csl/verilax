# Interfaces — the node interface, the flit, the carried protocol, the die link

The network's whole surface: what an agent sees, what a flit holds, what the
network asks of the protocol riding on it, and the link between two dies. The
paper fixes none of the signals; the handshake and the link model are this
tree's ([[D-0003]]).

## Node interface {#IO-NI-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin-status=interpretation refines=CHR-SCOPE-001 -->

Each node interface MUST present two channels to its agent, each a `valid` /
`ready` handshake carrying one flit ([[IO-FLIT-001]]) and transferring it in a
cycle where both are high:

```text ndf:normative
channel   direction          meaning of ready
inject    agent -> network   the inject queue has a free entry
eject     network -> agent   the agent takes the head of the eject queue
```

Once `valid` is raised on a channel, the flit and `valid` MUST be held until the
transfer.

The agent's side carries one obligation the network's liveness rests on: an
agent MUST raise `ready` on its eject channel within `Tdrain` cycles of `valid`
being raised, whatever the state of its own inject channel. An agent that stops
taking flits until it can send one creates a dependency the network cannot see,
and none of [[TAG-LIVE-001]], [[TAG-LAP-001]] or [[DLK-FREE-001]] then holds.
`Tdrain` is a property of the agents an instance attaches, not of the network.

## Flit fields {#IO-FLIT-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin-status=interpretation refines=IO-NI-001 depends-on=PRM-TOPO-001,PRM-FLIT-001 -->

A flit at a node interface MUST consist of these fields, the address fields each
as wide as the instance's topology requires and no wider:

```text ndf:normative
field      content
dst        destination: die, ring, station, node-interface index
src        source: die, ring, station, node-interface index
payload    W bits, opaque to the network          (PRM-FLIT-001)
```

On the ring a flit MUST also carry the fields the network adds and removes
itself — its leaving station on the current ring ([[RTE-XY-001]]) and its E-tag
mark ([[TAG-E-001]]) — and these MUST NOT appear at a node interface. The paper
gives no field list and no widths ([[Q-001]]).

## The carried protocol {#IO-PROT-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=paraphrase refines=CHR-SCOPE-001 -->

The network MUST NOT read, interpret or depend on the payload. A protocol carried
over it MUST accept out-of-order delivery ([[FLT-ORD-001]]), MUST express every
transaction as one flit ([[FLT-ONE-001]]), and MUST keep any state that relates
transactions in the agents ([[FLT-STATE-001]]). The paper's protocol, AMBA 5 CHI,
meets all three: it is out-of-order and non-blocking, and its endpoint buffers are
the ones that absorb deflection's reordering.

How a protocol with several message classes — CHI's requests, responses, snoops
and data — shares one network without one class blocking another is not stated
by the paper ([[Q-005]]).

## Die-to-die link {#IO-D2D-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin-status=interpretation refines=ARCH-DIE-001 -->

Between the two halves of an RBRG-L2, each direction MUST be one flit-wide channel
of fixed latency `Ld` cycles with credit-based flow control: the sender holds one
credit per free entry of the receiver's inject queue, spends one per flit sent
and regains it when the receiver's entry frees ([[PRM-BRG-001]]). The link never
drops a flit.

The paper's link is an in-house low-latency parallel I/O block with its own
protocol, and the paper gives neither. This model is what the network needs to
know of it — a latency and a backpressure — and nothing about the physical layer
([[D-0003]]).
