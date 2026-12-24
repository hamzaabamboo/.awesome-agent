#!/bin/sh
input=$(cat)

usage_dir="$HOME/.config/agent-usage"
mkdir -p "$usage_dir"
case "${CLAUDE_CONFIG_DIR:-$HOME/.claude}" in
  "$HOME/.claude"|"$HOME/.claude/") account=claudeAgent ;;
  "$HOME/.claude-work"|"$HOME/.claude-work/") account=$(jq -r '.managed // empty' "$usage_dir/accounts.json" 2>/dev/null) ;;
  *) account= ;;
esac
if [ -n "$account" ]; then
  file="$usage_dir/$account.json"
  if printf '%s' "$input" | jq -ec 'select(.rate_limits) | {ts: now, model: .model.id, rate_limits}' > "$file.$$.tmp" 2>/dev/null; then
    mv "$file.$$.tmp" "$file"
  else
    rm -f "$file.$$.tmp"
  fi
fi

user=$(whoami)
dir=$(echo "$input" | jq -r '.workspace.current_dir // .cwd')
model=$(echo "$input" | jq -r '.model.display_name // "Claude"')
used=$(echo "$input" | jq -r '.context_window.used_percentage // empty')

dir_display=$(echo "$dir" | sed "s|$HOME|~|")

if [ -n "$used" ]; then
  remaining=$(echo "$input" | jq -r '.context_window.remaining_percentage')
  printf "%s  %s  %s  ctx:%s%% used" "$user" "$dir_display" "$model" "$used"
else
  printf "%s  %s  %s" "$user" "$dir_display" "$model"
fi
