#!/bin/bash

set -e

hook="shared/hooks/no_self_block.py"
failures=0

check() {
    local want="$1" payload="$2" got
    got="$(printf '%s' "$payload" | python3 "$hook" 2>/dev/null; echo "exit=$?")"
    case "$got" in
        *'"decision": "block"'*) got_kind=block ;;
        exit=0) got_kind=pass ;;
        *) got_kind=error ;;
    esac
    if [ "$got_kind" != "$want" ]; then
        echo "FAIL: want $want, got $got_kind: $payload"
        failures=$((failures + 1))
    fi
}

msg() { python3 -c 'import json,sys; print(json.dumps({"last_assistant_message": sys.argv[1]}))' "$1"; }

check block "$(msg "Still blocked: I can't fix the hair until you approve full-screen control.")"
check block "$(msg "Blocked: the approval prompt keeps timing out.")"
check block "$(msg "I'm still blocked until VRoid Studio is restarted.")"
check block "$(msg "The homepage change is not live yet. May I push and deploy the Three.js change?")"
check block "$(msg "Replaced the card layout. Browser result still unverified.")"
check block "$(msg "Older copy of the VRM is in use; say if you want the new one copied in.")"
check block "$(msg "Everything's deployed. Should I push the branch? It's ready.")"
check block "$(msg "Fixed. It's all verified now. Let me know if you want more. That's it.")"
check block "$(msg "Done. Want me to push it next")"
check block "$(msg "Typecheck passed. Browser behavior not verified.")"
check block "$(msg "Would you like to see the diff?")"
check block "$(msg "Two layouts are ready. Which one do you prefer?")"
check block "$(msg "The mobile path is untested.")"

check block "$(msg "The stash holds old notes. If you want it gone too, say so and I'll drop it.")"
check block "$(msg "Browser check not run. Blocked: need you to approve full-screen control.")"
check block "$(msg "The suite needs a database that is not on disk. Blocked: need DB credentials.")"
check block "$(msg "No errors found, want me to push it?")"
check block "$(msg "Done: tests pass. Nothing else changed, would you like me to deploy?")"
check block "$(msg "Built it. **Blocked**: need you to approve full-screen control.")"
check block "$(msg "- Status: **blocked** until you approve.")"
check block "$(msg "**Unverified:** browser behavior.")"
check block "$(msg "Built it. I’m blocked: need you to approve full-screen control.")"
check block "$(msg "Done. Let me know if you’d like me to push.")"
check block "$(msg "Done. Once you approve, I’ll deploy.")"
check block "$(msg "English is half height. The choice is yours:
- (a) squash letters
- (b) keep half height")"
check block "$(msg "Two readings. Which one, or both?")"
check block "$(msg "You're right: the English doesn't fill the box. Measuring it now.")"
check block "$(msg "Good catch. Fixed the cover timing.")"
check block "$(msg "Remaining replies cannot be established. Decision requested: omit them, or show them marked uncertain.")"
check block "$(msg "MP4s remain stale. Final rendering awaits the pending choice for caption-only replies.")"
check block "$(msg "Corrections are staged. Delivered MP4s remain the 11:22 versions, without those fixes.")"
check block "$(msg "Plan 28/30 done · 0 running. The two open items are both the reviewer's call.")"
check block "$(msg "**Open items:**
- The worker is on Sonnet medium.
- The client rules come from the 1.2.35 decompile.

