#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export COMPOSE_PROJECT_NAME="kong-test-$$"
export TARNKAPPE_API_KEY="$(openssl rand -hex 32)"
export DEMO_FILE="$(mktemp)"
trap 'docker compose down --volumes; rm -f "$DEMO_FILE"' EXIT
cat >"$DEMO_FILE" <<YAML
_format_version: "3.0"
services:
  - name: demo
    url: http://upstream:8000
    routes:
      - name: chat
        paths: [/v1/chat/completions]
        strip_path: false
    plugins:
      - name: betterprivacy
        config:
          origin: http://detector:8080
          api_key: "$TARNKAPPE_API_KEY"
YAML
chmod 644 "$DEMO_FILE"
trap 'docker compose logs --tail 35 kong' ERR
docker compose up -d --wait --wait-timeout 120
endpoint=http://127.0.0.1:18084/v1/chat/completions
body='{"model":"demo","messages":[{"role":"system","content":"hello"},{"role":"user","content":"Email demo@example.org"}]}'
curl -fsS --json "$body" "$endpoint" |
  python3 -c 'import json,sys; assert json.load(sys.stdin)["choices"][0]["message"]["content"]=="PASS"'
for payload in '{"model":"demo","messages":[{"role":"user","content":"{}"}]}' '{"model":"demo","messages":[{"role":"user","content":"hello"}],"tools":[]}'; do
  test "$(curl -sS -o /dev/null -w '%{http_code}' --json "$payload" "$endpoint")" = 422
done
docker compose stop detector
test "$(curl -sS -o /dev/null -w '%{http_code}' --json "$body" "$endpoint")" = 503
docker compose exec -T upstream python -c '
import urllib.request,json
assert json.load(urllib.request.urlopen("http://127.0.0.1:8000/"))["calls"]==1'
