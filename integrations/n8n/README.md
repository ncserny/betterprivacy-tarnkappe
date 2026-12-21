# @betterprivacy/n8n-nodes-betterprivacy

Redact personal data from text before passing it to a model or another workflow step. This node calls the hosted [BetterPrivacy API](https://betterprivacy.me/developers/docs). It supports English, German, French and Spanish. Detection can miss personal data.

## Installation

On a self-hosted n8n instance with community nodes enabled, open **Settings → Community nodes → Install** and enter [`@betterprivacy/n8n-nodes-betterprivacy`](https://www.npmjs.com/package/@betterprivacy/n8n-nodes-betterprivacy). For local development, run `npm install`, `npm test`, `npm run lint` and `npm run scan` from this directory. Use `npm pack` to build a tarball for a self-hosted test instance.

## Credentials

Create a project key on the [BetterPrivacy keys page](https://betterprivacy.me/developers/keys). In n8n, create a **BetterPrivacy API** credential and paste the key into **API Key**. The credential test requests usage details without sending sample text. Keep the key out of workflow fields.

## Example workflow

1. Add a Manual Trigger and an Edit Fields node. Set the string field `text` to `Email demo@example.org`.
2. Connect BetterPrivacy, select **Redact**, choose your credential and set **Text** to the expression `{{ $json.text }}`.
3. Execute the workflow. The output item should contain `{"text":"Email [EMAIL]","count":1}`.
4. In the next node use only `{{ $json.text }}` from BetterPrivacy. Referencing Edit Fields directly would expose the original input.

Each item sends the original text to BetterPrivacy and consumes one request. The output contains only the redacted text and detection count. The node stops on failed requests or invalid responses. Keep the error setting on **Stop Workflow**. Earlier nodes and saved execution data may still contain the original text. Review retention and permissions before processing sensitive data.

## License

MIT for this n8n adapter. The detector, models and SDKs have their own licensing terms.
