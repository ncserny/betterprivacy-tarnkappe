# BetterPrivacy for OpenAI Agents (Python)

Install `python -m pip install openai-agents betterprivacy-sdk==0.2.1` and copy
[betterprivacy_guardrails.py](betterprivacy_guardrails.py) into your server.
Set OPENAI_API_KEY and BETTERPRIVACY_API_KEY in the server environment.
Use synthetic data with the hosted preview. The detector sees the original
input and output. For local detection, configure the [Python client](../../sdk/python/).

```python
from agents import (
    Agent, Runner, RunConfig, InputGuardrailTripwireTriggered,
    OutputGuardrailTripwireTriggered,
)
from betterprivacy import BetterPrivacy
from betterprivacy_guardrails import privacy_guardrails

before, after = privacy_guardrails(BetterPrivacy())
agent = Agent(name="Help", input_guardrails=[before], output_guardrails=[after])

async def answer(text: str):
    try:
        result = await Runner.run(agent, text, run_config=RunConfig(tracing_disabled=True))
    except (InputGuardrailTripwireTriggered, OutputGuardrailTripwireTriggered):
        return "Privacy check blocked this exchange."
    return result.final_output
```

Use a single agent with a plain string prompt and final text. Input checks
finish before generation. Detected PII, empty text, unsupported formats,
invalid detector responses and detector outages block the exchange.
The model sees allowed text unchanged. Detection can miss PII.

Output checks happen after generation. Never stream unchecked events or log
exceptions, traces or run history. Do not rely on these checks for tools,
sessions, handoffs, instructions, or intermediate model calls.

Run `python test_guardrails.py -v` with no keys to exercise the SDK runner
with a fake detector and model.
