# Contributing to verilax

Thank you for your interest in contributing. Bug reports, questions and pull
requests are all welcome.

## Reporting a problem

Open a GitHub issue with:

- what you ran (the command, and the design if it is a flow run),
- what you expected and what happened (the stage verdict and the relevant lines
  of its log),
- your environment: OS, Python version, and the versions of the tools the stage
  uses (Verilator, Yosys, OpenROAD, KLayout, ...).

Please do not report security vulnerabilities in a public issue; use GitHub's
private vulnerability reporting for this repository instead.

## Making a change

1. Fork the repository and create a branch from `main`.
2. Set up the commit hooks once per clone (see [Publishing](README.md#publishing)):

   ```sh
   git config core.hooksPath .githooks
   cp .githooks/forbidden-terms.example.txt .githooks/forbidden-terms.local.txt
   ```

   The hooks also need [gitleaks](https://github.com/gitleaks/gitleaks) (every
   commit) and [trufflehog](https://github.com/trufflesecurity/trufflehog)
   (every push) on `PATH`; their release binaries are enough.

3. Make your change. Keep each pull request to one topic.
4. Run the gates (see [Gates](README.md#gates)); at least:

   ```sh
   python -m pytest scripts/tests
   scripts/harness.py check
   scripts/design.py check
   scripts/ndf.py --design <name> check   # for each design you touched
   ```

5. Open a pull request against `main` that says what changed and why.

A few rules specific to this repository:

- **A gap is reported, never skipped.** A stage that cannot do its job says so
  (`n/a`, `unserved`, MISSING, PARTIAL); a change must not turn a gap into a pass.
- **NDF trees** (`docs/ndf-harness/`, `designs/*/ndf/`): a clause edit lands with
  its entry in that tree's `NDF_changes.md` and, where it departs from a source,
  the `Q-*` or `D-*` that records why. [`designs/NDF.md`](designs/NDF.md) has the format.
- **Vendored code** (the submodules, `designs/cva6-ara/hw/ara-patches/`,
  `designs/xiangshan/fw/coremark/coremark/`) is not edited by hand. Changes to it
  go upstream, or into a patch applied at build time.
- **The MemPool trees** (`designs/mempool/`, `designs/mempool-pulp/`) are
  clean-room: they are written from the published paper only. Do not contribute
  to them anything taken from the MemPool reference implementation.

## License

By contributing, you agree that your contributions are licensed under the
[Clear BSD License](LICENSE) that covers this repository. Material from another
project keeps its own license and must be listed in
[`THIRD_PARTY_LICENSES`](THIRD_PARTY_LICENSES).
