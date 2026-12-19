// mkTHMit — upstream's harness mkTH around mkH264Mit instead of mkH264.
//
// The same input generator (input.hex), frame buffer and output printer
// (`OUT <hex>` a sample) as mkTH, wired the same way; the five line buffers are
// no longer here, being inside mkH264Mit as macros. hw/baseline/sim.py reads
// its output exactly as it reads mkTH's. mkH264Mit is its own (* synthesize *)
// module, so a gate-level run swaps the netlist in for mkH264Mit.v and keeps
// everything else.

package mkTHMit;

import H264Types::*;
import IFrameBuffer::*;
import IInputGen::*;
import IFinalOutput::*;
import mkFrameBuffer::*;
import mkInputGen::*;
import mkFinalOutput::*;
import mkH264Mit::*;

import Connectable::*;
import GetPut::*;
import ClientServer::*;

(* synthesize *)
module mkTHMit(Empty);

   IInputGen    inputgen    <- mkInputGen();
   IH264Mit     h264        <- mkH264Mit();
   IFrameBuffer framebuffer <- mkFrameBuffer();
   IFinalOutput finaloutput <- mkFinalOutput();

   Reg#(Bit#(32)) cyclecount <- mkReg(0);

   rule countCycles (True);
      if (cyclecount[4:0] == 0) $display("CCLCycleCount %0d", cyclecount);
      cyclecount <= cyclecount + 1;
      if (cyclecount > 600000000)
         begin
            $display("ERROR mkTHMit: time out");
            $finish(0);
         end
   endrule

   mkConnection(inputgen.ioout, h264.ioin);
   mkConnection(h264.buffer_client_load1, framebuffer.server_load1);
   mkConnection(h264.buffer_client_load2, framebuffer.server_load2);
   mkConnection(h264.buffer_client_store, framebuffer.server_store);
   mkConnection(h264.ioout, finaloutput.ioin);

endmodule

endpackage
