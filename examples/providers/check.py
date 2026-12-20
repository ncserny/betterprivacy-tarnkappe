"""Run against localhost with TARNKAPPE_API_KEY. No external model requests."""
from types import SimpleNamespace
import os
import sys
from pathlib import Path
import httpx
import httpx2
from anthropic import Anthropic
from openai import OpenAI
from betterprivacy import BetterPrivacy
from protected import anthropic_reply, openai_reply

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integrations/langchain"))
from betterprivacy_chain import protected_chain

bp = BetterPrivacy(base_url="http://127.0.0.1:18083", api_key=os.environ["TARNKAPPE_API_KEY"])
prompt = "Send the receipt to demo@example.org"


def echo(text):
    assert "demo@example.org" not in text
    return text


def handle(request):
    import json
    data = json.loads(request.content)
    assert b"demo@example.org" not in request.content
    if "messages" in data:
        return httpx2.Response(200, json=dict(id="msg_test", type="message", role="assistant", model="test",
            stop_reason="end_turn", usage=dict(input_tokens=1, output_tokens=1),
            content=[dict(type="text", text=echo(data["messages"][0]["content"]))]))
    return httpx.Response(200, json=dict(id="resp_test", object="response", status="completed",
        output=[dict(type="message", role="assistant", content=[dict(type="output_text", text=echo(data["input"]))])]))


with httpx.Client(transport=httpx.MockTransport(handle)) as client:
    assert openai_reply(bp, OpenAI(api_key="mock", http_client=client), "test", prompt) == prompt
with httpx2.Client(transport=httpx2.MockTransport(handle)) as client:
    assert anthropic_reply(bp, Anthropic(api_key="mock", http_client=client), "test", prompt) == prompt
model = SimpleNamespace(invoke=lambda text: SimpleNamespace(content=echo(text)))
assert protected_chain(bp, model).invoke(prompt) == prompt
print("OpenAI, Anthropic and LangChain round trips passed")
