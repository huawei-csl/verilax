# Constraints

Technology, clock, rate and size ([[D-0004]]).

## Reference technology {#CON-TECH-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-TIME-001 -->

Every timing, area and power figure this tree states MUST be measured in the
ASAP7 7 nm predictive process, at the typical corner (TT, 0.7 V, 25 °C), with
the RVT cell threshold flavour, the line buffers as that process's memory
macros ([[ARCH-MEM-002]]).

## Clock period {#CON-TIME-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-002 depends-on=CON-TECH-001 -->

The decoder MUST meet timing at this period, setup at the corner
[[CON-TECH-001]] names:

```text ndf:normative
clock period      2500 ps         = 400 MHz
input delay        500 ps         20 % of the period, on every non-clock input
output delay       500 ps         20 % of the period, on every output
```

It is the period the neighbouring decoder in this repository closed at in the
same process and language ([[D-0004]]), chosen before anything here was
synthesised; the first place and route either confirms it or moves it with a
decision record.

## Decoding rate {#CON-RATE-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-INTENT-002 depends-on=IO-IN-001,IO-MEM-001,IO-PIC-001,CON-TIME-001 -->

With `in_valid` and `pic_ready` high in every cycle, and a memory that takes a
request in every cycle and returns every read within 32 cycles of taking it, a
stream inside the boundary MUST be decoded within this many cycles, from the
cycle that accepts its first byte to the cycle that raises its last
`pic_valid`:

```text ndf:normative
cycles  <=  16 B + 1100 M + 4096 P + 512 S
            B = the stream's bytes, M its macroblocks, P its pictures, S its slices
```

At 400 MHz that is 1920 x 1088 at 30 frames per second with room to spare:
level 4.0's largest bit rate, 24 Mbit/s, costs 48 M cycles a second, 30 frames
of 8160 macroblocks 269 M, and their pictures and eight slices each under 1 M,
317 M of the 400 M available. A producer, consumer or memory that is slower
adds its stalls and nothing else.

## Frame size {#CON-SIZE-001}
<!-- ndf: kind=constraint level=must layer=L1 status=draft since=0.1 refines=CHR-SCOPE-003 depends-on=DEC-SCOPE-002 -->

The decoder MUST decode every frame size [[DEC-SCOPE-002]] admits — W from 1
to 128 and H from 1 to 68 macroblocks, W x H at most 8192 — with the same
storage whatever the size: the frame's dimensions reach only counters,
addresses and the depth of the line buffers ([[ARCH-MEM-002]]).

## Power-grid IR drop {#CON-IR-001}
<!-- ndf: kind=constraint level=must layer=L2 status=draft since=0.1 refines=CON-TECH-001 -->

The routed layout's power grid MUST keep the worst-case voltage drop on every
supply net within these fractions of the nominal supply (VDD) of the corner it
is analysed at. The ground net's rise above 0 V is held to the same fraction of
VDD.

```text ndf:normative
static IR drop      5 %    of VDD, worst case per net, vectorless
dynamic IR drop    10 %    of VDD, worst case per net, from switching activity
```

The static row is checked on every routed layout against the power-grid
analysis of the place-and-route flow's final report (the `ir-em` stage); the
dynamic row is stated and not yet measured. Both are the budget every design in
this repository holds to.
