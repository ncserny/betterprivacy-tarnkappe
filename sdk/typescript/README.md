# BetterPrivacy TypeScript SDK

Server-side ESM for Node.js 20+. From this directory run `npm install` and
`npm pack`, then install the generated tarball in your application.
Set `BETTERPRIVACY_API_KEY` in the server environment using a
[project key](https://betterprivacy.me/developers/keys).

```ts
import { BetterPrivacy } from "@betterprivacy/sdk";

const bp = new BetterPrivacy();
console.log((await bp.redact("Email demo@example.org")).text); // Email [EMAIL]
console.log(await bp.batch(["demo@example.org", "demo@example.org"], "pseudonymize"));
console.log((await bp.redactJson({email: "demo@example.org"})).data);
```

For local inference use `new BetterPrivacy({baseUrl: "http://127.0.0.1:8080", apiKey: localKey})`.
The default timeout is 10000 milliseconds. Catch `BetterPrivacyError` and inspect
`error.status` for HTTP failures. Each method makes one request.

## Reversible masking

```ts
const protectedPrompt = await bp.protect("Send a receipt to demo@example.org");
try {
  const reply = await callYourModel(protectedPrompt.text); // Complete text response
  const displayText = protectedPrompt.restore(reply);
} finally {
  protectedPrompt.close();
}
```

The detector receives the original input. Use a local endpoint for offline detection.
Only send `protectedPrompt.text` to the model. The mapping stays in the Node process.
Restoration substitutes exact tokens once per response, with a five-minute deadline.
Close the object to release its mapping immediately on cancellation. Keep restored
text within the original user's session. Detection can miss personal data.
