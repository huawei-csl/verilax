#!/usr/bin/env bash
# Fetch the published archive of the MIT CSAIL H.264 decoder, check it against
# the pinned digest, and unpack it under this design's build root.
#
# The Bluespec sources are vendored beside this script; this is for what is not
# — the sample streams and the reference decoder in the archive's test/ — and
# for checking the vendored copy against its origin (--check).
#
#   designs/h264/hw/fetch-upstream.sh            # fetch, verify, unpack
#   designs/h264/hw/fetch-upstream.sh --check    # also diff release/ against the vendored copy
#
# Nothing fetched is executed by this script.
set -euo pipefail

URL="https://csg.csail.mit.edu/oshd/h264.tgz"
SHA256="3ee753648026ef96302de113833d4c13b82da8f5f455f4785f89d6320e4c6d63"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
OUT="${REPO}/designs/h264/build/upstream"
CHECK=0
[ "${1:-}" = "--check" ] && CHECK=1

mkdir -p "${OUT}"
TGZ="${OUT}/h264.tgz"
if [ ! -f "${TGZ}" ] || ! echo "${SHA256}  ${TGZ}" | sha256sum -c --status; then
  curl --proto '=https' --tlsv1.2 --fail --location --max-time 600 -o "${TGZ}.part" "${URL}"
  echo "${SHA256}  ${TGZ}.part" | sha256sum -c --status || {
    echo "fetch-upstream: digest mismatch — the published archive is not the pinned one" >&2
    rm -f "${TGZ}.part"
    exit 1
  }
  mv "${TGZ}.part" "${TGZ}"
fi

# Refuse an archive member that would land outside ${OUT}/h264. The listing is
# read whole first: `tar | grep -q` under pipefail fails exactly when grep finds
# one and tar is still listing (SIGPIPE), and the archive was then let through.
members=$(tar tzf "${TGZ}")
if grep -Eq '(^/|(^|/)\.\.(/|$))' <<<"${members}" || grep -vq '^h264/' <<<"${members}"; then
  echo "fetch-upstream: archive holds a path outside h264/" >&2
  exit 1
fi
rm -rf "${OUT:?}/h264"
tar xzf "${TGZ}" -C "${OUT}" --no-same-owner
echo "fetch-upstream: ${OUT}/h264 (verified ${SHA256})"

if [ "${CHECK}" = 1 ]; then
  diff -r -x '#*#' "${OUT}/h264/release" "${HERE}/upstream/release"
  diff "${OUT}/h264/readme.txt" "${HERE}/upstream/readme.txt"
  echo "fetch-upstream: the vendored copy matches the archive"
fi
