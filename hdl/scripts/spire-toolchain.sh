#!/usr/bin/env bash
#
# The Spire HDL toolchain — installed, checked and named, at the pin, outside
# the repository.
#
#   hdl/scripts/spire-toolchain.sh install     # the venv and Spire's pinned deps (idempotent), then check
#   hdl/scripts/spire-toolchain.sh check       # refuse unless every pin is what is installed; smoke a counter
#   hdl/scripts/spire-toolchain.sh env         # shell assignments: eval "$(... env)"
#   hdl/scripts/spire-toolchain.sh python ...  # run Spire's interpreter with Spire on its path
#   hdl/scripts/spire-toolchain.sh where       # the venv
#
# What it pins, and where each pin comes from (TODO #168a):
#
#   Spire     toolchains/spire's gitlink      read from that checkout's src/ through
#                                             PYTHONPATH, never installed into the venv
#   Python    >= 3.12                         Spire's pyproject.toml (requires-python)
#   pyosys, aigverse                          the exact `==` pins in the checkout's own
#                                             requirements.txt, binary wheels only
#
# THE VENV IS HOST-LOCAL AND NOT IN GIT. It defaults to
# ${XDG_DATA_HOME:-~/.local/share}/verilax/spire-venv, so every worktree shares
# one install; SPIRE_VENV (or SPIRE_PYTHON, an interpreter in another venv)
# overrides it. Nothing is ever written under the repository by this script.
#
# WHY SPIRE ITSELF IS NOT INSTALLED. A `pip install -e` binds the venv to the
# one checkout it was run in, so a worktree with its own populated
# toolchains/spire, or SPIRE_ROOT pointed at a candidate, would silently import
# the main checkout's. Instead the venv holds only the native-wheel
# dependencies, and every caller runs with PYTHONPATH=<SPIRE_ROOT>/src, which
# wins over anything in site-packages. `check` verifies that the imported
# `spire` is the resolved checkout's. It also means no build backend
# (hatchling) is ever fetched or run.
#
# WHY THE GITLINK IS ENFORCED. `check` refuses a checkout whose HEAD is not the
# gitlink, unless SPIRE_ROOT was set by the caller: pointing it at another
# checkout is how a candidate Spire is measured without moving the pin, and
# then the mismatch is reported, not refused.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

die()  { printf '\033[31m[spire] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[spire]\033[0m %s\n' "$*" >&2; }
warn() { printf '\033[33m[spire] warn:\033[0m %s\n' "$*" >&2; }

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
_spire_root_given="${SPIRE_ROOT:+1}"
# shellcheck source=toolchains.sh
. "${REPO_DIR}/hdl/scripts/toolchains.sh"      # SPIRE_ROOT, SPIRE_VENV, SPIRE_PYTHON

PY_MIN_MAJOR=3 PY_MIN_MINOR=12
SPIRE_SRC="${SPIRE_ROOT}/src"
REQS="${SPIRE_ROOT}/requirements.txt"

need_checkout() {
    [ -f "${SPIRE_SRC}/spire/__init__.py" ] || die "no Spire checkout at ${SPIRE_ROOT}. Populate the pin with
       git submodule update --init toolchains/spire
     or set SPIRE_ROOT to another checkout."
}

# The `name==version` lines of the checkout's requirements.txt — the pins this
# Spire was released against. A pin move that changes them changes what
# `install` fetches and what `check` demands, with no edit here.
exact_pins() { sed -n 's/^[[:space:]]*\([A-Za-z0-9_.-]*\)==\([^[:space:]#;]*\).*/\1 \2/p' "${REQS}"; }

# A python3 that satisfies requires-python, for creating the venv.
base_python() {
    local c
    for c in ${SPIRE_BASE_PYTHON:-} python3.13 python3.12 python3; do
        command -v "${c}" >/dev/null 2>&1 || continue
        # The interpreter a venv's python was made from, so the new venv does
        # not stack on whichever venv happens to lead PATH.
        if "${c}" -c "import sys; sys.exit(sys.version_info < (${PY_MIN_MAJOR}, ${PY_MIN_MINOR}))" 2>/dev/null; then
            "${c}" -c 'import sys; print(getattr(sys, "_base_executable", sys.executable))'; return 0
        fi
    done
    return 1
}

