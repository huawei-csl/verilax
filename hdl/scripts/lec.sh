#!/usr/bin/env bash
#
# Prove the mapped netlist still implements the emitted RTL, module by module.
#
#   hdl/scripts/lec.sh                    # every module, cheapest first
#   hdl/scripts/lec.sh --design fir       # a sibling design (default: fir)
#   hdl/scripts/lec.sh decoder alu        # only these
#   hdl/scripts/lec.sh --timeout 900      # per-module cap (default: the design's)
#   hdl/scripts/lec.sh --skip mac_cell    # exclude a module
#   hdl/scripts/lec.sh --flat             # the pre-#65 recipe, for comparison
#   hdl/scripts/lec.sh --no-sec           # no ABC fallback after a SAT timeout or UNPROVEN
#
# Outputs, under <out-dir>/lec/, where <out-dir> is the design's own build root
# from designs/<name>/design.yaml — no two designs share one:
#   lec.tsv          module, gold cells, gate cells (primitives, see below),
#                    proven, unproven, verdict, seconds, method, children
#   <module>.log     the full yosys log for each attempt
#   <module>.ys      the exact script, so a failure is reproducible by hand
#
# Why (TODO #25): nothing connected the RTL to the mapped netlist, so every area
# and timing number rested on an ASSUMED equivalence -- the exact shape of
# assumption that F13 punished, where two lowerings of one design disagreed on 12
# of 130 outputs and no tool objected.
#
# HIERARCHICAL, not flat (TODO #65). One module at a time was never enough on its
# own: both sides used to be flattened, so proving a parent re-derived every
# multiplier its children contain, having just proven the one cell they are copies
# of. Measured on `fir`, which is six instances of one 8x8 signed multiplier:
#
#   fir6_top, both sides flattened      26024 gate cells   TIMEOUT at 2400 s
#   fir6_top, children from the RTL       128 gate cells   PROVEN 754/754, <1 s
#   mac_cell (a leaf, unchanged)         4326 gate cells   PROVEN  40/40, 1128 s
#
# So the gate side of module M is the mapped netlist for M with every OTHER module
# replaced by its RTL counterpart. M's row then proves M's own logic and wiring,
# and each child's obligation is discharged by the child's own row:
#
#   row(mac_cell):  mapped(mac_cell) == RTL(mac_cell)
#   row(fir6_top):  mapped(fir6_top glue) + RTL(mac_cell) == RTL(fir6_top)
#   -------------------------------------------------------------------------
#   together:       mapped(fir6_top) == RTL(fir6_top)
#
# That bottom line is a CONJUNCTION, and the report has to say so: a green `hier`
# row is not a proof of its module on its own. The `method` column says which
# rows stand alone (`flat` -- a leaf, the whole mapped-vs-RTL question) and which
# are conditional (`hier`), the `children` column names what they are conditional
# on, and the summary states the transitive verdict for the top separately from
# the per-module ones. Nothing is averaged and nothing is implied.
#
# THE ARITHMETIC LEAF gets a second engine, not a longer timeout (TODO #69).
# 1128 s for one 8x8 multiplier is the cost of asking yosys's equiv_simple to
# prove mapped arithmetic monolithically: after mapping the internal names are
# gone, so the only $equiv points are ports and registers, and each output cone
# -- the whole multiplier -- is one SAT call. ABC's dprove instead sweeps the
# miter with simulation + fraiging, finds the internal equivalences the two
# lowerings of one design are full of, and discharges them as many small SAT
# calls. Measured, same machine, same netlists:
#
#   mac_cell (8x8 signed mult)   equiv_simple  1155 s   dprove  37 s   PROVEN
#   muldiv   (64-bit datapath)   equiv_simple  TIMEOUT at 600 s   dprove  24 s
#
# So when the SAT engine times out on a module (or leaves cones unproven), this script builds a sequential
# miter (yosys `miter -equiv`), wraps it so that rst is forced high in cycle 0
# and the mismatch check starts in cycle 1, exports AIGER and calls ABC. A row
# proven that way says `-sec` in the method column, because it is a DIFFERENT
# CLAIM: equiv_simple+equiv_induct prove every matched cone equal over ALL
# states (any-state induction); the ABC row proves the two netlists agree from
# cycle 1 onward on every trace that starts from the exporter's zero initial
# state and asserts rst in cycle 0 -- equivalence after reset. For a design
# whose reset determines all live state (pyc_reg resets every register) the
# after-reset claim is the one silicon cares about; it is still weaker in kind,
# and the method column is where that stays visible. A cex from ABC is recorded
# as UNPROVEN -- same as a SAT disproof, exit 1 -- and an UNDECIDED or timed-out
# ABC run leaves the verdict TIMEOUT exactly as before. LEC_SEC=0 or --no-sec
# turns the fallback off; ABC_EXE overrides the yosys-abc next to $YOSYS.
# A row that goes through the fallback can cost up to 3x the timeout: the SAT
# attempt, the miter export, and the ABC run are bounded separately.
#
# The gate side needs its ASAP7 cells turned back into logic before it can be
# compared: `read_liberty` WITHOUT -lib imports each cell as a module carrying its
# own `function`, and `flatten` then inlines them. This has to happen BEFORE
# `design -stash`, or the stash keeps cell instances whose modules stay behind and
# equiv_make dies on "Module `\INVx1_ASAP7_75t_R' ... is not part of the design".
#
# WHICH IS WHY `gate_cells` IS NOT A CELL COUNT, and must never be read as one.
# It is counted after those liberty functions are inlined and the module is
# flattened, so it counts primitive gates, not standard cells -- a SAT-difficulty
# proxy. One module of a large design once reported 936 598 against the whole
# design's 589 817 mapped standard cells (synth/area.txt). A reader comparing the
# two columns would conclude the netlist had exploded; nothing has. If you want cells,
# `synth.sh` measures cells.
#
# The RTL stash is elaborated (`hierarchy`) and then flattened one level -- only
# M's children -- so each child arrives self-contained. Both halves are load-
# bearing. Without the flatten, copying a child in brings a module that still
# instantiates `pyc_reg`, whose paramods stayed behind: the liberty failure above,
# one level up. Without the elaboration, the flatten inlines an UNPARAMETERISED
# `pyc_reg`, so the child's registers arrive at the default width and the miter
# is quietly wrong rather than loudly broken -- 176 of 546 points proven, where
# the elaborated stash proves 754 of 754. Flattening the whole stash instead is
# not an option: with a top set, `flatten` removes the modules it inlined away,
# and the child this needs is exactly one of them.
#
# REGISTERS ARE PAIRED BY THE MAP SYNTHESIS WROTE, not by the names that happen to
# survive it (P-0016). `equiv_make` pairs by name, and a flat netlist -- Spire's,
# one module with every register inside -- loses all of them: an ASAP7 flop has
# only QN, `dfflibmap` puts an inverter behind it and `abc` absorbs the inverter
# with the register's name. pyCircuit never showed this because each register
# sits in a primitive module whose port name survives. So synth.sh names each
# flop after the register bit it holds and writes `<top>.regs.json`, and
# hdl/scripts/lec_regs.py turns both into commands here: the gate side's flops
# get their register names back (on the true-polarity state wire the liberty
# function defines), the gold side `splitnets` that module's registers to one wire per bit,
# and every register bit synthesis folded to a constant or merged into another
# flop becomes an extra `$equiv` -- an OBLIGATION proven like the rest, never an
# assumption, so a wrong map can fail a row and cannot pass one. Measured on
# fir's Spire netlist: 1 of 19 proven and the after-reset fallback UNDECIDED,
# before; 717 of 717 proven in 20 s with 510 flops renamed, 190 constant and 17
# merged register bits, after.
#
# Do not run this against a pre-F13-fix netlist: multi-driven nets have no defined
# semantics, so there is nothing for the mapped netlist to be equivalent TO.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HDL_DIR=$(cd "${HERE}/.." && pwd)
REPO_DIR=$(cd "${HDL_DIR}/.." && pwd)

