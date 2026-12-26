#!/bin/bash

set -e

hook="$PWD/shared/hooks/agent_gates.py"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export HOME="$work/home"
export AGENT_GATES_STATE="$work/state"
mkdir -p "$HOME/.claude/skills/demo-skill" "$HOME/.agents/skills/other-skill" "$work/src"
mkdir -p "$HOME/.agents/skills/agent-usage/scripts"
cat > "$HOME/.agents/skills/agent-usage/scripts/agent_usage.py" <<'PY'
import json
import os
import sys

mode = os.environ.get("ROUTE_TEST_MODE", "success")
if mode == "error":
    sys.exit(1)
if mode == "malformed":
    print("invalid")
else:
    print(json.dumps({"routing": "Use maintenance route" if "--maintenance" in sys.argv else "Use test route", "targets": {"main": {}}, "verdicts": {"codex": "OK"}}))
PY
printf -- '---\nname: demo-skill\n---\nDEMO BODY\n' > "$HOME/.claude/skills/demo-skill/SKILL.md"
printf -- '---\nname: other-skill\n---\nOTHER BODY\n' > "$HOME/.agents/skills/other-skill/SKILL.md"
failures=0

run() { printf '%s' "$2" | python3 -B "$hook" "$1" 2>/dev/null || true; }
expect() {
    local name="$1" want="$2" got="$3"
    case "$want" in
        empty) [ -z "$got" ] && return ;;
        ruleonly) case "$got" in *"Look facts up in the user's references"*) case "$got" in *'## Skill'*) ;; *) return ;; esac ;; esac ;;
        *) case "$got" in *"$want"*) return ;; esac ;;
    esac
    echo "FAIL: $name want '$want', got '${got:0:160}'"
    failures=$((failures + 1))
}
json() { python3 -c 'import json,sys; print(json.dumps(dict(zip(sys.argv[1::2], sys.argv[2::2]))))' "$@"; }

