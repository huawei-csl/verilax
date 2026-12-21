#!/usr/bin/env bash
# problem-issue.sh — open a GitHub issue for a major blocker recorded in PROBLEMS.md.
#
#   scripts/problem-issue.sh P-NNNN [--dry-run] [--body-file <file>]
#
# Issue text never passes through the commit hooks, so this runs the same two
# checks on the title and body before anything leaves the machine: the
# forbidden-term list, and .githooks/public_checks.py (session ids, home paths,
# addresses). An entry is written for the private log and usually names the
# session that found the problem, so the `Opened:` line loses its "who, which
# session" tail here, and an entry that still fails is refused: write the
# issue's public text to a file and pass it with --body-file. The first three
# issues were filed before the second check and had to be filed again
# (2026-12-02). An issue's edit history keeps what an edit removes, so the text
# has to be right when it is filed. Run it
# after the entry has landed, from the main checkout (reading is fine there): a
# worktree commit changes its id when `wt.sh land` rebases it, so only a commit
# on main is worth citing.
# Prints the issue as GH-<n>, the form PROBLEMS.md records it in.
{   # Bash parses this whole group before it runs a line of it, and `}; exit` at
    # the bottom is the last thing it reads from this file, so an edit saved while
    # this runs cannot splice into it (TODO #113a, scripts/tests/test_parse_whole.py).

set -euo pipefail

usage='usage: problem-issue.sh P-NNNN [--dry-run] [--body-file <file>]'
id=${1:?$usage}
shift
dry='' body_file=''
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)   dry=--dry-run; shift ;;
    --body-file) body_file=${2:?$usage}; shift 2 ;;
    *) echo "$usage" >&2; exit 2 ;;
  esac
done
[ -z "$body_file" ] || [ -f "$body_file" ] || { echo "problem-issue: no file $body_file" >&2; exit 1; }
[ -z "$body_file" ] || body_file=$(readlink -f "$body_file")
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
if [ -n "$(gh issue list --state all --search "\"$id\" in:title" --json number --jq '.[].number')" ]; then
  echo "problem-issue: an issue for $id already exists:" >&2
  gh issue list --state all --search "\"$id\" in:title" >&2
  exit 1
fi

title=$(head -n1 <<<"$entry" | sed 's/^### //')
commit=$(git rev-parse --short HEAD)
if [ -n "$body_file" ]; then
  text=$(cat "$body_file")
else
  # `- **Opened:** <when> at `<sha>` — <who>, session <id>`: the tail is the private log's.
  text=$(tail -n +2 <<<"$entry" | sed -E '/^- \*\*Opened:\*\*/ s/ — [^—]*session[^—]*$//')
fi
body=$(printf '%s\n\n---\nRecorded as %s in the project problem log, seen on `main` at `%s`. Keep the two in step: resolve the entry there and close this issue citing the fixing commit.\n' \
  "$text" "$id" "$commit")

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
printf '%s\n%s\n' "$title" "$body" >"$tmp"
"$root/.githooks/scan-forbidden.sh" --file "$tmp" || {
  echo "problem-issue: forbidden term in $id; reword the entry, commit, retry" >&2
  exit 1
}
python3 "$root/.githooks/public_checks.py" message "$tmp" || {
  echo "problem-issue: $id's text names something a public issue must not (above)." >&2
  echo "  Write the issue's text without it to a file and pass --body-file <file>." >&2
  exit 1
}

if [ "$dry" = --dry-run ]; then
  printf '%s\n\n%s\n' "$title" "$body"
  exit 0
fi

grep -qx blocker <<<"$(gh label list --json name --jq '.[].name')" ||
  gh label create blocker --color b60205 --description "Major blocker recorded in PROBLEMS.md" >/dev/null
url=$(gh issue create --title "$title" --body "$body" --label blocker)
echo "GH-${url##*/}  $url"
}; exit
