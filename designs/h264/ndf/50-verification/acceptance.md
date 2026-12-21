# Verification — acceptance criteria

What holds the model to the standard, the hardware to the model, and the
vendored baseline to its pin.

## Every frame against an independent decoder {#VER-XDEC-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=VER-MODEL-002,DEC-PROC-002,DEC-OUT-002,DEC-POC-001,DEC-NALT-001,DEC-SPS-001,DEC-PPS-001,DEC-SH-001,DEC-CAVLC-001,DEC-RECON-001,DEC-DQ-001,DEC-IT-001,DEC-I4MODE-001,DEC-IAVAIL-001,DEC-PART-001,DEC-DBFL-001 depends-on=VER-MODEL-002,VER-STREAM-001 -->

For every stream of [[VER-STREAM-001]] that the model does not refuse, every
sample of every frame the model announces, inside its crop, MUST equal the
frame an independent conforming decoder outputs for it, the model's frames
taken in ascending POC within each run [[DEC-OUT-002]] names. The driver runs
`ffmpeg`; where it is not installed the check MUST report a gap and never a
pass ([[Q-003]]).

## The tables against a second transcription {#VER-TAB-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=DEC-CT-001,DEC-TZ-001,DEC-RB-001,DEC-CBP-001,DEC-DBT-001,DEC-QP-001 -->

Every code of [[DEC-CT-001]], [[DEC-TZ-001]] and [[DEC-RB-001]], every entry of
[[DEC-CBP-001]], the three threshold tables of [[DEC-DBT-001]] and the QPC row
of [[DEC-QP-001]] MUST be read out of this tree's normative blocks and compared
with the same table as the vendored Bluespec computes it, evaluated from its
source on every test run. The vendored design is lenient in two places —
`000000000` is also total_zeros 15 at TotalCoeff 1, and `00000000000` is also
run_before 14 when more than six zeros are left — and a check MAY accept a code
it decodes that the tree's table lacks only where that is stated here.

## The vendored sources are the pinned ones {#VER-PIN-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CHR-SCOPE-004 -->

The files under `hw/upstream/` MUST be checked against a digest of the whole
vendored tree on every test run, and every `.bsv` among them MUST carry the
licence notice it was published with. A changed, added or missing file fails the
check: the baseline is the published design, and a change to it is a recorded
patch beside the sources, never an edit in place.

## A corpus that reaches every clause {#VER-STREAM-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=DEC-SCOPE-002,DEC-SD-001,DEC-MBL-001,DEC-MBT-001,DEC-BLK-001,DEC-LVL-001,DEC-NC-001,DEC-I4-001,DEC-I16-001,DEC-ICH-001,DEC-MVP-001,DEC-SKIP-001,DEC-MC-001,DEC-DBF-001,DEC-BS-001,DEC-REF-001,DEC-RPL-001,DEC-POC-001 depends-on=VER-MODEL-002 -->

The streams the criteria below run on MUST be ones this repository may
redistribute, generated in the tree or under a stated licence, and together
MUST reach, as the model counts them while decoding:

```text ndf:normative
every mb_type and sub_mb_type of both slice types, and P_Skip
every Intra_4x4, Intra_16x16 and chroma mode, with each neighbour missing in turn
every coeff_token, total_zeros and run_before code; level_prefix 0 .. 15 with every
  suffixLength
every QPY 0 .. 51 and chroma_qp_index_offset -12 and 12
every quarter-sample position, luma and chroma, and vectors that reach outside the frame
every bS 0 .. 4 on luma and chroma, each disable_deblocking_filter_idc, offsets -6 and 6
picture order count types 0 and 2; every marking operation 1 .. 6; the sliding window;
  list modification codes 0, 1, 2; num_ref_idx_l0_active_minus1 up to 15
several slices a picture, the smallest frame (1 x 1) and the largest (1920 x 1088)
```

A count of zero for any row is a failure of the corpus, not a pass.

## An implementation against the model {#VER-GOLD-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=CHR-SCOPE-004,DEC-OUT-002,IO-PIC-001,IO-IN-001,IO-MEM-001,CON-SIZE-001 depends-on=VER-MODEL-002,VER-STREAM-001,ARCH-DBF-001 -->

For every stream of [[VER-STREAM-001]], a simulation of the implementation with
a memory model of [[IO-MEM-001]] MUST give, at each announcement, the model's
frame in the store `pic_store` names, and every `pic_` field equal to the
model's; the announcements MUST be the model's, in its order. The memory model
MUST also find every sample of each picture written exactly once and no byte
outside a frame written or read ([[ARCH-DBF-001]]). Each stream runs at least
once with every input offered and taken at once, and once with `in_valid`,
`mem_req_ready`, the read latency and `pic_ready` varied by a seeded generator.

## Refused streams {#VER-ERR-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=DEC-ERR-002,IO-ERR-001,DEC-SCOPE-002,DEC-FN-001 depends-on=VER-MODEL-002,VER-GOLD-001 -->

For streams made from those of [[VER-STREAM-001]] with one defect each, one per
class of [[IO-ERR-001]], the implementation MUST pulse `err_valid` once with
the model's class, announce exactly the frames the model announces, before and
after, and decode the IDR picture that follows the defect.

## Any byte sequence {#VER-FUZZ-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=IO-MEM-001,IO-PIC-001,DEC-ERR-002 depends-on=VER-GOLD-001,ARCH-FS-001 -->

For byte sequences made by corrupting streams of [[VER-STREAM-001]] at random,
the implementation MUST keep accepting bytes, MUST issue no request outside the
frame stores, MUST NOT write a store holding a reference frame or an
announcement not yet taken, and after the sequence MUST decode a stream of the
corpus as the model does.

## The decoding rate {#VER-RATE-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=CON-RATE-001 depends-on=VER-GOLD-001 -->

The cycles of every stream of [[VER-GOLD-001]]'s first run MUST be within
[[CON-RATE-001]]'s bound, with a memory model that returns every read 32 cycles
after taking it.

## The signal list {#VER-SIG-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=simulation verifies=IO-SIG-002 -->

The generated top module's ports MUST be [[IO-SIG-002]]'s, by name, direction
and width, and no others.

## Timing at the clock {#VER-TIME-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=CON-TIME-001 depends-on=CON-TECH-001 -->

The routed layout MUST meet setup at [[CON-TIME-001]]'s period and hold at the
fast corner, with the SDC of `designs/h264/pnr/` stating the same period and
delays as the clause.

## The code decoders against their tables {#VER-CODES-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=DEC-CT-001,DEC-TZ-001,DEC-RB-001,DEC-LVL-001,DEF-DESC-001 depends-on=ARCH-PARSE-001 -->

The modules `h264_coeff_token`, `h264_total_zeros` and `h264_run_before` MUST
each be proven equal, for every input, to a circuit written from its clause's
table as read by the tree's own reader — one arm per code, every output zero
where no code starts. `h264_expg` and `h264_level`, whose clauses are
arithmetic rather than tables, MUST agree with the golden model's own
functions on windows that reach every count of leading zeros, at every
suffixLength.

## The hierarchy changes nothing {#VER-HIER-001}
<!-- ndf: kind=verif level=must layer=L3 status=draft since=0.1 gate=unit verifies=ARCH-TOP-002 depends-on=ARCH-HIER-001 -->

Every composition of blocks MUST be proven, from reset, equal to the same
source emitted flat — `hdl/scripts/spire_hier_eq.sh`, a sequential miter with
the reset forced in the first cycle, discharged by ABC — so that the instance
lines, port order and clock and reset wiring of each block are shown right.
