import { NodeConnectionTypes, NodeOperationError } from "n8n-workflow";
import type {
  IExecuteFunctions,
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
    description: "Send text to BetterPrivacy for redaction",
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
            name: "Redact",
            value: "redact",
            action: "Redact personal data",
            description: "Mask personal data in plain text",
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
      },
    ],
  };
  async execute(this: IExecuteFunctions): Promise<INodeExecutionData[][]> {
    const output: INodeExecutionData[] = [];
    const items = this.getInputData();
    for (let i = 0; i < items.length; i++) {
      try {
        const text = this.getNodeParameter("text", i);
        if (typeof text !== "string" || !text.trim()) throw Error();
        const result = await this.helpers.httpRequestWithAuthentication.call(
          this,
          "betterPrivacyApi",
          {
            method: "POST",
            url: "https://api.betterprivacy.me/v1/pii/redact",
            body: { text },
            json: true,
            timeout: 10000,
            disableFollowRedirect: true,
          },
        );
        if (
          typeof result?.text !== "string" ||
          !Number.isSafeInteger(result.count) ||
          result.count < 0
        )
          throw Error();
        output.push({
          json: { text: result.text, count: result.count },
          pairedItem: { item: i },
        });
      } catch {
        throw new NodeOperationError(
          this.getNode(),
          "BetterPrivacy redaction failed for item " + (i + 1),
          { itemIndex: i },
        );
      }
    }
    return [output];
  }
}
