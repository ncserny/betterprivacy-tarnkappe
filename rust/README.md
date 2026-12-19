# Tarnkappe Rust preview

Run the four-language ONNX tagger on CPU. The binary supports stdin, local MCP stdio and an authenticated HTTP service. See the [product brief](../docs/BetterPrivacy-MVP.md) for milestones.

## Build and verify

From the repository root on Linux x86-64, use stable Rust (1.88+), Python 3.12 with venv and the checked-in model files.

```sh
bash rust/build.sh
cd rust
export ORT_DYLIB_PATH="$PWD/target/model/libonnxruntime.so"
export TARNKAPPE_MODEL="$PWD/target/model"
echo 'Contact Laura Becker at demo@example.org' | target/release/tarnkappe redact
python3 smoke.py
```

The build converts the vector tables and copies ONNX Runtime from its Linux wheel. Deploy the executable **and** the model directory, including notices and the shared library. Python is only needed for packaging, tests and training. Code is Apache-2.0, model weights are CC BY-SA 4.0. Preserve upstream runtime and third-party notices when redistributing.

## REST

Run `target/release/tarnkappe serve` in the same shell. By default only 127.0.0.1:8080 is bound. Set PORT and BIND to override. Non-loopback binding requires TARNKAPPE_API_KEY (32+ characters). Use a random secret and HTTPS outside the local machine. The Render preview uses a separate key stored in the service environment.

```sh
curl -sS http://127.0.0.1:8080/v1/redact -H 'Content-Type: application/json' \
  -d '{"text":"Send a receipt to demo@example.org"}'
```

Use the same body for POST /v1/detect. Its spans use end-exclusive Unicode scalar offsets. GET /healthz is public. For hosted requests add an Authorization header with the Bearer scheme. Avoid live personal data during preview. One inference at a time, 16 KiB of text, 64 KiB HTTP body. Concurrent calls may get 503. Reject unsupported input on 422 and avoid silently forwarding the original text.

## MCP stdio

Configure the client with an absolute executable path and these two environment variables. A local tool cannot prevent disclosure that already happened in a cloud conversation.

```json
{"mcpServers":{"betterprivacy":{
  "command":"/opt/tarnkappe/tarnkappe",
  "args":["mcp"],
  "env":{"TARNKAPPE_MODEL":"/opt/tarnkappe/model","ORT_DYLIB_PATH":"/opt/tarnkappe/model/libonnxruntime.so"}
}}}
```

Tools accept one string field named text. detect_pii returns positions, redact_pii returns masked text and a count.

## LiteLLM text adapter

POST /beta/litellm_basic_guardrail_api accepts a texts array of up to 32 entries. Use a pre-call guardrail, preserve ordering and fail closed. Example for local testing with both processes on the same host, with a matching API key configured in both environments.

```yaml
guardrails:
  - guardrail_name: betterprivacy
    litellm_params:
      guardrail: generic_guardrail_api
      mode: pre_call
      default_on: true
      api_base: http://127.0.0.1:8080
      api_key: os.environ/TARNKAPPE_API_KEY
      fail_on_error: true
      unreachable_fallback: fail_closed
```

LiteLLM sends x-api-key on this route. The remaining protected endpoints require bearer authentication. Only the texts array is inspected. Restrict this preview to plain text without tools, images, files or structured data.

### Reproduce the checks

After building, run these from the rust directory. Use a separate environment for LiteLLM.

```sh
cargo test --release --locked
python3 smoke.py
# With the Python reference dependencies installed
PYTHONPATH=.. python3 compare.py
PYTHONPATH=.. python3 challenge_score.py
python3 -m venv target/litellm
target/litellm/bin/pip install 'litellm[proxy]==1.114.2'
PATH="$PWD/target/litellm/bin:$PATH" python3 test_litellm.py
```

The proxy test uses temporary credentials and local ports 18401 and 18402. It checks the complete upstream body for a leaked synthetic email, verifies blocking for a serialized JSON object, then stops the detector and ensures the mock receives no further calls. Expected negative tests produce LiteLLM error logs. The test uses no external model provider. Production gateway logging must be reviewed separately.

The comparison uses 27 small examples. It keeps names together and maps ORGANIZATION to ORG. Agreement with the reference on these examples measures regression coverage, not accuracy on customer data.

## Known gaps

The preview checks IBAN, payment card, Spanish DNI/NIE, French NIR, Belgian national register and Swiss AHV checksums. It also recognizes email (including %40), IPv4, common phone formats, postal codes and company suffixes. The Python phone library, name splitting, organization classifier, registration number exclusions and page profile remain outside this preview. Expect misses and false positives. Do not rely on this as the only privacy control. There is no restoration, credential scanner, hosted MCP or billing.

## Development benchmark

On the 87 fictional English and German records in the repository challenge set, the updated Rust preview and Python reference each covered 353 of 370 marked values in full. Rust masked 457 additional non-space characters outside the labels, Python 442. The count ignores entity type and treats even one exposed non-space character as a miss. These examples informed rule changes, so use a separate holdout before making production accuracy claims.
