# BetterPrivacy for OpenAI Agents (Python)

Install `python -m pip install betterprivacy-openai-agents`.
Set OPENAI_API_KEY and BETTERPRIVACY_API_KEY in the server environment.
Use synthetic data with the hosted preview. The detector sees the original
input and output. For local detection, configure the [Python client](https://github.com/ncserny/betterprivacy-tarnkappe/tree/main/sdk/python/).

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

## Let the agent check skills, web pages and breaches

```python
from betterprivacy_guardrails import check_tools

agent = Agent(name="Help", tools=check_tools(BetterPrivacy()))
```

The tools are `check_skill`, `check_trackers` and `search_breaches`. The tools need the hosted API and a project key; a local Tarnkappe does not have them. Each call makes one request and counts once against the project quota. A skill check can take over a minute. The result holds the level, the score, the summary and each finding's severity, category and title. Text quoted from the checked skill or page is left out: it can hold instructions written for a model. A clean level means no known trick was found, not that the content is safe. The breach list names organisations only and cannot tell whether a particular person is affected.

Run `python test_guardrails.py -v` with no keys to exercise the SDK runner
with a fake detector and model.
