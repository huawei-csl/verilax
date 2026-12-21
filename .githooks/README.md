# Git hooks

`pre-commit` and `commit-msg` scan for terms that must not appear in this
public repository. `pre-commit` checks the staged file contents and paths;
`commit-msg` checks the commit message. Both then run `public_checks.py`, and
`pre-push` runs it over what a push would publish:

| check | what it refuses | why it is here |
|---|---|---|
| `private-path` | `TODO.md`, `PROBLEMS.md`, the private half, `designs/*/chat/`, the term list, `local.env`, `cluster.env` | all gitignored; this guards `git add -f` and a loosened `.gitignore` |
| `symlink` | a link to an absolute path or out of the tree | dead for every other clone, and names the host's layout |
| `submodule-url` | a `.gitmodules` URL that is not `https://github.com/…` | an Overleaf URL once published a private project id and broke `--recurse-submodules` |
| `home-path` | `/home/<user>/`, `/storage/users/<user>`, `~<user>/` | user names and cluster storage reached scripts and test fixtures |
| `private-ip` | 10/8, 172.16/12, 192.168/16 addresses | hosts on the internal network |
| `email` | an e-mail address (`…-by:` trailers in a message excepted) | personal data |
| `session-id` | `session` + 8 hex digits; a UUID in a message | agent session ids are private process; provenance names a commit instead |
| `third-party` | a new file with a non-Huawei copyright or SPDX header whose path `THIRD_PARTY_LICENSES` does not list (unless the same commit edits it) | third-party code once arrived with no notice |
| `secrets` | gitleaks (staged change; pushed history) and trufflehog (pushed history, `--no-verification`, so nothing is sent anywhere) | |
| `push-ref` | anything but `main` pushed to `huawei-csl/verilax` | the public repository carries `main` only |

Only added lines are checked on commit, so an old line never blocks an unrelated
change. A push checks every commit the remote lacks — after a history rewrite,
all of them. A remote named in `git config --add verilax.privateRemote <name>`
(an internal mirror) is not checked. A hit that a person has decided may be
published passes with `PUBLIC_CHECKS_SKIP=<check>[,<check>]`; `--no-verify` is
never the way, since it skips the secret scan and the term list as well.

`commit-msg` also refuses a staged change to a design ledger's DRC count
(`drc_own`, `drc_library` in `designs/*/RESULTS.tsv`) unless a paragraph of the
message gives `<old> → <new>` and a reason, e.g. `rv32i drc_own 917 → 794: the
re-route at <commit> cleared the M2 spacing hits` (`scripts/results_ledger.py
moves`). A row added where none was is a first measurement and passes.

`commit-msg` also runs `subject-length.sh`, which **warns and never refuses**
when the subject — the first line that is not a comment or blank — is over 100
characters (`SUBJECT_MAX` changes the limit). A subject is what `git log
--oneline` shows: say what changed there, and put the measurements, the
reasons and the evidence in the body.

### The scanners

gitleaks and trufflehog must be on `PATH`; without them the hooks fail closed.
Download the release binaries, check them against the release's checksum
file, and put them in `~/.local/bin`:

```sh
v=8.30.1; curl -fsSLO https://github.com/gitleaks/gitleaks/releases/download/v$v/gitleaks_${v}_linux_x64.tar.gz
curl -fsSLO https://github.com/gitleaks/gitleaks/releases/download/v$v/gitleaks_${v}_checksums.txt
grep " gitleaks_${v}_linux_x64.tar.gz$" gitleaks_${v}_checksums.txt | sha256sum -c -
tar -xzf gitleaks_${v}_linux_x64.tar.gz gitleaks && install -m 755 gitleaks ~/.local/bin/
# trufflehog: the same, from trufflesecurity/trufflehog (trufflehog_<v>_linux_amd64.tar.gz)
```

## Setup (once per clone)

```sh
git config core.hooksPath .githooks
cp .githooks/forbidden-terms.example.txt .githooks/forbidden-terms.local.txt
$EDITOR .githooks/forbidden-terms.local.txt
```

Hooks are per-clone config, so every collaborator must run this. The term list
is not tracked, so it has to be shared out of band.

## Protecting a vendored submodule (once per clone, per submodule)

```sh
.githooks/protect-submodule.sh                  # every initialised submodule
.githooks/protect-submodule.sh designs/cva6-ara/hw/ara
```

A vendored submodule's working tree is modified on purpose — `designs/cva6-ara`
applies a patch set to Ara — and that diff must stay a patch: a commit inside
the submodule forks somebody else's repository into a state no rebase carries.
The script disables pushing (a push URL with no transport) and installs a
`pre-commit` hook in the submodule's own git directory that refuses. Fetch is
left working, because moving a pin needs it. Both are per-clone, like
`core.hooksPath` above, and neither survives a fresh clone —
[`designs/cva6-ara/hw/README.md`](../designs/cva6-ara/hw/README.md) carries the
procedure for moving a pin.

## Auditing the whole repo

```sh
.githooks/scan-forbidden.sh --all             # every tracked file
.githooks/scan-forbidden.sh --range main      # every commit: paths, added lines, messages
.githooks/public_checks.py range main         # the checks above, gitleaks and trufflehog
```

A commit hook only guards new commits; `pre-push` is what reads the history.
A term already in history stays in history until the history is rewritten.

## Notes

- Fails closed: with no term list present, commits are refused. A contributor
  with no terms of their own copies the template unchanged; its placeholders
  match nothing, so every scan passes.
- Submodules are not scanned; they are separate repositories.
- `git commit --no-verify` bypasses every hook, the secret scan included.
  `pre-push` still reads what such a commit added, unless the push is
  `--no-verify` too.
