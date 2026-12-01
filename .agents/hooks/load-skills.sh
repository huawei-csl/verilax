#!/usr/bin/env bash
# SessionStart / SubagentStart hook: load project skills into every agent.
#
#   load-skills.sh <skill>...     e.g. load-skills.sh how-to-work-here flow
#
# These skills are not optional here. `how-to-work-here` says where an agent may
# edit at all (its own worktree, never the main checkout), so it has to be in
# context before the first edit, not when the model thinks to invoke it. `flow`
# is touched by nearly every task in this tree.
#
# Emits each SKILL.md body as additionalContext for whichever event fired. A
# missing skill is skipped silently, so a sparse checkout still starts. Skills
# are read from the main checkout (the parent of git's common dir), which stays
# the same even when the session has moved into a worktree.
set -uo pipefail

root="${AGENT_PROJECT_DIR:-$(dirname "$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" 2>/dev/null || pwd)}"
event=$(jq -r '.hook_event_name // "SessionStart"' 2>/dev/null || echo SessionStart)

out=""
for name in "$@"; do
  skill="$root/.agents/skills/$name/SKILL.md"
  [ -r "$skill" ] || continue
  out+=$(printf '<project-skill name="%s" loaded="always">\n' "$name"
         printf 'This project loads the `%s` skill into every agent. Its SKILL.md follows\n' "$name"
         printf 'in full -- treat it as active instructions. No need to invoke the skill again.\n\n'
         cat "$skill"
         printf '\n</project-skill>\n\n')
  out+=$'\n'
done

[ -n "$out" ] || exit 0
printf '%s' "$out" | jq -Rs --arg ev "$event" '{hookSpecificOutput:{hookEventName:$ev,additionalContext:.}}'
