#!/usr/bin/env bash
# protect-submodule.sh — make a vendored submodule read-only to this clone.
#
# A submodule here is somebody else's repository, pinned. We change its working
# tree (designs/cva6-ara/hw/ara-patches/apply.sh does, deliberately) and we must
# never commit that change or push it: the diff is the patch set's output, the
# patch set is the thing under review, and a commit inside the submodule turns a
# reviewable patch into an unreviewable fork nobody upstream can take.
#
# So when upstream moves, the pin moves and the PATCHES are rebased — conflicts
# are resolved by editing a patch or writing a new one, never by committing the
# merge inside the submodule. `../designs/cva6-ara/hw/README.md` has that
# procedure.
#
# Two locks, because `git commit` and `git push` fail in different places:
#
#   push    the push URL is set to a value with no transport, so a push cannot
#           reach a remote even with an explicit refspec. Fetch still works, on
#           purpose: moving the pin needs it.
#   commit  a `pre-commit` hook in the submodule's own git directory refuses.
#           Hooks are per-clone and live in `.git/modules/<path>/hooks/`, which
#           no clone or `submodule update` writes, so this is run once per
#           clone — the same shape as `git config core.hooksPath .githooks`
#           for this repository's own hooks (see README.md here).
#
# Neither lock is a security boundary. `--no-verify` skips the hook and a remote
# can be named explicitly; they are there to stop the mistake, not an attacker.
#
# Usage:  .githooks/protect-submodule.sh [<path> ...]
#         With no argument, every initialised submodule this repository has.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO}"

say()  { printf '\033[36m[protect]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[protect] %s\033[0m\n' "$*"; }

paths=("$@")
if [ ${#paths[@]} -eq 0 ]; then
    # `submodule status` prefixes an uninitialised entry with `-`; those have no
    # git directory to protect and are skipped rather than reported as failures.
    mapfile -t paths < <(git submodule status --recursive=0 2>/dev/null |
                         awk '$0 !~ /^-/ {print $2}')
fi

[ ${#paths[@]} -gt 0 ] || { warn "no initialised submodule to protect"; exit 0; }

for path in "${paths[@]}"; do
    if [ ! -e "${path}/.git" ]; then
        warn "${path}: not an initialised submodule — skipped"
        continue
    fi

    # A transport-less push URL. Git accepts it as a URL and every push fails at
    # the transport rather than at the remote, which keeps the error local and
    # readable: "Unable to find remote helper for 'protected'".
    git -C "${path}" remote set-url --push origin "protected://no-push/${path}"

    hooks="$(git -C "${path}" rev-parse --git-path hooks)"
    hooks="$(cd "${path}" && cd "${hooks}" 2>/dev/null && pwd || true)"
    if [ -z "${hooks}" ]; then
        hooks="$(cd "${path}" && git rev-parse --absolute-git-dir)/hooks"
        mkdir -p "${hooks}"
    fi

    cat > "${hooks}/pre-commit" <<'HOOK'
#!/usr/bin/env bash
# Installed by .githooks/protect-submodule.sh in the superproject.
#
# This is a vendored submodule, pinned by the superproject. Its working tree is
# modified on purpose by that design's apply.sh, and that diff must stay a
# PATCH: committing it here forks somebody else's repository into a state no
# rebase can carry and no upstream can take.
#
# To change what this tree contains, change the patch set:
#   designs/<design>/hw/ara-patches/       the patches and their apply scripts
#   designs/<design>/hw/README.md          the rebase-and-reconcile procedure
#
# To move the pin: fetch here, check out the new commit, re-run apply.sh,
# resolve fallout by editing or adding a patch, then commit the GITLINK in the
# superproject.
printf '\033[31mrefusing to commit inside a vendored submodule.\033[0m\n' >&2
printf 'Its working-tree diff belongs in a patch under the design'"'"'s hw/ara-patches/.\n' >&2
printf 'See designs/*/hw/README.md. Override with --no-verify only if you know\n' >&2
printf 'why this hook exists and why it does not apply.\n' >&2
exit 1
HOOK
    chmod +x "${hooks}/pre-commit"
    say "${path}: push disabled, commits refused ($(git -C "${path}" rev-parse --short HEAD))"
done
