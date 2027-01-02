"""Synchronous BetterPrivacy API client."""
import base64
import http.client
import json
import math
import os
from typing import Any, Literal, TypedDict
from urllib.parse import urlencode, urlsplit
from .reversible import ProtectedText, protect as _protect

Mode = Literal["redact", "pseudonymize"]
Document = dict[str, Any] | list[Any]
# Types the detector reports today. New ones may be added, so treat Entity["type"] as an open set.
ENTITY_TYPES = ("PERSON", "ORG", "LOCATION", "STREET", "ZIP", "EMAIL", "PHONE",
                "IBAN", "CREDIT_CARD", "IP_ADDRESS", "NATIONAL_ID", "TAX_ID", "VEHICLE_ID",
                "DATE_OF_BIRTH", "LICENSE_PLATE", "CUSTOMER_ID", "CREDENTIAL")


class Entity(TypedDict):
    type: str
    start: int
    end: int


class Detection(TypedDict):
    entities: list[Entity]
    has_pii: bool


class Masked(TypedDict):
    text: str
    count: int


class Batch(TypedDict):
    texts: list[str]
    count: int


class MaskedDocument(TypedDict):
    data: Document
    count: int


class _FindingDetails(TypedDict, total=False):
    evidence: str  # The text the finding is about, quoted from the input.
    file: str
    line: int
    count: int


class Finding(_FindingDetails):
    id: str
    severity: Literal["critical", "high", "medium", "low"]
    category: str
    title: str
    detail: str
    source: Literal["pattern", "registry", "review"]


class SkillCheck(TypedDict):
    kind: Literal["text", "url", "npm", "mcp"]
    subject: str
    score: int  # 0 (no red flags found) to 100 (recorded malware).
    level: Literal["clean", "caution", "suspicious", "danger", "unverified"]
    summary: str
    findings: list[Finding]
    positives: list[str]
    facts: list[dict[str, str]]
    files: dict[str, Any]
    reviewed: bool  # False when only patterns and records decided.
    notes: list[str]
    limits: list[str]  # Why the check is incomplete, such as "sign_in".


class Tracker(TypedDict):
    name: str
    company: str
    category: str
    source: Literal["page", "tag_manager", "cookie"]
    evidence: str


class TrackerCheck(TypedDict):
    url: str
    final_url: str
    title: str
    checked_at: int  # Unix time in seconds.
    level: Literal["clean", "low", "medium", "high"]
    score: int
    tracker_count: int
    trackers: list[Tracker]
    hosts: list[dict[str, Any]]
    cookies: list[dict[str, Any]]
    protections: dict[str, bool]
    containers: list[str]
    third_party_forms: list[str]


class _BreachDetails(TypedDict, total=False):
    day_unknown: bool  # True when only the month is known; the day is then the 1st.
    domain: str | None  # The organisation's website, such as example.com.
    occurred_on: str | None  # When it happened, as a month (YYYY-MM) or a day.
    # How exposed passwords were stored; only when data includes passwords.
    passwords: Literal["plain", "weak", "strong", "unknown"] | None


class Breach(_BreachDetails):
    id: str
    org: str
    country: str
    sector: str
    disclosed_on: str  # The day the breach became public, YYYY-MM-DD.
    people: int | None  # None when nobody has given a number.
    basis: Literal["company", "regulator", "independent", "claim", "press"]
    data: list[str]
    summary: str
    sources: list[dict[str, str]]
    first_seen: str
    updated: str


class Breaches(TypedDict):
    total: int
    updated: str
    breaches: list[Breach]


class Usage(TypedDict):
    plan: str
    period: str  # The month counted, YYYY-MM (UTC).
    active: bool
    monthly_requests: int
    requests_per_minute: int
    requests: int
    bytes: int


_HINTS = {
    400: "Check the JSON request.",
    401: "Check the API key and whether it was revoked.",
    403: "Use a server-side client and check access.",
    404: "This server does not offer that endpoint.",
    413: "Reduce the request size.",
    422: "Check the operation, input type and text limits.",
    429: "Check the minute limit and monthly quota before retrying.",
    503: "Privacy check unavailable. Keep the original text private and back off.",
}


