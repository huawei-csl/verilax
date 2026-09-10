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

## Auditing the whole repo

```sh
.githooks/scan-forbidden.sh --all      # every tracked file
git log -p | grep -inE -f <(sed -e 's/#.*//' -e '/^$/d' .githooks/forbidden-terms.local.txt)
```

The hook only guards new commits. A term already in history stays in history
until the history is rewritten.

## Notes

- Fails closed: with no term list present, commits are refused.
- Submodules are not scanned; they are separate repositories.
- `git commit --no-verify` bypasses both hooks.
