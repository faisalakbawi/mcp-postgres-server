"""MCP server exposing a read-only crypto/finance PostgreSQL database as typed tools.

The server brings up its own embedded PostgreSQL (initdb + pg_ctl from the
bundled binaries found by db.py), seeds it with deterministic synthetic data on
first run, then serves read-only tools over stdio. There is intentionally no
write tool: the database is a data source for agents, not a store they mutate.

Tools:
  - list_coins()                 -> every coin with its latest price and 24h change
  - get_price_history(symbol, hours) -> hourly closes, oldest first
  - top_movers(hours, limit)     -> biggest % gainers/losers over a window
  - get_price_at(symbol, ts)     -> closest recorded price to a UTC timestamp

Run:  python -m src.server          (speaks MCP over stdio)
"""
from __future__ import annotations

import sys
from typing import Any
from datetime import datetime, timezone

import asyncpg
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from src import db

server = MCPServer(
    "crypto-mcp",
    instructions=(
        "Read-only tools over a PostgreSQL table of hourly USD prices for "
        "BTC, ETH, SOL, XRP and DOGE (90 days, synthetic deterministic data)."
    ),
)

_pool: asyncpg.Pool | None = None


async def pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        await db.ensure_async()
        _pool = await asyncpg.create_pool(user="postgres", host="127.0.0.1",
                                          port=db.PORT, database=db.DBNAME,
                                          min_size=1, max_size=4)
    return _pool


def _pct(first: float, last: float) -> float:
    return round((last / first - 1) * 100, 2)


@server.tool(structured_output=True)
async def list_coins() -> list[dict[str, Any]]:
    """List all tracked coins with their latest USD price and 24h percent change."""
    p = await pool()
    rows = await p.fetch(
        """
        WITH ranked AS (
          SELECT symbol, ts, price_usd,
                 row_number() OVER (PARTITION BY symbol ORDER BY ts DESC) AS rn_new,
                 (array_agg(price_usd) OVER (PARTITION BY symbol ORDER BY ts DESC
                     ROWS BETWEEN CURRENT ROW AND 24 FOLLOWING))[25] AS price_24h_ago
          FROM prices
        )
        SELECT c.symbol, c.name, r.price_usd AS latest_price_usd, r.price_24h_ago
        FROM coins c JOIN ranked r ON r.symbol = c.symbol AND r.rn_new = 1
        ORDER BY c.symbol
        """
    )
    out = []
    for r in rows:
        d = {"symbol": r["symbol"], "name": r["name"],
             "latest_price_usd": round(r["latest_price_usd"], 6)}
        d["change_24h_pct"] = _pct(r["price_24h_ago"], r["latest_price_usd"]) if r["price_24h_ago"] else None
        out.append(d)
    return out


@server.tool(structured_output=True)
async def get_price_history(symbol: str, hours: int = 24) -> list[dict[str, Any]]:
    """Hourly USD closes for a coin over the last `hours` hours (max 2160 = 90 days).

    Args:
        symbol: Coin ticker, e.g. BTC or DOGE (case-insensitive).
        hours:  Lookback window in hours, 1-2160.
    """
    symbol = symbol.upper()
    hours = max(1, min(int(hours), 2160))
    p = await pool()
    known = await p.fetchval("SELECT 1 FROM coins WHERE symbol=$1", symbol)
    if not known:
        raise ToolError(f"unknown symbol {symbol!r}; tracked: BTC, ETH, SOL, XRP, DOGE")
    rows = await p.fetch(
        """
        SELECT ts, price_usd FROM prices
        WHERE symbol=$1 AND ts > (SELECT max(ts) FROM prices WHERE symbol=$1)
                                - make_interval(hours => $2)
        ORDER BY ts
        """, symbol, hours,
    )
    return [{"ts": r["ts"].astimezone(timezone.utc).isoformat(),
             "price_usd": round(r["price_usd"], 6)} for r in rows]


@server.tool(structured_output=True)
async def top_movers(hours: int = 24, limit: int = 5) -> list[dict[str, Any]]:
    """Rank coins by percent change over a lookback window, best first.

    Args:
        hours: Lookback window in hours, 1-2160.
        limit: How many coins to return (1-5).
    """
    hours = max(1, min(int(hours), 2160))
    limit = max(1, min(int(limit), 5))
    p = await pool()
    rows = await p.fetch(
        """
        WITH win AS (
          SELECT symbol, price_usd, ts,
                 first_value(price_usd) OVER (PARTITION BY symbol ORDER BY ts DESC) AS last_p,
                 first_value(price_usd) OVER (PARTITION BY symbol ORDER BY ts ASC)  AS first_p
          FROM prices
          WHERE ts >= (SELECT max(ts) FROM prices) - make_interval(hours => $1)
        )
        SELECT DISTINCT symbol, first_p, last_p, (last_p / first_p) AS gain FROM win
        ORDER BY gain DESC
        LIMIT $2
        """, hours, limit,
    )
    return [{"symbol": r["symbol"], "change_pct": _pct(r["first_p"], r["last_p"]),
             "window_hours": hours} for r in rows]


@server.tool(structured_output=True)
async def get_price_at(symbol: str, ts: str) -> dict[str, Any]:
    """Closest recorded hourly price to a UTC timestamp.

    Args:
        symbol: Coin ticker, e.g. BTC (case-insensitive).
        ts:     ISO-8601 timestamp, e.g. '2026-01-15T12:00:00Z'.
    """
    symbol = symbol.upper()
    target = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    p = await pool()
    row = await p.fetchrow(
        """
        SELECT ts, price_usd FROM prices
        WHERE symbol=$1 ORDER BY abs(extract(epoch FROM ts - $2)) ASC LIMIT 1
        """, symbol, target,
    )
    if row is None:
        raise ToolError(f"unknown symbol {symbol!r}")
    return {"symbol": symbol,
            "requested_ts": target.isoformat(),
            "matched_ts": row["ts"].astimezone(timezone.utc).isoformat(),
            "price_usd": round(row["price_usd"], 6)}


def main() -> None:
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
