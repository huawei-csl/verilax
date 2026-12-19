// mkH264Mit — MIT's decoder as a chip block: mkH264 with its five line buffers
// on memory macros, the frame buffer outside.
//
// Upstream's mkH264 has every memory behind a client port; upstream's harness
// mkTH puts the five line buffers (mkMemED, RegFiles) and the frame buffer
// (mkFrameBuffer, 2^25 words) around it. This block draws the line the tree
// draws for h264_top (ARCH-MEM-002: line buffers on chip, frames in an external
// memory): the line buffers are inside, each a FakeRAM macro (MemFakeRam.bsv,
// ../pnr/srams.cfg), and the frame-buffer ports and the byte input and sample
// output are its ports. Sizes are upstream's, from H264Types (PicWidthSz 7).

package mkH264Mit;

import H264Types::*;
import IMemED::*;
import IH264::*;
import mkH264::*;
import MemFakeRam::*;

import Connectable::*;
import GetPut::*;
import ClientServer::*;

interface IH264Mit;
   interface Put#(InputGenOT)                                 ioin;
   interface Client#(FrameBufferLoadReq, FrameBufferLoadResp) buffer_client_load1;
   interface Client#(FrameBufferLoadReq, FrameBufferLoadResp) buffer_client_load2;
   interface Get#(FrameBufferStoreReq)                        buffer_client_store;
   interface Get#(BufferControlOT)                            ioout;
endinterface

(* synthesize *)
module mkH264Mit(IH264Mit);

   IH264 h264 <- mkH264();
   IMemED#(TAdd#(PicWidthSz,1),20) memED          <- mkMemFR();
   IMemED#(TAdd#(PicWidthSz,2),68) memP_intra     <- mkMemFR();
   IMemED#(TAdd#(PicWidthSz,2),32) memP_inter     <- mkMemFR();
   IMemED#(TAdd#(PicWidthSz,5),32) memD_data      <- mkMemFR();
   IMemED#(PicWidthSz,13)          memD_parameter <- mkMemFR();

   mkConnection(h264.mem_clientED,          memED.mem_server);
   mkConnection(h264.mem_clientP_intra,     memP_intra.mem_server);
   mkConnection(h264.mem_clientP_inter,     memP_inter.mem_server);
   mkConnection(h264.mem_clientD_data,      memD_data.mem_server);
   mkConnection(h264.mem_clientD_parameter, memD_parameter.mem_server);

   interface ioin                = h264.ioin;
   interface buffer_client_load1 = h264.buffer_client_load1;
   interface buffer_client_load2 = h264.buffer_client_load2;
   interface buffer_client_store = h264.buffer_client_store;
   interface ioout               = h264.ioout;

endmodule

endpackage
