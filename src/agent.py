"""Pydantic AI agent that answers crypto-market questions through the MCP server.

The agent gets its tools from `src.server` over stdio (MCPToolset +
StdioTransport), so the only way it can see the database is through the typed,
read-only MCP interface - exactly what an agent in production would get.

With no LLM API key configured the demo CLI refuses to run rather than fake an
answer; tests use pydantic-ai's TestModel to exercise the same wiring offline.

Usage:
    OPENAI_API_KEY=... python -m src.agent "which coin moved most in the last day?"
    # or pick any model pydantic-ai supports:
    MCP_AGENT_MODEL=openai:gpt-4o-mini python -m src.agent "..."
"""
from __future__ import annotations

import os
import sys

from pydantic_ai import Agent
from pydantic_ai.mcp import MCPToolset, StdioTransport

SYSTEM_PROMPT = (
    "You answer questions about a crypto price database using only the MCP "
    "tools provided. The data is synthetic hourly USD prices for 90 days. "
    "Never invent prices: call a tool. If a tool errors, say so. "
    "Answer with numbers, the time window you used, and the tool you called."
)

DEFAULT_MODEL = os.environ.get("MCP_AGENT_MODEL", "openai:gpt-4o-mini")


def make_toolset() -> MCPToolset:
    """Tools from the MCP server as a subprocess over stdio."""
    return MCPToolset(StdioTransport(
        command=sys.executable,
        args=["-m", "src.server"],
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    ))


def make_agent(model=None) -> Agent:
    """Build the agent. `model` may be a model name or a TestModel for tests."""
    return Agent(model or DEFAULT_MODEL, system_prompt=SYSTEM_PROMPT,
                 toolsets=[make_toolset()])


async def ask(question: str, model=None) -> str:
    agent = make_agent(model)
    async with agent:
        result = await agent.run(question)
    return result.output


def main() -> None:
    import asyncio
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    if model_needs_key(DEFAULT_MODEL) and not os.environ.get("OPENAI_API_KEY"):
        print("error: set OPENAI_API_KEY (or MCP_AGENT_MODEL to another provider) to run the live demo.")
        print("The tests exercise the same MCP wiring offline with pydantic-ai's TestModel.")
        sys.exit(2)
    print(asyncio.run(ask(" ".join(sys.argv[1:]))))


def model_needs_key(name: str) -> bool:
    return name.startswith("openai:")


if __name__ == "__main__":
    main()
