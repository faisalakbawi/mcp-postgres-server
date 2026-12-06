# mcp-postgres-server

An MCP (Model Context Protocol) server that exposes a read-only PostgreSQL
database of crypto prices as typed tools, plus a Pydantic AI agent that answers
market questions through those tools. Built with AI assistance.

The point: an LLM agent should reach data through a narrow, typed, read-only
interface - not raw SQL against a live database. This repo shows that pattern
end to end, with tests that run a real MCP client against a real server against
a real database.

## What you get

- **MCP server** (`src/server.py`) - four read-only tools over stdio, with
  structured (typed) output schemas and proper tool errors:
  | Tool | Returns |
  |---|---|
  | `list_coins()` | every coin, latest USD price, 24h % change |
  | `get_price_history(symbol, hours)` | hourly closes, oldest first |
  | `top_movers(hours, limit)` | biggest % gainers over a window |
  | `get_price_at(symbol, ts)` | closest recorded price to a timestamp |
- **Pydantic AI agent** (`src/agent.py`) - connects to the server with
  `MCPToolset` + `StdioTransport`, so its only path to the data is the MCP
  interface. Works with any model pydantic-ai supports.
- **Self-contained PostgreSQL** (`src/db.py`) - brings up its own throwaway
  Postgres (initdb/pg_ctl from a local install), seeds a deterministic
  synthetic dataset: 5 coins (BTC, ETH, SOL, XRP, DOGE), hourly prices for 90
  days from a seeded random walk, plus an injected +35% DOGE pump over the last
  24 hours so `top_movers` has a stable, testable answer.

## Quick start

```bash
pip install -r requirements.txt
python -m src.db                 # brings up embedded Postgres, seeds data
python -m pytest tests/ -q       # 9 tests: db, tools over stdio, agent wiring
```

Run the live agent (needs an LLM API key; any pydantic-ai model works):

```bash
OPENAI_API_KEY=... python -m src.agent "which coin moved most in the last day?"
MCP_AGENT_MODEL=anthropic:claude-haiku-4-5 python -m src.agent "..."
```

Without a key, the CLI exits with instructions instead of faking an answer; the
test suite exercises the exact same MCP wiring offline with pydantic-ai's
`TestModel`.

## Requirements

- Python 3.10+ (developed and tested on 3.10; no 3.12-only features used)
- PostgreSQL server binaries with `initdb` and `pg_ctl` on the machine. Set
  `MCP_PGBIN` to the bin directory if it is not found automatically. Client
  access is pure Python (asyncpg), so no `psql` is needed.
- No Docker, no external database, no network services: the embedded Postgres
  listens on 127.0.0.1:5544 only (port override: `MCP_PG_PORT`).

## Example

```
$ python demo.py
list_coins() ->
  BTC  $69,771.76   (24h: -3.66%)
  ...
top_movers(hours=24, limit=3) ->
  1. DOGE  +42.9%
  2. ETH   +8.7%
  3. SOL   -1.9%
```

![demo](docs/demo.png)

## Honest limits

- **The data is synthetic.** It exists so the tools and tests have a stable,
  deterministic answer, not to model real markets. Point `src/db.py` at your
  own schema to use the tools on real data.
- **Read-only by design.** There is no write tool; an agent connected to this
  server cannot modify the database. SQL injection through tool arguments is
  not possible: all inputs are parameterized or validated against the coin
  table.
- The agent's answer quality depends on the model behind it; the tests verify
  wiring and data correctness, not LLM reasoning.
- Embedded Postgres data lives under `~/.mcp-postgres-server/pgdata`; delete it
  to reseed from scratch.

## Layout

```
src/db.py      embedded Postgres lifecycle + deterministic seed
src/server.py  MCP server: 4 read-only typed tools over stdio
src/agent.py   Pydantic AI agent using the server via MCPToolset/StdioTransport
tests/         db tests, end-to-end MCP client<->server tests, agent wiring test
demo.py        prints real tool output (what docs/demo.png shows)
```
