import assert from "node:assert/strict";
import { BetterPrivacy, BetterPrivacyError } from "@betterprivacy/sdk";

const baseUrl = "http://127.0.0.1:18083";
const client = new BetterPrivacy({ baseUrl, apiKey: process.env.TARNKAPPE_API_KEY });
const email = "demo@example.org";
assert.deepEqual((await client.detect("📩 " + email)).entities, [{type: "EMAIL", start: 2, end: 18}]);
assert.deepEqual(await client.redact(email), {text: "[EMAIL]", count: 1});
assert.equal((await client.pseudonymize(email)).text, "[EMAIL_1]");
assert.deepEqual((await client.redactJson({email, id: 42})).data, {email: "[EMAIL]", id: 42});
assert.deepEqual((await client.batch([email, email], "pseudonymize")).texts, ["[EMAIL_1]", "[EMAIL_1]"]);
for (const [instance, payload, expected] of [[new BetterPrivacy({baseUrl}), [email], 401], [client, [], 422]]) {
  await assert.rejects(instance.batch(payload), error =>
    error instanceof BetterPrivacyError && error.status === expected && !error.message.includes(email));
}
console.log("TypeScript SDK passed");