die()  { printf '\033[31m[lec] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[lec]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[lec] warn:\033[0m %s\n' "$*" >&2; }

usage() { awk 'NR>2 && /^#/ { sub(/^# ?/, ""); print; next } NR>2 { exit }' "$0"; }

[ -f "${HERE}/local.env" ] && . "${HERE}/local.env"
. "${REPO_DIR}/hdl/scripts/toolchains.sh"   # own submodules, else the main checkout's
. "${REPO_DIR}/hdl/scripts/verdict.sh"      # the 0 / 2 / 42 convention

# The design decides the top module and the build root it reads from; both come
# from designs/<name>/design.yaml (TODO #61). TOP and OUT_DIR still win when set
# explicitly, so every existing invocation keeps working unchanged.
DESIGN="${DESIGN:-fir}"
OUT_DIR="${OUT_DIR:-}"
TOP="${TOP:-}"
YOSYS="${YOSYS_EXE:-yosys}"
TIMEOUT="${LEC_TIMEOUT:-}"
FLAT=0
SEC="${LEC_SEC:-1}"
WANT=()
SKIP=()

while [ $# -gt 0 ]; do
    case "$1" in
        --design)     DESIGN=${2:?--design needs a name}; shift 2 ;;
        --top)        TOP=${2:?--top needs a module name}; shift 2 ;;
        -o|--out-dir) OUT_DIR=${2:?--out-dir needs a path}; shift 2 ;;
        --timeout)    TIMEOUT=${2:?--timeout needs seconds}; shift 2 ;;
        --skip)       SKIP+=("${2:?--skip needs a module}"); shift 2 ;;
        --flat)       FLAT=1; shift ;;
        --no-sec)     SEC=0; shift ;;
        -h|--help)    usage; exit 0 ;;
        -*)           die "unknown argument $1 (try --help)" ;;
        *)            WANT+=("$1"); shift ;;
    esac
done

# ── the design ────────────────────────────────────────────────────────────
# One call, one eval. `lec` reads what an earlier stage wrote, so the build
# root here must be the same one gen-rtl.sh wrote into — which is why both take
# it from the manifest rather than each defaulting to a path written out here.
PYTHON="${PYTHON:-python3}"
DESIGN_ENV="$("${PYTHON}" "${REPO_DIR}/scripts/design.py" env "${DESIGN}")" \
    || die "no design manifest for '${DESIGN}' — scripts/design.py list"
