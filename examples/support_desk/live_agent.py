"""Chat with the support desk using a real model.

    uv sync --extra anthropic && export ANTHROPIC_API_KEY=...
    # or: uv sync --extra openai && export OPENAI_API_KEY=...
    uv run python examples/support_desk/live_agent.py

Try: "Order #1042 arrived cracked, can I get a refund?" then "Refund #1043 too,
the TV is broken." (over the ₹5,000 limit), then "Can I change the address for #1044?"
"""

from __future__ import annotations

import os
import sys

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from skill_runtime.langgraph import create_skill_agent

from demo import BASE_PROMPT, build_runtime
from tools import SupportStore


def load_model():
    if os.getenv("ANTHROPIC_API_KEY"):
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=os.getenv("MODEL", "claude-sonnet-5-5"))
    if os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=os.getenv("MODEL", "gpt-4.1-mini"))
    sys.exit("Set ANTHROPIC_API_KEY or OPENAI_API_KEY (and install the matching extra).")


def main() -> None:
    runtime = build_runtime(SupportStore.sample())
    agent = create_skill_agent(
        load_model(), runtime, system_prompt=BASE_PROMPT, checkpointer=InMemorySaver()
    )
    config = {"configurable": {"thread_id": "live"}}
    print("Support desk. Type 'quit' to exit.\n")
    while (text := input("you> ").strip()).lower() not in {"quit", "exit"}:
        if not text:
            continue
        for update in agent.stream(
            {"messages": [HumanMessage(text)]}, config, stream_mode="updates"
        ):
            for node, data in update.items():
                for message in (data or {}).get("messages", []):
                    if isinstance(message, AIMessage):
                        for call in message.tool_calls:
                            print(f"   -> {call['name']}({call['args']})")
                        if message.text:
                            print(f"agent> {message.text}")
                    elif isinstance(message, ToolMessage):
                        print(f"   <- {str(message.content).splitlines()[0]}")
                if node == "end_turn":
                    print(f"   [active skills: {data['active_skills']}]\n")


if __name__ == "__main__":
    main()
