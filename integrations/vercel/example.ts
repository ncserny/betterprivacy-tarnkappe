import { generateText, wrapLanguageModel } from "ai";
import { openai } from "@ai-sdk/openai";
import { BetterPrivacy } from "@betterprivacy/sdk";
import { privacyMiddleware } from "./index";

export async function generate(prompt: string, modelId: string) {
  const model = wrapLanguageModel({
    model: openai(modelId),
    middleware: privacyMiddleware(new BetterPrivacy()),
  });
  return (await generateText({ model, prompt })).text;
}
