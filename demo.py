"""Prints real output from the MCP tools over stdio (what docs/demo.png shows)."""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    params = StdioServerParameters(command=sys.executable, args=["-m", "src.server"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            print("connected to MCP server 'crypto-mcp' over stdio\n")
            r = await s.call_tool("list_coins", {})
            print("list_coins() ->")
            for c in r.structured_content["result"]:
                chg = f"{c['change_24h_pct']:+.2f}%" if c["change_24h_pct"] is not None else "n/a"
                print(f"  {c['symbol']:<5} ${c['latest_price_usd']:>12,.2f}   (24h: {chg})")
            r = await s.call_tool("top_movers", {"hours": 24, "limit": 3})
            print("\ntop_movers(hours=24, limit=3) ->")
            for i, m in enumerate(r.structured_content["result"], 1):
                print(f"  {i}. {m['symbol']:<5} {m['change_pct']:+.1f}%")
            r = await s.call_tool("get_price_history", {"symbol": "DOGE", "hours": 6})
            print("\nget_price_history(symbol='DOGE', hours=6) ->")
            for p in r.structured_content["result"]:
                print(f"  {p['ts']}  ${p['price_usd']:.6f}")

asyncio.run(main())
