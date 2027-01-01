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

## Tools for skill checks, tracker checks and breaches

```ts
import { stepCountIs } from "ai";
import { privacyTools } from "@betterprivacy/vercel-ai";

const answer = await generateText({
  model: openai("gpt-4.1-mini"),
  tools: privacyTools(new BetterPrivacy()), // checkSkill, checkTrackers, searchBreaches
  stopWhen: stepCountIs(3),
  prompt: "Is `npx -y some-package` safe to run?",
});
```

The tools need the hosted API and a project key; a local Tarnkappe does not have them. Each call makes one request and counts once against the project quota. A skill check can take over a minute. The result holds the level, the score, the summary and each finding's severity, category and title. Text quoted from the checked skill or page is left out: it can hold instructions written for a model. A clean level means no known trick was found, not that the content is safe. The breach list names organisations only and cannot tell whether a particular person is affected. Errors stop the tool call. The tools do not go through the redaction middleware.

## Limits

The same wrapped model works with streamText. Only plain text prompt messages are redacted. Files, tools and JSON output are unsupported. Provider options, headers, traces and model output are outside this check. Disable sensitive logging. The hosted detector receives the original input and may miss PII. Use synthetic data with the preview. Errors stop generation. Provider charges may apply.
