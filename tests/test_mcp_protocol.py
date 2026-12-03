# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""End-to-end: start the real privacy-mcp server over stdio and drive it with the MCP client SDK."""

import asyncio
import json
import os
import shutil
import sys

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

TOOLS = {"search_privacy_rules", "get_jurisdiction_compliance", "evaluate_cross_border_transfer",
         "get_consent_requirements", "compare_jurisdictions"}


def run(scenario):
    """Start a fresh server process, initialize a session, run the scenario, shut down."""
    exe = shutil.which("privacy-mcp")
    command, args = (exe, []) if exe else (sys.executable, ["-m", "privacy_mcp.server"])
    params = StdioServerParameters(command=command, args=args, env=dict(os.environ))

    async def main():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            return await scenario(session)

    return asyncio.run(asyncio.wait_for(main(), timeout=60))


def payload(result) -> dict:
    assert not result.is_error, result.content[0].text
    return json.loads(result.content[0].text)


def test_lists_tools_and_resource():
    async def scenario(s):
        return await s.list_tools(), await s.list_resources()

    tools, resources = run(scenario)
    assert {t.name for t in tools.tools} == TOOLS
    assert all(t.description and t.input_schema["properties"] for t in tools.tools)
    assert all(t.annotations.read_only_hint for t in tools.tools)
    assert [str(r.uri) for r in resources.resources] == ["privacy://registry/frameworks"]


def test_every_tool_is_advisory_over_protocol():
    async def scenario(s):
        return [payload(await s.call_tool(name, args)) for name, args in [
            ("get_jurisdiction_compliance", {"jurisdiction_code": "GB"}),
            ("evaluate_cross_border_transfer", {"origin_code": "GB", "destination_code": "IN", "detail": True}),
            ("get_consent_requirements", {"jurisdiction_code": "US-CA", "tracking_type": "advertising"}),
            ("compare_jurisdictions", {"jurisdiction_codes": ["GB", "EU", "US-CA", "BR"]}),
        ]], json.loads((await s.read_resource("privacy://registry/frameworks")).contents[0].text)

    results, index = run(scenario)
    assert all(r["advisory_only"] is True and r["disclaimer"] for r in results)
    assert results[0]["jurisdiction"]["code"] == "GB" and results[0]["jurisdiction"]["regulator"]
    assert results[0]["jurisdiction"]["id"] == "PRIVACY:GB"
    assert index["advisory_only"] is True and index["count"] >= 60
    assert all(j["id"] == "PRIVACY:" + j["code"] for j in index["jurisdictions"])


def test_lean_tools_send_compact_text_and_no_structured_copy():
    async def scenario(s):
        return (await s.call_tool("search_privacy_rules", {"query": "GDPR breach notification deadline"}),
                await s.call_tool("evaluate_cross_border_transfer", {"origin_code": "GB", "destination_code": "US"}),
                await s.call_tool("get_jurisdiction_compliance", {"jurisdiction_code": "GB"}))

    search, transfer, full = run(scenario)
    assert search.content[0].text == ('{"advisory_only":true,"matches":[{"id":"PRIVACY:EU:BREACH_NOTIFY",'
                                      '"title":"Breach notification deadline","score":1.0,"value":72,'
                                      '"unit":"hours"}],"total":1}')
    assert transfer.content[0].text == ('{"advisory_only":true,"id":"PRIVACY:GB:TRANSFER","to":"US",'
                                        '"status":"conditional","risk":"low"}')
    assert search.structured_content is None and transfer.structured_content is None
    assert payload(full)["jurisdiction"]["id"] == "PRIVACY:GB" and payload(full)["disclaimer"]


def test_errors_are_reported_and_session_survives():
    async def scenario(s):
        bad = await s.call_tool("get_jurisdiction_compliance", {"jurisdiction_code": "not a code"})
        bad_type = await s.call_tool("get_consent_requirements", {"jurisdiction_code": "GB", "tracking_type": "x"})
        after = await s.call_tool("get_jurisdiction_compliance", {"jurisdiction_code": "BR"})
        return bad, bad_type, after

    bad, bad_type, after = run(scenario)
    assert bad.is_error and "jurisdiction code" in bad.content[0].text
    assert bad_type.is_error and "tracking_type" in bad_type.content[0].text
    assert payload(after)["jurisdiction"]["code"] == "BR"
