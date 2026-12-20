#!/usr/bin/env bash
# Run only on a trusted host. Docker administrators can inspect container env.
set -euo pipefail
set +x
cd "$(dirname "$0")/.."
case "${1:-}" in
  --hosted)
    origin=https://api.betterprivacy.me
    read -rs -p 'Disposable BetterPrivacy test key: ' BETTERPRIVACY_API_KEY </dev/tty
    echo
    [[ "$BETTERPRIVACY_API_KEY" =~ ^bp_[a-f0-9]{64}$ ]] || exit 2
    ;;
  --local)
    origin=http://detector:8080
    BETTERPRIVACY_API_KEY=$(openssl rand -hex 32)
    ;;
  *) echo 'Choose --local or --hosted' >&2; exit 2 ;;
esac
export BETTERPRIVACY_API_KEY
export LITELLM_MASTER_KEY="sk-$(openssl rand -hex 32)"
export BETTERPRIVACY_BASE_URL="$origin"
export COMPOSE_PROJECT_NAME="bp-verify-$(openssl rand -hex 6)"
work=$(mktemp -d)
compose() { docker compose --project-directory "$PWD" -f "$work/compose.yml" "$@"; }
cleanup() {
  compose down --volumes --remove-orphans || echo "Check Docker cleanup for $COMPOSE_PROJECT_NAME" >&2
  rm -f "$work/compose.yml" "$work/kong.yml"
  rmdir "$work"
}
trap cleanup EXIT
cat >"$work/kong.yml" <<YAML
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
          origin: $origin
          api_key: "{vault://env/betterprivacy-api-key}"
YAML
chmod 644 "$work/kong.yml"
export BP_KONG_CONFIG="$work/kong.yml"
cat >"$work/compose.yml" <<'YAML'
services:
  upstream:
    image: python:3.12-slim-bookworm
    command: ["python", "-B", "/mock.py"]
    volumes: ["./examples/litellm/mock.py:/mock.py:ro"]
    networks: [private]
  proxy:
    build: ./examples/litellm
    environment:
      LITELLM_MASTER_KEY:
      BETTERPRIVACY_BASE_URL:
      BETTERPRIVACY_API_KEY:
      DEMO_UPSTREAM: http://upstream:8000/v1
    ports: ["127.0.0.1:4000:4000"]
    networks: [private, public]
  kong:
    image: kong:3.9
    environment:
      KONG_DATABASE: "off"
      KONG_DECLARATIVE_CONFIG: /tmp/demo.yml
      KONG_ADMIN_LISTEN: "off"
      KONG_PLUGINS: bundled,betterprivacy
      KONG_LUA_SSL_TRUSTED_CERTIFICATE: system
      KONG_NGINX_MAIN_ENV: BETTERPRIVACY_API_KEY
      BETTERPRIVACY_API_KEY:
    ports: ["127.0.0.1:18084:8000"]
    networks: [private, public]
    volumes:
      - ./integrations/kong/handler.lua:/usr/local/share/lua/5.1/kong/plugins/betterprivacy/handler.lua:ro
      - ./integrations/kong/schema.lua:/usr/local/share/lua/5.1/kong/plugins/betterprivacy/schema.lua:ro
      - ${BP_KONG_CONFIG}:/tmp/demo.yml:ro
    healthcheck:
      test: ["CMD", "kong", "health"]
      interval: 3s
      retries: 20
  detector:
    profiles: [local]
    image: tarnkappe:local
    environment:
      TARNKAPPE_API_KEY: ${BETTERPRIVACY_API_KEY}
    networks: [private]
networks:
  private:
    internal: true
  public: {}
YAML
if [[ "$1" == --local ]]; then export COMPOSE_PROFILES=local; else unset COMPOSE_PROFILES; fi
compose up -d --wait --wait-timeout 120 --build
python3 examples/litellm/check.py
body='{"model":"demo","messages":[{"role":"system","content":"hello"},{"role":"user","content":"Email demo@example.org"}]}'
curl --max-time 20 -fsS --json "$body" http://127.0.0.1:18084/v1/chat/completions |
  python3 -c 'import json,sys; sys.exit(json.load(sys.stdin)["choices"][0]["message"]["content"] != "PASS")'
compose exec -T upstream python -c '
import urllib.request,json,sys
sys.exit(json.load(urllib.request.urlopen("http://127.0.0.1:8000/", timeout=5))["calls"] != 2)'
echo 'Both proxies forwarded only the expected masked messages'
