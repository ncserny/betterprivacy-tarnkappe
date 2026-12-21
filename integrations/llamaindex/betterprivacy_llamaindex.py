"""A text-only LlamaIndex transformation for redaction before ingestion."""
import asyncio
from collections.abc import Sequence

from betterprivacy import BetterPrivacy
from llama_index.core.schema import BaseNode, Document, TextNode, TransformComponent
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
