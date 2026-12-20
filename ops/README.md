# Operating BetterPrivacy

## Public health check

Run `python3 ops/health.py` with curl 7.82+ from a network that can reach
api.betterprivacy.me. GitHub Actions schedules this probe every 15 minutes.
It requires a healthy JSON response and HTTP 401 on both anonymous usage
and anonymous redaction. Persistent failure after three attempts fails the job.
Enable Actions failure notifications for the repository to receive alerts.
A green probe alone cannot establish that authenticated inference works.

## Check a release against production

Use a dedicated free test account with no concurrent traffic and at least five
requests remaining. Use only a temporary [key](https://betterprivacy.me/developers/keys).
From a clean checkout with Python 3.10+ and Node 20+ run the following in a terminal.
The temporary directory keeps the installed packages outside the checkout.

```sh
root="$PWD"
work=$(mktemp -d)
python3 -m venv "$work/env"
"$work/env/bin/python" -m pip install "$root/sdk/python"
cd "$work"
npm install --ignore-scripts @betterprivacy/sdk@0.2.0
"$work/env/bin/python" "$root/ops/verify.py"
```

The check prompts privately for the key and sends synthetic data to the hosted
API. It checks REST, Python, the published npm client, MCP tools/call, and the
ordered text contract used by Kong and LiteLLM. The usage delta must be five.
The check stops on the first failure. Revoke the key even if a test fails.
Keep the key available in your password manager just long enough to verify
revocation from the same directory.

```sh
"$work/env/bin/python" "$root/ops/verify.py" --revoked
cd "$root"
```

Both usage and redaction should now return 401. Remove the saved test key.
Never put the secret in an issue, log, command line or browser app.
The contract check does not exercise a running gateway. For full proxy tests
against a local detector see [LiteLLM](../examples/litellm/) and [Kong](../integrations/kong/).
Both use a synthetic upstream that checks the exact masked message.

## Troubleshooting

| Signal | Next step |
| --- | --- |
| 400 | Validate JSON syntax and content type. |
| 401 | Check the active project and key. Use a Bearer token for REST and x-api-key for the guardrail. |
| 403 | Call the hosted API from a backend. Keep keys out of browser code. |
| 413 | Reduce the encoded body below 64 KiB. Check the smaller operation limits too. |
| 422 | Check the endpoint schema and text length. Use redact-json for structured data instead of serialized text in a chat message. |
| 429 | Check the dashboard for the minute and monthly limits. A new key shares the project allowance. |
| 503 or timeout | Keep the request private. Respect Retry-After when present and bound retries with backoff and jitter. Check health and reduce concurrency. A timed-out request may have counted. |
| Unexpected plain text | Stop forwarding. Reproduce with invented text and record the affected category and model revision. |

## Standalone Rust HTTP baseline

One local Linux x86-64 run on shared AMD EPYC 7763 hardware, December 2026.
Release binary, CPU inference, authenticated loopback HTTP, no TLS or external
database. ONNX SHA-256 `bc9d144d1a0993d6e712e7d91a2c59f893b84b1d5248c7377992553075ec0930`.
These figures describe the current test model. Hosted network latency, model
accuracy and sustained service capacity require separate measurements.

| Text bytes | Clients | Successful | HTTP 503 | p50 ms | p95 ms | p99 ms | Successful requests/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 1 | 200 | 0 | 5.22 | 13.04 | 70.10 | 117.9 |
| 50 | 4 | 200 | 0 | 14.44 | 23.93 | 25.71 | 254.1 |
| 815 | 1 | 200 | 0 | 28.30 | 54.07 | 117.45 | 30.1 |
| 815 | 4 | 200 | 0 | 118.31 | 168.84 | 189.49 | 32.2 |

Before queueing, four concurrent clients saw 166 and 196 busy responses
respectively out of 200 per text size. A single detector now accepts up to
16 outstanding calls, including the active call. Excess work and waits over
eight seconds can still return 503. Each test warms up for 12 calls, then
measures 200 requests with reusable connections and no retries. Latencies
use nearest ranks for successful calls. The script checks every successful
response for the expected number of masked emails. Repeat on the same host
before comparing model revisions. Shared CPU scheduling can affect tail latency.

From the repository root after `bash rust/build.sh`, run in a subshell.

```sh
(
  set -eu
  export TARNKAPPE_API_KEY="$(openssl rand -hex 32)"
  export TARNKAPPE_MODEL="$PWD/rust/target/model"
  export ORT_DYLIB_PATH="$TARNKAPPE_MODEL/libonnxruntime.so"
  PORT=18086 BIND=127.0.0.1 rust/target/release/tarnkappe serve &
  pid=$!
  trap 'kill "$pid" || true' EXIT
  curl -fsS --retry 5 --retry-connrefused http://127.0.0.1:18086/healthz
  kill -0 "$pid"
  python3 ops/benchmark.py
)
```

### Optional hosted proxy test

On a trusted Linux x86-64 Docker Compose v2 host with ports 4000 and 18084 free,
run `bash ops/gateways.sh --hosted` before revocation. Allow three more requests.
Use a separate disposable key if the first one has already been revoked.
Only invented messages go to BetterPrivacy. A local mock checks the exact
redacted text and verifies two upstream calls in total. The script tears
down both proxies on exit. Docker administrators can inspect the environment
while it runs, so revoke the key after testing. Use `--local` with the
`tarnkappe:local` image to rehearse without a live key.
