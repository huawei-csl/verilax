// cva6ara_soc lint/elaboration: OpenTitan subset + generated register blocks
// (paths relative to the repo root).
//
// Usage (from the repo root, after `a bender flist for the vendored Ara/CVA6 RTL` produced the bender
// file list for the vendored Ara/CVA6 RTL). File-list order matters:
//   1. this file FIRST: OpenTitan's prim_assert.sv must win the shared
//      PRIM_ASSERT_SV include guard against pulp common_cells' assertions.svh
//      (the OpenTitan copy is a superset of the pulp fork);
//   2. the bender flist (declares ara_pkg & friends);
//   3. cva6ara_rtl.f LAST: the cva6ara modules wildcard-import ara_pkg, which
//      must already be declared.
//
//   $ verilator --lint-only -f designs/cva6-ara/hw/soc/lint.f \
//       -f designs/cva6-ara/build/sim/flist.f \
//       -f designs/cva6-ara/hw/soc/cva6ara_rtl.f \
//       -Wno-fatal -Wno-PINCONNECTEMPTY -Wno-BLKANDNBLK -Wno-CASEINCOMPLETE \
//       -Wno-CMPCONST -Wno-LATCH -Wno-LITENDIAN -Wno-UNOPTFLAT -Wno-UNPACKED \
//       -Wno-UNSIGNED -Wno-WIDTH -Wno-WIDTHCONCAT -Wno-ENUMVALUE -Wno-COMBDLY \
//       --top-module cva6ara_soc
//
// The -Wno set is the SoC workspace's sim waiver list for third-party RTL, and the same
// one hdl/scripts/rtlsim.sh passes -- it is not a lint of that RTL.
// The flist above is what `rtlsim.sh --build` writes; scripts/flow.sh --design
// cva6-ara --to rtlsim produces it.

// --- OpenTitan TL-UL / prim subset (sparse checkout, see ../README.md)
+incdir+designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl

designs/cva6-ara/hw/opentitan/hw/top_earlgrey/rtl/top_pkg.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_util_pkg.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_mubi_pkg.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_secded_pkg.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_subreg_pkg.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_count_pkg.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_pkg.sv

designs/cva6-ara/hw/opentitan/hw/ip/prim_generic/rtl/prim_buf.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim_generic/rtl/prim_flop.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_sec_anchor_buf.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_sec_anchor_flop.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_secded_inv_39_32_enc.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_secded_inv_39_32_dec.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_secded_inv_64_57_enc.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_secded_inv_64_57_dec.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_count.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_fifo_sync_cnt.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_fifo_sync.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_intr_hw.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_onehot_check.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_reg_we_check.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_subreg_arb.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_subreg.sv
designs/cva6-ara/hw/opentitan/hw/ip/prim/rtl/prim_subreg_ext.sv

designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_err.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_data_integ_enc.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_data_integ_dec.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_cmd_intg_chk.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_cmd_intg_gen.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_rsp_intg_chk.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_rsp_intg_gen.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_adapter_reg.sv
designs/cva6-ara/hw/opentitan/hw/ip/tlul/rtl/tlul_adapter_host.sv

// --- generated register blocks + variant package (make spec)
designs/cva6-ara/build/soc/variants/baseline_cva6/cva6ara_soc_pkg.sv
designs/cva6-ara/build/soc/blocks/csr_reg_pkg.sv
designs/cva6-ara/build/soc/blocks/csr_reg_top.sv
designs/cva6-ara/build/soc/blocks/uart_reg_pkg.sv
designs/cva6-ara/build/soc/blocks/uart_reg_top.sv

// The cva6ara SoC RTL itself is in cva6ara_rtl.f, which must be passed AFTER
// the bender flist (see header).
