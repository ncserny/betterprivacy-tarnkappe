import type {
  IAuthenticateGeneric,
  ICredentialType,
  ICredentialTestRequest,
  INodeProperties,
} from "n8n-workflow";
export class BetterPrivacyApi implements ICredentialType {
  icon = {
    light: "file:betterprivacy.svg",
    dark: "file:betterprivacy-dark.svg",
  } as const;
  name = "betterPrivacyApi";
  displayName = "BetterPrivacy API";
  documentationUrl = "https://betterprivacy.me/developers/keys";
  test: ICredentialTestRequest = {
    request: {
      baseURL: "https://api.betterprivacy.me",
      url: "/v1/usage",
      method: "GET",
    },
  };
  properties: INodeProperties[] = [
    {
      displayName: "API Key",
      name: "apiKey",
      type: "string",
      typeOptions: { password: true },
      default: "",
      required: true,
    },
  ];
  authenticate: IAuthenticateGeneric = {
    type: "generic",
    properties: {
      headers: { Authorization: "=Bearer {{$credentials.apiKey}}" },
    },
  };
}
