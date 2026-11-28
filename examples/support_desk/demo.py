"""Customer-support desk: one big prompt vs. skills loaded per use case.

    uv run python examples/support_desk/demo.py

Runs offline with a scripted model, so the output is reproducible. The tools,
guardrails, skill loading and eviction are all real; only the model's choices
are scripted. Use live_agent.py next to this file to try a real model.
"""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.checkpoint.memory import InMemorySaver

from skill_runtime import SkillRuntime
from skill_runtime.langgraph import create_skill_agent, skill_meta_tools
from skill_runtime.testing import ScriptedChatModel, tool_call

from tools import SupportStore, make_support_tools

SKILLS_DIR = Path(__file__).resolve().parent / "skills"
BASE_PROMPT = "You are a friendly customer-support agent for an online store."


def build_runtime(store: SupportStore) -> SkillRuntime:
    """Bounded to 2 active skills, so the third use case evicts the oldest one."""
    return SkillRuntime.from_directory(
        SKILLS_DIR, tools=make_support_tools(store), mode="bounded", max_active=2
    )


def ai(*calls, text=""):
    return AIMessage(text, tool_calls=list(calls))


TURNS = [
    "Hi, order #1042 arrived yesterday but the earbuds are cracked. Can I get a refund?",
    "Thanks! Order #1043 too please, the TV has a line of dead pixels.",
    "How long until the money shows up in my bank account?",
]

# What a well-behaved model does. Swap ScriptedChatModel for a real model to get
# its own decisions instead (see live_agent.py).
SCRIPT = [
    # Turn 1: look up the order, then switch to the refund workflow.
    ai(tool_call("activate_skill", name="order-lookup")),
    ai(tool_call("find_order", order_id="1042")),
    ai(
        tool_call("activate_skill", name="refunds"),
        tool_call("read_skill_resource", skill="refunds", path="references/refund-policy.md"),
    ),
    ai(tool_call("issue_refund", order_id="1042", amount=1499, reason="damaged")),
    ai(
        text="Sorry about the cracked earbuds! I've refunded ₹1,499 for order #1042. "
        "It reaches UPI in 1-2 business days, or cards in 5-7."
    ),
    # Turn 2: the guardrail inside issue_refund blocks a large refund; the agent escalates.
    ai(tool_call("find_order", order_id="1043")),
    ai(tool_call("issue_refund", order_id="1043", amount=42000, reason="defective")),
    ai(tool_call("create_ticket", order_id="1043", summary="TV dead pixels, ₹42,000 refund")),
    ai(
        text="Refunds over ₹5,000 need a specialist's approval, so I've raised ticket "
        "TCK-1001. You'll hear back within 24 hours."
    ),
    # Turn 3: a policy question. The FAQ skill uses search (RAG) as one of its tools.
    ai(tool_call("activate_skill", name="faq")),
    ai(tool_call("search_help_articles", query="refund bank timeline")),
    ai(
        text="According to 'Refund timelines', card and net-banking refunds take 5-7 "
        "business days after they're issued."
    ),
]


def approx_tokens(text: str) -> int:
    return round(len(text) / 4)  # rough rule of thumb; fine for a comparison


def schema_tokens(tools) -> int:
    return sum(approx_tokens(json.dumps(convert_to_openai_tool(t))) for t in tools)


def main() -> None:
    store = SupportStore.sample()
    runtime = build_runtime(store)
    model = ScriptedChatModel(responses=SCRIPT)
    agent = create_skill_agent(
        model, runtime, system_prompt=BASE_PROMPT, checkpointer=InMemorySaver()
    )
    config = {"configurable": {"thread_id": "customer-asha"}}
    tools_by_name = {name: runtime.tools.get(name) for name in runtime.tools.names()}
    meta_tools = skill_meta_tools()

    print("Skills in the catalog (the model sees only name + description):")
    for entry in runtime.catalog():
        print(f"  - {entry['name']}")

    seen = 0
    call_sizes: list[int] = []
    for turn in TURNS:
        result = agent.invoke({"messages": [HumanMessage(turn)]}, config)
        print(f"\nCUSTOMER: {turn}")
        for message in result["messages"][seen:]:
            if isinstance(message, AIMessage):
                i = len(call_sizes)
                unlocked = [n for n in model.bound_tools[i] if n in tools_by_name]
                call_sizes.append(
                    approx_tokens(model.prompts[i][0].content)
                    + schema_tokens([tools_by_name[n] for n in unlocked] + meta_tools)
                )
                print(f"  [model call {i + 1}] unlocked tools: {', '.join(unlocked) or '-'}")
                for call in message.tool_calls:
                    args = ", ".join(f"{k}={v!r}" for k, v in call["args"].items())
                    print(f"     -> {call['name']}({args})")
                if message.content:
                    print(f"  AGENT: {message.content}")
            elif isinstance(message, ToolMessage):
                lines = str(message.content).splitlines()
                print(f"     <- {lines[0]}")
                for line in lines[1:]:
                    if line.startswith("Deactivated to make room"):
                        print(f"     <- {line}")
        seen = len(result["messages"])
        print(f"  active skills: {result['active_skills']}")

    # The alternative: every use case, the policy doc and every tool in one prompt.
    refunds_dir = runtime.skills.get("refunds").directory
    big_prompt = runtime.system_prompt(runtime.skills.names(), BASE_PROMPT)
    big_prompt += runtime.resources.read(refunds_dir, "references/refund-policy.md")
    big = approx_tokens(big_prompt) + schema_tokens(tools_by_name.values())
    average = sum(call_sizes) // len(call_sizes)

    print("\nContext sent per model call (approx. tokens, instructions + tool schemas):")
    print(f"  one big prompt : {big:>5} on every call")
    print(f"  skills         : {average:>5} on average ({min(call_sizes)} to {max(call_sizes)})")
    print(f"  saved          : {100 - average * 100 // big}% with only 4 use cases;")
    print("                   the gap grows with every use case you add.")
    print("  never loaded   : shipping-changes (not needed in this conversation)")


if __name__ == "__main__":
    main()
