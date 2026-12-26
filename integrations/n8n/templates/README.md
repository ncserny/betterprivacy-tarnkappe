# Redact text before AI in n8n

Import one JSON file from the workflow menu. The standard version uses HTTP Request and built-in AI nodes. The second version uses the [BetterPrivacy community node](../) on self-hosted n8n. Both call the hosted preview. **Use invented data only.**

| Workflow | Standard | Community node | Check |
| --- | --- | --- | --- |
| Summarize an email | [JSON](email.json) | [JSON](email-node.json) | The summary should mention Friday. No email is sent. |
| Classify a ticket | [JSON](tickets.json) | [JSON](tickets-node.json) | Expect the billing queue. Inspect the proposed label before acting. |
| Index a document | [JSON](documents.json) | [JSON](documents-node.json) | Inspect the text stored in Qdrant. Each run inserts new points. |

1. [Create a test key](https://betterprivacy.me/developers/keys). Enter the key alone in a Bearer Auth credential, or use a BetterPrivacy API credential for the community node.
2. Connect OpenAI. For indexing, also connect Qdrant and create a test collection named `redacted_documents` with 1536 dimensions and Cosine distance for text-embedding-3-small. Provider fees may apply.
3. Execute the redaction step first. Check that `demo@example.org` became `[EMAIL]`. Run the full example and inspect the downstream input.
4. To change the sample, edit the text field. For a test trigger map only one synthetic plain-text body per execution. Keep headers, attachments, source metadata and previous node outputs out of the model input.

n8n and the hosted API see the original text. Check execution history, pinned data, logging and provider retention. Keep Stop Workflow enabled. Invalid or empty results do not proceed. Detection can miss data and a zero count can pass unchanged text through. Treat model output as untrusted.

## Monitor dropped items

Check the output count of **Require valid text** as well as the workflow status. In a simulated HTTP 200 response with a boolean count and the original address, the HTTP workflows ended successfully with no downstream items. The community node workflows raised an error. Neither variant contacted the provider. If you need alerts for dropped items, count them without logging the rejected body.

Tested on n8n 2.50.17 with community node 0.1.2, local Rust redaction and simulated OpenAI and Qdrant endpoints. All six examples passed masked text onward. Invalid credentials stopped all six before a provider call. Live model output quality and hosted storage were not tested.

## Ticket review and local verification

The ticket templates accept billing, access or technical after trimming whitespace and normalizing case. Other and unexpected text go to review. Each output emits just a fixed queue name. A valid label can still be wrong. Inspect suggestions before taking any external action.

On 21 December 2026 all six examples also ran against local Rust, a Qwen3 0.6B test server and Qdrant 1.20.4. The test server used padded local vectors to verify insertion and readback, without measuring retrieval quality. The sample email retained Friday, the duplicate charge went to billing and the stored policy contained the masked email. A separate unrelated merchandise question was misclassified by the local model. These checks do not establish OpenAI behavior.

## Optional live check

The [n8n live template check](https://github.com/ncserny/betterprivacy-tarnkappe/actions/workflows/n8n-live.yml) runs manually on main. It imports the three standard HTTP templates into temporary n8n, uses a disposable Qdrant collection and tests the synthetic examples against hosted BetterPrivacy and OpenAI. It does not publish to the n8n directory.

Configure OPENAI_API_KEY and BETTERPRIVACY_API_KEY as Actions secrets in the n8n-live environment. Use dedicated restricted test keys. A normal run makes three redaction requests, two chat completions and one embedding request. Provider charges and automatic retries are possible. The job checks the outputs and discards the containers without uploading execution data. Remove the test keys when finished.

## Production-style support intake (review first)

Import [support-intake.json](support-intake.json) as a separate workflow. It uses only built-in n8n nodes and works independently of the community-node review. It does not update a help desk or send replies. The manual trigger uses one invented ticket; the webhook is inactive until you publish the workflow.

1. Configure a **Header Auth** credential for the webhook with a unique, random secret (e.g. header name `X-Intake-Key`). Configure separate **Bearer Auth** credentials for BetterPrivacy and OpenAI in the corresponding HTTP Request nodes. Never put keys in the workflow JSON. Use invented data with the hosted BetterPrivacy preview. For real data, configure an approved redaction endpoint and review data retention and processing terms first.
2. Run the synthetic sample; it should suggest `billing`. The model is sent only the text returned by redaction, not the ticket ID, webhook headers, original body or any other input fields. If needed, change the OpenAI model to one supporting JSON Schema structured output.
3. Publish only after you have tested with your own credentials and an approved HTTPS deployment. POST one JSON object with an opaque UUID and a string of 1–8,000 characters, for example:

   ```json
   {"ticket_id":"476f97f8-8566-4b6f-9f62-3a4da4200e11","text":"I was billed twice. Contact demo@example.org about a refund."}
   ```

4. The caller receives a fixed-schema JSON decision (`ticket_id`, `queue`, `reason`, `requires_human_review`). A valid UUID is echoed to allow correlation in the caller's own support system. Do not use an email, customer name or other personal identifier as the ticket ID. `review` is a normal outcome, not a workflow error: route invalid input, malformed/failed redaction, zero detections, unchanged text, model failure, refusal or uncertain/unexpected categories to a trusted human reviewer using the original help-desk ticket. Do not retry with the unmasked body. Treat suggested queues as recommendations; review before acting.

The conservative masking gate requires a positive integer detection count and a changed, nonempty string before a model request. This intentionally routes even non-PII text with zero detections to review. It does **not** prove the returned text is free of PII. n8n and the configured redactor receive the original body; the model sees the detector's output. Disable execution storage, pinned data, external tracing, request/body logging and failure payload propagation, and verify your deployment's retention policy. The template turns off n8n success/error/manual execution saving and execution-progress persistence. Manual UI runs may still display input and intermediate data; use synthetic tickets only.

Run `node integrations/n8n/test-support-intake.cjs` from the repository root for deterministic contract and branch tests. A disposable n8n runtime test with synthetic providers is recommended before distribution; no production provider keys or real customer data are required for that test.
