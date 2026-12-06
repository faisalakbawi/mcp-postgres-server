"""End-to-end tests: real MCP client <-> server over stdio, real database."""
import asyncio
import json
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def run(coro):
    return asyncio.run(coro)


async def _call(tool: str, args: dict):
    params = StdioServerParameters(command=sys.executable, args=["-m", "src.server"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            result = await session.call_tool(tool, args)
            return names, result


def call(tool: str, args: dict | None = None):
    names, result = run(_call(tool, args or {}))
    assert not result.is_error, f"tool {tool} errored: {result.content}"
    sc = result.structured_content
    if isinstance(sc, dict) and set(sc) == {"result"}:
        return names, sc["result"]
    if sc is not None:
        return names, sc
    return names, json.loads(result.content[0].text)


class TestTools(unittest.TestCase):
    def test_server_exposes_the_four_tools(self):
        names, _ = call("list_coins")
        assert set(names) == {"list_coins", "get_price_history", "top_movers", "get_price_at"}

    def test_list_coins(self):
        _, coins = call("list_coins")
        assert {c["symbol"] for c in coins} == {"BTC", "ETH", "SOL", "XRP", "DOGE"}
        for c in coins:
            assert c["latest_price_usd"] > 0
            assert isinstance(c["change_24h_pct"], float)

    def test_price_history_shape_and_order(self):
        _, hist = call("get_price_history", {"symbol": "btc", "hours": 48})
        assert len(hist) == 48
        assert all(p["price_usd"] > 0 for p in hist)
        assert [p["ts"] for p in hist] == sorted(p["ts"] for p in hist)

    def test_top_movers_finds_seeded_doge_pump(self):
        _, movers = call("top_movers", {"hours": 24, "limit": 3})
        assert movers[0]["symbol"] == "DOGE"
        assert movers[0]["change_pct"] > 25

    def test_get_price_at_matches_closest_hour(self):
        _, hist = call("get_price_history", {"symbol": "ETH", "hours": 24})
        target = hist[7]["ts"]
        _, got = call("get_price_at", {"symbol": "ETH", "ts": target})
        assert got["matched_ts"] == target
        assert got["price_usd"] == hist[7]["price_usd"]

    def test_unknown_symbol_is_a_tool_error_not_a_crash(self):
        async def go():
            params = StdioServerParameters(command=sys.executable, args=["-m", "src.server"])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    return await session.call_tool("get_price_history", {"symbol": "NOPE", "hours": 5})
        result = run(go())
        assert result.is_error
        assert "unknown symbol" in result.content[0].text


if __name__ == "__main__":
    unittest.main()
