# BetterPrivacy for Vercel AI SDK 6

Install on the server with Node 20 or newer. Set BETTERPRIVACY_API_KEY and OPENAI_API_KEY in the server environment. [Create a test key](https://betterprivacy.me/developers/keys).

```sh
npm install @betterprivacy/vercel-ai @betterprivacy/sdk ai@6 @ai-sdk/openai@3
```

```ts
import { generateText, wrapLanguageModel } from "ai";
import { openai } from "@ai-sdk/openai";
import { BetterPrivacy } from "@betterprivacy/sdk";
import { privacyMiddleware } from "@betterprivacy/vercel-ai";

const model = wrapLanguageModel({
  model: openai("gpt-4.1-mini"),
  middleware: privacyMiddleware(new BetterPrivacy()),
});
const result = await generateText({ model, prompt: "Write a receipt for demo@example.org" });
```

The same wrapped model works with streamText. Only plain text prompt messages are redacted. Files, tools and JSON output are unsupported. Provider options, headers, traces and model output are outside this check. Disable sensitive logging. The hosted detector receives the original input and may miss PII. Use synthetic data with the preview. Errors stop generation. Provider charges may apply.