class BetterPrivacyError(Exception):
    """`code` is the API's own reason, such as "rate_limited", "quota_exceeded", "invalid_url"
    or "unreachable". `retry_after` is in seconds and `limit` is the limit a 429 reached."""

    def __init__(self, message: str, status: int | None = None, *, code: str | None = None,
                 retry_after: int | None = None, limit: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after
        self.limit = limit


def _failure(response: http.client.HTTPResponse) -> BetterPrivacyError:
    body: dict = {}
    try:
        parsed = json.loads(response.read(4097))
        if isinstance(parsed, dict):
            body = parsed
    except (OSError, http.client.HTTPException, ValueError):
        pass  # No readable reason: the status alone decides.
    reason = body.get("error")
    if not isinstance(reason, str) or not reason:
        reason = _HINTS.get(response.status, "Check the API documentation.")

    def whole(value: Any) -> int | None:
        return value if type(value) is int else None

    wait = whole(body.get("retry_after"))
    header = response.getheader("Retry-After", "")
    if wait is None and header.isascii() and header.isdigit():
        wait = int(header)
    code = body.get("code")
    return BetterPrivacyError(f"BetterPrivacy HTTP {response.status}. {reason}", response.status,
                              code=code if isinstance(code, str) else None,
                              retry_after=wait, limit=whole(body.get("limit")))


class BetterPrivacy:
    def __init__(self, api_key: str | None = None, *,
                 base_url: str = "https://api.betterprivacy.me", timeout: float = 10,
                 check_timeout: float = 120):
        """`timeout` (seconds) is for the personal-data, breach and usage requests.
        `check_timeout` is for skill and tracker checks, which read other sites and can
        take over a minute."""
        url = urlsplit(base_url)
        if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
                or url.path not in ("", "/") or url.query or url.fragment):
            raise ValueError("Expected an HTTP(S) origin")
        local = url.hostname in ("localhost", "127.0.0.1", "::1")
        if url.scheme == "http" and not local:
            raise ValueError("Use HTTPS outside loopback")
        for seconds in (timeout, check_timeout):
            if not math.isfinite(seconds) or seconds <= 0:
                raise ValueError("Expected a positive timeout in seconds")
        if api_key is None and url.scheme == "https" and url.netloc == "api.betterprivacy.me":
            api_key = os.getenv("BETTERPRIVACY_API_KEY")
        if not local and not api_key:
            raise ValueError("Provide a BetterPrivacy API key")
        self._url = url
        self._key = api_key
        self._timeout = timeout
        self._check_timeout = check_timeout

    def _request(self, path: str, payload: dict | None = None, timeout: float | None = None) -> Any:
        transport = (http.client.HTTPSConnection if self._url.scheme == "https"
                     else http.client.HTTPConnection)
        connection = transport(self._url.hostname, self._url.port, timeout=timeout or self._timeout)
        headers = {}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False,
                              separators=(",", ":")).encode()
        if self._key:
            headers["Authorization"] = "Bearer " + self._key
        try:
            connection.request("GET" if body is None else "POST", path, body, headers)
            response = connection.getresponse()
            if response.status != 200:
                raise _failure(response)
            result = json.loads(response.read())
            if not isinstance(result, dict):
                raise BetterPrivacyError("Invalid BetterPrivacy response")
            return result
        except (OSError, http.client.HTTPException, ValueError):
            raise BetterPrivacyError("BetterPrivacy transport or response error") from None
        finally:
            connection.close()

    def _post(self, operation: str, payload: dict) -> Any:
        return self._request("/v1/pii/" + operation, payload)

    def skill_check(self, input: str) -> SkillCheck:
        """Checks an AI agent skill, a prompt, an npm package or a remote MCP server for malware,
        hidden instructions, data theft and phishing. `input` is the text itself, a link, a
        package name, a command such as "npx some-package", or an MCP server's https address.
        Nothing is run. Hosted API only."""
        # Sent encoded, because text worth checking often contains attack commands that a
        # firewall on the way would reject.
        encoded = base64.b64encode(input.encode()).decode("ascii")
        return self._request("/v1/skill-check", {"input_base64": encoded}, self._check_timeout)

    def tracker_check(self, url: str) -> TrackerCheck:
        """Lists the tracking tags a public web page loads, the cookies it sets before any
        consent and the other companies' servers it contacts. The page is read once; nothing
        on it is run. Hosted API only."""
        return self._request("/v1/tracker-check", {"url": url}, self._check_timeout)

    def breaches(self, q: str | None = None, *, country: str | None = None,
                 sector: str | None = None, basis: str | None = None, data: str | None = None,
                 since: str | None = None, lang: str | None = None,
                 limit: int | None = None) -> Breaches:
        """Searches the list of newly reported data breaches, newest first. Every word of `q`
        must match the organisation's name or the summary; `country` is a two-letter ISO code,
        `since` a day as YYYY-MM-DD, `lang` one of en, de, fr, es and `limit` 1 to 100
        (default 25). Hosted API only."""
        fields = {"q": q, "country": country, "sector": sector, "basis": basis, "data": data,
                  "since": since, "lang": lang, "limit": limit}
        query = urlencode({k: v for k, v in fields.items() if v is not None})
        return self._request("/v1/breaches" + ("?" + query if query else ""))

    def usage(self) -> Usage:
        """The project's plan, limits and requests used this month. Costs no request.
        Hosted API only."""
        return self._request("/v1/usage")

    def detect(self, text: str) -> Detection:
        return self._post("detect", {"text": text})

    def redact(self, text: str) -> Masked:
        return self._post("redact", {"text": text})

    def pseudonymize(self, text: str) -> Masked:
        return self._post("pseudonymize", {"text": text})

    def redact_json(self, data: Document, mode: Mode = "redact") -> MaskedDocument:
        return self._post("redact-json", {"data": data, "mode": mode})

    def batch(self, texts: list[str], mode: Mode = "redact") -> Batch:
        return self._post("batch", {"texts": texts, "mode": mode})

    def protect(self, text: str) -> ProtectedText:
        return _protect(text, self.detect(text))
