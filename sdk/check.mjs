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
    error instanceof BetterPrivacyError && error.status === expected && !error.message.includes(email) &&
      error.message.includes(expected === 401 ? "API key" : "input type"));
}
console.log("TypeScript SDK passed");

const original = "📩 " + email + ", " + email;
const first = await client.protect(original);
const second = await client.protect(original);
assert(!JSON.stringify(first).includes(email));
assert.notEqual(first.text, second.text);
assert.equal(first.text.split(", ")[0].slice(3), first.text.split(", ")[1]);
assert.equal(first.restore(first.text + second.text), original + second.text);
second.close();
for (const item of [first, second]) assert.throws(() => item.restore(item.text), BetterPrivacyError);
