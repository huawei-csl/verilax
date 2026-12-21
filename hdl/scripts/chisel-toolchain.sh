#!/usr/bin/env bash
#
# The Chisel toolchain a vendored Chisel design elaborates with — installed,
# checked and put on PATH, at pinned versions, outside the repository.
#
#   hdl/scripts/chisel-toolchain.sh install     # download + verify everything below (idempotent)
#   hdl/scripts/chisel-toolchain.sh check       # refuse unless every pin is what is installed
#   hdl/scripts/chisel-toolchain.sh env         # shell assignments: eval "$(... env)"
#   hdl/scripts/chisel-toolchain.sh prefetch <mill-root>   # resolve Scala + Chisel into the cache
#   hdl/scripts/chisel-toolchain.sh where       # the prefix
#
# What it pins, and where each pin comes from (TODO #120a, Q-003 reading 2):
#
#   JDK      Temurin 21.0.12.1+1         Adoptium's release tarball, sha256 below
#   Mill     0.12.17                     mill-dist's assembly from Maven Central,
#                                        sha256 below; XiangShan's .mill-version
#   firtool  1.149.0                     CIRCT's firrtl-bin release tarball, sha256
#                                        below; what Chisel 7.13.0 was built against
#   Scala    2.13.17, Chisel 7.13.0      NOT downloaded here: XiangShan's build.mill
#                                        declares them and Mill resolves them through
#                                        coursier. `prefetch` does that into this
#                                        prefix's own coursier cache, and `check`
#                                        reads back what was resolved, so a build
#                                        that drifted is refused rather than run
#
# THE PREFIX IS HOST-LOCAL AND NOT IN GIT. ~1.3 GB of JDK, firtool and jars. It
# defaults to ${XDG_DATA_HOME:-~/.local/share}/verilax/chisel so every worktree
# of this repository shares one install; CHISEL_PREFIX overrides it. Nothing is
# ever written under the repository by this script.
#
# WHY firtool IS CHECKED BY VERSION, NOT FOUND BY NAME. This host has a firtool
# 1.75.0 on PATH (~/.local/bin, another core's toolchain). Q-003 records the
# trap: a XiangShan build pointed at that one compiles the core with the wrong
# compiler rather than failing. So `env` puts this prefix's firtool FIRST on
# PATH, the elaboration passes it explicitly with --firtool-binary-path, and
# `check` refuses any firtool whose --version is not exactly 1.149.0.
#
# WHY A PINNED JDK and not the host's /usr/bin/java: the host's is whatever apt
# last upgraded to. The elaboration is a JVM program; its memory behaviour
# (the RSS the flow records) is a property of the JVM, and a run must be
# reproducible on a host that has a different one.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

die()  { printf '\033[31m[chisel] error:\033[0m %s\n' "$*" >&2; exit 1; }
step() { printf '\033[36m[chisel]\033[0m %s\n' "$*" >&2; }

PREFIX="${CHISEL_PREFIX:-${XDG_DATA_HOME:-${HOME}/.local/share}/verilax/chisel}"

JDK_VERSION=21.0.12.1+1
JDK_URL=https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.12.1%2B1/OpenJDK21U-jdk_x64_linux_hotspot_21.0.12.1_1.tar.gz
JDK_SHA256=ce79869e1307ed8ee1e2baa86a412b1eb5b75d10a01006d788a6f968bcfaee94

MILL_VERSION=0.12.17
MILL_URL=https://repo1.maven.org/maven2/com/lihaoyi/mill-dist/0.12.17/mill-dist-0.12.17.exe
# The SHA-256 of the assembly whose SHA-1 is Maven Central's own .sha1
# (81ebe9417fc53b3bffca559226b2f0d4642444a4), so the pin still traces to it.
MILL_SHA256=dc6178be2ab620fa20ce25b056538f3963494b52accdd8c516d7c321ee6036ab

FIRTOOL_VERSION=1.149.0
FIRTOOL_URL=https://github.com/llvm/circt/releases/download/firtool-1.149.0/firrtl-bin-linux-x64.tar.gz
FIRTOOL_SHA256=3b32374cf3fe364698d02439766b95ec085072f57d68f90e6b83212b7afdf54c