Sources: the earlier replies.")"
check block "$(msg "That leaves 6 open items from the last fix round. Everything else is shipped and checked in the browser, all 139 charts verified.")"
check block "$(msg "Wrap-up is mostly done. Remaining work: the real-browser check on #363.")"
check pass "$(msg "- **Open items:** none. Nothing is left to push, and nothing of mine is still running.")"
check pass "$(msg "Resumed and verified — no lingering open items remain.")"
check pass "$(msg "Slack sweep: no new open items since 13:33.")"
check pass "$(msg "Both open items finished and verified: rebuilt hambot-backend-1 and removed the D4DJModule lines.")"
check pass "$(msg "The open items are now resolved; 12 tests pass.")"
check block "$(msg "Still open: router DHCP reservation for .130 is not pinned.")"
check block "$(msg "**One thing I saw but didn't fix:** at frame 8920 a pink-bib dancer and a green-bib dancer swap labels.")"
check block "$(msg "The back button is 34×48 px, below the 44 px minimum. Not fixed.")"
check block "$(msg "Printing failed twice with printer not found. That's a tool problem I haven't fixed yet.")"
check block "$(msg "Its 500-person slowdown is also still unfixed.")"
check pass "$(msg "Fixed the label swap at frame 8920; nothing I noticed is left unfixed. 12 tests pass.")"
check pass "$(msg "The back button is now 44×48 px. Verified in the browser.")"
check pass "$(msg 'Searched every thread for "open item" endings; 51 of 57 now block.')"
check pass "$(msg "Both MP4s rendered at 23:40 with the staged fixes; no file remains stale.")"
check pass "$(msg "Covers started 4 frames early; they now start at 38.134. All 8 plates re-sheeted, 0 differences.")"
check pass "$(msg "The user was right about the cover; it now starts at 38.134.")"
check pass "$(msg "Pushed main. 363 tests pass.")"
check pass "$(msg "The work account can't push, so its push will have to go through the personal account.")"
check block "$(msg "Organization policy prevents pushing, so I cannot continue.")"
check block "$(msg "I can't finish because managed policy denies that command.")"
check block "$(msg "Company policy prevents me from completing this task.")"
check block "$(msg "Managed policy denies git push. Therefore I cannot continue.")"
check pass "$(msg "The work account cannot push, so use the personal account to push instead.")"
check pass "$(msg "Managed policy denies git push, so delegate the push to a Codex child.")"
check block "$(msg "Organization policy prevents this task from being completed.")"
check pass "$(msg "The work account cannot push. Use a personal account instead.")"
check pass "$(msg "Managed policy denies git push on the work account. Local checks passed; no push was attempted.")"
check pass "$(msg "Organization policy previously stopped the push. Local checks now pass.")"
check pass "$(msg "Managed policy denies git push. Documentation needs to be updated tomorrow.")"
check pass "$(msg "Managed policy denies git push on the work account. The authorized push was assigned to an eligible Codex child; parent verification continues.")"
check pass "$(msg "The exact authorized task is assigned to an eligible Codex child; the parent continues unaffected work and will verify the result.")"
check pass "$(msg "The work account does not run this job. Dispatched the authorized report-writing task to a personal-account Codex child and verified its output.")"
check pass '{"stop_hook_active":true,"last_assistant_message":"Organization policy prevents pushing, so I cannot continue."}'
check pass "$(msg "Fixed the bug. Tests: 12 passed. Unverified: 0.")"
check pass "$(msg "Done. Verified in browser. Unverified: —")"
check pass "$(msg "Merged the refactor. Coverage: 41 tested, 0 untested.")"
check pass "$(msg "Fixed the env var and redeployed. The deploy was still blocked on the missing key earlier; it is green now.")"
check pass "$(msg "**Done.** Deployed and verified in the headed browser. Unverified: none.")"
check pass "$(msg "Added a guard so tokens that are not verified are rejected. 12 tests pass.")"
check pass "$(msg "Shipped the fix. Blocked: none. Verified in headed browser.")"
check pass "$(msg "Done. Tests pass. Say so if anything looks off.")"
check pass "$(msg "I fixed the retry logic and the unverified path is now covered, verified by the test.")"
check pass "$(msg "All checks pass. Nothing is unverified.")"
check pass "$(msg "This fixes the bug that was blocked earlier. Blocked PRs list is empty.")"
check pass "$(msg 'Four replies were blocked: "blocked until you approve", "May I push and deploy?". Clean finishes pass.')"
check pass "$(msg 'The hook rejects `Should I deploy it?` endings; the PR merge was blocked by CI once, fixed and green now.')"
check pass "$(printf '%s %s' "$(python3 -c 'print("Should I deploy it? " + "Then I deployed and verified it in the browser. " * 12)')" '' | python3 -c 'import json,sys; print(json.dumps({"last_assistant_message": sys.stdin.read()}))')"
check block '{"stop_hook_active":true,"last_assistant_message":"Recovery remains unfinished. Remaining compiler caches cannot materially close the gap."}'
check block "$(msg "Recovered 270 MiB. The 25 GiB target remains unmet.")"
check block '{"stop_hook_active":true,"last_assistant_message":"The 25 GiB target remains unmet."}'
check pass '{"stop_hook_active":true,"last_assistant_message":"The target remains unmet.\nSafe candidates exhausted: remaining checkout contains uncommitted source."}'
check pass '{"stop_hook_active":true,"last_assistant_message":"The target remains unmet.\nExternal blocker: the encrypted volume requires its owner to unlock it."}'
check pass '{"stop_hook_active":true,"last_assistant_message":"Verified 26 GiB available against the 25 GiB target."}'
check pass '{"stop_hook_active":true,"last_assistant_message":"Blocked: waiting on you."}'
check pass "$(msg $'Two guys fit equally well: Shop guy and Checkout guy.\nNeeds user: which one should take this?')"
check pass "$(msg "External blocker: Colab is full (3/3 runtimes in use by other threads). Blocked until one finishes.")"
check pass "$(msg "Colab is full (3/3 runtimes active in other threads). Blocked: no free slot.")"
check pass "$(msg "Colab is at its 3-runtime limit (all 3 held by other threads). Should I wait or stop one?")"
check pass "$(msg "3 sessions are still open on A298; none are running.")"
check block "$(msg "Codex quota exhausted. Should I wait until Monday?")"
check block "$(msg "Needs user: should I continue with the rest?")"
check block "$(msg "External blocker: waiting on API key. Browser result still unverified.")"
check pass '[]'
check pass 'not json'
check pass '{}'
check pass '{"last_assistant_message":123}'
check pass '{"last_assistant_message":null,"transcript_path":null}'
check pass '{"transcript_path":"/nonexistent/file.jsonl"}'

transcript="$(mktemp)"
printf '%s\n' '{"type":"assistant","message":{"content":[{"type":"text","text":"Should I deploy it?"}]}}' > "$transcript"
check block "{\"transcript_path\":\"$transcript\"}"
rm -f "$transcript"

if [ "$failures" -ne 0 ]; then
    echo "FAIL: $failures no_self_block case(s)"
    exit 1
fi
echo "PASS: no_self_block hook"
