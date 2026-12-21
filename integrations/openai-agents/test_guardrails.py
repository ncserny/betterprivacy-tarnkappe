import unittest
from unittest.mock import AsyncMock, Mock

from agents import (
    Agent, InputGuardrailTripwireTriggered, Model, ModelResponse,
    OutputGuardrailTripwireTriggered, RunConfig, Runner, Usage,
)
from openai.types.responses import ResponseOutputMessage, ResponseOutputText

from betterprivacy_guardrails import privacy_guardrails

RAW = "demo@example.org"
CLEAR = {"has_pii": False, "entities": []}
BLOCK = {"has_pii": True, "entities": [{"type": "EMAIL"}]}


class TestGuardrails(unittest.IsolatedAsyncioTestCase):
    def setup_agent(self, reply, decisions):
        self.client = Mock()
        self.client.detect.side_effect = decisions
        before, after = privacy_guardrails(self.client)
        model = Mock(spec=Model)
        model.get_response = AsyncMock(return_value=ModelResponse(
            output=[ResponseOutputMessage(
                id="msg_test", role="assistant", status="completed", type="message",
                content=[ResponseOutputText(type="output_text", text=reply, annotations=[])],
            )], usage=Usage(), response_id=None,
        ))
        self.model = model
        return Agent(name="test", model=model, input_guardrails=[before],
                     output_guardrails=[after])

    async def run_agent(self, agent, prompt):
        return await Runner.run(agent, prompt, run_config=RunConfig(tracing_disabled=True))

    async def test_no_model_call_on_block_or_failure(self):
        for result in [BLOCK, {}, {"has_pii": False, "entities": [1]}, TimeoutError(RAW)]:
            agent = self.setup_agent("OK", [result])
            with self.assertRaises(InputGuardrailTripwireTriggered):
                await self.run_agent(agent, RAW)
            self.model.get_response.assert_not_called()

    async def test_reject_history(self):
        agent = self.setup_agent("OK", [CLEAR])
        with self.assertRaises(InputGuardrailTripwireTriggered):
            await self.run_agent(agent, [{"role": "user", "content": RAW}])
        self.model.get_response.assert_not_called()

    async def test_output_block(self):
        for result in [BLOCK, TimeoutError(), None]:
            agent = self.setup_agent(RAW, [CLEAR, result])
            with self.assertRaises(OutputGuardrailTripwireTriggered):
                await self.run_agent(agent, "Hello")
            self.client.detect.assert_called_with(RAW)

    async def test_clean_run(self):
        agent = self.setup_agent("OK", [CLEAR, CLEAR])
        self.assertEqual((await self.run_agent(agent, "Hello")).final_output, "OK")
        self.assertEqual(self.client.detect.call_count, 2)


if __name__ == "__main__":
    unittest.main()