expect prompt_injects_dollar "DEMO BODY" "$(run prompt "$(json session_id s1 prompt 'fix it $demo-skill now')")"
expect prompt_injects_agents_root "OTHER BODY" "$(run prompt "$(json session_id s1b prompt 'use /other-skill please')")"
expect prompt_injects_research_rule ruleonly "$(run prompt "$(json session_id s2r prompt 'fix the setlist labels')")"
expect prompt_skips_unknown ruleonly "$(run prompt "$(json session_id s2 prompt 'cost is $5 and see /usr/bin')")"
expect prompt_skips_code_mention ruleonly "$(run prompt "$(json session_id s4 prompt 'the `$demo-skill` cap is too high')")"
expect prompt_skips_delegated_result empty "$(run prompt "$(json session_id s5 prompt 'Delegated task node:x (Test) in child thread t [completed]: use $demo-skill')")"
expect prompt_skips_titled_delegated_result empty "$(run prompt "$(json session_id s5b prompt 'Delegated task "Review: push $demo-skill" [completed] in child thread thread:x (…1): done')")"
expect prompt_skips_failed_delegated_result empty "$(run prompt "$(json session_id s5d prompt 'Delegated task "Fix $demo-skill" [failed] (…2f18): stopped')")"
expect prompt_keeps_user_delegation ruleonly "$(run prompt "$(json session_id s5c prompt 'Delegated task results look wrong, check them')")"
expect prompt_skips_task_notification empty "$(run prompt "$(json session_id s6 prompt '<task-notification>done $demo-skill</task-notification>')")"
expect prompt_skips_cross_session empty "$(run prompt "$(json session_id s6b prompt '<cross-session-message from="uds:/tmp/x.sock" from-name="Peer">stop $demo-skill</cross-session-message>')")"
expect prompt_skips_thread_agent empty "$(run prompt "$(json session_id s6c prompt '[T3 Code: the agent in T3 thread "abc" sent this message, not the user.] use $demo-skill')")"
expect prompt_keeps_user_quote ruleonly "$(run prompt "$(json session_id s6d prompt 'why did the agent say [T3 Code: not the user]')")"
expect prompt_skips_leading_slash ruleonly "$(run prompt "$(json session_id s3 prompt '/demo-skill go')")"
expect prompt_route_without_pattern "Use test route" "$(run prompt "$(json session_id m1 prompt 'water the plants')")"
mkdir -p "$HOME/.config/agent-usage"
printf '%s' '{"managed":"demo","maintenance":"water the","personal_projects":["job-search","freelance"]}' > "$HOME/.config/agent-usage/accounts.json"
expect prompt_route_with_pattern "Use maintenance route" "$(run prompt "$(json session_id m2 prompt 'Water the plants')")"
expect prompt_route_no_match "Use test route" "$(run prompt "$(json session_id m3 prompt 'read the plants')")"
expect prompt_route_personal_cwd "Use maintenance route" "$(run prompt "$(json session_id m4 cwd "$HOME/code/job-search" prompt 'update resume')")"
expect prompt_route_work_cwd "Use test route" "$(run prompt "$(json session_id m5 cwd "$HOME/code/work-app" prompt 'fix endpoint')")"
rm "$HOME/.config/agent-usage/accounts.json"
expect stop_blocks_unreported '"decision": "block"' "$(run stop "$(json session_id s1 last_assistant_message 'Done.')")"
expect stop_passes_reported empty "$(run stop "$(json session_id s1 last_assistant_message 'demo-skill: steps 3/3 done.')")"
expect stop_cleared_after_pass empty "$(run stop "$(json session_id s1 last_assistant_message 'Done.')")"
expect stop_no_skills empty "$(run stop "$(json session_id s9 last_assistant_message 'Done.')")"
q="$work/q.jsonl"
qp() { python3 -c 'import json,sys; d={"session_id":sys.argv[2],"transcript_path":sys.argv[1]}; d.update(dict(zip(sys.argv[3::2], sys.argv[4::2]))); print(json.dumps(d))' "$q" "$@"; }
printf '%s\n' '{"type":"user","message":{"role":"user","content":"are skills self-learning?"}}' '{"type":"assistant","message":{"role":"assistant","content":[{"type":"tool_use","name":"Bash","input":{"command":"grep -r learn ."}}]}}' > "$q"
run prompt "$(json session_id r1 prompt 'are skills self-learning?')" >/dev/null
expect stop_blocks_unresearched_question 'HARD RULE: look it up' "$(run stop "$(qp r1 last_assistant_message 'No.')")"
run prompt "$(json session_id r2 prompt 'are skills self-learning?')" >/dev/null
expect stop_passes_sources_line empty "$(run stop "$(qp r2 last_assistant_message $'No.\nSources: shared/hooks/agent_gates.py')")"
run prompt "$(json session_id r3 prompt 'fix the labels')" >/dev/null
expect stop_passes_non_question empty "$(run stop "$(qp r3 last_assistant_message 'Fixed.')")"
printf '%s\n' '{"type":"assistant","message":{"role":"assistant","content":[{"type":"tool_use","name":"WebSearch","input":{"query":"x"}}]}}' >> "$q"
run prompt "$(json session_id r4 prompt 'what is new?')" >/dev/null
expect stop_passes_web_researched empty "$(run stop "$(qp r4 last_assistant_message 'This.')")"
run prompt "$(json session_id r5 prompt 'why?')" >/dev/null
run stop "$(qp r5 last_assistant_message 'Because.')" >/dev/null
expect stop_research_once empty "$(run stop "$(qp r5 last_assistant_message 'Because.')")"
brief="Role: builder. $(printf 'Follow the contract. %.0s' {1..80})"
run prompt "$(json session_id r8 prompt "$brief"$'\nThis view answers "what needs me?".\nReport the files.')" >/dev/null
expect stop_passes_quoted_question_in_brief empty "$(run stop "$(qp r8 last_assistant_message 'Built.')")"
printf '%s\n' '{"type":"user","message":{"role":"user","content":"next"}}' >> "$q"
run prompt "$(json session_id r9 prompt "$brief"$'\nWhich of these is right?')" >/dev/null
expect stop_blocks_long_question 'HARD RULE: look it up' "$(run stop "$(qp r9 last_assistant_message 'The first.')")"
cx="$work/cx.jsonl"
printf '%s\n' '{"type":"event_msg","payload":{"type":"user_message","message":"what changed?"}}' '{"type":"response_item","payload":{"type":"web_search_call","status":"completed","action":{"type":"search","query":"x"}}}' > "$cx"
run prompt "$(json session_id r6 prompt 'what changed?')" >/dev/null
expect stop_passes_codex_web_search empty "$(run stop "$(python3 -c 'import json,sys;print(json.dumps({"session_id":"r6","transcript_path":sys.argv[1],"last_assistant_message":"This."}))' "$cx")")"
printf '%s\n' '{"type":"event_msg","payload":{"type":"user_message","message":"why?"}}' '{"type":"response_item","payload":{"type":"function_call","name":"shell"}}' > "$cx"
run prompt "$(json session_id r7 prompt 'why?')" >/dev/null
expect stop_blocks_codex_unresearched 'HARD RULE: look it up' "$(run stop "$(python3 -c 'import json,sys;print(json.dumps({"session_id":"r7","transcript_path":sys.argv[1],"last_assistant_message":"Because."}))' "$cx")")"
printf '%s\n' '{"type":"user","message":{"role":"user","content":"which sessions are open?"}}' '{"type":"assistant","message":{"role":"assistant","content":[{"type":"tool_use","name":"mcp__t3-code__t3_thread_list","input":{"allProjects":true}}]}}' >> "$q"
run prompt "$(json session_id r10 prompt 'which sessions are open?')" >/dev/null
expect stop_passes_t3_live_state empty "$(run stop "$(qp r10 last_assistant_message '3 sessions open on A298.')")"
printf '%s\n' '{"type":"user","message":{"role":"user","content":"how much disk is free?"}}' '{"type":"assistant","message":{"role":"assistant","content":[{"type":"tool_use","name":"Bash","input":{"command":"df -h /System/Volumes/Data"}}]}}' >> "$q"
run prompt "$(json session_id r11 prompt 'how much disk is free?')" >/dev/null
expect stop_passes_local_inline_source empty "$(run stop "$(qp r11 last_assistant_message '1.5 GiB free on /System/Volumes/Data.')")"
printf '%s\n' '{"type":"event_msg","payload":{"type":"user_message","message":"which sessions are open?"}}' '{"type":"response_item","payload":{"type":"function_call","name":"mcp__t3-code__t3_thread_list","arguments":"{}"}}' >> "$cx"
run prompt "$(json session_id r12 prompt 'which sessions are open?')" >/dev/null
expect stop_passes_codex_live_state empty "$(run stop "$(python3 -c 'import json,sys;print(json.dumps({"session_id":"r12","transcript_path":sys.argv[1],"last_assistant_message":"3 sessions open."}))' "$cx")")"
expect stop_hook_active empty "$(run stop '{"session_id":"s3","stop_hook_active":true,"last_assistant_message":"x"}')"

