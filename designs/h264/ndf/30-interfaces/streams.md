# Interfaces — the top module's own

Read from `hw/upstream/release/IH264.bsv` and `H264Types.bsv` at the pin.

## Signal list {#IO-SIG-001}
<!-- ndf: kind=req level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001 origin=mit-h264#IH264.bsv origin-status=paraphrase -->

The decoder's boundary MUST be the Bluespec interface `IH264`, which is ten
sub-interfaces:

```text ndf:normative
ioin                    Put     one stream byte (8 bits), or end-of-file
ioout                   Get     one 32-bit word of decoded samples, or end-of-file
mem_clientED            Client  entropy-decoding line memory
mem_clientP_intra       Client  intra-prediction line memory
mem_clientP_inter       Client  inter-prediction line memory
mem_clientD_parameter   Client  deblocking parameter memory
mem_clientD_data        Client  deblocking data memory
buffer_client_load1     Client  frame buffer, read port 1
buffer_client_load2     Client  frame buffer, read port 2
buffer_client_store     Get     frame buffer, write requests
```

The widths of the memory interfaces are [[ARCH-MEM-001]]'s. What these become as
Verilog ports — names, ready/enable signals — is the Bluespec compiler's to
decide and is not stated here until something has been compiled ([[Q-001]]).
