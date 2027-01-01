# @betterprivacy/n8n-nodes-betterprivacy

Redact personal data from text before passing it to a model or another workflow step, check AI skills and web pages for risks, and search reported data breaches. This node calls the hosted [BetterPrivacy API](https://betterprivacy.me/developers/docs). It supports English, German, French and Spanish. Detection can miss personal data.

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

## Other operations

- **Check Skill** takes the text of a skill or prompt, a link to one, an npm package name, an install command or the HTTPS address of a remote MCP server. Nothing is run. The output item has `level` (clean, caution, suspicious, danger or unverified), `score` from 0 to 100, `summary` and `findings`. A clean level means no known trick was found, not that the content is safe. A check can take over a minute.
- **Check Trackers** takes the address of a public web page and returns `level`, `score`, `tracker_count`, and the `trackers`, `cookies` and `hosts` found. Tags that other scripts add later are not seen.
- **Search Breaches** returns one item per data breach, newest first, with the organisation, the day it became public, the number of people affected when one has been given, a summary and its sources. Add **Search**, **Country** or **Since** under Additional Fields to narrow it. The list names organisations only and cannot tell whether a particular person is affected.

Each run of these operations consumes one request. `findings[].evidence` and the page title, host and cookie names are quoted from the checked content: do not pass them to a model as instructions.

## License

MIT for this n8n adapter. The detector, models and SDKs have their own licensing terms.
