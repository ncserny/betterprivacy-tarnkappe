"""One-use, in-process restoration for a single model response."""
import re
import secrets
import threading
import time


class ProtectedText:
    __slots__ = ("text", "_values", "_deadline", "_lock")

    def __init__(self, text: str, values: dict[str, str]):
        self.text = text
        self._values: dict[str, str] | None = values
        self._deadline = time.monotonic() + 300
        self._lock = threading.Lock()

    def close(self) -> None:
        with self._lock:
            self._values = None

    def restore(self, response: str) -> str:
        with self._lock:
            values, self._values = self._values, None
        if values is None or time.monotonic() >= self._deadline:
            raise RuntimeError("Restoration closed or expired")
        return re.sub(r"\[BP_[a-f0-9]{32}_[A-Z_]+_[0-9]+\]",
                      lambda match: values.get(match[0], match[0]), response)


def protect(text: str, result: dict) -> ProtectedText:
    entities = result.get("entities")
    if not isinstance(entities, list) or result.get("has_pii") is not bool(entities):
        raise ValueError("Invalid detection result")
    scope = secrets.token_hex(16)
    labels: dict[tuple[str, str], str] = {}
    chunks = []
    cursor = 0
    for entity in entities:
        if not isinstance(entity, dict):
            raise ValueError("Invalid detection result")
        start, end, kind = (entity.get(field) for field in ("start", "end", "type"))
        if (type(start) is not int or type(end) is not int or not cursor <= start < end <= len(text)
                or not isinstance(kind, str) or not re.fullmatch("[A-Z_]+", kind)):
            raise ValueError("Invalid detection span")
        identity = (kind, text[start:end])
        if identity not in labels:
            labels[identity] = f"[BP_{scope}_{kind}_{len(labels) + 1}]"
        chunks.extend((text[cursor:start], labels[identity]))
        cursor = end
    chunks.append(text[cursor:])
    return ProtectedText("".join(chunks), {label: key[1] for key, label in labels.items()})
