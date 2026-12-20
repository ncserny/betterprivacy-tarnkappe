const assert = require("node:assert/strict");
const { BetterPrivacy } = require("./dist/BetterPrivacy.node.js");
const run = (handler) =>
  new BetterPrivacy().execute.call({
    getInputData: () => [{ json: { raw: "sensitive" } }],
    getNodeParameter: () => "demo@example.org",
    helpers: { httpRequestWithAuthentication: handler },
  });
(async () => {
  assert.deepEqual(
    await run(async (name, opts) => {
      assert.equal(name, "betterPrivacyApi");
      assert.equal(opts.disableFollowRedirect, true);
      assert.deepEqual(opts.body, { text: "demo@example.org" });
      return { text: "[EMAIL]", count: 1, raw: "sensitive" };
    }),
    [[{ json: { text: "[EMAIL]", count: 1 }, pairedItem: { item: 0 } }]],
  );
  for (const handler of [
    async () => ({}),
    async () => {
      throw Error("sensitive");
    },
  ])
    await assert.rejects(run(handler), {
      message: "BetterPrivacy redaction failed for item 1",
    });
})();
