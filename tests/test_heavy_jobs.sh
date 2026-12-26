#!/bin/bash

set -e

hook="$PWD/shared/hooks/heavy_jobs.py"
heavy="$PWD/meta/heavy"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export HEAVY_LOCK="$work/heavy.lock"
unset HEAVY_HELD
export MACHINE_LIMITS='{}'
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
import tempfile
from pathlib import Path

hook, heavy = sys.argv[1:]
spec = importlib.util.spec_from_file_location("heavy_jobs", hook)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

folder = tempfile.TemporaryDirectory()
Path(folder.name, "app").mkdir()
Path(folder.name, "app/check.sh").write_text("#!/bin/bash\nset -e\ncd app\nnpx tsc --noEmit\n")
Path(folder.name, "app/outer.sh").write_text('bash "$(dirname "$0")/x.sh"\n./check.sh\n')
Path(folder.name, "queued.sh").write_text(f"echo start\n{heavy} npx tsc --noEmit\n")
Path(folder.name, "dev.sh").write_text("exec npx turbo run dev\n")
Path(folder.name, "loop.sh").write_text("bash loop.sh\n")

DENY = [
    "npx tsc 2>&1 | tail -5", "npx tsc>log", "npx tsc &> log", "2>&1 npm test", "npm run build > log 2>&1", "bash 2>/dev/null app/check.sh",
    "bash app/check.sh", "cd app && ./check.sh", "bash app/check.sh | tail -3", "cd app; bash outer.sh", "bash -lc 'cd app && npm test'",
    "npx turbo run build", "turbo build --filter web", "npx nx run-many -t test", "nx run-many --targets=lint,build", "nx run web:build",
    "nx build web", "pnpm -r build", "pnpm -r test", "pnpm -w build", "npx turbo run lint test:unit", "vite --config a.ts build --outDir x",
    "npm run build -w packages/a", "npx -p typescript tsc", "cargo test list", "bun run --filter x build", "npx jest -w 2",
    "npx vitest run --watch=false", "cd app && \\\n  npx tsc", "(npx tsc)", "echo it # don't\nnpx tsc", "cat <<< x\nnpx tsc",
    "../heavy.sh npx jest a.spec.ts", "cat > new.sh <<'X'\nnpx vitest run\nX\nbash new.sh",
    "npx tsc --noEmit", "cd app && npm run build", "NODE_OPTIONS=--max-old-space-size=4096 npx vitest run --shard=1/3",
    "nice -n 19 npx jest --no-cache a.spec.ts", "node node_modules/.bin/vike build", "pnpm --filter web test", "bun test",
    "yarn typecheck", "./node_modules/.bin/tsc -p . | tail -5", "timeout 600 pnpm exec vite build", "npm run test:unit",
    "if npx tsc; then echo ok; fi", "cat > a.txt <<'X'\nhello\nX\nnpx vitest run", "out=$(npx tsc --noEmit)",
    "node node_modules/typescript/bin/tsc -b",
]
ALLOW = [
    f"{heavy} \\\n  npx vitest run", "ssh host \\\n  npm run build", "docker compose exec app \\\n  npm test",
    "grep -rn '' tsc", "grep -c ';' jest", "xcodebuild -version", "xcodebuild -list", "npx playwright test --list",
    "npx jest --listTests", "npx vitest --watch=true", "tools=(tsc vitest)", "case $x in\ntsc) echo a;;\nesac",
    "cat > a.md <<\\EOF\nnpx tsc\nEOF", "npm run test -- -w", "# npx tsc", "cat > a <<X\n" + "\n" * 20000,
    "cat a > tsc", "echo x >tsc", "npm run dev > build 2>&1", "cat <<< tsc", "ls 2> jest",
    "npx turbo run dev", "pnpm turbo run dev --filter=web", "bash dev.sh", "npx nx run-many -t serve", "ng serve --configuration test",
    "npx vite preview --outDir build", "pnpm -w add -D vitest", "pnpm -r add jest", "turbo run lint", "npx nx run-many -t lint",
    "nx run web:serve", "turbo run dev --filter build",
    "bash queued.sh", "bash loop.sh", "bash missing.sh", "cat app/check.sh", f"../heavy.sh {heavy} npx jest a.spec.ts",
    f"{heavy} bash app/check.sh", "bash -c 'npm run dev'", "../heavy.sh ng serve",
    "npm run dev", "npx vite", "npx tsc --version", "npx vitest --watch", "npx tsc -w", 'grep -rn "npx tsc" src',
    "npm install", 'git commit -m "fix build && npm test"', f"{heavy} npx tsc", f"cd app && CI=1 {heavy} npm run build",
    "ssh host 'npm run build'", "cat > run.sh <<'X'\nnpx vitest run\nX\necho saved", "ls node_modules/.bin/tsc",
    "npm run test:watch", "",
]
wrong = [command for command in DENY if not gate.find_heavy(command, folder.name)]
wrong += [command for command in ALLOW if gate.find_heavy(command, folder.name)]


def answer(command):
    payload = json.dumps({"tool_input": {"command": command}})
    return subprocess.run([sys.executable, "-B", hook], input=payload, capture_output=True, text=True, check=True).stdout


if '"deny"' not in answer("npx tsc") or answer("npm run dev") or answer('echo "unclosed'):
    wrong.append("answers of the hook itself")
for command in wrong:
    print(f"FAIL: wrong decision for {command!r}")
sys.exit(bool(wrong))
PY

"$heavy" bash -c "echo a1 >> '$work/order'; for _ in {1..400}; do [ -s '$work/waiting' ] && break; sleep 0.05; done; echo a2 >> '$work/order'" &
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
