"""Synchronous BetterPrivacy API client."""
import http.client
import json
import math
import os
from typing import Any, Literal, TypedDict
from urllib.parse import urlsplit
from .reversible import ProtectedText, protect as _protect

Mode = Literal["redact", "pseudonymize"]
Document = dict[str, Any] | list[Any]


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


_HINTS = {
    400: "Check the JSON request.",
    401: "Check the API key and whether it was revoked.",
    403: "Use a server-side client and check access.",
    413: "Reduce the request size.",
    422: "Check the operation, input type and text limits.",
    429: "Check the minute limit and monthly quota before retrying.",
    503: "Privacy check unavailable. Keep the original text private and back off.",
}


class BetterPrivacyError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class BetterPrivacy:
    def __init__(self, api_key: str | None = None, *,
                 base_url: str = "https://api.betterprivacy.me", timeout: float = 10):
        url = urlsplit(base_url)
        if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
                or url.path not in ("", "/") or url.query or url.fragment):
            raise ValueError("Expected an HTTP(S) origin")
        local = url.hostname in ("localhost", "127.0.0.1", "::1")
        if url.scheme == "http" and not local:
            raise ValueError("Use HTTPS outside loopback")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Expected a positive timeout in seconds")
        if api_key is None and url.scheme == "https" and url.netloc == "api.betterprivacy.me":
            api_key = os.getenv("BETTERPRIVACY_API_KEY")
        if not local and not api_key:
            raise ValueError("Provide a BetterPrivacy API key")
        self._url = url
        self._key = api_key
        self._timeout = timeout

    def _post(self, operation: str, payload: dict) -> Any:
        transport = (http.client.HTTPSConnection if self._url.scheme == "https"
                     else http.client.HTTPConnection)
        connection = transport(self._url.hostname, self._url.port, timeout=self._timeout)
        headers = {"Content-Type": "application/json"}
        if self._key:
            headers["Authorization"] = "Bearer " + self._key
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode()
        try:
            connection.request("POST", "/v1/pii/" + operation, body, headers)
            response = connection.getresponse()
            if response.status != 200:
                hint = _HINTS.get(response.status, "Check the API documentation.")
                raise BetterPrivacyError(f"BetterPrivacy HTTP {response.status}. {hint}", response.status)
            result = json.loads(response.read())
            if not isinstance(result, dict):
                raise BetterPrivacyError("Invalid BetterPrivacy response")
            return result
        except (OSError, http.client.HTTPException, ValueError):
            raise BetterPrivacyError("BetterPrivacy transport or response error") from None
        finally:
            connection.close()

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
