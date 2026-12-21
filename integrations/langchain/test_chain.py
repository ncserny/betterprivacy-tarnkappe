import asyncio
import unittest
from unittest.mock import Mock

from betterprivacy import BetterPrivacy
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from betterprivacy_chain import BetterPrivacyDocumentTransformer, protected_chain, redact_text

EMAIL = "demo@example.org"


class TestPrivacy(unittest.TestCase):
    def setUp(self):
        self.bp = BetterPrivacy(api_key="local-test")
        self.bp.redact = Mock(return_value={"text": "[EMAIL]", "count": 1})
        self.bp.detect = Mock(return_value={"has_pii": True, "entities": [
            {"type": "EMAIL", "start": 0, "end": len(EMAIL)}
        ]})

    def test_prompt(self):
        seen = []
        chain = redact_text(self.bp) | RunnableLambda(lambda text: seen.append(text) or text)
        self.assertEqual(chain.batch([EMAIL, EMAIL]), ["[EMAIL]"] * 2)
        self.assertEqual(asyncio.run(chain.ainvoke(EMAIL)), "[EMAIL]")
        self.assertEqual(list(chain.stream(EMAIL)), ["[EMAIL]"])
        self.assertEqual(seen, ["[EMAIL]"] * 4)

    def test_bad_results_stop_chain(self):
        sink = Mock()
        chain = redact_text(self.bp) | RunnableLambda(lambda text: sink(text))
        for bad in [None, {}, {"text": EMAIL, "count": False}, {"text": "", "count": 0}]:
            self.bp.redact.return_value = bad
            with self.assertRaises(ValueError):
                chain.invoke(EMAIL)
        self.bp.redact.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            chain.invoke(EMAIL)
        with self.assertRaises(TypeError):
            chain.invoke({"text": EMAIL})
        sink.assert_not_called()

    def test_documents(self):
        doc = Document(page_content=EMAIL, metadata={"source": EMAIL}, id=EMAIL)
        transformer = BetterPrivacyDocumentTransformer(self.bp)
        expected = [Document(page_content="[EMAIL]")]
        self.assertEqual(transformer.transform_documents([doc]), expected)
        self.assertEqual(asyncio.run(transformer.atransform_documents([doc])), expected)
        self.assertEqual(doc.page_content, EMAIL)

    def test_restore_with_sdk(self):
        def echo(text):
            self.assertNotIn(EMAIL, text)
            return AIMessage(content=text)
        self.assertEqual(protected_chain(self.bp, RunnableLambda(echo)).invoke(EMAIL), EMAIL)

    def test_tool_call_and_provider_failure_close_mapping(self):
        for error in (ValueError, TimeoutError):
            safe = Mock(text="[EMAIL]")
            self.bp.protect = Mock(return_value=safe)
            model = Mock()
            if error is TimeoutError:
                model.invoke.side_effect = TimeoutError()
            else:
                model.invoke.return_value = AIMessage(content="", tool_calls=[
                    {"name": "send", "args": {}, "id": "test"}])
            with self.assertRaises(error):
                protected_chain(self.bp, model).invoke(EMAIL)
            safe.close.assert_called_once()
            safe.restore.assert_not_called()