eval "${DESIGN_ENV}"
TOP="${TOP:-${DESIGN_TOP}}"
OUT_DIR="${OUT_DIR:-${REPO_DIR}/${DESIGN_BUILD}}"
[ -n "${TOP}" ] || die "design '${DESIGN}' declares no top module — it is a specification, \
not a generator. scripts/design.py show ${DESIGN}"
# 600 s was calibrated on control logic and is simply wrong for
# arithmetic: `fir`'s mac_cell — 10 RTL cells, one 8x8 multiplier, 4326 mapped
# cells — times out at 300 s and PROVES at 1128 s. That is a property of the
# design, not of this script, so the design says it (TODO #65).
TIMEOUT="${TIMEOUT:-${DESIGN_LEC_TIMEOUT_S:-600}}"
step "design   ${DESIGN} — top ${TOP}"

command -v "${YOSYS}" >/dev/null 2>&1 || die "${YOSYS} is not on PATH"
RTL="${OUT_DIR}/${TOP}.v"
MAPPED="${OUT_DIR}/synth/${TOP}.mapped.v"
REGMAP="${OUT_DIR}/synth/${TOP}.regs.json"   # synth.sh's register map (P-0016)
[ -f "${RTL}" ]    || die "no ${RTL#"${REPO_DIR}/"} — run hdl/scripts/gen-rtl.sh first"
[ -f "${MAPPED}" ] || die "no ${MAPPED#"${REPO_DIR}/"} — run hdl/scripts/synth.sh first"
# A netlist older than the RTL is a SKEWED PAIR: the comparison is then between
# today's design and yesterday's synthesis, and every mismatch it reports is
# about the skew, not the mapping. Seen live on 2026-09-03: a regenerated
# <top>.v against a day-old mapped.v made equiv_make die on ports the
# netlist no longer has. Warn, don't die — reproducing an old run is legitimate.
[ "${RTL}" -nt "${MAPPED}" ] && \
    warn "$(basename "${MAPPED}") is OLDER than $(basename "${RTL}") — a skewed pair; re-run hdl/scripts/synth.sh before trusting any verdict below"

# The fallback engine (#69). ABC ships next to yosys as yosys-abc in every
# install this flow uses; ABC_EXE overrides. Missing ABC downgrades the fallback
# to a warning, never the run to a failure.
ABC="${ABC_EXE:-}"
if [ -z "${ABC}" ]; then
    case "${YOSYS}" in
        */*) ABC="${YOSYS%/*}/yosys-abc" ;;
        *)   ABC="yosys-abc" ;;
    esac
fi
if [ "${SEC}" = 1 ] && ! command -v "${ABC}" >/dev/null 2>&1; then
    warn "no ${ABC} — SAT timeouts and UNPROVEN rows stay as they are (set ABC_EXE, or --no-sec to silence)"
    SEC=0
fi

LIB_DIR="${OUT_DIR}/asap7-lib"
libs=$(ls "${LIB_DIR}"/*.lib 2>/dev/null || true)
[ -n "${libs}" ] || die "no decompressed liberty in ${LIB_DIR#"${REPO_DIR}/"} — run hdl/scripts/synth.sh first"

INCDIR="${PYCIRCUIT_ROOT}/include/verilog"   # pyCircuit's primitives (the RTL is sv2v-flattened)

# ── technology macros (TODO #167g) ───────────────────────────────────────────
# A memory macro (gen-rtl.sh's <top>.macros) is defined on neither side: both
# read its liberty view with -lib, so it is a black box, and once a side is
# flattened `expose -evert` removes every instance and turns its pins into
# ports named after it -- `u_fakeram7_128x256_65.addr_in` an output,
# `...rd_out` an input. The instance names survive synthesis, so the two sides
# grow the same ports and equiv_make pairs them: what the logic drives INTO a
# macro is proven equal, what comes OUT is a shared free input. That proves the
# logic around the macro and nothing about the macro, which is its own views'
# claim (gen-srams.sh).
MACRO_READ=""; MACRO_EVERT=""
MACRO_LIST="${OUT_DIR}/${TOP}.macros"
if [ -s "${MACRO_LIST}" ]; then
    [ -n "${DESIGN_MACRO_VIEWS:-}" ] || die "${MACRO_LIST#"${REPO_DIR}/"} lists macros and design.yaml names no macro-views:"
    sel=""
    while read -r mm; do
        [ -n "${mm}" ] || continue
        l="${REPO_DIR}/${DESIGN_MACRO_VIEWS}/lib/${mm}.lib"
        [ -f "${l}" ] || die "macro ${mm}: no ${DESIGN_MACRO_VIEWS}/lib/${mm}.lib"
        MACRO_READ="${MACRO_READ}read_liberty -lib ${l}"$'\n'
        sel="${sel} t:${mm}"
    done < "${MACRO_LIST}"
    MACRO_EVERT="expose -evert${sel}"$'\n'
    step "macros   black boxes, cut at their pins: $(tr '\n' ' ' < "${MACRO_LIST}")"
fi
LEC_DIR="${OUT_DIR}/lec"
mkdir -p "${LEC_DIR}"

# The modules both sides define. A name in one and not the other is a finding, not
# something to skip quietly, so say so.
mods_gate=$(grep -oE '^module [A-Za-z_][A-Za-z0-9_]*' "${MAPPED}" | awk '{print $2}' | sort -u)
mods_rtl=$(grep -oE '^module [A-Za-z_][A-Za-z0-9_]*' "${RTL}" | awk '{print $2}' | sort -u)
only_gate=$(comm -23 <(printf '%s\n' "${mods_gate}") <(printf '%s\n' "${mods_rtl}"))
only_rtl=$(comm -13 <(printf '%s\n' "${mods_gate}") <(printf '%s\n' "${mods_rtl}"))
[ -z "${only_gate}" ] || warn "only in the mapped netlist: $(printf '%s ' ${only_gate})"
[ -z "${only_rtl}" ]  || warn "only in the RTL: $(printf '%s ' ${only_rtl})"
common=$(comm -12 <(printf '%s\n' "${mods_gate}") <(printf '%s\n' "${mods_rtl}"))

# `M -> its direct children`, read out of the RTL. Only the method column, the
# ordering and the transitivity check depend on this. The PROOF does not: the gate
# side takes every module but M from the RTL and `hierarchy -top M` prunes
# whatever M cannot reach, so a missed instantiation costs a wrong note in the
# table and never a wrong verdict.
MODS_RTL_LINE=$(printf '%s ' ${mods_rtl})
children_of() {
    awk -v want="$1" -v mods="${MODS_RTL_LINE}" '
        BEGIN { n = split(mods, M, " ") }
        /^module[ \t]+[A-Za-z_]/ { cur = $2; sub(/[(;].*/, "", cur); next }
        cur == want {
            for (i = 1; i <= n; i++)
                if (M[i] != want && $0 ~ "^[ \t]*" M[i] "[ \t#(]") seen[M[i]] = 1
        }
        END { for (m in seen) printf "%s ", m }
    ' "${RTL}"
}

