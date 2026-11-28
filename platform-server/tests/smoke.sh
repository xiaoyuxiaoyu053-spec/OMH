#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE:-http://127.0.0.1:8080}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
curl -fsS "$BASE/health"
REG=$(curl -fsS -X POST "$BASE/api/register" -H 'Content-Type: application/json' -d '{"username":"smoke_test","password":"correct-horse-battery"}')
TOKEN=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])' <<<"$REG")
AUTH="Authorization: Bearer $TOKEN"
GAME=$(curl -fsS -X POST "$BASE/api/games" -H "$AUTH" -H 'Content-Type: application/json' -d '{"name":"Smoke Test"}')
ID=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])' <<<"$GAME")
printf 'test place bytes' > "$TMP/test.rbxl"
curl -fsS -X PUT "$BASE/api/games/$ID/file?filename=test.rbxl" -H "$AUTH" --data-binary "@$TMP/test.rbxl"
curl -fsS -X POST "$BASE/api/games/$ID/publish" -H "$AUTH"
curl -fsS "$BASE/api/games" -H "$AUTH"
curl -fsS "$BASE/api/games/$ID/download" -H "$AUTH" -o "$TMP/download.rbxl"
cmp "$TMP/test.rbxl" "$TMP/download.rbxl"
echo 'MVP API smoke test passed.'
