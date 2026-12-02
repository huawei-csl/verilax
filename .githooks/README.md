# Git hooks

`pre-commit` and `commit-msg` scan for terms that must not appear in this
public repository. `pre-commit` checks the staged file contents and paths;
`commit-msg` checks the commit message.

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
.githooks/scan-forbidden.sh --all      # every tracked file
git log -p | grep -inE -f <(sed -e 's/#.*//' -e '/^$/d' .githooks/forbidden-terms.local.txt)
```

The hook only guards new commits. A term already in history stays in history
until the history is rewritten.

## Notes

- Fails closed: with no term list present, commits are refused. A contributor
  with no terms of their own copies the template unchanged; its placeholders
  match nothing, so every scan passes.
- Submodules are not scanned; they are separate repositories.
- `git commit --no-verify` bypasses both hooks.
