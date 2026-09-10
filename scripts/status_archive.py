#!/usr/bin/env python3
"""Keep the newest status report per design in `reports/status/`; archive the rest.

    scripts/status_archive.py                 # archive, and say what moved
    scripts/status_archive.py --dry-run       # say what would move, move nothing

`scripts/flow.sh` writes one report per run, and a run is cheap to repeat: sixteen
of them accumulated in `reports/status/` inside two weeks, forty-five loose files
deep, and the current state of each design was somewhere in the middle of it. This
keeps the directory answering the question a reader actually brings to it -- *where
does this design stand now* -- by leaving exactly one report per design at the top
and moving every older run into `archive/`.

Nothing is deleted. An archived run keeps all three of its parts (`<name>.md`,
`<name>.html` and its collected-artifact directory) and stays openable.

Two things it deliberately does NOT do:

* **`patches/` does not move.** Every report names its patch by the fixed
  repo-relative path `reports/status/patches/<id>.patch`, in prose and in its
  "Reproducing this run" block. Moving the pool would break that line in every
  archived report, which is the one line that makes a dirty run reproducible at
  all. The pool is content-addressed and already tidy; the mess was never there.
* **It does not rewrite the archived files.** A report is evidence, and evidence
  that gets edited on its way into the archive is worth less than evidence that
  does not. The one relative link a report carries out of its own directory is
  `../report.html`, which resolves one level short from `archive/`, so
  `reports/status/` gets a `report.html` symlink to bridge it and the archived
  files stay byte-identical to what the run produced.

The design a report belongs to comes from the report itself -- its `Design:`
author line, or its title -- and not from the filename. A report old enough to
carry neither still names its design in the title, which is why the title is
the fallback and the filename is not parsed at all.

ONE PER DESIGN *AND CLOCK*. `flow.sh --clock-ns 10` measures the same design at a
clock it is not for, and pnr.sh keeps that run's evidence in a variant directory
of its own precisely so the target run's survives it. Archiving on the design
alone would undo that at the last step: whichever of the two finished last would
be the only one left at the top, and "where does this design stand" would answer
with a 10 ns exploration. So the key is the design plus the variant its `Clock:`
author line names -- a target run and each exploration keep a slot, and a re-run
of either still replaces only itself.
"""
from __future__ import annotations

import argparse
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

DESIGN_AUTHOR = re.compile(r'^\s*-\s*"Design:\s*(\S+)', re.M)
# A report that names no design in either place. It still gets a slot of its
# own rather than being folded into some design's -- one report per design is
# the rule, and a report whose design cannot be read is not evidence about any
# particular one.
UNKNOWN_DESIGN = "unknown"
# flow_report.py writes this line only for a run that was NOT at the design's own
# clock, so its absence is the answer for every report ever written before the
# flag existed: base.
VARIANT_AUTHOR = re.compile(r'^\s*-\s*"Clock:[^"]*\((?P<v>[A-Za-z0-9_]+)\)', re.M)
DESIGN_TITLE = re.compile(r'^title:\s*"(.+?)\s+—\s+Flow Status', re.M)
RUN_DATE = re.compile(r'^date:\s*"([^"]*)"', re.M)


