#!/bin/bash

set -e

hook="$PWD/shared/hooks/browser_windows.py"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export AGENT_GATES_STATE="$work/state"
failures=0

expect() {
    local name="$1" want="$2" session="$3" command="$4" got
    got="$(python3 -c 'import json,sys; print(json.dumps({"session_id": sys.argv[1], "tool_input": {"command": sys.argv[2]}}))' "$session" "$command" | python3 -B "$hook")"
    if [ "$want" = allow ]; then [ -z "$got" ] && return 0; else case "$got" in *"$want"*) return 0 ;; esac; fi
    echo "FAIL: $name want '$want', got '${got:0:160}'"
    failures=$((failures + 1))
}

H='export AGENT_BROWSER_HEADED=true AGENT_BROWSER_ARGS="--mute-audio,--use-mock-keychain"; agent-browser'
expect headless_open allow s1 'agent-browser --session x open http://localhost:1'
expect headless_restart allow s1 'agent-browser --session x close; agent-browser --session x open http://localhost:1'
expect headed_false allow s1 'agent-browser --headed false open http://localhost:1'
expect search_text allow s1 'grep -rn "AGENT_BROWSER_HEADED" shared; grep -n bringToFront a.md'
expect first_headed 'fires once per session' s1 "$H open http://localhost:1"
expect second_headed allow s1 "$H open http://localhost:1"
expect same_window allow s1 "$H screenshot a.png"
expect same_args_reordered allow s1 'AGENT_BROWSER_HEADED=1 AGENT_BROWSER_ARGS="--use-mock-keychain,--mute-audio" agent-browser reload'
expect changed_args 'restart the visible browser' s1 'AGENT_BROWSER_HEADED=1 AGENT_BROWSER_ARGS="--use-mock-keychain" agent-browser reload'
expect restart_wrapped 'closes and reopens' s1 'export AGENT_BROWSER_HEADED=true
ab() { agent-browser "$@"; }
ab close >/dev/null; ab open http://localhost:1'
expect restart_named 'closes and reopens' s1 'agent-browser --session x --headed close; agent-browser --session x --headed open http://localhost:1'
expect relaunch 'closes and reopens' s1 'agent-browser --headed --relaunch open http://localhost:1'
expect final_close allow s1 'agent-browser --session x close'
expect reopen_after_close 'already closed' s1 "$H open http://localhost:1"
expect reopen_retry allow s1 "$H open http://localhost:1"
expect window_move 'moves or raises' s2 "node -e 'b.send(\"Browser.setWindowBounds\",{})'"
expect other_session 'fires once per session' s3 'agent-browser open http://localhost:1 --headed'

[ "$failures" -eq 0 ] || exit 1
echo "PASS: browser window gate"