# Cheapest first, by synth.sh's per-module area when it is available.
#
# That area counts a module's OWN cells, before the flatten -- which is exactly
# what the hierarchical proof costs, because a module's children arrive from the
# RTL rather than as mapped gates. Under the old flat recipe the same number was
# actively misleading: `fir6_top` is 1.49 µm² of its own logic and six `mac_cell`
# instances, `mac_cell` is 52.59 µm², so the hardest module in the design sorted
# first and spent the whole 2400 s cap before one cheap answer had landed. Same
# metric, and now it means what the sort claims (TODO #65).
order() {
    local area="${OUT_DIR}/synth/area.txt"
    if [ -f "${area}" ]; then
        for m in ${common}; do
            a=$(awk -F'\t' -v m="\\\\${m}" '$1==m {print $2; f=1; exit} END {if(!f) print 1e12}' "${area}")
            printf '%s\t%s\n' "${a}" "${m}"
        done | sort -g | cut -f2
    else
        printf '%s\n' ${common}
    fi
}

targets=$(order)
if [ "${#WANT[@]}" -gt 0 ]; then targets=$(printf '%s\n' "${WANT[@]}"); fi
for s in "${SKIP[@]:-}"; do [ -n "${s}" ] && targets=$(printf '%s\n' ${targets} | grep -vx "${s}" || true); done

# The SEC wrapper is design-independent because it names only what every
# pyCircuit-emitted module has: the miter's shared clk and rst inputs and its
# trigger output. Everything else is left unconnected and freed with
# `setundef -undriven -anyseq`. `first` masks cycle 0 — before the forced reset
# lands, the two sides sit in unrelated initial states and a mismatch there
# says nothing — and rst|first is what makes cycle 1 a defined, common state.
SEC_WRAP="${LEC_DIR}/sec_wrap.v"
cat > "${SEC_WRAP}" <<'EOF'
// generated by hdl/scripts/lec.sh — after-reset SEC wrapper (TODO #69)
module sec_top(input clk, input rst, output bad);
  wire trig;
  reg first = 1'b1;
  always @(posedge clk) first <= 1'b0;
  miter u_miter (.in_clk(clk), .in_rst(rst | first), .trigger(trig));
  assign bad = trig & ~first;
endmodule
EOF

TSV="${LEC_DIR}/lec.tsv"
printf 'module\tgold_cells\tgate_cells\tproven\tunproven\tverdict\tseconds\tmethod\tchildren\n' > "${TSV}"
step "modules  $(printf '%s\n' ${targets} | wc -l), per-module timeout ${TIMEOUT}s, cheapest first"
[ "${FLAT}" = 1 ] && step "recipe   --flat: both sides flattened, so a parent re-derives its children"

