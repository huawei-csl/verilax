# Behaviour — the data link layer

`slink_link_layer`, on `clk_sl_i`. With one channel and the allocator absent it
talks to the physical layer directly ([[ARCH-LAYER-001]]).

## A packet is sent as six flits {#LINK-SPLIT-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PROT-XFER-001
     origin=pulp-suite#serial_link/main/src/slink_link_layer.sv origin-status=paraphrase -->

Outside raw mode the layer MUST send each stream word as consecutive flits of
`NumChannels * NumBitsPerCycle` bits, least significant first, and release the
word only after the flit that reaches its last bit is accepted. On receive it
MUST collect `PayloadSplits` flits, in order, into one stream word, and offer
it only when all of them are held ([[PRM-DER-001]]: 6 flits of 16 bits for a
96-bit word).

## The receive buffer holds one packet per credit {#LINK-FIFO-001}
<!-- ndf: kind=req level=must layer=L2 status=draft since=0.1 refines=PROT-CRD-001
     origin=pulp-suite#serial_link/main/src/slink.sv origin-status=paraphrase -->

The receive flow-control FIFO MUST be `RecvFifoDepth` = `NumCredits *
PayloadSplits` flits deep, so that every credit a link grants is backed by room
for a whole packet. A write of 1 to `flow_control_fifo_clear` MUST flush it
([[REG-MAP-001]]).

## Raw mode {#LINK-RAW-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-001
     origin=pulp-suite#serial_link/main/src/slink_link_layer.sv origin-status=paraphrase -->

With `raw_mode_en` set, the layer MUST bypass the protocol layer in both
directions: software writes flits into an 8-entry transmit FIFO through
`raw_mode_out_data_fifo`, and they are sent on the channels in
`raw_mode_out_ch_mask` while `raw_mode_out_en` is set; software reads received
flits of the channel `raw_mode_in_ch_sel` selects through `raw_mode_in_data`.
Raw mode is upstream's means of training and testing the physical link
([[REG-MAP-001]]).
