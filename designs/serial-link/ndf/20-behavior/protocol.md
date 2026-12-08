# Behaviour — the protocol layer

`slink_prot_layer`, on `clk_sl_i`. It turns the five AXI4 channels of both
ports into one stream of packets and back.

## AXI transactions cross the link {#PROT-XFER-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001 -->

Every AXI4 transaction a manager issues on one link's `axi_in` port MUST be
issued, unchanged, by the other link's `axi_out` port, and every response the
subordinate there returns MUST reach the issuing manager unchanged: AW, W and AR
beats travel one way, R and B beats the other ([[VER-TB-001]]).

## The packet {#PROT-PKT-001}
<!-- ndf: kind=def level=must layer=L2 status=draft since=0.1 refines=PROT-XFER-001
     origin=pulp-suite#serial_link/main/src/slink.sv origin-status=verbatim -->

One packet MUST be one `payload_t`, packed most significant field first:

```text ndf:normative
axi_ch    MaxAxiChannelBits   one AW, W, AR or R beat, zero-extended
b_valid   1                   a B beat rides along
b         $bits(b_chan_t)     that B beat
hdr       4                   tag_e: Idle 0, AW 1, W 2, AR 3, R 4
credit    $bits(credit_t)     credits returned to the far end
```

`hdr = Idle` with `b_valid = 0` is a credit-only packet.

## One AXI beat and one B beat per packet {#PROT-ARB-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PROT-XFER-001
     origin=pulp-suite#serial_link/main/src/slink_prot_layer.sv origin-status=paraphrase -->

A packet MUST carry at most one of AW, W, AR, R, chosen by the committer, and a
pending B beat in addition, always. The committer MUST obey:

```text ndf:normative
Idle        AW and AR both valid: one of them, chosen by the entropy bit; else whichever is valid;
            R only if neither AW nor AR is granted
AwPend      an AR is granted first if valid; else W and R, chosen by the entropy bit if both valid;
            leaves on the W beat with last set
ArPend      an AW is granted first if valid; else W and R as above;
            leaves on the R beat with last set
ArAwPend    W and R as above; clears each pending bit on its last beat
priority    when several grants are set the packet takes AW, then W, then AR, then R
```

The entropy bit toggles on every packet that leaves the layer, so neither of two
competing channels starves.

## Credit-based flow control {#PROT-CRD-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PROT-XFER-001
     depends-on=LINK-FIFO-001
     origin=pulp-suite#serial_link/main/src/slink_prot_layer.sv origin-status=paraphrase -->

A link MUST NOT send a packet the far end has no room for. Each side MUST keep:

```text ndf:normative
credits_out        starts at NumCredits; minus 1 per packet sent; plus the credit field of every packet received
credits_to_send    starts at 0; plus 1 per packet received; reset to 0 by every packet sent, which carries it
send blocked       when credits_out = 0, or credits_out = 1 and credits_to_send = 0
forced send        a credit-only packet when credits_to_send >= ForceSendThresh
```

The second blocking rule keeps the last credit for a packet that returns
credits, so two links waiting on each other cannot both run dry.

## The receiver unpacks a two-beat packet in step {#PROT-UNP-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PROT-XFER-001
     origin=pulp-suite#serial_link/main/src/slink_prot_layer.sv origin-status=paraphrase -->

A received packet MUST be consumed only when every beat it carries has been
accepted by its AXI channel. A packet that carries an AXI beat and a B beat whose
two handshakes do not complete in the same cycle MUST enter `Sync`, hold the beat
already accepted low, and leave when the other completes; the packet is consumed
then and not before.