declare -A VERDICT=() KIDS=()
n_proven=0; n_unproven=0; n_timeout=0; n_error=0; n_sec=0
for m in ${targets}; do
    ys="${LEC_DIR}/${m}.ys"
    log="${LEC_DIR}/${m}.log"
    kids=$(children_of "${m}"); kids="${kids% }"      # one field, no trailing pad
    # `flat` means "this row is the whole question and stands alone", which is true
    # of a leaf and of every row under --flat -- so --flat clears the children too,
    # or the transitive check would demand a row the flat proof already covered.
    method=hier
    if [ "${FLAT}" = 1 ] || [ -z "${kids}" ]; then method=flat; kids=""; fi
    # Register correspondence (P-0016, hdl/scripts/lec_regs.py): the gate side's
    # flops renamed to the register bits they hold, and the bits synthesis folded
    # or merged as extra $equiv obligations. Without a register map (a netlist
    # from before synth.sh wrote one) only the names that survived pair, as before.
    lib_args=(); for l in ${libs}; do lib_args+=(--lib "${l}"); done
    regs_log="${LEC_DIR}/${m}.regs.log"
    regmap_args=(); [ -f "${REGMAP}" ] && regmap_args=(--regmap "${REGMAP}")
    gate_regs=$("${PYTHON}" "${HERE}/lec_regs.py" gate --mapped "${MAPPED}" --module "${m}" \
        "${lib_args[@]}" "${regmap_args[@]}" 2>"${regs_log}") || { warn "${m}: lec_regs.py gate failed (${regs_log#"${REPO_DIR}/"})"; gate_regs=""; }
    lemmas=""
    if [ -f "${REGMAP}" ]; then
        lemmas=$("${PYTHON}" "${HERE}/lec_regs.py" lemmas --regmap "${REGMAP}" --module "${m}" \
            2>>"${regs_log}") || { warn "${m}: lec_regs.py lemmas failed (${regs_log#"${REPO_DIR}/"})"; lemmas=""; }
    fi
    {
        printf '# generated by hdl/scripts/lec.sh — %s, method %s\n' "${m}" "${method}"
        if [ "${method}" = hier ]; then
            printf '# The gate side is the MAPPED %s with every other module taken from the RTL,\n' "${m}"
            printf '# so this proves %s own logic and wiring and re-derives none of its\n' "${m}'s"
            printf '# children. Each child carries its own row; the two together are the proof.\n'
            printf '# `hierarchy` FIRST, then flatten only the children: elaboration is what gives\n'
            printf '# a parameterised submodule its real width, and a child flattened without it\n'
            printf '# arrives carrying default-width registers. Measured: 176 of 546 points\n'
            printf '# proven that way, against 754 of 754 with the elaboration in place.\n'
            printf '%s' "${MACRO_READ}"
            printf 'read_verilog -sv -I %s %s\n' "${INCDIR}" "${RTL}"
            printf 'hierarchy -top %s\n' "${m}"
            printf 'proc\n'
            printf 'flatten %s\n' "${kids}"
            # The same `opt` the gold side's `prep` runs, so the two copies of
            # the RTL children are optimised alike (TODO #166c). Without it
            # gold's opt_muxtree rewrites a mux inside its own context, leaves
            # the rewritten net's name on a different signal, and equiv_make
            # pairs it by name with the gate side's untouched net: jpegdec's
            # top row was 46 781 proven, 4 unproven between two copies of one
            # RTL. With it: 46 781 proven, 0 unproven. RTL to RTL, -keepdc:
            # the claim about the mapped module is unchanged.
            printf 'opt_expr\nopt -noff -keepdc\nopt_clean\n'
            # An RTL array is a $mem cell after `proc`, and equiv_make refuses a
            # module that still holds one ("Gate module contains memories").
            # synth.sh maps every array to flip-flops with `memory`; the RTL
            # children are mapped the same way here, and the gold side below.
            printf 'memory\nopt_clean\n'
            printf 'design -stash rtl\n'
            printf 'design -reset\n'
        fi
        printf '# gate first: the ASAP7 cells must become logic BEFORE the stash.\n'
        printf '%s' "${MACRO_READ}"
        for l in ${libs}; do printf 'read_liberty -ignore_miss_func %s\n' "${l}"; done
        printf 'read_verilog %s\n' "${MAPPED}"
        if [ "${method}" = hier ]; then
            for g in ${mods_gate}; do [ "${g}" = "${m}" ] || printf 'delete %s\n' "${g}"; done
            for r in ${mods_rtl}; do
                [ "${r}" = "${m}" ] || printf 'design -copy-from rtl -as %s %s\n' "${r}" "${r}"
            done
        fi
        printf 'hierarchy -top %s\n' "${m}"
        printf 'flatten\n'
        printf '%s' "${MACRO_EVERT}"
        # P-0016: name each flop's true-polarity state after its register bit.
        [ -n "${gate_regs}" ] && printf '%s\n' "${gate_regs}"
        printf 'opt_clean\n'
        printf 'stat -top %s\n' "${m}"
        printf 'design -stash gate\n'
        printf 'design -reset\n'
        printf '%s' "${MACRO_READ}"
        printf 'read_verilog -sv -I %s %s\n' "${INCDIR}" "${RTL}"
        if [ "${method}" = hier ]; then
            # `prep -flatten` without its `wreduce`. The children are RTL on
            # both sides, and their internal nets pair by name; `wreduce` here,
            # and not in the stash, turns a child net's unused bits into x, so
            # `{3'x, n[13:0]}` paired with 16 driven bits -- a point no engine
            # can prove, and every cone behind it failed with it (h264_inter:
            # 0 of 5 405 points in the first pass with it, 3 428 without,
            # TODO #167g). Hiding the children's nets instead cost rv32i_core
            # the cut points SAT proves it by (2 s -> ABC's 603 s).
            printf 'hierarchy -check -top %s\nproc\nflatten\nfuture\n' "${m}"
            printf 'opt_expr -keepdc\nopt_clean\ncheck\nopt -noff -keepdc\n'
            printf 'opt_clean\nmemory_collect\nopt -noff -keepdc -fast\nsort\n'
        else
            printf 'prep -top %s -flatten\n' "${m}"
        fi
        # `prep` stops at `memory -nomap`: an RTL array would reach equiv_make
        # as a $mem_v2 cell, for which SAT has no model ("No SAT model available
        # for cell ..."). Mapped to flip-flops as synth.sh maps it, its words
        # are wires `mem[i]` and splitnets below makes each bit `mem[i][k]`,
        # the name synthesis gave the flop that holds it. No array, no change.
        printf 'memory_map\nopt_clean\n'
        printf '%s' "${MACRO_EVERT}"
        if [ -n "${gate_regs}" ]; then
            # One wire per bit of THIS module's registers, the names its flops now
            # carry on the gate side. Only these: a flattened child's registers
            # (`inst.q`) pair whole, and splitting a word costs equiv_simple its
            # grouping by wire -- aes's top row, nothing renamed in it, went from
            # 20 s to 143 s when every register was split.
            printf 'splitnets t:$*dff* %%co:+[Q] w:* %%i w:*.* %%d\n'
        fi
        printf 'stat -top %s\n' "${m}"
        printf 'design -stash gold\n'
        printf 'design -copy-from gold -as gold %s\n' "${m}"
        printf 'design -copy-from gate -as gate %s\n' "${m}"
        printf 'equiv_make gold gate equiv\n'
        if [ -n "${lemmas}" ]; then
            printf '# register bits synthesis folded to a constant or merged into another\n'
            printf '# flop (%s): each is an obligation, proven like the rest.\n' "${REGMAP#"${OUT_DIR}/"}"
            printf 'cd equiv\n%s\ncd ..\n' "${lemmas}"
        fi
        printf 'prep -top equiv -flatten\n'
        printf 'equiv_simple -short\n'
        printf 'equiv_simple\n'
        printf 'equiv_induct\n'
        printf 'equiv_status\n'
    } > "${ys}"

    t0=${SECONDS}
    set +e
    timeout "${TIMEOUT}" "${YOSYS}" -l "${log}" -s "${ys}" >/dev/null 2>&1
    rc=$?
    set -e
    secs=$((SECONDS - t0))

    # `stat` without -liberty prints "      623 cells", with no "Number of" label --
    # so match on the last field. Gate is stat'd first, gold second.
    gate_cells=$(awk '$NF=="cells" {print $1; exit}' "${log}" 2>/dev/null || echo "?")
    gold_cells=$(awk '$NF=="cells" {n++; if (n==2) {print $1; exit}}' "${log}" 2>/dev/null || echo "?")
    gate_cells=${gate_cells:-?}; gold_cells=${gold_cells:-?}
    read -r proven unproven <<EOF
