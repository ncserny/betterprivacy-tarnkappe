#!/usr/bin/env bash
# Run after rust/build.sh with Node 20+ and Python 3.10+.
set -euo pipefail
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
cleanup() {
  for pid in "${server_pid:-}" "${stub_pid:-}"; do
    if [[ -n "$pid" ]]; then
      kill "$pid" || true
      wait "$pid" || true
    fi
  done
  rm -rf "$stage"
}
trap cleanup EXIT
cp -R sdk/typescript sdk/python sdk/check.mjs sdk/check.py "$stage/"
python3 -m venv "$stage/env"
"$stage/env/bin/python" -m pip install "$stage/python"
(cd "$stage/typescript" && npm install --no-audit --no-fund && npm pack --pack-destination "$stage")
npm install --prefix "$stage" --no-audit --no-fund "$stage"/*.tgz
export TARNKAPPE_MODEL="${TARNKAPPE_MODEL:-$PWD/rust/target/model}"
export ORT_DYLIB_PATH="$TARNKAPPE_MODEL/libonnxruntime.so"
export TARNKAPPE_API_KEY="$(openssl rand -hex 32)"
export BETTERPRIVACY_API_KEY="$TARNKAPPE_API_KEY"
PORT=18083 BIND=127.0.0.1 "${TARNKAPPE_BIN:-rust/target/release/tarnkappe}" serve &
server_pid=$!
curl -fsS --retry 5 --retry-connrefused http://127.0.0.1:18083/healthz
kill -0 "$server_pid"
# The hosted API's other routes (skill check, tracker check, breaches, usage) get a stand-in.
python3 sdk/stub.py 18084 &
stub_pid=$!
curl -sS -o /dev/null --retry 5 --retry-connrefused http://127.0.0.1:18084/v1/usage
"$stage/env/bin/python" "$stage/check.py"
node "$stage/check.mjs"
