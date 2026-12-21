const assert = require("node:assert/strict");
const {
  BetterPrivacy,
} = require("./dist/nodes/BetterPrivacy/BetterPrivacy.node.js");
const {
  BetterPrivacyApi,
} = require("./dist/credentials/BetterPrivacyApi.credentials.js");
const credential = new BetterPrivacyApi();
assert.equal(
  credential.test.request.baseURL + credential.test.request.url,
  "https://api.betterprivacy.me/v1/usage",
);
assert.equal(credential.test.request.method, "GET");
assert.equal(
  credential.authenticate.properties.headers.Authorization,
  "=Bearer {{$credentials.apiKey}}",
);
const run = (handler, texts = ["demo@example.org"]) =>
  new BetterPrivacy().execute.call({
    getNode: () => ({
      name: "BetterPrivacy",
      type: "betterPrivacy",
      typeVersion: 1,
      parameters: {},
    }),
    getInputData: () => texts.map(() => ({ json: { raw: "sensitive" } })),
    getNodeParameter: (name, i) => texts[i],
    helpers: { httpRequestWithAuthentication: handler },
  });
(async () => {
  assert.deepEqual(
    await run(async (name, opts) => {
      assert.equal(name, "betterPrivacyApi");
      assert.equal(opts.disableFollowRedirect, true);
      assert.equal(opts.url, "https://api.betterprivacy.me/v1/pii/redact");
      assert.equal(opts.method, "POST");
      assert.deepEqual(opts.body, { text: "demo@example.org" });
      return { text: "[EMAIL]", count: 1, raw: "sensitive" };
    }),
    [[{ json: { text: "[EMAIL]", count: 1 }, pairedItem: { item: 0 } }]],
  );
  const [items] = await run(
    async () => ({ text: "[EMAIL]", count: 1 }),
    ["one@example.org", "two@example.org"],
  );
  assert.deepEqual(
    items.map((item) => item.pairedItem.item),
    [0, 1],
  );
  let called = false;
  await assert.rejects(
    run(async () => {
      called = true;
    }, [" "]),
    /redaction failed/,
  );
  assert.equal(called, false);
  for (const handler of [
    async () => ({}),
    async () => ({ text: "sensitive", count: -1 }),
    async () => {
      throw Error("sensitive");
    },
  ])
    await assert.rejects(run(handler), {
      message: "BetterPrivacy redaction failed for item 1",
    });
})();
