# BetterPrivacy for self-hosted n8n

Development package for n8n-workflow 2.x. Run `npm install`, `npm test` and `npm pack` here. Install the resulting tarball into the nodes directory of your self-hosted test instance and restart n8n. This package has not been submitted for n8n verification.

Create a BetterPrivacy API credential with a project key. Add the BetterPrivacy node before your AI node. Set Text to `{{ $json.text }}`. Use the resulting text field as the sole input to the next node. Test with `Email demo@example.org` and expect `Email [EMAIL]` and count 1.

Each item sends the original text to the hosted API and consumes a request. Only text and count are returned. The node stops on failed requests. Keep error handling set to stop the workflow. Earlier nodes and saved execution data may still contain the original text. Review retention and access controls before using sensitive data. Detection can miss personal data.
