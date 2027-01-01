import type {
  LanguageModelV3Middleware,
  LanguageModelV3Message,
} from "@ai-sdk/provider";
import type { BetterPrivacy } from "@betterprivacy/sdk";
import { jsonSchema, tool } from "ai";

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

type Checks = Pick<BetterPrivacy, "skillCheck" | "trackerCheck" | "breaches">;

/**
 * Tools for generateText and streamText: checkSkill, checkTrackers and searchBreaches. They
 * need the hosted API, and each call counts once against the project quota. Text quoted from
 * the checked skill or page is left out of the result: it can hold instructions written for
 * a model, and the verdict does not need it.
 */
export function privacyTools(bp: Checks) {
  const text = { type: "string" } as const;
  return {
    checkSkill: tool({
      description:
        "Check an AI agent skill, a prompt, an npm package or a remote MCP server for malware, hidden instructions, data theft and phishing before installing or following it. Nothing is run. A clean level means no known trick was found, not that the content is safe.",
      inputSchema: jsonSchema<{ input: string }>({
        type: "object",
        properties: {
          input: {
            ...text,
            description:
              'The text itself, a link, a package name, a command such as "npx some-package", or an MCP server\'s https address.',
          },
        },
        required: ["input"],
        additionalProperties: false,
      }),
      async execute({ input }) {
        const r = await bp.skillCheck(input);
        if (!Array.isArray(r?.findings)) throw new Error("Invalid skill check");
        const { kind, subject, level, score, summary, reviewed, limits } = r;
        const findings = r.findings.map(({ severity, category, title }) => ({
          severity,
          category,
          title,
        }));
        return { kind, subject, level, score, summary, reviewed, limits, findings };
      },
    }),
    checkTrackers: tool({
      description:
        "List the advertising, analytics and other tracking tags a public web page loads. Tags that other scripts add later are not seen.",
      inputSchema: jsonSchema<{ url: string }>({
        type: "object",
        properties: { url: { ...text, description: "The page's address." } },
        required: ["url"],
        additionalProperties: false,
      }),
      async execute({ url }) {
        const r = await bp.trackerCheck(url);
        if (!Array.isArray(r?.trackers)) throw new Error("Invalid tracker check");
        const { final_url, level, score, tracker_count, protections } = r;
        const trackers = r.trackers.map(({ name, company, category }) => ({
          name,
          company,
          category,
        }));
        return { final_url, level, score, tracker_count, protections, trackers };
      },
    }),
    searchBreaches: tool({
      description:
        "Search newly reported data breaches, newest first. The list names organisations only and cannot tell whether a particular person is affected.",
      inputSchema: jsonSchema<{
        query?: string;
        country?: string;
        since?: string;
        limit?: number;
      }>({
        type: "object",
        properties: {
          query: {
            ...text,
            description: "Words from the organisation's name or the summary.",
          },
          country: { ...text, description: "Two-letter code such as DE." },
          since: { ...text, description: "A day as YYYY-MM-DD." },
          limit: { type: "integer", minimum: 1, maximum: 100 },
        },
        additionalProperties: false,
      }),
      async execute({ query, country, since, limit = 10 }) {
        const r = await bp.breaches({
          q: query || undefined,
          country: country || undefined,
          since: since || undefined,
          limit,
        });
        if (!Array.isArray(r?.breaches)) throw new Error("Invalid breach list");
        const breaches = r.breaches.map((b) => ({
          org: b.org,
          country: b.country,
          sector: b.sector,
          disclosed_on: b.disclosed_on,
          people: b.people,
          basis: b.basis,
          data: b.data,
          summary: b.summary,
          sources: b.sources.map((s) => s.url),
        }));
        return { total: r.total, breaches };
      },
    }),
  };
}
