import type {
  LanguageModelV3Middleware,
  LanguageModelV3Message,
} from "@ai-sdk/provider";
import type { BetterPrivacy } from "@betterprivacy/sdk";

export function privacyMiddleware(
  bp: Pick<BetterPrivacy, "batch">,
): LanguageModelV3Middleware {
  return {
    specificationVersion: "v3",
    async transformParams({ params }) {
      if (params.tools?.length || params.responseFormat?.type === "json") {
        throw new Error("Only plain text generation is supported");
      }
      const texts = params.prompt.map((message) => {
        if (message.role === "system") return message.content;
        if (message.role === "tool" || !message.content.length)
          throw new Error("Expected text");
        return message.content
          .map((part) => {
            if (part.type !== "text") throw new Error("Expected text");
            return part.text;
          })
          .join("");
      });
      const result = await bp.batch(texts, "redact");
      if (
        !Array.isArray(result.texts) ||
        result.texts.length !== texts.length
      ) {
        throw new Error("Incomplete redaction");
      }
      const prompt = params.prompt.map((message, i): LanguageModelV3Message => {
        const text = result.texts[i];
        if (typeof text !== "string" || message.role === "tool")
          throw new Error("Invalid redaction");
        if (message.role === "system") return { role: "system", content: text };
        return { role: message.role, content: [{ type: "text", text }] };
      });
      return { ...params, prompt };
    },
  };
}