$(grep -oE 'Of those cells [0-9]+ are proven and [0-9]+ are unproven' "${log}" 2>/dev/null | tail -1 | awk '{print $4, $8}')
EOF
    proven=${proven:-0}; unproven=${unproven:-0}

    if [ "${rc}" = 124 ]; then
        verdict=TIMEOUT
    elif grep -q 'Equivalence successfully proven' "${log}" 2>/dev/null; then
        verdict=PROVEN
    elif [ "${unproven}" != "0" ]; then
        verdict=UNPROVEN
    else
        verdict=ERROR
    fi

    # #69: a SAT timeout is an unanswered question, so ask ABC the after-reset
    # version of it before recording one. So is an UNPROVEN row: equiv_simple
    # and equiv_induct failing is not a counterexample, only a cone the any-state
    # induction could not close -- e.g. a register whose output synthesis wired
    # straight to a port, so the pairing by name misses it. ABC either proves it
    # after reset (`-sec`) or returns the counterexample that makes it a real
    # UNPROVEN. Same gold/gate preparation, then a
    # sequential miter instead of $equiv cells, the sec_top wrapper, AIGER out,
    # `dprove`. The header says why the two engines differ and what `-sec`
    # claims; `zero` pins the exporter's don't-care initial values to a defined
    # state, which the wrapper then makes irrelevant from cycle 1 on.
    if { [ "${verdict}" = TIMEOUT ] || [ "${verdict}" = UNPROVEN ]; } && [ "${SEC}" = 1 ]; then
        sec_ys="${LEC_DIR}/${m}.sec.ys"
        sec_log="${LEC_DIR}/${m}.sec.log"
        sec_aig="${LEC_DIR}/${m}.sec.aig"
        sec_abc="${LEC_DIR}/${m}.sec.abc.log"
        {
            printf '# generated by hdl/scripts/lec.sh — %s, ABC after-reset SEC (TODO #69)\n' "${m}"
            printf '# Gold/gate preparation mirrors %s.ys; then a sequential miter, a wrapper\n' "${m}"
            printf '# that forces rst in cycle 0 and checks from cycle 1, and an AIGER export\n'
            printf '# for `%s -c "read_aiger ...; zero; strash; dprove"`.\n' "$(basename "${ABC}")"
            if [ "${method}" = hier ]; then
                printf '%s' "${MACRO_READ}"
                printf 'read_verilog -sv -I %s %s\n' "${INCDIR}" "${RTL}"
                printf 'hierarchy -top %s\n' "${m}"
                printf 'proc\n'
                printf 'flatten %s\n' "${kids}"
                printf 'opt_expr\nopt -noff -keepdc\nopt_clean\n'
                printf 'memory\nopt_clean\n'
                printf 'design -stash rtl\n'
                printf 'design -reset\n'
            fi
            printf '%s' "${MACRO_READ}"
            for l in ${libs}; do printf 'read_liberty -ignore_miss_func %s\n' "${l}"; done
            printf 'read_verilog %s\n' "${MAPPED}"
            if [ "${method}" = hier ]; then
                for g in ${mods_gate}; do [ "${g}" = "${m}" ] || printf 'delete %s\n' "${g}"; done
                for r in ${mods_rtl}; do
                    [ "${r}" = "${m}" ] || printf 'design -copy-from rtl -as %s %s\n' "${r}" "${r}"
                done
            fi
            printf 'hierarchy -top %s\n' "${m}"
            printf 'flatten\n'
            printf '%s' "${MACRO_EVERT}"
            printf 'opt_clean\n'
            printf 'design -stash gate\n'
            printf 'design -reset\n'
            printf '%s' "${MACRO_READ}"
            printf 'read_verilog -sv -I %s %s\n' "${INCDIR}" "${RTL}"
            printf 'prep -top %s -flatten\n' "${m}"
            printf 'memory_map\nopt_clean\n'
            printf '%s' "${MACRO_EVERT}"
            printf 'design -stash gold\n'
            printf 'design -reset\n'
            printf 'design -copy-from gold -as gold %s\n' "${m}"
            printf 'design -copy-from gate -as gate %s\n' "${m}"
            printf 'miter -equiv -flatten gold gate miter\n'
            printf 'read_verilog %s\n' "${SEC_WRAP}"
            printf 'hierarchy -top sec_top\n'
            printf 'proc\n'
            printf 'flatten\n'
            printf 'async2sync\ndffunmap\ntechmap\nopt_expr\nopt_clean\n'
            printf 'setundef -undriven -anyseq\n'
            printf 'aigmap\n'
            printf 'write_aiger %s\n' "${sec_aig}"
        } > "${sec_ys}"
        set +e
        timeout "${TIMEOUT}" "${YOSYS}" -l "${sec_log}" -s "${sec_ys}" >/dev/null 2>&1
        sec_rc=$?
        if [ "${sec_rc}" = 0 ] && [ -f "${sec_aig}" ]; then
            # cd: an undecided dprove drops its reduced miter (sm*.aig) in cwd.
            ( cd "${LEC_DIR}" && timeout "${TIMEOUT}" "${ABC}" \
                -c "read_aiger ${sec_aig}; zero; strash; dprove" ) > "${sec_abc}" 2>&1
            # dprove reports in two vocabularies. A miter it proves
            # sequentially says `Networks are equivalent`; one it proves
            # combinationally (no latches left, or the latches cut as free
            # inputs, which is the stronger claim) says `UNSATISFIABLE` — the
            # miter output can never be 1 — and a combinational
            # counterexample says `SATISFIABLE` (abc/src/base/abci/abcDar.c,
            # Abc_NtkDarProve). Only the first was read until jpegdec's pass
            # unit, a pure arithmetic module, was proven in 11 s and recorded
            # as a TIMEOUT (TODO #166c).
            if grep -q 'Networks are equivalent' "${sec_abc}" \
               || grep -q '^UNSATISFIABLE' "${sec_abc}"; then
                verdict=PROVEN; method="${method}-sec"
            elif grep -qi 'Networks are not equivalent' "${sec_abc}" \
               || grep -q '^SATISFIABLE' "${sec_abc}"; then
                verdict=UNPROVEN; method="${method}-sec"
            fi   # UNDECIDED or a timed-out ABC leaves the SAT verdict standing
        else
            warn "${m}: SEC miter export failed or timed out (${sec_log#"${REPO_DIR}/"}) — ${verdict} stands"
        fi
        set -e
        secs=$((SECONDS - t0))
    fi

    case "${verdict}" in
        PROVEN)   n_proven=$((n_proven+1)) ;;
        UNPROVEN) n_unproven=$((n_unproven+1)) ;;
        TIMEOUT)  n_timeout=$((n_timeout+1)) ;;
        *)        n_error=$((n_error+1)) ;;
    esac
    case "${method}" in *-sec) n_sec=$((n_sec+1)) ;; esac
    VERDICT[$m]="${verdict}"
    KIDS[$m]="${kids}"

    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "${m}" "${gold_cells}" "${gate_cells}" "${proven}" "${unproven}" "${verdict}" \
        "${secs}" "${method}" "${kids:-—}" >> "${TSV}"
    case "${verdict}:${method}" in
        PROVEN:*-sec)
                 printf '  \033[32m%-20s equivalent after reset (ABC, SAT timed out first)\033[0m  %ss  %s\n' \
                     "${m}" "${secs}" "${method}" ;;
        PROVEN:*)
                 printf '  \033[32m%-20s %s of %s cells proven\033[0m  %ss  %s%s\n' \
                     "${m}" "${proven}" "${proven}" "${secs}" "${method}" \
                     "$([ -n "${kids}" ] && printf ' — children from the RTL: %s' "${kids}")" ;;
        TIMEOUT:*)
                 printf '  \033[33m%-20s TIMEOUT after %ss\033[0m  %s\n' "${m}" "${secs}" "${method}" ;;
        UNPROVEN:*-sec)
                 printf '  \033[31m%-20s UNPROVEN — ABC found a mismatch after reset (%s.sec.abc.log)\033[0m  %ss  %s\n' \
                     "${m}" "${m}" "${secs}" "${method}" ;;
        *)       printf '  \033[31m%-20s %s  proven %s / unproven %s\033[0m  %ss  %s\n' \
                     "${m}" "${verdict}" "${proven}" "${unproven}" "${secs}" "${method}" ;;
    esac
