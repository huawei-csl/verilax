// fakeram_memload.svh — the backdoor a firmware load needs, for the SRAM macros.
//
// This repository's own file, not FakeRAM2.0's output. `gen-srams.sh` injects an
// include of it into every generated `fakeram7_*.v`, the way Ara's own patch puts
// the same three exports into `tc_sram.sv`.
//
// WHY IT HAS TO BE IN HERE. The testbench does not write the program image
// through the SoC's bus; it loads it by hierarchical path, and lowRISC's memutil
// resolves that path with `svGetScopeFromName` and then calls DPI functions
// EXPORTED FROM THAT SCOPE (sv_scoped.cc:13). So the scope holding the array has
// to carry the exports — there is no way to reach an array from outside the
// module that declares it. At RTL that scope is the patched `tc_sram`
// (ara-patches/apply.sh's `sram` step); after synthesis `tc_sram` is gone and the
// storage is inside a `fakeram7_*` macro, so the same three exports have to be
// here or the gate-level legs have no way to load a program at all.
//
// Mirrors tc_sram.sv's block exactly, against this model's own names:
//   tc_sram        fakeram7_*
//   sram           mem
//   DataWidth      BITS
//   NumWords       WORD_DEPTH
//
// Requires, of the module that includes it: an array `mem`, a parameter `BITS`
// giving the word size in bits, and a parameter `WORD_DEPTH` giving the depth.

`ifndef SYNTHESIS
  // Load `mem` with $readmemh. The image is written by dpi_memutil from the
  // ELF's PT_LOAD segments, so this is the same path the RTL leg takes.
  export "DPI-C" task simutil_memload;

  task simutil_memload;
    input string file;
    $readmemh(file, mem);
  endtask

  // Set one element of |mem|. 1 (true) for success, 0 (false) for an error.
  export "DPI-C" function simutil_set_mem;
  function int simutil_set_mem(input int index, input bit [511:0] val);
    // Only works for memories <= 512 bits, which every macro in srams.cfg is.
    if (BITS > 512)
      return 0;
    if (index >= WORD_DEPTH)
      return 0;

    mem[index] = val[BITS-1:0];
    return 1;
  endfunction

  // Get one element of |mem|.
  export "DPI-C" function simutil_get_mem;
  function int simutil_get_mem(input int index, output bit [511:0] val);
    if (BITS > 512)
      return 0;
    if (index >= WORD_DEPTH)
      return 0;

    val           = 0;
    val[BITS-1:0] = mem[index];
    return 1;
  endfunction
`endif