transcript="$work/t.jsonl"
tp() { python3 -c 'import json,sys; d={"session_id":"p1","transcript_path":sys.argv[1]}; d.update(dict(zip(sys.argv[2::2], sys.argv[3::2]))); print(json.dumps(d))' "$transcript" "$@"; }
printf '%s\n' '{"type":"user","message":{"role":"user","content":"go"}}' > "$transcript"
expect pretool_no_steer empty "$(run pretool "$(tp)")"
printf '%s\n' '{"type":"attachment","uuid":"u1","attachment":{"type":"queued_command","commandMode":"prompt","prompt":"wrong box /demo-skill"}}' >> "$transcript"
first="$(run pretool "$(tp)")"
expect pretool_denies_once '"permissionDecision": "deny"' "$first"
expect pretool_loads_steer_skill "DEMO BODY" "$first"
expect pretool_allows_retry empty "$(run pretool "$(tp)")"
expect stop_tracks_steer_skill '"decision": "block"' "$(run stop "$(tp last_assistant_message Done.)")"
printf '%s\n' '{"type":"attachment","uuid":"n1","attachment":{"type":"queued_command","commandMode":"task-notification","prompt":"<task-notification/>"}}' >> "$transcript"
expect pretool_ignores_notification empty "$(run pretool "$(tp)")"
printf '%s\n' '{"type":"attachment","uuid":"d1","attachment":{"type":"queued_command","commandMode":"prompt","prompt":"Delegated task node:x (Test) in child thread t [completed]: done"}}' >> "$transcript"
expect pretool_ignores_delegated_result empty "$(run pretool "$(tp)")"
printf '%s\n' '{"type":"assistant","message":{"role":"assistant","content":[{"type":"text","text":"On it."}]}}' >> "$transcript"
printf '%s\n' '{"type":"attachment","uuid":"u3","attachment":{"type":"queued_command","commandMode":"prompt","prompt":"third"}}' >> "$transcript"
printf '%s\n' '{"type":"assistant","message":{"role":"assistant","content":[{"type":"text","text":"Answered third."}]}}' >> "$transcript"
expect pretool_answered_steer empty "$(run pretool "$(tp)")"
printf '%s\n' '{"type":"attachment","uuid":"u4","attachment":{"type":"queued_command","commandMode":"prompt","prompt":"fourth"}}' >> "$transcript"
expect pretool_new_steer '"permissionDecision": "deny"' "$(run pretool "$(tp)")"
printf '%s\n' '{"type":"attachment","uuid":"u5","attachment":{"type":"queued_command","commandMode":"prompt","prompt":"fifth"}}' >> "$transcript"
expect pretool_allows_direct_reply empty "$(run pretool "$(tp tool_name mcp__t3-code__send_to_user)")"
expect pretool_after_direct_reply empty "$(run pretool "$(tp)")"
printf '%s\n' '{"type":"attachment","uuid":"u6","attachment":{"type":"queued_command","commandMode":"prompt","prompt":"sixth"}}' '{"type":"assistant","message":{"role":"assistant","content":[{"type":"tool_use","name":"mcp__t3-code__send_to_user","input":{"message":"YES CHEF"}}]}}' >> "$transcript"
expect pretool_direct_reply_counts empty "$(run pretool "$(tp)")"
printf '%s\n' '{"type":"attachment","uuid":"u7","attachment":{"type":"queued_command","commandMode":"prompt","prompt":"seventh /demo-skill"}}' >> "$transcript"
direct="$(run pretool "$(tp tool_name mcp__t3-code__send_to_user)")"
expect pretool_direct_reply_loads_skill "DEMO BODY" "$direct"
case "$direct" in *'"deny"'*) echo "FAIL: direct reply was denied"; failures=$((failures + 1)) ;; esac

