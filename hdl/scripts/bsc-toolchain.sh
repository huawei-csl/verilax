#!/usr/bin/env bash
#
# The Bluespec compiler a vendored Bluespec design compiles with — installed,
# checked and put on PATH, at a pinned release, outside the repository.
#
#   hdl/scripts/bsc-toolchain.sh install     # download + verify the release below (idempotent)
#   hdl/scripts/bsc-toolchain.sh check       # refuse unless the pin is what is installed
#   hdl/scripts/bsc-toolchain.sh env         # shell assignments: eval "$(... env)"
#   hdl/scripts/bsc-toolchain.sh run <cmd>   # run <cmd> with that environment (e.g. `run bsc -help`)
#   hdl/scripts/bsc-toolchain.sh where       # the prefix
#
# What it pins:
#
#   bsc  2026.07.1   B-Lang-org's open-source compiler (BSD-3-Clause, with the
#                    library licences in its tarball's own LICENSES), the
#                    release tarball built for this host's distribution; the
#                    sha256 below is the digest GitHub records for that asset
#
# Only the build for the distribution the host runs is pinned; another host
# picks its own with BSC_DIST (one of the DISTS below), and an unpinned one is
# refused rather than guessed. The prebuilt release is used, not a source build:
# a source build needs GHC and a Haskell package set this repository does not
# carry, and the release is the same compiler B-Lang-org tests.
#
# THE PREFIX IS HOST-LOCAL AND NOT IN GIT. ~100 MB unpacked. It defaults to
# ${XDG_DATA_HOME:-~/.local/share}/verilax/bsc so every worktree shares one
# install; BSC_PREFIX overrides it. Nothing is written under the repository.
#
# WHY A 2026 COMPILER FOR 2007 SOURCES. Upstream built with the 2007 commercial
# release and warns that later ones may not produce a working design
# (designs/h264/hw/upstream/readme.txt). That release is not obtainable; the
# open-source compiler is its descendant. Every change the sources need to
# compile with it is a recorded patch beside them, never an edit of the
# vendored files (designs/h264/hw/baseline/).
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

die()  { printf '\033[31m[bsc] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[bsc]\033[0m %s\n' "$*" >&2; }

PREFIX="${BSC_PREFIX:-${XDG_DATA_HOME:-${HOME}/.local/share}/verilax/bsc}"

BSC_VERSION=2026.07.1
# <dist> <sha256>, from the release's asset digests
DISTS="
ubuntu-24.04 4e69030f3a28cb819192a3780e20fd174ff7caf30cacf1cdbf2195cce913a933
ubuntu-22.04 cb6aad55786a91d1c85ab0e3609e86c086e4147367e3c623676bade0e73bbd05
rockylinux-9.8 37c30223714f7a391a9a2e8a7e29bd81074682743b6ecfaae9a50df2bdfa4af1
"

host_dist() {
    [ -n "${BSC_DIST:-}" ] && { printf '%s\n' "${BSC_DIST}"; return; }
    [ -r /etc/os-release ] || die "no /etc/os-release: set BSC_DIST to one of:$(awk 'NF{printf " %s",$1}' <<<"${DISTS}")"
    # shellcheck disable=SC1091
    ( . /etc/os-release; printf '%s-%s\n' "${ID}" "${VERSION_ID}" )
}

DIST=$(host_dist)
SHA256=$(awk -v d="${DIST}" '$1==d{print $2}' <<<"${DISTS}")
BSC_HOME="${PREFIX}/bsc-${BSC_VERSION}-${DIST}"
BSC_BIN="${BSC_HOME}/bin/bsc"
URL="https://github.com/B-Lang-org/bsc/releases/download/${BSC_VERSION}/bsc-${BSC_VERSION}-${DIST}.tar.gz"

# HTTPS only, redirects included, bounded in time, checked against the pinned
# SHA-256 before anything uses it: a mismatch deletes the file (fail closed).
fetch() {   # fetch <url> <dest> <sha256>
    local url=$1 dest=$2 sum=$3 got
    if [ ! -f "${dest}" ]; then
        step "download ${url##*/}"
        rm -f "${dest}.part"
        curl -fsSL --proto '=https' --proto-redir '=https' --tlsv1.2 \
             --connect-timeout 30 --max-time 1800 --retry 3 \
             -o "${dest}.part" "${url}" || { rm -f "${dest}.part"; die "download failed: ${url}"; }
        mv "${dest}.part" "${dest}"
    fi
    got=$(sha256sum "${dest}" | cut -d' ' -f1)
    [ "${got}" = "${sum}" ] || { rm -f "${dest}"; die "${dest##*/}: sha256 ${got} is not the pinned ${sum}"; }
}

cmd_install() {
    [ -n "${SHA256}" ] || die "no pinned bsc ${BSC_VERSION} build for '${DIST}' (pinned:$(awk 'NF{printf " %s",$1}' <<<"${DISTS}")); set BSC_DIST"
    if [ ! -x "${BSC_BIN}" ]; then
        mkdir -p "${PREFIX}/dl"
        fetch "${URL}" "${PREFIX}/dl/bsc.tar.gz" "${SHA256}"
        rm -rf "${BSC_HOME}.tmp" && mkdir -p "${BSC_HOME}.tmp"
        tar -xzf "${PREFIX}/dl/bsc.tar.gz" -C "${BSC_HOME}.tmp" --strip-components=1
        mv "${BSC_HOME}.tmp" "${BSC_HOME}"
        rm -f "${PREFIX}/dl/bsc.tar.gz"
    fi
    step "installed under ${BSC_HOME}"
    cmd_check
}

cmd_env() {
    cat <<EOF
export BSC_PREFIX='${PREFIX}'
export BSC='${BSC_BIN}'
export BLUESPECDIR='${BSC_HOME}/lib'
export PATH='${BSC_HOME}/bin':"\${PATH}"
EOF
}

cmd_check() {
    [ -x "${BSC_BIN}" ] || die "no bsc at ${BSC_BIN} — run: $0 install"
    local v
    # `bsc -v` prints "Bluespec Compiler, version <v> (build <hash>)"
    v=$(BLUESPECDIR="${BSC_HOME}/lib" "${BSC_BIN}" -v 2>&1 | sed -n 's/.*version \([^ ]*\).*/\1/p' | head -1)
    [ "${v}" = "${BSC_VERSION}" ] || die "bsc at ${BSC_BIN} reports '${v:-unknown}', not ${BSC_VERSION}"
    printf 'bsc      %s  %s  (%s)\n' "${v}" "${BSC_BIN}" "${DIST}"
}

case "${1:-}" in
    install) cmd_install ;;
    check)   cmd_check ;;
    env)     cmd_env ;;
    run)     shift; [ $# -gt 0 ] || die "run needs a command"; cmd_check >/dev/null; eval "$(cmd_env)"; exec "$@" ;;
    where)   printf '%s\n' "${PREFIX}" ;;
    *)       sed -n '2,/^{ /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
}; exit
