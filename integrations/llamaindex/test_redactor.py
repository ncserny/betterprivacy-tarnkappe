import asyncio
import unittest
from unittest.mock import Mock

from betterprivacy import BetterPrivacy
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.schema import Document, ImageNode, NodeRelationship, RelatedNodeInfo, TextNode

from betterprivacy_llamaindex import BetterPrivacyRedactor


class TestRedactor(unittest.TestCase):
    def setUp(self):
        self.client = Mock(spec=BetterPrivacy)
        self.client.redact.return_value = {"text": "Email [EMAIL]", "count": 1}
        self.transform = BetterPrivacyRedactor(self.client)
        self.doc = Document(text="Email demo@example.org", id_="private-id",
                            metadata={"source": "private-path"}, embedding=[0.1],
                            relationships={NodeRelationship.SOURCE: RelatedNodeInfo(node_id="private-parent")})

    def test_pipeline(self):
        pipeline = IngestionPipeline(transformations=[self.transform], disable_cache=True)
        for nodes in [pipeline.run(documents=[self.doc]),
                      asyncio.run(pipeline.arun(documents=[self.doc]))]:
            node, = nodes
            self.assertEqual(node.text, "Email [EMAIL]")
            self.assertEqual(node.metadata, {})
            self.assertEqual(node.relationships, {})
            self.assertIsNone(node.embedding)
            self.assertNotEqual(node.id_, self.doc.id_)
        self.client.redact.assert_called_with("Email demo@example.org")
        self.assertEqual(self.doc.text, "Email demo@example.org")

    def test_order_and_empty(self):
        self.assertEqual(self.transform([]), [])
        self.client.redact.side_effect = lambda text: {"text": text, "count": 0}
        nodes = self.transform([TextNode(text="one"), Document(text="two")])
        self.assertEqual([n.text for n in nodes], ["one", "two"])

    def test_errors(self):
        for result in [None, {}, {"count": False, "text": "input"}, {"count": 0, "text": ""}]:
            self.client.redact.return_value = result
            with self.assertRaises(ValueError):
                self.transform([self.doc])
        self.client.redact.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            asyncio.run(self.transform.acall([self.doc]))

    def test_unsupported(self):
        with self.assertRaises(TypeError):
            self.transform([ImageNode(text="image")])
        with self.assertRaises(ValueError):
            self.transform([TextNode(text=" ")])
        self.client.redact.assert_not_called()

    def test_client_excluded(self):
        redactor = BetterPrivacyRedactor(BetterPrivacy(api_key="test-key-only"))
        self.assertNotIn("test-key-only", redactor.to_json())
        self.assertNotIn("test-key-only", repr(redactor))