python3 -c 'print("x = 1\n" * 499, end="")' > "$work/src/small.py"
python3 -c 'print("x = 1\n" * 501, end="")' > "$work/src/big.py"
python3 -c 'print("x\n" * 900, end="")' > "$work/src/data.json"
mkdir -p "$work/src/node_modules"
python3 -c 'print("x\n" * 900, end="")' > "$work/src/node_modules/lib.js"
post() { run posttool "{\"session_id\":\"f1\",\"cwd\":\"$work/src\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$1\"}}"; }
expect post_small empty "$(post small.py)"
expect post_big '"decision": "block"' "$(post big.py)"
expect post_big_unchanged empty "$(post big.py)"
echo 'y = 2' >> "$work/src/big.py"
expect post_big_grew '"decision": "block"' "$(post big.py)"
expect post_data empty "$(post data.json)"
expect post_vendor empty "$(post node_modules/lib.js)"
patch_input="$(python3 -c 'import json; print(json.dumps({"session_id":"f2","cwd":"'"$work/src"'","tool_name":"apply_patch","tool_input":{"input":"*** Begin Patch\n*** Update File: big.py\n@@\n*** End Patch"}}))')"
expect post_codex_patch '"decision": "block"' "$(run posttool "$patch_input")"

agy() { python3 -c 'import json,sys; d={"conversationId":"g1","cwd":sys.argv[1],"transcriptPath":sys.argv[2]}; d.update(json.loads(sys.argv[3])); print(json.dumps(d))' "$work/src" "$work/agy.jsonl" "$1"; }
printf '%s\n' '{"type":"USER_INPUT","content":"go"}' '{"type":"PLANNER_RESPONSE","content":"Done."}' > "$work/agy.jsonl"
expect agy_inject_skill '"systemMessage": "The user named these skills: demo-skill' "$(run agy "$(agy '{"hookEventName":"PreInvocation","lastUserInput":"fix it $demo-skill"}')")"
expect agy_inject_route 'Use test route' "$(run agy "$(agy '{"hookEventName":"PreInvocation","lastUserInput":"check route"}')")"
expect agy_same_input_no_reinject '{"injectSteps": []}' "$(run agy "$(agy '{"hookEventName":"PreInvocation","lastUserInput":"check route"}')")"
expect agy_stop_continue '"decision": "continue"' "$(run agy "$(agy '{"hookEventName":"Stop"}')")"
expect agy_stop_loop_guard '{}' "$(run agy "$(agy '{"hookEventName":"Stop","continuationActive":true}')")"
expect agy_post_big '{}' "$(run agy "$(agy '{"hookEventName":"PostToolUse","toolCall":{"name":"write_to_file","args":{"TargetFile":"\"big.py\""}}}')")"
expect agy_split_notice 'over 500 lines' "$(run agy "$(agy '{"hookEventName":"PreInvocation","lastUserInput":"next"}')")"
printf '%s\n' '{"type":"PLANNER_RESPONSE","content":"demo-skill: 2/2 steps done."}' >> "$work/agy.jsonl"
expect agy_stop_reported '{}' "$(run agy "$(agy '{"hookEventName":"PreInvocation","lastUserInput":"use /demo-skill"}' >/dev/null; run agy "$(agy '{"hookEventName":"Stop"}')")")"
printf '%s\n' '{"type":"PLANNER_RESPONSE","content":"Needs user: which one, 1, 2 or 3?"}' >> "$work/agy.jsonl"
expect agy_unclear_question 'could not answer it' "$(run agy "$(agy '{"hookEventName":"Stop"}')")"
printf '%s\n' '{"type":"PLANNER_RESPONSE","content":"Needs user: may I publish the new shop page tonight? I recommend yes."}' >> "$work/agy.jsonl"
expect agy_empty_request 'does not show what' "$(run agy "$(agy '{"hookEventName":"Stop"}')")"

