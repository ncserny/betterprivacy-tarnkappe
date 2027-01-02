export type Mode = "redact" | "pseudonymize";
export type Json = null | boolean | number | string | Document;
export type Document = Json[] | { [key: string]: Json };
/** Types the detector reports today. New ones may be added, so `Entity.type` also accepts any string. */
export type EntityType =
  | "PERSON"
  | "ORG"
  | "LOCATION"
  | "STREET"
  | "ZIP"
  | "EMAIL"
  | "PHONE"
  | "IBAN"
  | "CREDIT_CARD"
  | "IP_ADDRESS"
  | "NATIONAL_ID"
  | "TAX_ID"
  | "VEHICLE_ID"
  | "DATE_OF_BIRTH"
  | "LICENSE_PLATE"
  | "CUSTOMER_ID"
  | "CREDENTIAL";
export interface Entity { type: EntityType | (string & {}); start: number; end: number }
export interface Options {
  apiKey?: string;
  baseUrl?: string;
  /** For the personal-data, breach and usage requests. Default 10000. */
  timeoutMs?: number;
  /** For skill and tracker checks, which read other sites and can take over a minute. Default 120000. */
  checkTimeoutMs?: number;
}

export type Severity = "critical" | "high" | "medium" | "low";
export interface Finding {
  id: string;
  severity: Severity;
  category: string;
  title: string;
  detail: string;
  /** The text the finding is about, quoted from the input. */
  evidence?: string;
  file?: string;
  line?: number;
  count?: number;
  source: "pattern" | "registry" | "review";
}
export interface SkillCheck {
  kind: "text" | "url" | "npm" | "mcp";
  subject: string;
  /** 0 (no red flags found) to 100 (recorded malware). */
  score: number;
  level: "clean" | "caution" | "suspicious" | "danger" | "unverified";
  summary: string;
  findings: Finding[];
  positives: string[];
  facts: { label: string; value: string }[];
  files: { analyzed: number; total: number; names: string[] };
  /** False when the text was not read for meaning and only patterns and records decided. */
  reviewed: boolean;
  notes: string[];
  /** Why the check is incomplete, such as "sign_in" for an MCP server that asks for sign-in. */
  limits: string[];
}

export type TrackerCategory = "advertising" | "replay" | "fingerprint" | "crm" | "analytics" |
  "social" | "tag_manager" | "embed" | "consent";
export interface Tracker {
  name: string;
  company: string;
  category: TrackerCategory;
  source: "page" | "tag_manager" | "cookie";
  evidence: string;
}
export interface TrackerCheck {
  url: string;
  final_url: string;
  title: string;
  /** Unix time in seconds. */
  checked_at: number;
  level: "clean" | "low" | "medium" | "high";
  score: number;
  tracker_count: number;
  trackers: Tracker[];
  hosts: { host: string; kinds: string[]; tracker?: string }[];
  cookies: { name: string; days: number; secure: boolean; http_only: boolean; same_site: string; tracker?: string }[];
  protections: { referrer_policy: boolean; content_security_policy: boolean; strict_transport: boolean; permissions_policy: boolean };
  containers: string[];
  third_party_forms: string[];
}

export type BreachSector = "health" | "finance" | "government" | "retail" | "technology" | "telecom" |
  "education" | "travel" | "media" | "energy" | "other";
export type BreachBasis = "company" | "regulator" | "independent" | "claim" | "press";
export type BreachData = "names" | "emails" | "usernames" | "phones" | "addresses" | "birthdates" |
  "ids" | "passwords" | "financial" | "health" | "ips" | "location" | "employment" | "other";
/** How exposed passwords were stored: readable, quickly undone, slow to undo, or not known. */
export type BreachPasswords = "plain" | "weak" | "strong" | "unknown";
export interface BreachSearch {
  /** Words to look for in the organisation's name and the summary. Every word must match. */
  q?: string;
  /** Two-letter ISO code of the organisation's home country, such as "DE". */
  country?: string;
  sector?: BreachSector;
  basis?: BreachBasis;
  data?: BreachData;
  /** Only breaches that became public on or after this day, YYYY-MM-DD. */
  since?: string;
  /** Language of the summaries. Default "en". */
  lang?: "en" | "de" | "fr" | "es";
  /** 1 to 100. Default 25. */
  limit?: number;
}
export interface Breach {
  id: string;
  org: string;
  /** The organisation's website, such as example.com, when known. */
  domain?: string | null;
  country: string;
  sector: BreachSector;
  /** The day the breach became public, YYYY-MM-DD. */
  disclosed_on: string;
  /** True when only the month is known; the day in disclosed_on is then the 1st. */
  day_unknown?: boolean;
  /** When the breach happened, as a month (YYYY-MM) or a day, when known. */
  occurred_on?: string | null;
  /** People or accounts affected; null when nobody has given a number. */
  people: number | null;
  basis: BreachBasis;
  data: BreachData[];
  /** Set only when data includes passwords and their storage has been looked at. */
  passwords?: BreachPasswords | null;
  summary: string;
  sources: { url: string; site: string }[];
  first_seen: string;
  updated: string;
}
export interface Breaches { total: number; updated: string; breaches: Breach[] }

