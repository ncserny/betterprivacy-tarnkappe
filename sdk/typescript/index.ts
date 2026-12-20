export type Mode = "redact" | "pseudonymize";
export type Json = null | boolean | number | string | Document;
export type Document = Json[] | { [key: string]: Json };
export interface Entity { type: string; start: number; end: number }
export interface Options { apiKey?: string; baseUrl?: string; timeoutMs?: number }

export class BetterPrivacyError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "BetterPrivacyError";
  }
}

const hints: Partial<Record<number, string>> = {
  400: "Check the JSON request.",
  401: "Check the API key and whether it was revoked.",
  403: "Use a server-side client and check access.",
  413: "Reduce the request size.",
  422: "Check the operation, input type and text limits.",
  429: "Check the minute limit and monthly quota before retrying.",
  503: "Privacy check unavailable. Keep the original text private and back off.",
};

const hosted = "https://api.betterprivacy.me";

export class BetterPrivacy {
  readonly #origin: string;
  readonly #key?: string;
  readonly #timeout: number;

  constructor({ apiKey, baseUrl = hosted, timeoutMs = 10000 }: Options = {}) {
    const url = new URL(baseUrl);
    const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (url.username || url.password || url.pathname !== "/" || url.search || url.hash ||
        !(url.protocol === "https:" || (local && url.protocol === "http:"))) {
      throw new TypeError("Use an HTTPS origin or loopback HTTP");
    }
    if (!Number.isInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 2147483647) {
      throw new TypeError("Invalid timeout in milliseconds");
    }
    this.#origin = url.origin;
    this.#timeout = timeoutMs;
    const runtime = globalThis as { process?: { env?: Record<string, string> } };
    this.#key = apiKey ?? (url.origin === hosted ? runtime.process?.env?.BETTERPRIVACY_API_KEY : undefined);
    if (!local && !this.#key) throw new TypeError("Provide a BetterPrivacy API key");
  }

  async #post<T>(operation: string, payload: object): Promise<T> {
    const headers = new Headers({ "Content-Type": "application/json" });
    if (this.#key) headers.set("Authorization", "Bearer " + this.#key);
    const body = JSON.stringify(payload);
    try {
      const response = await fetch(this.#origin + "/v1/pii/" + operation, {
        method: "POST", body, headers, redirect: "manual", signal: AbortSignal.timeout(this.#timeout)
      });
      if (response.status !== 200) {
        await response.body?.cancel();
        const hint = hints[response.status] ?? "Check the API documentation.";
        throw new BetterPrivacyError("BetterPrivacy HTTP " + response.status + ". " + hint, response.status);
      }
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
