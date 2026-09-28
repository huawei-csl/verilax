"""Makes this directory a package, which is the whole of what this file is for.

The canonical shape fixes the surface test's filename:
`scripts/design.py` derives `designs/<name>/tests/test_ndf_surface.py` from the
manifest's `tests:`, and `design-consistency.py`'s `surface-test` rule fails a
design that puts it anywhere else. So the day a *second* design grew a surface
map, two files in this repository had the same basename — and pytest's default
`prepend` import mode derives a test module's name from its basename alone,
refuses the duplicate, and aborts collection for both.

An `__init__.py` here moves the module name to `tests.test_ndf_surface`, which
`designs/fir/tests/` — no package, so `test_ndf_surface` — does not collide with.
The alternatives were worse: renaming the file diverges from the canonical shape,
and switching the whole repository to `--import-mode=importlib` changes how every
other design's suite is imported, including a nested clone's.

Nothing imports from this package. If a future design adds a third surface map,
it needs this file too, and at that point making every `designs/*/tests/` a
package is the tidier answer than three copies of this note.
"""
