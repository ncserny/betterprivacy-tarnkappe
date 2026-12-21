# Redact text before AI in n8n

Import one JSON file from the workflow menu. The standard version uses HTTP Request and built-in AI nodes. The second version uses the [BetterPrivacy community node](../) on self-hosted n8n. Both call the hosted preview. **Use invented data only.**

| Workflow | Standard | Community node | Check |
| --- | --- | --- | --- |
| Summarize an email | [JSON](email.json) | [JSON](email-node.json) | The summary should mention Friday. No email is sent. |
| Classify a ticket | [JSON](tickets.json) | [JSON](tickets-node.json) | Expect billing. Validate the label before routing. |
| Index a document | [JSON](documents.json) | [JSON](documents-node.json) | Inspect the text stored in Qdrant. Each run inserts new points. |

1. [Create a test key](https://betterprivacy.me/developers/keys). Enter the key alone in a Bearer Auth credential, or use a BetterPrivacy API credential for the community node.
2. Connect OpenAI. For indexing, also connect Qdrant and create a test collection named `redacted_documents` with 1536 dimensions and Cosine distance for text-embedding-3-small. Provider fees may apply.
3. Execute the redaction step first. Check that `demo@example.org` became `[EMAIL]`. Run the full example and inspect the downstream input.
4. To change the sample, edit the text field. For a test trigger map only one synthetic plain-text body per execution. Keep headers, attachments, source metadata and previous node outputs out of the model input.

n8n and the hosted API see the original text. Check execution history, pinned data, logging and provider retention. Keep Stop Workflow enabled. Invalid or empty results do not proceed. Detection can miss data and a zero count can pass unchanged text through. Treat model output as untrusted.

## Monitor dropped items

Check the output count of **Require valid text** as well as the workflow status. In a simulated HTTP 200 response with a boolean count and the original address, the HTTP workflows ended successfully with no downstream items. The community node workflows raised an error. Neither variant contacted the provider. If you need alerts for dropped items, count them without logging the rejected body.

Tested on n8n 2.50.17 with community node 0.1.2, local Rust redaction and simulated OpenAI and Qdrant endpoints. All six examples passed masked text onward. Invalid credentials stopped all six before a provider call. Live model output quality and hosted storage were not tested.
