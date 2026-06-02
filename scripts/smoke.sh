#!/usr/bin/env bash
# Usage: ./scripts/smoke.sh https://shraddha-backend-xxxxx-as.a.run.app
set -uo pipefail

if [ $# -lt 1 ]; then
  echo "usage: $0 <base-url>" >&2
  exit 2
fi

BASE="${1%/}"
PASS=0
FAIL=0

hit() {
  local method="$1" path="$2" expect="$3"
  local url="${BASE}${path}"
  local code body
  body=$(mktemp)
  code=$(curl -sS -o "$body" -w '%{http_code}' -X "$method" "$url" || echo "000")

  if [ "$code" = "$expect" ]; then
    printf '  PASS  %-4s %-40s -> %s\n' "$method" "$path" "$code"
    PASS=$((PASS + 1))
  else
    printf '  FAIL  %-4s %-40s -> %s (expected %s)\n' "$method" "$path" "$code" "$expect"
    echo "        body: $(head -c 200 "$body")"
    FAIL=$((FAIL + 1))
  fi
  rm -f "$body"
}

# Hit a listing endpoint and report items/categories counts. Also asserts 200.
count_listing() {
  local label="$1" path="$2"
  local url="${BASE}${path}"
  local body code
  body=$(mktemp)
  code=$(curl -sS -o "$body" -w '%{http_code}' "$url" || echo "000")

  if [ "$code" != "200" ]; then
    printf '  FAIL  GET  %-40s -> %s (expected 200)\n' "$path" "$code"
    echo "        body: $(head -c 200 "$body")"
    FAIL=$((FAIL + 1))
    rm -f "$body"
    return
  fi

  if command -v jq >/dev/null 2>&1; then
    local items cats cat_list
    items=$(jq '.items | length' "$body" 2>/dev/null || echo "?")
    cats=$(jq '.categories | length' "$body" 2>/dev/null || echo "?")
    cat_list=$(jq -r '.categories | join(", ")' "$body" 2>/dev/null || echo "")
    printf '  PASS  GET  %-40s -> 200  (%s items, %s categories: %s)\n' \
      "$path" "$items" "$cats" "$cat_list"
  else
    printf '  PASS  GET  %-40s -> 200  (install jq for counts)\n' "$path"
  fi
  PASS=$((PASS + 1))
  rm -f "$body"
}

echo "Smoke testing: $BASE"
echo

echo "[health]"
hit GET /healthz 200
hit GET /readyz  200

echo
echo "[images]"
count_listing images /v1/images
hit GET /v1/images?category=test 200
hit GET /v1/images/does-not-exist 404

echo
echo "[audio]"
count_listing audio /v1/audio
hit GET /v1/audio?category=test  200
hit GET /v1/audio/does-not-exist 404

echo
echo "[404s — expected]"
hit GET /            404
hit GET /v1/unknown  404

echo
echo "Passed: $PASS   Failed: $FAIL"
[ "$FAIL" -eq 0 ]
