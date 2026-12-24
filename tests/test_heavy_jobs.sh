#!/bin/bash

set -e

hook="$PWD/shared/hooks/heavy_jobs.py"
heavy="$PWD/meta/heavy"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export HEAVY_LOCK="$work/heavy.lock"
unset HEAVY_HELD
failures=0

fail() {
    echo "FAIL: $1"
    failures=$((failures + 1))
}

python3 -B - "$hook" "$heavy" <<'PY' || failures=$((failures + 1))
import importlib.util
import json
import subprocess
import sys

hook, heavy = sys.argv[1:]
spec = importlib.util.spec_from_file_location("heavy_jobs", hook)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

DENY = [
    "npx tsc --noEmit", "cd app && npm run build", "NODE_OPTIONS=--max-old-space-size=4096 npx vitest run --shard=1/3",
    "nice -n 19 npx jest --no-cache a.spec.ts", "node node_modules/.bin/vike build", "pnpm --filter web test", "bun test",
    "yarn typecheck", "./node_modules/.bin/tsc -p . | tail -5", "timeout 600 pnpm exec vite build", "npm run test:unit",
    "if npx tsc; then echo ok; fi", "cat > a.txt <<'X'\nhello\nX\nnpx vitest run", "out=$(npx tsc --noEmit)",
    "node node_modules/typescript/bin/tsc -b",
]
ALLOW = [
    "npm run dev", "npx vite", "npx tsc --version", "npx vitest --watch", "npx tsc -w", 'grep -rn "npx tsc" src',
    "npm install", 'git commit -m "fix build && npm test"', f"{heavy} npx tsc", f"cd app && CI=1 {heavy} npm run build",
    "ssh host 'npm run build'", "cat > run.sh <<'X'\nnpx vitest run\nX\necho saved", "ls node_modules/.bin/tsc",
    "npm run test:watch", "",
]
wrong = [command for command in DENY if not any(map(gate.is_heavy, gate.segments(command)))]
wrong += [command for command in ALLOW if any(map(gate.is_heavy, gate.segments(command)))]


def answer(command):
    payload = json.dumps({"tool_input": {"command": command}})
    return subprocess.run([sys.executable, "-B", hook], input=payload, capture_output=True, text=True, check=True).stdout


if '"deny"' not in answer("npx tsc") or answer("npm run dev") or answer('echo "unclosed'):
    wrong.append("answers of the hook itself")
for command in wrong:
    print(f"FAIL: wrong decision for {command!r}")
sys.exit(bool(wrong))
PY

"$heavy" bash -c "echo a1 >> '$work/order'; sleep 1; echo a2 >> '$work/order'" &
until [ -s "$work/order" ]; do sleep 0.05; done
"$heavy" bash -c "echo b >> '$work/order'" 2> "$work/waiting"
wait
[ "$(tr '\n' ' ' < "$work/order")" = 'a1 a2 b ' ] || fail "jobs overlapped: $(tr '\n' ' ' < "$work/order")"
grep -q 'waiting for bash' "$work/waiting" || fail 'the waiting job does not name the running one'

[ "$("$heavy" "$heavy" echo nested)" = nested ] || fail 'a nested call blocks itself'
code=0; "$heavy" bash -c 'exit 7' || code=$?
[ "$code" -eq 7 ] || fail "exit code $code, want 7"

"$heavy" sleep 30 &
holder=$!
until grep -q "\"pid\": $holder" "$HEAVY_LOCK" 2> /dev/null; do sleep 0.05; done
code=0; HEAVY_WAIT=1 "$heavy" true 2> "$work/waiting" || code=$?
[ "$code" -eq 75 ] || fail "timeout exit code $code, want 75"
kill "$holder"; wait "$holder" 2> /dev/null || true
HEAVY_WAIT=2 "$heavy" true || fail 'the slot stays taken after its job is killed'

[ "$failures" -eq 0 ] || exit 1
echo "All heavy job tests passed!"
