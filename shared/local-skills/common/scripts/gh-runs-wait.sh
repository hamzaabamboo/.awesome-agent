#!/usr/bin/env bash
set -u
repo=$1; sha=$2; deadline=$(( $(date +%s) + ${3:-2400} ))
while :; do
  json=$(gh run list --repo "$repo" --commit "$sha" --json databaseId,name,status,conclusion 2>/dev/null || echo '[]')
  total=$(jq length <<<"$json"); pending=$(jq '[.[]|select(.status!="completed")]|length' <<<"$json")
  if [ "$total" -gt 0 ] && [ "$pending" -eq 0 ]; then jq -r '.[]|"\(.name): \(.conclusion) (\(.databaseId))"' <<<"$json"; exit 0; fi
  if [ "$(date +%s)" -ge "$deadline" ]; then echo "TIMEOUT total=$total pending=$pending"; jq -r '.[]|"\(.name): \(.status) \(.conclusion)"' <<<"$json"; exit 2; fi
  sleep 20
done