export interface Usage {
  plan: string;
  /** The month counted, YYYY-MM (UTC). */
  period: string;
  active: boolean;
  monthly_requests: number;
  requests_per_minute: number;
  requests: number;
  bytes: number;
}

export class BetterPrivacyError extends Error {
  /** The API's own reason, such as "rate_limited", "quota_exceeded", "invalid_url" or "unreachable". */
  code?: string;
  /** Seconds to wait before trying again, when the API says so. */
  retryAfter?: number;
  /** The limit that was reached, for a 429. */
  limit?: number;

  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "BetterPrivacyError";
  }
}

const hints: Partial<Record<number, string>> = {
  400: "Check the JSON request.",
  401: "Check the API key and whether it was revoked.",
  403: "Use a server-side client and check access.",
  404: "This server does not offer that endpoint.",
  413: "Reduce the request size.",
  422: "Check the operation, input type and text limits.",
  429: "Check the minute limit and monthly quota before retrying.",
  503: "Privacy check unavailable. Keep the original text private and back off.",
};

const hosted = "https://api.betterprivacy.me";

// Sent encoded, because text worth checking often contains attack commands that a firewall
// on the way would reject.
function base64(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 8192) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  }
  return btoa(binary);
}

async function failure(response: Response): Promise<BetterPrivacyError> {
  let body: Record<string, unknown> = {};
  try {
    const text = await response.text();
    const parsed: unknown = text.length <= 4096 ? JSON.parse(text) : null;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) body = parsed as Record<string, unknown>;
  } catch {
    // No readable reason: the status alone decides.
  }
  const reason = typeof body.error === "string" && body.error ? body.error : undefined;
  const hint = reason ?? hints[response.status] ?? "Check the API documentation.";
  const error = new BetterPrivacyError("BetterPrivacy HTTP " + response.status + ". " + hint, response.status);
  if (typeof body.code === "string") error.code = body.code;
  if (Number.isInteger(body.limit)) error.limit = body.limit as number;
  const wait = Number.isInteger(body.retry_after) ? body.retry_after : Number(response.headers.get("retry-after") || NaN);
  if (Number.isInteger(wait)) error.retryAfter = wait as number;
  return error;
}

export class BetterPrivacy {
  readonly #origin: string;
  readonly #key?: string;
  readonly #timeout: number;
  readonly #checkTimeout: number;

  constructor({ apiKey, baseUrl = hosted, timeoutMs = 10000, checkTimeoutMs = 120000 }: Options = {}) {
    const url = new URL(baseUrl);
    const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (url.username || url.password || url.pathname !== "/" || url.search || url.hash ||
        !(url.protocol === "https:" || (local && url.protocol === "http:"))) {
      throw new TypeError("Use an HTTPS origin or loopback HTTP");
    }
    for (const ms of [timeoutMs, checkTimeoutMs]) {
      if (!Number.isInteger(ms) || ms < 1 || ms > 2147483647) {
        throw new TypeError("Invalid timeout in milliseconds");
      }
    }
    this.#origin = url.origin;
    this.#timeout = timeoutMs;
    this.#checkTimeout = checkTimeoutMs;
    const runtime = globalThis as { process?: { env?: Record<string, string> } };
    this.#key = apiKey ?? (url.origin === hosted ? runtime.process?.env?.BETTERPRIVACY_API_KEY : undefined);
    if (!local && !this.#key) throw new TypeError("Provide a BetterPrivacy API key");
  }

  async #request<T>(path: string, payload?: object, timeout = this.#timeout): Promise<T> {
    const headers = new Headers();
    if (payload) headers.set("Content-Type", "application/json");
    if (this.#key) headers.set("Authorization", "Bearer " + this.#key);
    try {
      const response = await fetch(this.#origin + path, {
        method: payload ? "POST" : "GET", body: payload && JSON.stringify(payload), headers,
        redirect: "manual", signal: AbortSignal.timeout(timeout)
      });
      if (response.status !== 200) throw await failure(response);
      const result = await response.json();
      if (!result || typeof result !== "object" || Array.isArray(result)) {
        throw new BetterPrivacyError("Invalid BetterPrivacy response");
      }
      return result as T;
    } catch (error) {
      if (error instanceof BetterPrivacyError) throw error;
      throw new BetterPrivacyError("BetterPrivacy transport or response error");
    }
  }