cmd_install() {
    need_checkout
    if [ ! -x "${SPIRE_PYTHON}" ]; then
        [ "${SPIRE_PYTHON}" = "${SPIRE_VENV}/bin/python" ] \
            || die "SPIRE_PYTHON=${SPIRE_PYTHON} does not exist; install creates only ${SPIRE_VENV}"
        local base
        base="$(base_python)" || die "no python >= ${PY_MIN_MAJOR}.${PY_MIN_MINOR} on PATH (set SPIRE_BASE_PYTHON)"
        step "venv ${SPIRE_VENV} from ${base}"
        mkdir -p "$(dirname "${SPIRE_VENV}")"
        "${base}" -m venv "${SPIRE_VENV}"
    fi
    step "pinned dependencies from ${REQS}"
    # Binary wheels only: nothing is compiled, and no sdist's build code runs.
    "${SPIRE_PYTHON}" -m pip install --quiet --disable-pip-version-check \
        --only-binary=:all: -r "${REQS}"
    cmd_check
}

cmd_env() {
    cat <<EOF
export SPIRE_ROOT='${SPIRE_ROOT}'
export SPIRE_VENV='${SPIRE_VENV}'
export SPIRE_PYTHON='${SPIRE_PYTHON}'
export SPIRE_PYTHONPATH='${SPIRE_SRC}'
EOF
}

# Spire's interpreter, with the resolved checkout first on its path.
cmd_python() {
    [ -x "${SPIRE_PYTHON}" ] || die "no Spire interpreter at ${SPIRE_PYTHON} — run: $0 install"
    PYTHONPATH="${SPIRE_SRC}${PYTHONPATH:+:${PYTHONPATH}}" exec "${SPIRE_PYTHON}" "$@"
}

# The smoke design: an 8-bit counter with an enable, reset the way pyCircuit resets
# (synchronous, active high, `rst`: spire.Reset.sync(), our commit on the pin). Its
# simulator must hold the count through a bare assertion and clear it at the next
# edge, and its Verilog must keep the reset out of the sensitivity list, so a pin
# without a configurable reset fails here rather than in a design. Beside it a
# register outside the reset that synthesis must keep (`reset=False, keep=True`,
# our second commit on the pin): it must count through the reset, and be emitted
# in a `(* keep *)` clock-only block of its own (fir10ghz, TODO #168g).
SMOKE_PY='
import sys
from spire import Component, IORecord, Input, Output, Bool, UInt, Simulator, Reset
from spire.expr import Register

class Counter(Component):
    def __init__(self):
        self.io = IORecord(en=Input(Bool()), q=Output(UInt(8)), f=Output(UInt(8)))
        self.elaborate()
    def elaborate(self):
        cnt = Register(UInt(8), init=0)
        cnt <<= cnt + self.io.en
        free = Register(UInt(8), name="free", reset=False, keep=True)
        free <<= free + self.io.en
        self.io.q <<= cnt
        self.io.f <<= free

sim = Simulator(Counter(), with_reset=Reset.sync())
sim.reset(); sim.step(); sim.deassert_reset()
sim.set("en", 1); sim.step(5)
sim.set("en", 0); sim.step(3)
held = sim.get("q")
sim.reset(); bare = sim.get("q"); sim.step(); cleared = sim.get("q")
if (held, bare, cleared) != (5, 5, 0):
    sys.exit(f"simulator: q={held} after 5 enabled and 3 held cycles, {bare} on a bare synchronous "
             f"assertion, {cleared} after the edge; expected 5, 5, 0")
free = sim.get("f")
if free != 5:
    sys.exit(f"simulator: a reset=False register reads {free} after the reset; expected 5")
text = Counter().to_verilog(name="spire_smoke_counter", with_clock=True, with_reset=Reset.sync())
if "always @(posedge clk) begin" not in text or "if (rst) begin" not in text:
    sys.exit("emitter: the counter does not reset synchronously on rst")
if "(* keep *) always @(posedge clk) begin\n    free <= " not in text:
    sys.exit("emitter: a reset=False, keep=True register is not in a (* keep *) clock-only block")
open(sys.argv[1], "w").write(text)
'