done

step "table    ${TSV#"${REPO_DIR}/"}"
printf '[lec] PROVEN %s   UNPROVEN %s   TIMEOUT %s   ERROR %s\n' \
    "${n_proven}" "${n_unproven}" "${n_timeout}" "${n_error}"
[ "${n_sec}" = 0 ] || printf '[lec] %s row(s) carry the -sec method: decided by ABC as equivalence after\n[lec] reset, not by any-state induction — the header says how the claims differ\n' "${n_sec}"

# The transitive verdict, stated separately from the per-module ones. A `hier` row
# proves its module with its children held identical, so the claim "mapped(TOP)
# implements RTL(TOP)" is the conjunction over TOP's whole subtree -- and the one
# thing this script must never do is let a green top row stand for it.
# Walks the children this run RECORDED, not the ones the RTL implies. The two are
# the same for a normal run and differ under --flat, where a row re-derives its
# children and so depends on no other row -- and `flow_report.py` computes the
# same conjunction from the `children` column. One fact, one source, or the
# console and the report can disagree about what a green line rests on.
subtree() {
    local m="$1" c cv
    local v="${VERDICT[$m]:-NOT-RUN}"
    if [ "${v}" != PROVEN ]; then printf '%s\t%s' "${v}" "${m}"; return; fi
    for c in ${KIDS[$m]:-}; do
        cv=$(subtree "${c}")
        [ "${cv%%$'\t'*}" = PROVEN ] || { printf '%s' "${cv}"; return; }
    done
    printf 'PROVEN\t%s' "${m}"
}
top_proven=0
if [ -n "${VERDICT[$TOP]:-}" ]; then
    tv=$(subtree "${TOP}"); tw="${tv#*$'\t'}"; tv="${tv%%$'\t'*}"
    [ "${tv}" = PROVEN ] && top_proven=1
    if [ "${tv}" = PROVEN ]; then
        printf '\033[32m[lec] %s: mapped ≡ RTL — proven transitively across %s module(s)\033[0m\n' \
            "${TOP}" "$(printf '%s\n' ${targets} | wc -l)"
    else
        printf '\033[33m[lec] %s: NOT proven transitively — %s is %s\033[0m\n' "${TOP}" "${tw}" "${tv}"
    fi