expect stop_unclear_question 'could not answer it' "$(run stop "$(json session_id q1 last_assistant_message 'Needs user: "21 yes" to push the shop, which puts it live.')")"
expect stop_empty_request 'does not show what' "$(run stop "$(json session_id q1b last_assistant_message 'Needs user: put the new shop page live? I recommend yes, every check passes.')")"
expect stop_question_asked empty "$(run stop '{"session_id":"q2","last_assistant_message":"![New page](/w/shop.png)\n\nNeeds user: put the new shop page live? I recommend yes, every check passes."}')"
expect stop_question_left_open 'is still open' "$(run stop '{"session_id":"q2","last_assistant_message":"Fixed the footer."}')"
expect stop_question_dropped empty "$(run stop '{"session_id":"q2","stop_hook_active":true,"last_assistant_message":"Fixed the footer."}'; run stop '{"session_id":"q2","last_assistant_message":"Fixed the header."}')"
run stop '{"session_id":"q3","last_assistant_message":"![New page](/w/shop.png)\n\nNeeds user: put the new shop page live? I recommend yes, every check passes."}' > /dev/null
run prompt "$(json session_id q3 prompt 'yes')" > /dev/null
expect stop_question_answered empty "$(run stop '{"session_id":"q3","last_assistant_message":"It is live."}')"