SCALA_VERSION=2.13.17
CHISEL_VERSION=7.13.0

JDK_HOME="${PREFIX}/jdk-${JDK_VERSION}"
MILL_BIN="${PREFIX}/mill-${MILL_VERSION}/mill"
FIRTOOL_HOME="${PREFIX}/firtool-${FIRTOOL_VERSION}"
FIRTOOL_BIN="${FIRTOOL_HOME}/bin/firtool"
COURSIER_DIR="${PREFIX}/coursier"

# Every download is HTTPS only, redirects included, bounded in time, and checked
# against a pinned SHA-256 before anything uses it: a mismatch deletes the file
# and stops the install (fail closed), whether it was just fetched or left over.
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
    mkdir -p "${PREFIX}/dl" "${COURSIER_DIR}"
    if [ ! -x "${JDK_HOME}/bin/java" ]; then
        fetch "${JDK_URL}" "${PREFIX}/dl/jdk.tar.gz" "${JDK_SHA256}"
        rm -rf "${JDK_HOME}.tmp" && mkdir -p "${JDK_HOME}.tmp"
        tar -xzf "${PREFIX}/dl/jdk.tar.gz" -C "${JDK_HOME}.tmp" --strip-components=1
        mv "${JDK_HOME}.tmp" "${JDK_HOME}"
    fi
    if [ ! -x "${MILL_BIN}" ]; then
        mkdir -p "${MILL_BIN%/*}"
        fetch "${MILL_URL}" "${MILL_BIN}.tmp" "${MILL_SHA256}"
        chmod +x "${MILL_BIN}.tmp" && mv "${MILL_BIN}.tmp" "${MILL_BIN}"
    fi
    if [ ! -x "${FIRTOOL_BIN}" ]; then
        fetch "${FIRTOOL_URL}" "${PREFIX}/dl/firtool.tar.gz" "${FIRTOOL_SHA256}"
        rm -rf "${FIRTOOL_HOME}.tmp" && mkdir -p "${FIRTOOL_HOME}.tmp"
        tar -xzf "${PREFIX}/dl/firtool.tar.gz" -C "${FIRTOOL_HOME}.tmp" --strip-components=1
        mv "${FIRTOOL_HOME}.tmp" "${FIRTOOL_HOME}"
    fi
    rm -f "${PREFIX}/dl/"*.tar.gz
    step "installed under ${PREFIX}"
    cmd_check_tools
}

# The environment an elaboration runs in. JAVA_HOME and PATH lead with this
# prefix, so neither the host's java nor the host's firtool can answer first.
cmd_env() {
    cat <<EOF
export CHISEL_PREFIX='${PREFIX}'
export JAVA_HOME='${JDK_HOME}'
export COURSIER_CACHE='${COURSIER_DIR}'
export CHISEL_FIRTOOL_PATH='${FIRTOOL_HOME}/bin'
export FIRTOOL='${FIRTOOL_BIN}'
export MILL='${MILL_BIN}'
export PATH='${JDK_HOME}/bin:${FIRTOOL_HOME}/bin:${MILL_BIN%/*}':"\${PATH}"
EOF
}

cmd_check_tools() {
    [ -x "${JDK_HOME}/bin/java" ] || die "no JDK at ${JDK_HOME} — run: $0 install"
    [ -x "${MILL_BIN}" ]          || die "no Mill at ${MILL_BIN} — run: $0 install"
    [ -x "${FIRTOOL_BIN}" ]       || die "no firtool at ${FIRTOOL_BIN} — run: $0 install"
    local fv jv
    fv=$("${FIRTOOL_BIN}" --version 2>&1 | sed -n 's/.*CIRCT firtool-\([0-9.]*\).*/\1/p' | head -1)
    [ "${fv}" = "${FIRTOOL_VERSION}" ] || die "firtool at ${FIRTOOL_BIN} is '${fv:-unknown}', not ${FIRTOOL_VERSION}"
    jv=$("${JDK_HOME}/bin/java" -version 2>&1 | sed -n 's/.*Runtime Environment.*(build \([^)]*\)).*/\1/p' | head -1)
    case "${jv}" in "${JDK_VERSION}"*) ;; *) die "JDK is '${jv:-unknown}', not ${JDK_VERSION}" ;; esac
    [ "$(sha256sum "${MILL_BIN}" | cut -d' ' -f1)" = "${MILL_SHA256}" ] || die "Mill at ${MILL_BIN} is not the pinned ${MILL_VERSION}"
    printf 'jdk      %s  %s\nmill     %s  %s\nfirtool  %s  %s\n' \
        "${jv}" "${JDK_HOME}" "${MILL_VERSION}" "${MILL_BIN}" "${fv}" "${FIRTOOL_BIN}"
}

