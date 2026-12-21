import assert from "node:assert/strict";
import { streamText, wrapLanguageModel } from "ai";
import { MockLanguageModelV3 } from "ai/test";
import { privacyMiddleware } from "./index";

async function test() {
  const provider = new MockLanguageModelV3({
    doStream: async ({ prompt }) => {
      assert.deepEqual(prompt, [
        { role: "user", content: [{ type: "text", text: "[EMAIL]" }] },
      ]);
      return {
        stream: new ReadableStream({
          start(controller) {
            controller.enqueue({ type: "text-start", id: "1" });
            controller.enqueue({ type: "text-delta", id: "1", delta: "OK" });
            controller.enqueue({ type: "text-end", id: "1" });
            controller.enqueue({
              type: "finish", finishReason: { unified: "stop", raw: "stop" },
              usage: { inputTokens: {}, outputTokens: {} },
            });
            controller.close();
          },
        }),
      };
    },
  });
  async function run(texts: string[]) {
    const model = wrapLanguageModel({
      model: provider,
      middleware: privacyMiddleware({
        batch: async (inputs, mode) => {
          assert.equal(mode, "redact");
          assert.deepEqual(inputs, ["demo@example.org"]);
          return { texts, count: 1 };
        },
      }),
    });
    const result = streamText({
      model, maxRetries: 0, onError: () => {},
      messages: [{ role: "user", content: [
        { type: "text", text: "demo@" }, { type: "text", text: "example.org" },
      ] }],
    });
    let text = "";
    for await (const part of result.fullStream) {
      if (part.type === "error") throw part.error;
      if (part.type === "text-delta") text += part.text;
    }
    return text;
  }
  assert.equal(await run(["[EMAIL]"]), "OK");
  await assert.rejects(run([]), /Incomplete redaction/);
  assert.equal(provider.doStreamCalls.length, 1);
}
test().catch(error => { console.error(error); process.exitCode = 1; });
