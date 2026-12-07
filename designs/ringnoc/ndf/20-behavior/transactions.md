# Behavior — the transaction as a flit

Three properties of the traffic that the paper takes from its applications and
then builds the network on: each transaction is one flit, no two are ordered,
and none depends on another. Each is a contract the network offers or a
condition it places on what it carries ([[IO-PROT-001]]).

## One transaction, one flit {#FLT-ONE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=paraphrase refines=CHR-INTENT-001 -->

Every transaction MUST travel as exactly one flit, carrying its whole payload —
in the paper, one L2 or L3 cache line — together with its routing header
([[IO-FLIT-001]]). The network MUST NOT split a payload over several flits or
join several into one.

The paper's argument is that bufferless deflection can scatter the flits of one
packet over different laps, so a multi-flit packet would need reassembly
buffering at its destination, while the header overhead of a single wide flit is
small against a cache-line payload. The flit width that follows is [[Q-001]].

## No ordering {#FLT-ORD-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=paraphrase refines=CHR-INTENT-001 -->

The network MUST NOT be required to deliver flits in the order they were
accepted — not between two sources, and not between two flits from one source to
one destination. A deflection ([[DEF-DEFL-001]]) delays one flit by a lap while
the next passes it, and the two directions of a full ring have different lengths
to the same stop.

## No transaction state {#FLT-STATE-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 origin=hpca22#3.2 origin-status=paraphrase refines=CHR-INTENT-001 -->

The network MUST route and deliver each flit from its own header alone. It MUST
hold no state that relates two flits to each other and none about a flit once it
has been delivered. The paper calls every two transactions "independent and
stateless", and derives that from its caches: only an L3 hit or miss reaches the
network in its server processor, and an interleaved L2 spreads its AI
processor's requests evenly.

The tags are not transaction state in this sense: an I-tag reserves a slot for a
station and an E-tag an entry for a flit in transit, and each is cleared when
that flit moves ([[TAG-I-001]], [[TAG-E-001]]).

## A header on every flit {#FLT-HDR-001}
<!-- ndf: kind=arch level=must layer=L2 status=draft since=0.1 origin=hpca22#3.4.3 origin-status=paraphrase refines=FLT-ONE-001 -->

Every flit MUST carry its full routing header in its own slot, alongside its
payload, for its whole journey. No station or bridge MAY rely on routing state
carried by another flit or set up in advance. The header's fields are
[[IO-FLIT-001]].