cmd_check() {
    need_checkout
    [ -x "${SPIRE_PYTHON}" ] || die "no Spire interpreter at ${SPIRE_PYTHON} — run: $0 install"

    # 1. The checkout is the pin (or, when the caller chose it, say that it is not).
    local rev pin
    rev="$(git -C "${SPIRE_ROOT}" rev-parse HEAD 2>/dev/null)" || die "${SPIRE_ROOT} is not a git checkout"
    pin="$(git -C "${REPO_DIR}" rev-parse ":toolchains/spire" 2>/dev/null || true)"
    if [ -z "${pin}" ]; then
        die "this tree has no toolchains/spire gitlink to check against"
    elif [ "${rev}" != "${pin}" ]; then
        if [ -n "${_spire_root_given}" ]; then
            warn "SPIRE_ROOT=${SPIRE_ROOT} is at ${rev:0:7}, off the pin ${pin:0:7}"
        else
            die "${SPIRE_ROOT} is at ${rev:0:7}, not the pinned ${pin:0:7}:
       git -C ${SPIRE_ROOT} checkout ${pin:0:7}     (or git submodule update toolchains/spire)"
        fi
    fi

    # 2. The interpreter, every exact pin, and where `spire` is imported from.
    local pins report
    pins="$(exact_pins | tr '\n' ';')"
    report="$(PYTHONPATH="${SPIRE_SRC}" PINS="${pins}" SPIRE_SRC="${SPIRE_SRC}" "${SPIRE_PYTHON}" - <<'PY'
import os, sys
from importlib import metadata
from pathlib import Path
bad = []
if sys.version_info < (3, 12):
    bad.append(f"python {sys.version.split()[0]} is older than 3.12")
for entry in filter(None, os.environ["PINS"].split(";")):
    name, want = entry.split()
    try:
        got = metadata.version(name)
    except metadata.PackageNotFoundError:
        bad.append(f"{name} is not installed (want {want})"); continue
    if got != want:
        bad.append(f"{name} is {got}, not the pinned {want}")
    print(f"{name:9s}{got}")
for mod in ("pyosys", "aigverse", "numpy"):
    try:
        __import__(mod)
    except Exception as e:  # a wheel that installed and will not load
        bad.append(f"import {mod}: {e}")
try:
    print(f"{'numpy':9s}{metadata.version('numpy')}")
except metadata.PackageNotFoundError:
    pass                                   # its import failure is already a finding
src = Path(os.environ["SPIRE_SRC"]).resolve()
try:
    import spire
    at = Path(spire.__file__).resolve()
    if src not in at.parents:
        bad.append(f"spire is imported from {at}, not {src}")
except Exception as e:
    bad.append(f"import spire: {type(e).__name__}: {e}")
print(f"{'python':9s}{sys.version.split()[0]}  {sys.executable}")
for b in bad:
    print("BAD " + b)
PY
)" || die "Spire's interpreter failed the check:
${report}"
    if grep -q '^BAD ' <<<"${report}"; then
        die "$(sed -n 's/^BAD //p' <<<"${report}" | paste -sd ';' | sed 's/;/; /g')"
    fi

    # 3. Smoke: elaborate, simulate and emit a counter, and have yosys read it.
    local yosys tmp
    # Global, and EXIT not RETURN: a RETURN trap also fires when `. local.env`
    # below finishes, and an EXIT trap runs after this function's locals are gone.
    _spire_tmp="$(mktemp -d "${TMPDIR:-/tmp}/spire-check.XXXXXX")"
    trap 'rm -rf "${_spire_tmp}"' EXIT
    tmp="${_spire_tmp}"
    PYTHONPATH="${SPIRE_SRC}" "${SPIRE_PYTHON}" -c "${SMOKE_PY}" "${tmp}/counter.v" \
        || die "the smoke counter did not elaborate, simulate or emit"
    [ -s "${tmp}/counter.v" ] || die "the smoke counter emitted no Verilog"
    [ -f "${REPO_DIR}/hdl/scripts/local.env" ] && [ -z "${YOSYS_EXE:-}" ] \
        && { set +u; . "${REPO_DIR}/hdl/scripts/local.env"; set -u; }
    yosys="${YOSYS_EXE:-$(command -v yosys || true)}"
    [ -n "${yosys}" ] && [ -x "${yosys}" ] || die "no yosys to read Spire's Verilog with (YOSYS_EXE, hdl/scripts/local.env)"
    "${yosys}" -q -p "read_verilog ${tmp}/counter.v; hierarchy -check -top spire_smoke_counter; proc; check -assert" \
        > "${tmp}/yosys.log" 2>&1 || die "yosys refused Spire's Verilog:
$(tail -20 "${tmp}/yosys.log")"

    printf 'spire    %s  %s%s\n' "${rev:0:7}" "${SPIRE_ROOT}" "$([ "${rev}" = "${pin}" ] && echo '  (the pin)' || echo "  (pin ${pin:0:7})")"
    printf '%s\n' "${report}"
    printf 'smoke    counter, synchronous reset: simulated (held 5, cleared at the edge), emitted, read by %s;\n         a reset=False keep=True register: counts through the reset, emitted (* keep *)\n' "${yosys}"
}

case "${1:-}" in
    install) cmd_install ;;
    check)   cmd_check ;;
    env)     cmd_env ;;
    python)  shift; cmd_python "$@" ;;
    where)   printf '%s\n' "${SPIRE_VENV}" ;;
    *)       sed -n '2,/^{ /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
}; exit
