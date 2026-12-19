# BetterPrivacy for Developers

**Product decision · 20 December 2026**  
Ship Tarnkappe as an open-source Rust detector with a hosted API. Let LiteLLM and Kong manage model routing, credentials and provider compatibility. Keep training and reference evaluation in Python.

## First customer and use case

A developer building a support assistant needs to summarize tickets without sending customer names and contact details to an external model. They can run Tarnkappe next to their app, or call BetterPrivacy on Render when they are comfortable sending the original text to a managed service.

Given “Contact Laura Becker at laura@example.org”, the desired model input is “Contact [PERSON] at [EMAIL]”. The developer should be able to inspect what changed, test on synthetic data and choose which workflows use the service.

## Delivery sequence

| Milestone | What developers can do | Evidence required |
| --- | --- | --- |
| Rust preview | Pipe UTF-8 text into a CLI, detect spans and redact using the existing quantized tagger | Python and Rust agree on model spans for fixed multilingual examples. Report differences from the full Python pipeline separately. |
| Developer API | Use the same binary as a local HTTP server or a protected Render preview | Synthetic tests exercise authentication, limits, Unicode offsets, readiness and failure responses. |
| Agent tools | Invoke detect_pii and redact_pii over local MCP stdio | A client initializes, discovers tools and receives redacted results without server logs on stdout. |
| LiteLLM | Inspect text before an upstream call through its generic HTTP guardrail | A test upstream receives only transformed text. Requests fail closed on detector failure. |
| Production pilot | Run a paid workload with tenant-specific policies and usage limits | Measure misses, over-redaction, latency and cost on held-out support messages and tool outputs. |

## Boundaries that matter

* The CLI and local MCP server run without a network request. A hosted call transfers the original text to BetterPrivacy. A tool called after a cloud model saw a message cannot undo that disclosure.
* The preview targets plain text. Structured tool calls, attachments, embedded credentials and streaming responses need separate coverage. Treat unsupported payloads explicitly. Never rewrite JSON field names as prose.
* Detection returns types and end-exclusive Unicode character offsets. Redaction returns transformed text. Avoid logging request bodies, matched values or authorization headers. Do not retain a lookup table in the preview.
* Future pseudonyms should be stable within one request. Reversible mappings require scoped authorization, expiry and separate review. An agent should have no default permission to restore values.
* The existing Python API stays available. This Rust preview has a smaller contract and different entity post-processing. Keep Python training, the model notice and the original weight license with each distribution.

## Integration strategy

Start with the [LiteLLM Generic Guardrail API](https://docs.litellm.ai/docs/adding_provider/generic_guardrail_api). Handle text arrays in order, keep the same number of entries and block unsupported inputs. Verify behavior against a pinned LiteLLM release before advertising compatibility. Ship a native plugin only if configuration or response restoration requires it.

Next evaluate [Kong AI Custom Guardrail](https://developer.konghq.com/plugins/ai-custom-guardrail/) for blocking and [Request Callout](https://developer.konghq.com/plugins/request-callout/) for JSON rewriting. Verify edition requirements and demand before maintaining a Lua plugin. Defer hosted MCP, SDKs and a management dashboard until the underlying API is stable.

## Release and business criteria

Use a separate Frankfurt Render preview with one warm model per process, bounded concurrency, a secret bearer key and a public readiness probe. Keep the existing service and main branch untouched. Use synthetic traffic until the hosting, logging and data-handling settings are reviewed. Roll back by suspending the preview or redeploying its last verified commit.

Test English, German, French and Spanish. Count a leak if any sensitive character survives. Measure unnecessary masking separately, including changes to developer vocabulary and identifiers. Track median and p95 latency at 100, 1,000 and 10,000 characters, cold start, peak memory and cost per million characters. Compare with the Python reference on identical hardware before making speed claims.

Keep self-hosted processing free. Test willingness to pay for managed capacity, team controls and reporting. Treat €9, €39 and €149 monthly tiers as interview prompts until cost and usage data support quotas. Start with three teams running LiteLLM and measure repeat use, manual corrections and time to the first successful protected request.
