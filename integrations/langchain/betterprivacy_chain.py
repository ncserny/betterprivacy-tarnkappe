"""Text-only BetterPrivacy adapters. Disable tracing before passing sensitive text."""
from collections.abc import Sequence

from betterprivacy import BetterPrivacy
from langchain_core.documents import BaseDocumentTransformer, Document
from langchain_core.runnables import Runnable, RunnableLambda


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
