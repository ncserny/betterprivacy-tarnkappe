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
        throw new BetterPrivacyError("BetterPrivacy HTTP " + response.status, response.status);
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
}
