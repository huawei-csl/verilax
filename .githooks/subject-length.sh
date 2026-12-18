#!/usr/bin/env bash
# subject-length.sh <message-file | ->  — warn when a commit subject is too long.
#
# A subject is what `git log --oneline` shows; past SUBJECT_MAX characters
# (default 100) it stops scanning and has become a report, which belongs in the
# body. This only warns: it always exits 0, so it never blocks a commit.
# commit-msg runs it on every commit here; verilax-private's link-private.sh
# runs it on its own commit messages ("-" reads the message from stdin).
set -uo pipefail
max=${SUBJECT_MAX:-100}
src=${1:--}
[ "$src" = - ] && src=/dev/stdin
# The subject: the first line that is neither a comment nor blank, as git takes it.
subject=$(grep -v '^#' "$src" 2>/dev/null | grep -m1 -v '^[[:space:]]*$') || exit 0
# Count characters, not bytes: subjects here carry em dashes and arrows.
n=$(printf '%s' "$subject" | LC_ALL=C.UTF-8 wc -m)
if [ "$n" -gt "$max" ]; then
  {
    echo "warning: the commit subject is $n characters (soft limit $max)."
    echo "  It no longer scans in 'git log --oneline'; keep the subject to what changed"
    echo "  and move the detail into the body. Committed anyway."
  } >&2
fi
exit 0
