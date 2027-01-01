"""Blocking guardrails for single-agent, plain-text, non-streaming runs, and check tools."""
import asyncio
from typing import Any

from agents import GuardrailFunctionOutput, function_tool, input_guardrail, output_guardrail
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


# What the check tools hand to a model. Text quoted from the checked skill or page is left
# out: it can hold instructions written for a model, and the verdict does not need it.
def _skill_verdict(result: Any) -> dict:
    if not isinstance(result, dict) or not isinstance(result.get("findings"), list):
        raise ValueError("Invalid BetterPrivacy skill check result")
    keep = ("kind", "subject", "level", "score", "summary", "reviewed", "limits")
    findings = [{k: f.get(k) for k in ("severity", "category", "title")}
                for f in result["findings"] if isinstance(f, dict)]
    return {**{k: result.get(k) for k in keep}, "findings": findings}


def _tracker_verdict(result: Any) -> dict:
    if not isinstance(result, dict) or not isinstance(result.get("trackers"), list):
        raise ValueError("Invalid BetterPrivacy tracker check result")
    keep = ("final_url", "level", "score", "tracker_count", "protections")
    trackers = [{k: t.get(k) for k in ("name", "company", "category")}
                for t in result["trackers"] if isinstance(t, dict)]
    return {**{k: result.get(k) for k in keep}, "trackers": trackers}


def _breach_list(result: Any) -> dict:
    if not isinstance(result, dict) or not isinstance(result.get("breaches"), list):
        raise ValueError("Invalid BetterPrivacy breach list result")
    keep = ("org", "country", "sector", "disclosed_on", "people", "basis", "data", "summary")
    breaches = [{**{k: b.get(k) for k in keep},
                 "sources": [s.get("url") for s in b.get("sources") or [] if isinstance(s, dict)]}
                for b in result["breaches"] if isinstance(b, dict)]
    return {"total": result.get("total"), "breaches": breaches}


def check_tools(bp: BetterPrivacy) -> list:
    """Tools for an agent: check_skill, check_trackers and search_breaches. They need the
    hosted API. Each call makes one request and counts once against the project quota."""

    @function_tool
    async def check_skill(input: str) -> dict:
        """Check an AI agent skill, a prompt, an npm package or a remote MCP server for malware,
        hidden instructions, data theft and phishing before installing or following it. `input`
        is the text itself, a link, a package name, a command such as "npx some-package", or an
        MCP server's https address. Nothing is run. A clean level means no known trick was
        found, not that the content is safe."""
        return _skill_verdict(await asyncio.to_thread(bp.skill_check, input))

    @function_tool
    async def check_trackers(url: str) -> dict:
        """List the advertising, analytics and other tracking tags a public web page loads.
        `url` is the page's address. Tags that other scripts add later are not seen."""
        return _tracker_verdict(await asyncio.to_thread(bp.tracker_check, url))

    @function_tool
    async def search_breaches(query: str = "", country: str = "", since: str = "",
                              limit: int = 10) -> dict:
        """Search newly reported data breaches, newest first. `query` holds words from the
        organisation's name or the summary, `country` a two-letter code such as DE, `since` a
        day as YYYY-MM-DD. The list names organisations only and cannot tell whether a
        particular person is affected."""
        return _breach_list(await asyncio.to_thread(
            bp.breaches, query or None, country=country or None, since=since or None,
            limit=limit))

    return [check_skill, check_trackers, search_breaches]
