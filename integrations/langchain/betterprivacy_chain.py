"""Text-only BetterPrivacy adapters. Disable tracing before passing sensitive text."""
from collections.abc import Sequence
from typing import Any

from betterprivacy import BetterPrivacy
from langchain_core.documents import BaseDocumentTransformer, Document
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_core.tools import StructuredTool


def _validate(prompt: str) -> None:
    if not isinstance(prompt, str):
        raise TypeError("Only text prompts are supported")
    if not prompt.strip():
        raise ValueError("Expected non-empty input")


def _redact(bp: BetterPrivacy, prompt: str) -> str:
    _validate(prompt)
    result = bp.redact(prompt)
    if isinstance(result, dict):
        text, count = result.get("text"), result.get("count")
        if isinstance(text, str) and text.strip() and type(count) is int and count >= 0:
            return text
    raise ValueError("Invalid BetterPrivacy redaction result")


def redact_text(bp: BetterPrivacy) -> Runnable[str, str]:
    """Redact one string per invocation. LangChain handles batch and async execution."""
    def run(prompt: str) -> str:
        return _redact(bp, prompt)

    return RunnableLambda(run, name="BetterPrivacyRedact")


class BetterPrivacyDocumentTransformer(BaseDocumentTransformer):
    """Redact page content and discard untrusted IDs and metadata before indexing."""

    def __init__(self, bp: BetterPrivacy):
        self.bp = bp

    def transform_documents(self, documents: Sequence[Document], **kwargs) -> list[Document]:
        return [Document(page_content=_redact(self.bp, doc.page_content)) for doc in documents]


def protected_chain(bp: BetterPrivacy, model: Runnable) -> Runnable[str, str]:
    """Restore a complete single-turn chat reply for display to an authorized caller."""
    def run(prompt: str) -> str:
        _validate(prompt)
        safe = bp.protect(prompt)
        try:
            response = model.invoke(safe.text)
            extra = getattr(response, "additional_kwargs", {})
            if (getattr(response, "tool_calls", None)
                    or getattr(response, "invalid_tool_calls", None)
                    or extra.get("tool_calls") or extra.get("function_call")
                    or not isinstance(getattr(response, "content", None), str)):
                raise ValueError("Expected a plain text reply")
            return safe.restore(response.content)
        finally:
            safe.close()

    return RunnableLambda(run, name="BetterPrivacyProtect")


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


def check_tools(bp: BetterPrivacy) -> list[StructuredTool]:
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

    return [StructuredTool.from_function(f) for f in (check_skill, check_trackers, search_breaches)]