  #post<T>(operation: string, payload: object): Promise<T> {
    return this.#request<T>("/v1/pii/" + operation, payload);
  }

  /**
   * Checks an AI agent skill, a prompt, an npm package or a remote MCP server for malware, hidden
   * instructions, data theft and phishing. `input` is the text itself, a link, a package name,
   * a command such as "npx some-package", or an MCP server's https address. Nothing is run.
   * Hosted API only.
   */
  skillCheck(input: string) {
    return this.#request<SkillCheck>("/v1/skill-check", { input_base64: base64(input) }, this.#checkTimeout);
  }

  /**
   * Lists the tracking tags a public web page loads, the cookies it sets before any consent and
   * the other companies' servers it contacts. The page is read once; nothing on it is run.
   * Hosted API only.
   */
  trackerCheck(url: string) {
    return this.#request<TrackerCheck>("/v1/tracker-check", { url }, this.#checkTimeout);
  }

  /** Searches the list of newly reported data breaches, newest first. Hosted API only. */
  breaches(search: BreachSearch = {}) {
    const query = new URLSearchParams();
    for (const [name, value] of Object.entries(search)) {
      if (value !== undefined) query.set(name, String(value));
    }
    const fields = query.toString();
    return this.#request<Breaches>("/v1/breaches" + (fields ? "?" + fields : ""));
  }

  /** The project's plan, limits and requests used this month. Costs no request. Hosted API only. */
  usage() {
    return this.#request<Usage>("/v1/usage");
  }

  detect(text: string) {
    return this.#post<{ entities: Entity[]; has_pii: boolean }>("detect", { text });
  }

  redact(text: string) {
    return this.#post<{ text: string; count: number }>("redact", { text });
  }

  pseudonymize(text: string) {
    return this.#post<{ text: string; count: number }>("pseudonymize", { text });
  }

  redactJson(data: Document, mode: Mode = "redact") {
    return this.#post<{ data: Document; count: number }>("redact-json", { data, mode });
  }

  batch(texts: string[], mode: Mode = "redact") {
    return this.#post<{ texts: string[]; count: number }>("batch", { texts, mode });
  }

  async protect(text: string): Promise<ProtectedText> {
    const { entities, has_pii } = await this.detect(text);
    if (!Array.isArray(entities) || has_pii !== Boolean(entities.length)) {
      throw new BetterPrivacyError("Invalid detection result");
    }
    const chars = Array.from(text);
    const scope = crypto.randomUUID().replaceAll("-", "");
    const labels = new Map<string, string>();
    const values = new Map<string, string>();
    const chunks: string[] = [];
    let cursor = 0;
    for (const entity of entities) {
      const { start, end, type } = entity;
      if (!Number.isInteger(start) || !Number.isInteger(end) || start < cursor ||
          end <= start || end > chars.length || typeof type !== "string" || !/^[A-Z_]+$/.test(type)) {
        throw new BetterPrivacyError("Invalid detection span");
      }
      const original = chars.slice(start, end).join("");
      const identity = type + ":" + original;
      let label = labels.get(identity);
      if (!label) {
        label = `[BP_${scope}_${type}_${labels.size + 1}]`;
        labels.set(identity, label);
        values.set(label, original);
      }
      chunks.push(chars.slice(cursor, start).join(""), label);
      cursor = end;
    }
    chunks.push(chars.slice(cursor).join(""));
    return new ProtectedText(chunks.join(""), values);
  }
}

export class ProtectedText {
  readonly #deadline = performance.now() + 300000;
  #values?: Map<string, string>;

  constructor(readonly text: string, values: Map<string, string>) {
    this.#values = values;
  }

  close() {
    this.#values = undefined;
  }

  restore(response: string): string {
    const values = this.#values;
    this.close();
    if (!values || performance.now() >= this.#deadline) {
      throw new BetterPrivacyError("Restoration closed or expired");
    }
    return response.replace(/\[BP_[a-f0-9]{32}_[A-Z_]+_[0-9]+\]/g, token => values.get(token) ?? token);
  }
}