expect bad_json empty "$(run stop 'not json')"
expect bad_mode empty "$(run nope '{}')"

export ROUTE_TEST_MODE=error
expect routing_failure_visible 'Routing check failed (CalledProcessError)' "$(run prompt ' {"session_id":"route-error","prompt":"continue"}')"
expect routing_failure_report_required 'Routing check failed' "$(run stop '{"session_id":"route-error","last_assistant_message":"Done."}')"
expect routing_failure_loop_guard_visible 'Routing check failed' "$(run stop '{"session_id":"route-error","stop_hook_active":true,"last_assistant_message":"Done."}')"
expect routing_failure_reported empty "$(run stop '{"session_id":"route-error","last_assistant_message":"Routing check failed. Checking the executable path while work continues."}')"
expect routing_report_keeps_unresolved_visible 'Routing check failed' "$(run stop '{"session_id":"route-error","stop_hook_active":true,"last_assistant_message":"Routing check failed. Checking the executable path while work continues."}')"
export ROUTE_TEST_MODE=malformed
expect routing_malformed_visible 'Routing check failed (JSONDecodeError)' "$(run prompt '{"session_id":"route-malformed","prompt":"continue"}')"
unset ROUTE_TEST_MODE
expect routing_same_turn_recovery empty "$(run stop '{"session_id":"route-malformed","last_assistant_message":"Checker recovered."}')"
expect routing_recovered 'Use test route' "$(run prompt '{"session_id":"route-malformed","prompt":"continue"}')"
expect routing_recovery_clears_error empty "$(run stop '{"session_id":"route-malformed","last_assistant_message":"Done."}')"

# The user's decisions per project. Claude gets them from memory_notes.py, so its share here stays empty.
mkdir -p "$HOME/.awesome-agent/memory"
printf '# shop\n\n- Prices include tax.\n' > "$HOME/.awesome-agent/memory/shop.md"
in_shop() { json session_id "$1" cwd "$HOME/code/shop" transcript_path "$2" "${@:3}"; }
codex="$work/codex.jsonl"
echo '{"type":"event_msg"}' > "$codex"
expect memory_reaches_codex 'Prices include tax.' "$(run prompt "$(in_shop d1 "$codex" prompt 'add a cart')")"
expect memory_reaches_codex_worker 'Prices include tax.' "$(run prompt "$(in_shop d2 "$codex" prompt '[T3 Code: the agent in T3 thread "abc" sent this message, not the user.] add a cart')")"
expect memory_told_once empty "$(run prompt "$(in_shop d2 "$codex" prompt '<task-notification>done</task-notification>')")"
expect memory_quiet_after_tools empty "$(run posttool "$(in_shop d1 "$codex")")"
echo '{"timestamp":"x","type":"compacted","payload":{}}' >> "$codex"
expect memory_after_codex_compaction 'Prices include tax.' "$(run posttool "$(in_shop d1 "$codex")")"
expect memory_after_codex_compaction_once empty "$(run posttool "$(in_shop d1 "$codex")")"
expect memory_left_to_claude_hook empty "$(run posttool "$(in_shop d3 "$HOME/.claude/projects/x.jsonl")" | grep Prices || true)"

if [ "$failures" -gt 0 ]; then
    echo "FAIL: $failures agent_gates case(s)"
    exit 1
fi
echo "PASS: agent_gates hook"