else
    warn "${TOP} was not among the modules checked — no transitive verdict"
fi

# An unproven or errored module is a real finding: the mapped netlist may not
# implement the RTL. A timeout is not a finding, it is an unanswered question --
# reported as such, and not dressed up as either result. flow.sh keeps the two
# apart too: exit 1 is FAIL, exit 2 is PARTIAL.
#
# Every row that ran can be PROVEN while the claim the stage exists for --
# mapped(TOP) implements RTL(TOP) -- is still open: the top was not checked (a
# module list, --skip) or a module in its subtree never ran. That is a gap, not
# a pass, so it counts as an open question like a timeout does; a green
# per-module table must not stand for it.
open_q=$(( n_timeout + (top_proven == 1 ? 0 : 1) ))
lec_verdict=$(verdict_of_counts "${n_proven}" "$((n_unproven + n_error))" "${open_q}")
if [ "${lec_verdict}" = PARTIAL ]; then
    [ "${n_timeout}" = 0 ] || warn "${n_timeout} module(s) did not converge in ${TIMEOUT}s — the table names them"
    [ "${top_proven}" = 1 ] || [ "${n_timeout}" != 0 ] || warn "${TOP} is not proven transitively — the run is partial"
fi
verdict_exit "${lec_verdict}"
}; exit
