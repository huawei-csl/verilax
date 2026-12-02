#!/usr/bin/env bash
# Regenerate histeq_pipeline.c and .h from histeq_gen.cpp with Halide 18
# (D-0029: built from source; HALIDE_DIR names its install prefix, the
# directory holding include/Halide.h and lib/libHalide.so).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
H=${HALIDE_DIR:?set HALIDE_DIR to the Halide 18 install prefix (D-0029)}
[ -f "$H/include/Halide.h" ] || { echo "gen.sh: no include/Halide.h under HALIDE_DIR=$H" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
g++ -std=c++17 -O1 "$here/histeq_gen.cpp" -I"$H/include" -L"$H/lib" -lHalide -Wl,-rpath,"$H/lib" -o "$tmp/gen"
cd "$here" && "$tmp/gen" histeq_pipeline
