import { NodeConnectionTypes, NodeOperationError } from "n8n-workflow";
import type {
  IDataObject,
  IExecuteFunctions,
  IHttpRequestOptions,
  INodeExecutionData,
  INodeType,
  INodeTypeDescription,
} from "n8n-workflow";
export class BetterPrivacy implements INodeType {
  description: INodeTypeDescription = {
    displayName: "BetterPrivacy",
    icon: {
      light: "file:betterprivacy.svg",
      dark: "file:betterprivacy-dark.svg",
    },
    subtitle: '={{$parameter["operation"]}}',
    usableAsTool: true,
    name: "betterPrivacy",
    group: ["transform"],
    version: 1,
    description:
      "Redact personal data, check skills and web pages, and search reported data breaches",
    defaults: { name: "BetterPrivacy" },
    inputs: [NodeConnectionTypes.Main],
    outputs: [NodeConnectionTypes.Main],
    credentials: [{ name: "betterPrivacyApi", required: true }],
    properties: [
      {
        displayName: "Operation",
        name: "operation",
        type: "options",
        noDataExpression: true,
        options: [
          {
            name: "Check Skill",
            value: "checkSkill",
            action: "Check a skill prompt or package",
            description:
              "Check an AI skill, a prompt, an npm package or an MCP server for malware, hidden instructions and data theft",
          },
          {
            name: "Check Trackers",
            value: "checkTrackers",
            action: "Check a web page for trackers",
            description: "List the tracking tags a public web page loads",
          },
          {
            name: "Redact",
            value: "redact",
            action: "Redact personal data",
            description: "Mask personal data in plain text",
          },
          {
            name: "Search Breaches",
            value: "searchBreaches",
            action: "Search reported data breaches",
            description:
              "Search newly reported data breaches by organisation, country or date",
          },
        ],
        default: "redact",
      },
      {
        displayName: "Text",
        name: "text",
        type: "string",
        default: "",
        required: true,
        typeOptions: { rows: 4 },
        displayOptions: { show: { operation: ["redact"] } },
      },
      {
        displayName: "Input",
        name: "input",
        type: "string",
        default: "",
        required: true,
        typeOptions: { rows: 4 },
        placeholder: "npx -y some-package",
        description:
          "The text of a skill or prompt, a link to one, an npm package name, an install command, or the HTTPS address of a remote MCP server. Nothing is run.",
        displayOptions: { show: { operation: ["checkSkill"] } },
      },
      {
        displayName: "URL",
        name: "url",
        type: "string",
        default: "",
        required: true,
        placeholder: "https://example.com",
        description:
          "A public web page. Everything after the question mark is left out.",
        displayOptions: { show: { operation: ["checkTrackers"] } },
      },
      {
        displayName: "Limit",
        name: "limit",
        type: "number",
        typeOptions: { minValue: 1, maxValue: 100 },
        default: 50,
        description: "Max number of results to return",
        displayOptions: { show: { operation: ["searchBreaches"] } },
      },
      {
        displayName: "Additional Fields",
        name: "filters",
        type: "collection",
        placeholder: "Add Field",
        default: {},
        displayOptions: { show: { operation: ["searchBreaches"] } },
        options: [
          {
            displayName: "Country",
            name: "country",
            type: "string",
            default: "",
            placeholder: "DE",
            description: "Two-letter code of the organisation's home country",
          },
          {
            displayName: "Search",
            name: "query",
            type: "string",
            default: "",
            description: "Words from the organisation's name or the summary",
          },
          {
            displayName: "Since",
            name: "since",
            type: "string",
            default: "",
            placeholder: "2027-01-01",
            description:
              "Only breaches that became public on or after this day, as YYYY-MM-DD",
          },
        ],
      },
    ],
  };
  async execute(this: IExecuteFunctions): Promise<INodeExecutionData[][]> {
    const output: INodeExecutionData[] = [];
    const items = this.getInputData();
    const api = "https://api.betterprivacy.me/v1/";
    const call = (options: IHttpRequestOptions) =>
      this.helpers.httpRequestWithAuthentication.call(
        this,
        "betterPrivacyApi",
        { json: true, disableFollowRedirect: true, ...options },
      );
    const text = (name: string, i: number) => {
      const value = this.getNodeParameter(name, i, "");
      if (typeof value !== "string" || !value.trim()) throw Error();
      return value;
    };
    // Only fields we know leave the node, each with the type we expect.
    const pick = (from: IDataObject, names: string[]): IDataObject =>
      Object.fromEntries(
        names
          .filter((name) =>
            ["string", "number", "boolean"].includes(typeof from?.[name]),
          )
          .map((name) => [name, from[name]]),
      ) as IDataObject;
    const list = (value: unknown): IDataObject[] => {
      if (!Array.isArray(value)) throw Error();
      return value.filter((entry) => entry && typeof entry === "object");
    };
    for (let i = 0; i < items.length; i++) {
      const operation = this.getNodeParameter("operation", i, "redact");
      const add = (json: IDataObject) =>
        output.push({ json, pairedItem: { item: i } });
      try {
        if (operation === "checkSkill") {
          const input = Buffer.from(text("input", i), "utf8").toString(
            "base64",
          );
          const result = await call({
            method: "POST",
            url: api + "skill-check",
            body: { input_base64: input },
            timeout: 120000,
          });
          if (typeof result?.level !== "string") throw Error();
          add({
            ...pick(result, [
              "kind",
              "subject",
              "level",
              "score",
              "summary",
              "reviewed",
            ]),
            findings: list(result.findings).map((finding) =>
              pick(finding, [
                "severity",
                "category",
                "title",
                "detail",
                "evidence",
                "file",
                "line",
              ]),
            ),
          });
        } else if (operation === "checkTrackers") {
          const result = await call({
            method: "POST",
            url: api + "tracker-check",
            body: { url: text("url", i) },
            timeout: 60000,
          });
          if (typeof result?.level !== "string") throw Error();
          add({
            ...pick(result, [
              "url",
              "final_url",
              "title",
              "level",
              "score",
              "tracker_count",
            ]),
            trackers: list(result.trackers).map((tracker) =>
              pick(tracker, [
                "name",
                "company",
                "category",
                "source",
                "evidence",
              ]),
            ),
            cookies: list(result.cookies).map((cookie) =>
              pick(cookie, ["name", "days", "tracker"]),
            ),
            hosts: list(result.hosts).map((host) =>
              pick(host, ["host", "tracker"]),
            ),
          });
        } else if (operation === "searchBreaches") {
          const limit = this.getNodeParameter("limit", i, 50);
          const qs: IDataObject = { limit };
          const filters = this.getNodeParameter(
            "filters",
            i,
            {},
          ) as IDataObject;
          for (const [field, name] of [
            ["q", "query"],
            ["country", "country"],
            ["since", "since"],
          ]) {
            const value = filters[name] ?? "";
            if (typeof value !== "string") throw Error();
            if (value.trim()) qs[field] = value.trim();
          }
          const result = await call({
            method: "GET",
            url: api + "breaches",
            qs,
            timeout: 10000,
          });
          for (const breach of list(result?.breaches)) {
            add({
              ...pick(breach, [
                "id",
                "org",
                "country",
                "sector",
                "disclosed_on",
                "people",
                "basis",
                "summary",
              ]),
              data: Array.isArray(breach.data)
                ? breach.data.filter((kind) => typeof kind === "string")
                : [],
              sources: list(breach.sources ?? [])
                .map((source) => source.url)
                .filter((url) => typeof url === "string"),
            });
          }
        } else {
          const result = await call({
            method: "POST",
            url: api + "pii/redact",
            body: { text: text("text", i) },
            timeout: 10000,
          });
          if (
            typeof result?.text !== "string" ||
            !Number.isSafeInteger(result.count) ||
            result.count < 0
          )
            throw Error();
          add({ text: result.text, count: result.count });
        }
      } catch {
        const what =
          operation === "checkSkill"
            ? "skill check"
            : operation === "checkTrackers"
              ? "tracker check"
              : operation === "searchBreaches"
                ? "breach search"
                : "redaction";
        throw new NodeOperationError(
          this.getNode(),
          "BetterPrivacy " + what + " failed for item " + (i + 1),
          { itemIndex: i },
        );
      }
    }
    return [output];
  }
}
