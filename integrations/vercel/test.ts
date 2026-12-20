import assert from "node:assert/strict";
import { generateText, wrapLanguageModel } from "ai";
import { MockLanguageModelV3 } from "ai/test";
import { privacyMiddleware } from "./index";

async function test() {
  const raw = "demo@example.org";
  const provider = new MockLanguageModelV3({
    doGenerate: async ({ prompt }) => {
      assert.ok(!JSON.stringify(prompt).includes(raw));
      assert.ok(JSON.stringify(prompt).includes("[EMAIL]"));
      return {
        content: [{ type: "text", text: "OK" }],
        finishReason: { unified: "stop", raw: "stop" },
        usage: { inputTokens: {}, outputTokens: {} },
        warnings: [],
      } as any;
    },
  });
  const wrap = (batch: any) =>
    wrapLanguageModel({
      model: provider,
      middleware: privacyMiddleware({ batch }),
    });
  const model = wrap(async (texts: string[]) => ({
    texts: texts.map((t) => t.replace(raw, "[EMAIL]")),
    count: 2,
  }));
  await generateText({ model, system: raw, prompt: raw });
  await assert.rejects(
    generateText({ model: wrap(async () => ({ texts: [] })), prompt: raw }),
    /Incomplete redaction/,
  );
  await assert.rejects(
    generateText({
      model: wrap(async () => {
        throw Error("offline");
      }),
      prompt: raw,
    }),
    /offline/,
  );
  assert.equal(provider.doGenerateCalls.length, 1);
}
test().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
