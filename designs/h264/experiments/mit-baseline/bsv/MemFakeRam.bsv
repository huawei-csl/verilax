// mkMemFR — upstream's IMemED line-buffer server on a single-port memory macro.
//
// Upstream's mkMemED (upstream/release/mkMemED.bsv) is a RegFile behind a
// request FIFO and a response FIFO: a load is read combinationally and its
// word enqueued in the same cycle. A macro reads synchronously, the word
// appearing on rd_out the cycle after the request, so here a load is issued to
// the macro from the request FIFO and its word captured the next cycle. A
// store is written the cycle it leaves the request FIFO, as before.
//
// Credits keep the response FIFO from overflowing: a load is issued only while
// fewer than RespDepth words are owed (issued and not yet taken by the
// client), so the word captured the cycle after its load always has a slot.
// With three slots the macro serves a load every cycle while the client takes
// one every cycle. A load's word reaches the client one cycle later than from
// mkMemED; the client's ports are latency-insensitive Get/Put, so nothing else
// changes. The macro itself is mit_lbuf (../verilog/mit_lbuf.v), one
// FakeRAM2.0 instance per shape.

package MemFakeRam;

import H264Types::*;
import IMemED::*;
import GetPut::*;
import ClientServer::*;
import FIFO::*;
import FIFOF::*;

interface SramPort#(numeric type aw, numeric type dw);
   method Action req(Bool we, Bit#(aw) addr, Bit#(dw) data);
   method Bit#(dw) rdata;
endinterface

import "BVI" mit_lbuf =
module mkSramPort(SramPort#(aw, dw));
   parameter ADDR_WIDTH = valueOf(aw);
   parameter BITS = valueOf(dw);
   default_clock clk(clk, (*unused*) clk_gate);
   default_reset no_reset;
   method req(we_in, addr_in, wd_in) enable(ce_in);
   method rd_out rdata();
   schedule (rdata) CF (rdata, req);
   schedule (req) C (req);
endmodule

typedef 3 RespDepth;

module mkMemFR(IMemED#(index_size, data_size))
   provisos (Bits#(MemReq#(index_size, data_size), mReqLen),
             Bits#(MemResp#(data_size), mRespLen));

   SramPort#(index_size, data_size) sram <- mkSramPort;

   FIFO#(MemReq#(index_size, data_size)) reqQ  <- mkFIFO();
   FIFOF#(MemResp#(data_size))           respQ <- mkSizedFIFOF(valueOf(RespDepth));

   Reg#(UInt#(2)) owed    <- mkReg(0);       // loads issued, words not yet taken
   Reg#(Bool)     pending <- mkReg(False);   // a load was issued last cycle
   PulseWire      issued  <- mkPulseWire;
   PulseWire      taken   <- mkPulseWire;

   rule capture (pending);
      respQ.enq(tagged LoadResp sram.rdata);
   endrule

   rule storing (reqQ.first() matches tagged StoreReq { addr: .a, data: .d });
      sram.req(True, a, d);
      reqQ.deq();
   endrule

   rule loading (reqQ.first() matches tagged LoadReq .a &&& owed < fromInteger(valueOf(RespDepth)));
      sram.req(False, a, ?);
      reqQ.deq();
      issued.send();
   endrule

   (* fire_when_enabled, no_implicit_conditions *)
   rule account;
      pending <= issued;
      owed <= owed + (issued ? 1 : 0) - (taken ? 1 : 0);
   endrule

   interface Server mem_server;
      interface Put request = fifoToPut(reqQ);
      interface Get response;
         method ActionValue#(MemResp#(data_size)) get();
            respQ.deq();
            taken.send();
            return respQ.first();
         endmethod
      endinterface
   endinterface

endmodule

endpackage
