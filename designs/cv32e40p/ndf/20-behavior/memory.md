# Behaviour — the memory ports

## Two OBI ports {#MEM-PORT-001}
<!-- ndf: kind=def level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-001
     origin=pulp-suite#cv32e40p/main/rtl/cv32e40p_core.sv origin-status=verbatim -->

The core MUST reach memory through two ports, each a request, grant and
response-valid handshake (`cv32e40p_obi_interface`): an instruction port that
only reads, and a data port with write enable and byte enables. Neither carries
an error response.

```text ndf:normative
instruction   instr_req_o instr_gnt_i instr_rvalid_i instr_addr_o instr_rdata_i
data          data_req_o data_gnt_i data_rvalid_i data_we_o data_be_o data_addr_o
              data_wdata_o data_rdata_i
```
