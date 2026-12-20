#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export BETTERPRIVACY_API_KEY="$(openssl rand -hex 32)"
export LITELLM_MASTER_KEY="sk-$(openssl rand -hex 32)"
export COMPOSE_PROJECT_NAME="tarnkappe-test-$$"
trap 'docker compose down --volumes' EXIT
docker compose up -d --build
python3 check.py
docker compose stop detector
python3 check.py --offline
docker compose exec -T upstream python -c '
import json, urllib.request
with urllib.request.urlopen("http://127.0.0.1:8000/") as res:
    assert json.load(res)["calls"] == 1, "unexpected upstream traffic"
'
