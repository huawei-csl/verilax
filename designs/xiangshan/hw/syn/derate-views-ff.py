#!/usr/bin/env python3
"""The FF (fast) liberty view of every XiangShan macro, derived from its TT one (D-0013).

    designs/xiangshan/hw/syn/derate-views-ff.py <work-dir>           # views/lib -> views/lib_ff
    designs/xiangshan/hw/syn/derate-views-ff.py <work-dir> --check   # exit 1 if lib_ff is not what this writes

The macro views under <work-dir>/views/lib/ are generated per run by
hw/syn/gen-sources.sh (FakeRAM2.0, D-0008) and are TT only (tt_1.0_25.0). The pnr
configs declare `CORNERS = tc bc` so that hold is read at the fast corner, and that
corner needs a view of every macro. FakeRAM2.0 characterises nothing, so the FF view
is derived, by the same derivation cva6-ara uses (its hw/syn/derate-fakeram-ff.py,
whose `derate()` this imports rather than copies, so the two designs cannot drift):
clk->q, output transition and setup x0.72, hold unchanged.

The output goes to views/lib_ff/, outside the views/lib/*.lib wildcard that
ADDITIONAL_LIBS, yosys and the single-corner LIB_FILES read. A file is written only
when its text changes, so a rerun touches nothing, and a view whose TT source is gone
is removed. gen-sources.sh runs this on every synth; run it by hand on a build root
whose views predate it (the configs refuse to run without it).
"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
CVA6_DERATE = HERE.parents[2] / "cva6-ara" / "hw" / "syn" / "derate-fakeram-ff.py"


def load_derate():
    spec = importlib.util.spec_from_file_location("derate_fakeram_ff", CVA6_DERATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def derive(text, name, mod):
    body = mod.derate(text, name)
    # derate() heads its output with cva6-ara's paths; state this design's instead.
    body = body.split("*/\n", 1)[1]
    return (f"/* FF view DERIVED from views/lib/{name}.lib by"
            f" designs/xiangshan/hw/syn/derate-views-ff.py:\n"
            f"   clk->q, output transition and setup x{mod.FF_OVER_TT}, hold unchanged"
            f" (D-0013).\n"
            f"   Not characterised. Do not edit; re-run the script. */\n") + body


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    check = "--check" in argv
    if len(args) != 1:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    views = pathlib.Path(args[0]) / "views"
    src_dir, dst_dir = views / "lib", views / "lib_ff"
    srcs = sorted(src_dir.glob("fakeram7_*.lib"))
    if not srcs:
        print(f"derate-views-ff: no macro views under {src_dir}", file=sys.stderr)
        return 1
    mod = load_derate()
    if not check:
        dst_dir.mkdir(exist_ok=True)
    bad, wrote = [], 0
    for src in srcs:
        want = derive(src.read_text(), src.stem, mod)
        dst = dst_dir / src.name
        have = dst.read_text() if dst.exists() else None
        if have == want:
            continue
        if check:
            bad.append(dst.name)
        else:
            dst.write_text(want)
            wrote += 1
    names = {s.name for s in srcs}
    for orphan in sorted(dst_dir.glob("*.lib")) if dst_dir.is_dir() else []:
        if orphan.name not in names:
            if check:
                bad.append(orphan.name)
            else:
                orphan.unlink()
    if bad:
        print("derate-views-ff: stale, missing or orphaned:", " ".join(bad), file=sys.stderr)
        return 1
    if not check:
        print(f"derate-views-ff: {len(srcs)} FF views under {dst_dir} ({wrote} rewritten)",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
