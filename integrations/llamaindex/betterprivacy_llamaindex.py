"""A text-only LlamaIndex transformation for redaction before ingestion, and check tools."""
import asyncio
from collections.abc import Sequence
from typing import Any

from betterprivacy import BetterPrivacy
from llama_index.core.schema import BaseNode, Document, TextNode, TransformComponent
from llama_index.core.tools import FunctionTool
from pydantic import PrivateAttr


class BetterPrivacyRedactor(TransformComponent):
    """Create fresh nodes containing only redacted text, without source identifiers."""

    _client: BetterPrivacy = PrivateAttr()

    def __init__(self, client: BetterPrivacy):
        super().__init__()
        self._client = client

    @classmethod
    def class_name(cls) -> str:
        return "BetterPrivacyRedactor"

    def __call__(self, nodes: Sequence[BaseNode], **kwargs) -> list[TextNode]:
        clean = []
        for node in nodes:
            if type(node) not in (Document, TextNode):
                raise TypeError("Only plain Document and TextNode inputs are supported")
            if isinstance(node, Document) and any(
                getattr(node, field, None) is not None
                for field in ("audio_resource", "video_resource", "image_resource")
            ):
                raise ValueError("Media documents are unsupported")
            # Access the text directly to avoid custom templates and metadata.
            text = node.text
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Expected non-empty text")
            result = self._client.redact(text)
            if not isinstance(result, dict):
                raise ValueError("Invalid redaction result")
            value, count = result.get("text"), result.get("count")
            if (not isinstance(value, str) or not value.strip()
                    or type(count) is not int or count < 0):
                raise ValueError("Invalid redaction result")
            clean.append(TextNode(text=value))
        return clean

    async def acall(self, nodes: Sequence[BaseNode], **kwargs) -> list[TextNode]:
        return await asyncio.to_thread(self, nodes, **kwargs)


# What the check tools hand to a model. Text quoted from the checked skill or page is left
# out: it can hold instructions written for a model, and the verdict does not need it.
def _skill_verdict(result: Any) -> dict:
    if not isinstance(result, dict) or not isinstance(result.get("findings"), list):
        raise ValueError("Invalid BetterPrivacy skill check result")
    keep = ("kind", "subject", "level", "score", "summary", "reviewed", "limits")
    findings = [{k: f.get(k) for k in ("severity", "category", "title")}
                for f in result["findings"] if isinstance(f, dict)]
    return {**{k: result.get(k) for k in keep}, "findings": findings}


def _tracker_verdict(result: Any) -> dict:
    if not isinstance(result, dict) or not isinstance(result.get("trackers"), list):
        raise ValueError("Invalid BetterPrivacy tracker check result")
    keep = ("final_url", "level", "score", "tracker_count", "protections")
    trackers = [{k: t.get(k) for k in ("name", "company", "category")}
                for t in result["trackers"] if isinstance(t, dict)]
    return {**{k: result.get(k) for k in keep}, "trackers": trackers}


def _breach_list(result: Any) -> dict:
    if not isinstance(result, dict) or not isinstance(result.get("breaches"), list):
        raise ValueError("Invalid BetterPrivacy breach list result")
    keep = ("org", "country", "sector", "disclosed_on", "people", "basis", "data", "summary")
    breaches = [{**{k: b.get(k) for k in keep},
                 "sources": [s.get("url") for s in b.get("sources") or [] if isinstance(s, dict)]}
                for b in result["breaches"] if isinstance(b, dict)]
    return {"total": result.get("total"), "breaches": breaches}


def check_tools(bp: BetterPrivacy) -> list[FunctionTool]:
    """Tools for an agent: check_skill, check_trackers and search_breaches. They need the
    hosted API. Each call makes one request and counts once against the project quota."""

    def check_skill(input: str) -> dict:
        """Check an AI agent skill, a prompt, an npm package or a remote MCP server for malware,
        hidden instructions, data theft and phishing before installing or following it. `input`
        is the text itself, a link, a package name, a command such as "npx some-package", or an
        MCP server's https address. Nothing is run. A clean level means no known trick was
        found, not that the content is safe."""
        return _skill_verdict(bp.skill_check(input))

    def check_trackers(url: str) -> dict:
        """List the advertising, analytics and other tracking tags a public web page loads.
        `url` is the page's address. Tags that other scripts add later are not seen."""
        return _tracker_verdict(bp.tracker_check(url))

    def search_breaches(query: str = "", country: str = "", since: str = "",
                        limit: int = 10) -> dict:
        """Search newly reported data breaches, newest first. `query` holds words from the
        organisation's name or the summary, `country` a two-letter code such as DE, `since` a
        day as YYYY-MM-DD. The list names organisations only and cannot tell whether a
        particular person is affected."""
        return _breach_list(bp.breaches(query or None, country=country or None,
                                        since=since or None, limit=limit))

    return [FunctionTool.from_defaults(fn=f) for f in (check_skill, check_trackers, search_breaches)]
