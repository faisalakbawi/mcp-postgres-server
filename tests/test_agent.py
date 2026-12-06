"""Agent wiring test with pydantic-ai's TestModel: no LLM API key needed.

TestModel drives the same MCPToolset over stdio as the live agent, so this
verifies the agent really reaches the MCP server and quotes real database
numbers. The live-LLM path (python -m src.agent "...") needs an API key and is
not exercised here.
"""
import asyncio
import unittest

from pydantic_ai.models.test import TestModel

from src import agent


class TestAgent(unittest.TestCase):
    def test_agent_calls_mcp_tools_and_reports_real_data(self):
        # Restrict TestModel to top_movers so it doesn't call other tools with
        # placeholder args; its output then summarizes that tool's real result.
        model = TestModel(call_tools=["top_movers"])
        text = asyncio.run(agent.ask("Which coin moved most in the last 24 hours?", model=model))
        assert "DOGE" in text  # the seeded pump must be visible in the agent's answer material


if __name__ == "__main__":
    unittest.main()
