# Protect model inputs

Set BETTERPRIVACY_API_KEY in the server environment. The hosted detector receives the original input. Use a [local endpoint](../../sdk/python/) for offline detection. Detection can miss details. Keep prompts, restored replies and secrets out of telemetry, workflow history and provider options. Use fictional data for tests.

## OpenAI and Anthropic

From this directory install `python -m pip install betterprivacy-sdk openai anthropic`. Set the relevant provider key and model ID in your environment. Each example makes a provider call that may incur charges.

```python
import os
from openai import OpenAI
from anthropic import Anthropic
from betterprivacy import BetterPrivacy
from protected import openai_reply, anthropic_reply

bp = BetterPrivacy()
prompt = "Draft a receipt for demo@example.org"
a = openai_reply(bp, OpenAI(), os.environ["OPENAI_MODEL"], prompt)
b = anthropic_reply(bp, Anthropic(), os.environ["ANTHROPIC_MODEL"], prompt)
```

Only exact placeholders returned by the provider can be restored. Each mapping closes even if the request fails. Return the result only to the original caller.

## LangChain

Copy [betterprivacy_chain.py](../../integrations/langchain/betterprivacy_chain.py) into your app and install `langchain-core` and `betterprivacy-sdk`. Supply a synchronous chat model that returns text. Disable tracing and callbacks that capture the outer runnable's raw input or restored output.

```python
from betterprivacy_chain import protected_chain
from betterprivacy import BetterPrivacy

def reply(model, prompt):
    return protected_chain(BetterPrivacy(), model).invoke(prompt)
```

## Vercel AI SDK

Install `npm install ai@6 @ai-sdk/provider@3 @ai-sdk/openai@3 @betterprivacy/sdk`. Copy [the middleware and example](../../integrations/vercel/) into your server. Call `generate(prompt, modelId)` with OPENAI_API_KEY configured. The middleware redacts text before provider generation or streaming. It joins adjacent text parts in each message and rejects tools, files and structured output. It does not restore replies. Keep metadata, model IDs and headers free of personal data. Run `node --import tsx test.ts` from the middleware directory with tsx installed to test the provider boundary.

## Local checks

With the Rust API listening at 127.0.0.1:18083 and TARNKAPPE_API_KEY set, run `python check.py`. Tested with betterprivacy-sdk 0.2.1, openai 3.74.1, anthropic 2.23.0 and langchain-core 1.9.5. The check uses real SDKs with mock provider transports and a local detector. Leave LangSmith tracing disabled.
