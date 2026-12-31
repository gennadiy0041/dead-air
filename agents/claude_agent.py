"""Claude as the supervisor, through the Claude Agent SDK.

    pip install claude-agent-sdk      (and be signed in to Claude Code)
    python judge.py agents/claude_agent.py --timeout 900 --env DEADAIR_MODEL
"""
import asyncio
import json
import os

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, create_sdk_mcp_server, query, tool

from _supervisor import SYSTEM, Notebook

MODEL = os.environ.get("DEADAIR_MODEL", "claude-haiku-5-5")


async def play(env):
    book = Notebook(env)

    def plant_tool(spec):
        @tool(spec["name"], spec["description"], spec["parameters"])
        async def run(args):
            reply = {"note": "The job is closed. Stop here."} if env.done else book.call(spec["name"], args)
            return {"content": [{"type": "text", "text": json.dumps(reply)}]}
        return run

    server = create_sdk_mcp_server(name="plant", tools=[plant_tool(t) for t in env.brief["tools"]])
    options = ClaudeAgentOptions(model=MODEL, system_prompt=SYSTEM, mcp_servers={"plant": server}, tools=[],
                                 allowed_tools=[f"mcp__plant__{t['name']}" for t in env.brief["tools"]],
                                 setting_sources=[], max_turns=160)
    brief = {k: v for k, v in env.brief.items() if k not in ("tools", "how_to_reply")}
    async for message in query(prompt=json.dumps(brief, indent=1), options=options):
        if isinstance(message, ResultMessage):
            print(json.dumps({"turns": message.num_turns, "seconds": round(message.duration_ms / 1000),
                              "usage": message.usage, "caught_by_own_check": book.caught}), flush=True)


def solve(env):
    asyncio.run(play(env))
