"""Blocking guardrails for single-agent, plain-text, non-streaming runs."""
import asyncio

from agents import GuardrailFunctionOutput, input_guardrail, output_guardrail
from betterprivacy import BetterPrivacy


def privacy_guardrails(client: BetterPrivacy):
    async def check(text):
        reason = "unsupported_input"
        if isinstance(text, str) and text.strip():
            try:
                result = await asyncio.to_thread(client.detect, text)
                if result.get("has_pii") is False and result.get("entities") == []:
                    reason = "clear"
                elif result.get("has_pii") is True or result.get("entities"):
                    reason = "pii"
                else:
                    reason = "invalid_detection"
            except Exception:
                # Avoid attaching raw text, provider errors or entity spans to traces.
                reason = "detection_failed"
        return GuardrailFunctionOutput(
            output_info={"reason": reason}, tripwire_triggered=reason != "clear"
        )

    @input_guardrail(run_in_parallel=False)
    async def check_input(ctx, agent, input):
        return await check(input)

    @output_guardrail
    async def check_output(ctx, agent, output):
        return await check(output)

    return check_input, check_output
