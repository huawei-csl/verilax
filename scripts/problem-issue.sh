#!/usr/bin/env bash
# problem-issue.sh — open a GitHub issue for a major blocker recorded in PROBLEMS.md.
#
#   scripts/problem-issue.sh P-NNNN [--dry-run]
#
# Issue text never passes through the commit hooks, so this scans the title and
# body with the forbidden-term list before anything leaves the machine. Run it
# after the entry has landed, from the main checkout (reading is fine there): a
# worktree commit changes its id when `wt.sh land` rebases it, so only a commit
# on main is worth citing.
# Prints the issue as GH-<n>, the form PROBLEMS.md records it in.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

id=${1:?usage: problem-issue.sh P-NNNN [--dry-run]}
dry=${2:-}
root=$(git rev-parse --show-toplevel)
cd "$root"

# The entry: from its heading up to the next heading of the same level or above.
entry=$(awk -v id="$id" '
  /^### / { on = (index($0, "### " id " ") == 1) }
  /^## /  { on = 0 }
  on' PROBLEMS.md)
[ -n "$entry" ] || { echo "problem-issue: no entry $id in PROBLEMS.md" >&2; exit 1; }

# PROBLEMS.md is a link into the private half (verilax-private/); the entry
# must be committed there, so the issue cites a record that exists.
priv=$(dirname "$(readlink -f PROBLEMS.md)")
if [ "$(git branch --show-current)" != main ] || ! git -C "$priv" diff --quiet HEAD -- PROBLEMS.md; then
  echo "problem-issue: commit $id in the private half first (verilax-private/link-private.sh commit) and run this from the main checkout" >&2
  exit 1
fi
if gh issue list --state all --search "\"$id\" in:title" --json number --jq '.[].number' | grep -q .; then
  echo "problem-issue: an issue for $id already exists:" >&2
  gh issue list --state all --search "\"$id\" in:title" >&2
  exit 1
fi

title=$(head -n1 <<<"$entry" | sed 's/^### //')
commit=$(git rev-parse --short HEAD)
body=$(printf '%s\n\n---\nRecorded as %s in the project problem log, seen on `main` at `%s`. Keep the two in step: resolve the entry there and close this issue citing the fixing commit.\n' \
  "$(tail -n +2 <<<"$entry")" "$id" "$commit")

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
printf '%s\n%s\n' "$title" "$body" >"$tmp"
"$root/.githooks/scan-forbidden.sh" --file "$tmp" || {
  echo "problem-issue: forbidden term in $id; reword the entry, commit, retry" >&2
  exit 1
}

if [ "$dry" = --dry-run ]; then
  printf '%s\n\n%s\n' "$title" "$body"
  exit 0
fi

gh label list --json name --jq '.[].name' | grep -qx blocker ||
  gh label create blocker --color b60205 --description "Major blocker recorded in PROBLEMS.md" >/dev/null
url=$(gh issue create --title "$title" --body "$body" --label blocker)
echo "GH-${url##*/}  $url"
}; exit
