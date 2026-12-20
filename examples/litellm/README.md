# Protect plain-text LiteLLM prompts with BetterPrivacy

Use this demo to see exactly what reaches a model provider. It runs LiteLLM 1.114.2, the Rust detector and a local stand-in for an OpenAI chat endpoint. No model account or BetterPrivacy subscription is needed.

## Run the regression test

Start with Docker Compose v2 on Linux x86-64, Bash, OpenSSL and Python 3. Use a free local port 4000. From the repository root run

```sh
bash examples/litellm/test.sh
```

The initial build downloads dependencies and compiles Rust. The script creates temporary keys, starts the three services and checks the following before tearing down the stack.

| Input | Expected at the mock provider |
| --- | --- |
| Two user messages, `hello` and `Email demo@example.org` | `hello` then `Email [EMAIL]`, with no original address anywhere in the body |
| Serialized JSON containing an email | No request |
| Plain text while the detector is stopped | No request |

Only LiteLLM is published on the host, at `127.0.0.1:4000`. Use synthetic inputs only. The mock accepts a specific test fixture and returns PASS or FAIL. It does not generate text.

## Add to an existing proxy

Merge the following list entry under your existing `guardrails` key. Keep your own model list and proxy settings. Use a separate proxy or a dedicated route for plain text while testing.

```yaml
guardrails:
  - guardrail_name: betterprivacy
    litellm_params:
      guardrail: generic_guardrail_api
      mode: pre_call
      default_on: true
      api_base: os.environ/BETTERPRIVACY_BASE_URL
      api_key: os.environ/BETTERPRIVACY_API_KEY
      fail_on_error: true
      unreachable_fallback: fail_closed
```

Choose one deployment and set both variables **on the LiteLLM process**.

| Deployment | BETTERPRIVACY_BASE_URL | BETTERPRIVACY_API_KEY |
| --- | --- | --- |
| Hosted | `https://api.betterprivacy.me` | [Create a project key](https://betterprivacy.me/developers/keys) and supply it through your secret manager |
| Self-hosted | `http://detector:8080` on the example network | Same local random secret as the detector's `TARNKAPPE_API_KEY` |

LiteLLM appends `/beta/litellm_basic_guardrail_api` and sends the key in `x-api-key`. Use HTTPS across network boundaries. Hosted mode sends original text to BetterPrivacy and uses your project quota. Local mode keeps inference on your infrastructure. The demo uses local mode.

Restart LiteLLM and inspect a synthetic request at a controlled upstream before enabling real traffic. Check missing or revoked keys, timeouts, quota exhaustion and detector downtime. Never retry by sending the original request directly to the provider.

## Scope

This preview processes the text entries supplied by LiteLLM, up to 32 entries and 16 KiB of text in total, within a 64 KiB HTTP request. Validate your incoming request schema before LiteLLM. Reject files, multimodal content, tool calls and structured payloads at ingress. Fields omitted from the guardrail request cannot be inspected. Review proxy logs, tracing and caches for raw data. This is input redaction only, with no response restoration. Detection can miss PII.

[Standalone Rust runtime](../../rust/README.md) · [Hosted reference](https://api.betterprivacy.me/docs)