class Run:
    """One report: its name, the design it measured, when it ran, and its parts."""

    def __init__(self, out_dir: Path, name: str):
        self.name = name
        self.md = out_dir / f"{name}.md"
        self.html = out_dir / f"{name}.html"
        self.dir = out_dir / name
        head = ""
        if self.md.is_file():
            # The frontmatter is the first thing in the file; reading 2 kB of it
            # is enough and keeps this cheap on a directory of 50 reports.
            head = self.md.read_text(errors="replace")[:2048]
        m = DESIGN_AUTHOR.search(head) or DESIGN_TITLE.search(head)
        self.design = m.group(1) if m else UNKNOWN_DESIGN
        v = VARIANT_AUTHOR.search(head)
        self.variant = v.group("v") if v else "base"
        self.when = self._when(head)

    @property
    def key(self) -> tuple[str, str]:
        """What this run is the current answer FOR -- see the module docstring."""
        return (self.design, self.variant)

    @property
    def label(self) -> str:
        return self.design if self.variant == "base" else f"{self.design}@{self.variant}"

    def _when(self, head: str) -> datetime:
        m = RUN_DATE.search(head)
        if m:
            try:
                return datetime.strptime(m.group(1).replace(" UTC", "").strip(),
                                         "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            except ValueError:
                pass
        # No parseable date: fall back to the newest mtime among this run's parts,
        # which is a worse answer than the run's own timestamp and still an answer.
        times = [p.stat().st_mtime for p in self.parts() if p.exists()]
        return datetime.fromtimestamp(max(times) if times else 0, timezone.utc)

    def parts(self) -> list[Path]:
        return [p for p in (self.md, self.html, self.dir) if p.exists()]


def discover(out_dir: Path) -> list[Run]:
    names = set()
    for p in out_dir.iterdir():
        if p.name in ("patches", "archive") or not p.name.startswith("status_"):
            continue
        # `.stem`, not a fixed-width strip: `.html` is five characters and `.md`
        # is three, and taking three off both invents a run called `<name>.h`
        # for every report in the directory.
        names.add(p.stem if p.suffix in (".md", ".html") else p.name)
    return sorted((Run(out_dir, n) for n in names), key=lambda r: r.when, reverse=True)


def plan(runs: list[Run]) -> tuple[dict[tuple[str, str], Run], list[Run]]:
    """(newest per design and clock, everything else). Ties break on name, so it is stable."""
    keep: dict[tuple[str, str], Run] = {}
    for r in sorted(runs, key=lambda r: (r.when, r.name)):
        keep[r.key] = r                         # last write wins = newest
    kept = {r.name for r in keep.values()}
    return keep, [r for r in runs if r.name not in kept]


def link_back(out_dir: Path, dry: bool) -> None:
    """Keep `../report.html` working for a report that moved down a level.

    A report links to the repository review as `../report.html`, which resolves to
    `reports/report.html` from `reports/status/` and to `reports/status/report.html`
    from `reports/status/archive/`. The bridge therefore belongs at the SECOND of
    those -- `..` from inside the archive is this directory, not the archive itself.
    """
    review = out_dir.parent / "report.html"
    link = out_dir / "report.html"
    if link.exists() or link.is_symlink() or not review.is_file():
        return
    print(f"  link   {link} -> ../report.html   (so archived reports keep theirs)")
    if not dry:
        link.symlink_to(Path("..") / "report.html")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out-dir", type=Path, default=Path("reports/status"))
    ap.add_argument("--dry-run", action="store_true")
    # flow.sh runs this after every report and the common case is "one run
    # moved". Listing what stayed as well, every time, is three lines of noise
    # at the end of a flow that already printed a summary.
    ap.add_argument("--quiet", action="store_true",
                    help="print only what moved, and only if something did")
    args = ap.parse_args()

    out_dir: Path = args.out_dir
    if not out_dir.is_dir():
        print(f"[status-archive] no {out_dir} — nothing to do")
        return 0

    runs = discover(out_dir)
    if not runs:
        print(f"[status-archive] no reports in {out_dir}")
        return 0
    keep, old = plan(runs)
    archive = out_dir / "archive"

    for k in sorted(keep):
        r = keep[k]
        if not args.quiet:
            print(f"  keep   {r.label:<22} {r.name}  ({r.when:%Y-%m-%d %H:%M} UTC)")
    # Before the early return: the bridge serves reports that are ALREADY archived,
    # so a run that has nothing new to move still has to be able to repair it.
    if old or archive.is_dir():
        link_back(out_dir, args.dry_run)
    if not old:
        if not args.quiet:
            print(f"[status-archive] {len(runs)} report(s), one per design and clock "
                  "already — nothing to archive")
        return 0

    if not args.dry_run:
        archive.mkdir(exist_ok=True)

    moved = 0
    for r in old:
        for p in r.parts():
            dest = archive / p.name
            if dest.exists() or dest.is_symlink():
                # The same run archived twice: the copy already there is the same
                # evidence under the same name, so this replaces it rather than
                # failing and leaving the directory half-tidied.
                if not args.dry_run:
                    shutil.rmtree(dest) if dest.is_dir() else dest.unlink()
            if not args.dry_run:
                shutil.move(str(p), str(dest))
            moved += 1
        if not args.quiet:
            print(f"  {'would move' if args.dry_run else 'archive'}"
                  f"   {r.label:<22} {r.name}  ({r.when:%Y-%m-%d %H:%M} UTC)")

    verb = "would archive" if args.dry_run else "archived"
    print(f"[status-archive] {verb} {len(old)} run(s), {moved} path(s) -> "
          f"{archive}; kept {len(keep)} (one per design and clock). patches/ untouched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
