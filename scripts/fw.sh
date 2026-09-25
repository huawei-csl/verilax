#!/usr/bin/env bash
# fw.sh — build a design's test programs.
#
# The `fw` stage. A design's firmware is hand-crafted source under
# `designs/<name>/fw/<program>/`, one directory per program, each with its own
# Makefile; everything it builds lands under `<build>/fw/<program>/`. Which
# programs exist is read off the tree rather than declared, for the reason
# `designs/README.md` gives under "One shape, and no exceptions": a list in a
# manifest is a second place for a fact the directory already states.
#
# What this stage does NOT do is run them. A program that has been compiled has
# been checked for exactly one thing -- that it compiles -- and the question a
# design asks of its firmware is what the hardware does when it executes it.
# `harness.yaml`'s `cppsim` and `verify-sys` are where that lands, and they are
# MISSING here; this stage is what makes the artifact they are owed exist.
#
# Usage:  scripts/fw.sh --design <name> [--check]
#         --check reports what would be built and builds nothing (exit 1 if a
#         program is missing or older than its source).
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DESIGN=""
CHECK=0

while [ $# -gt 0 ]; do
    case "$1" in
        --design) DESIGN=${2:?--design needs a name}; shift 2 ;;
        --check)  CHECK=1; shift ;;
        *) echo "fw.sh: unknown argument $1" >&2; exit 2 ;;
    esac
done
[ -n "${DESIGN}" ] || { echo "fw.sh: --design is required" >&2; exit 2; }

PYTHON="${PYTHON:-python3}"
eval "$("${PYTHON}" "${REPO}/scripts/design.py" env "${DESIGN}")"
FW="${REPO}/designs/${DESIGN}/fw"
OUT="${REPO}/${DESIGN_BUILD}/fw"

say()  { printf '\033[36m[fw]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[fw] %s\033[0m\n' "$*"; }
die()  { printf '\033[31m[fw] %s\033[0m\n' "$*" >&2; exit 1; }

[ -d "${FW}" ] || die "no firmware tree at designs/${DESIGN}/fw — this stage has nothing to build
     (a design with no programs marks fw: n/a in its design.yaml)"

mapfile -t programs < <(find "${FW}" -mindepth 2 -maxdepth 2 -name Makefile -printf '%h\n' | sort)
[ ${#programs[@]} -gt 0 ] || die "designs/${DESIGN}/fw has no <program>/Makefile"

# The cross compiler is a host prerequisite and not in this repository, like
# verilator and pycc. Named once, here, rather than by each program's Makefile
# failing its own way.
CROSS="${CROSS:-riscv-none-elf-}"
if ! command -v "${CROSS}gcc" >/dev/null 2>&1; then
    die "${CROSS}gcc is not on PATH — a RISC-V GCC with the V extension (rv64gcv)
     is a host prerequisite; set CROSS= for a differently-prefixed toolchain,
     and hdl/scripts/local.env is where a host records its own tool paths"
fi

built=0 stale=0
for dir in "${programs[@]}"; do
    name="$(basename "${dir}")"
    elf="${OUT}/${name}/${name}.elf"
    if [ "${CHECK}" = 1 ]; then
        if [ ! -f "${elf}" ]; then
            warn "${name}: not built"; stale=$((stale + 1)); continue
        fi
        newer="$(find "${dir}" -type f -newer "${elf}" -print -quit)"
        if [ -n "${newer}" ]; then
            warn "${name}: ${newer#"${REPO}/"} is newer than the built ELF"; stale=$((stale + 1))
        else
            say "${name}: up to date — ${elf#"${REPO}/"}"; built=$((built + 1))
        fi
        continue
    fi
    make -C "${dir}" CROSS="${CROSS}" >/dev/null || die "${name}: build failed — re-run
     make -C designs/${DESIGN}/fw/${name}
     for the compiler's own output"
    [ -f "${elf}" ] || die "${name}: make succeeded and wrote no ${elf#"${REPO}/"}"
    size="$("${CROSS}size" -G "${elf}" 2>/dev/null | awk 'NR==2 {print $1+$2+$3}')"
    say "$(printf '%-14s %s bytes -> %s' "${name}" "${size:-?}" "${elf#"${REPO}/"}")"
    built=$((built + 1))
done

if [ "${CHECK}" = 1 ]; then
    say "${built} up to date, ${stale} missing or stale"
    exit $(( stale > 0 ? 1 : 0 ))
fi
say "${built} program(s) built into ${OUT#"${REPO}/"}"
}; exit