# Mill's resolution, read back. A build.mill at another pin could declare
# another Scala or Chisel; this is what notices before an elaboration measures it.
cmd_check_build() {
    local root=${1:?check needs the Mill workspace root for the Scala/Chisel pins}
    [ "$(cat "${root}/.mill-version" 2>/dev/null)" = "${MILL_VERSION}" ] \
        || die "${root}/.mill-version is not ${MILL_VERSION}"
    eval "$(cmd_env)"
    local sv cp
    sv=$(cd "${root}" && "${MILL_BIN}" --no-server --ticker false show xiangshan.scalaVersion 2>/dev/null | tr -d '"')
    [ "${sv}" = "${SCALA_VERSION}" ] || die "the build resolves Scala '${sv}', not ${SCALA_VERSION}"
    cp=$(cd "${root}" && "${MILL_BIN}" --no-server --ticker false show xiangshan.resolvedIvyDeps 2>/dev/null)
    grep -q "chisel_${SCALA_VERSION%.*}/${CHISEL_VERSION}/chisel_${SCALA_VERSION%.*}-${CHISEL_VERSION}.jar" <<<"${cp}" \
        || die "the build does not resolve chisel ${CHISEL_VERSION} for Scala ${SCALA_VERSION}"
    if grep -q "/chisel_${SCALA_VERSION%.*}/" <<<"${cp}"; then
        local others
        others=$(grep -o "chisel_${SCALA_VERSION%.*}-[0-9][^\"]*\.jar" <<<"${cp}" | grep -v -- "-${CHISEL_VERSION}.jar" || true)
        [ -z "${others}" ] || die "the build resolves a second chisel: ${others}"
    fi
    # And the firtool Chisel itself was released against: chisel3.BuildInfo
    # carries it, and it must be the one this prefix installed.
    local jar="${COURSIER_DIR}/https/repo1.maven.org/maven2/org/chipsalliance/chisel_${SCALA_VERSION%.*}/${CHISEL_VERSION}/chisel_${SCALA_VERSION%.*}-${CHISEL_VERSION}.jar"
    if [ -f "${jar}" ]; then
        # Read whole, then searched: `| grep -q` under pipefail fails on a match
        # when the writer is still writing (SIGPIPE).
        grep -qx "${FIRTOOL_VERSION}" <<<"$(unzip -p "${jar}" 'chisel3/BuildInfo$.class' | strings)" \
            || die "chisel ${CHISEL_VERSION}'s BuildInfo does not name firtool ${FIRTOOL_VERSION}"
    fi
    printf 'scala    %s\nchisel   %s  (built against firtool %s)\n' "${sv}" "${CHISEL_VERSION}" "${FIRTOOL_VERSION}"
}

cmd_prefetch() {
    local root=${1:?prefetch needs the Mill workspace root}
    eval "$(cmd_env)"
    step "resolving Scala ${SCALA_VERSION} + Chisel ${CHISEL_VERSION} into ${COURSIER_DIR}"
    (cd "${root}" && "${MILL_BIN}" --no-server --ticker false xiangshan.resolvedIvyDeps >/dev/null)
}

case "${1:-}" in
    install)  cmd_install ;;
    check)    cmd_check_tools; [ $# -lt 2 ] || cmd_check_build "$2" ;;
    env)      cmd_env ;;
    prefetch) shift; cmd_prefetch "$@" ;;
    where)    printf '%s\n' "${PREFIX}" ;;
    *)        sed -n '2,/^{ /p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
}; exit
