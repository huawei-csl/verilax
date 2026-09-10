#!/usr/bin/env bash
# Scan content that is about to become public for forbidden terms.
#
# Modes:
#   --staged        scan the staged tree (file contents + paths)
#   --file <path>   scan one file's contents (used by commit-msg)
#   --all           scan every tracked file (audit before going public)
#
# The term list is deliberately NOT tracked by git: publishing the list of
# words you are hiding defeats the purpose. See forbidden-terms.example.txt.
set -uo pipefail

hook_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
terms_file="${FORBIDDEN_TERMS_FILE:-$hook_dir/forbidden-terms.local.txt}"

if [ ! -f "$terms_file" ]; then
  cat >&2 <<MSG
forbidden-term scan: no term list found at
  $terms_file

This repo is meant to be published, so the hook fails closed rather than
letting an unscanned commit through. To set it up:

  cp .githooks/forbidden-terms.example.txt .githooks/forbidden-terms.local.txt
  \$EDITOR .githooks/forbidden-terms.local.txt   # add the real terms

Set FORBIDDEN_TERMS_FILE to use a list from elsewhere.
MSG
  exit 1
fi

# One extended regex per line; '#' starts a comment.
pattern=$(sed -e 's/#.*//' -e 's/[[:space:]]*$//' "$terms_file" | grep -v '^$' | paste -sd '|' -)
if [ -z "$pattern" ]; then
  echo "forbidden-term scan: term list is empty, nothing to check" >&2
  exit 1
fi

hits=0

report() {
  if [ "$hits" -eq 0 ]; then
    echo "" >&2
    echo "BLOCKED: forbidden term(s) found in content headed for a public repo." >&2
    echo "" >&2
  fi
  hits=$((hits + 1))
  printf '  %s\n' "$1" >&2
}

scan_names() {
  # $1: newline-separated paths
  [ -z "$1" ] && return 0
  while IFS= read -r path; do
    [ -z "$path" ] && continue
    if printf '%s' "$path" | grep -qiE -- "$pattern"; then
      report "path: $path"
    fi
  done <<< "$1"
}

case "${1:---staged}" in
  --staged)
    names=$(git diff --cached --name-only --diff-filter=ACMR)
    scan_names "$names"
    # -I skips binaries; scans staged blob contents, not the worktree.
    while IFS= read -r line; do
      [ -n "$line" ] && report "$line"
    done < <(git grep -I -n -i -E --cached -e "$pattern" -- . 2>/dev/null)
    ;;
  --file)
    target="${2:?--file needs a path}"
    while IFS= read -r line; do
      [ -n "$line" ] && report "commit message:$line"
    done < <(grep -I -n -i -E -- "$pattern" "$target" 2>/dev/null)
    ;;
  --all)
    scan_names "$(git ls-files)"
    while IFS= read -r line; do
      [ -n "$line" ] && report "$line"
    done < <(git grep -I -n -i -E -e "$pattern" -- . 2>/dev/null)
    ;;
  *)
    echo "usage: scan-forbidden.sh [--staged|--all|--file <path>]" >&2
    exit 2
    ;;
esac

if [ "$hits" -gt 0 ]; then
  cat >&2 <<MSG

$hits match(es). Remove or reword the content, then commit again.
Submodule contents are not scanned: they live in their own repos.
If a match is a genuine false positive, override with:
  git commit --no-verify
MSG
  exit 1
fi
exit 0
