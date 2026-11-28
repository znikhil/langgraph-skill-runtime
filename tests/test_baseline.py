"""Smoke tests for the monolithic create_react_agent baseline."""

from __future__ import annotations

import sys
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples" / "support_desk"
if str(EXAMPLES_DIR) not in sys.path:
    sys.path.insert(0, str(EXAMPLES_DIR))

from skill_runtime.testing import ScriptedChatModel, tool_call  # noqa: E402

from baseline import build_monolithic_prompt, create_baseline_agent  # noqa: E402
from demo import BASE_PROMPT, build_runtime  # noqa: E402
from tools import SupportStore  # noqa: E402


def test_monolithic_prompt_contains_all_skills_and_policy():
    runtime = build_runtime(SupportStore.sample())
    prompt = build_monolithic_prompt(runtime, BASE_PROMPT)

    assert BASE_PROMPT in prompt
    for name in ["faq", "order-lookup", "refunds", "shipping-changes"]:
        assert f'<skill name="{name}">' in prompt
    assert '<resource path="references/refund-policy.md">' in prompt
    assert "activate_skill" not in prompt  # no catalog / meta-tool instructions


def test_baseline_agent_binds_all_tools_upfront_and_refunds():
    store = SupportStore.sample()
    runtime = build_runtime(store)
    model = ScriptedChatModel(
        responses=[
            AIMessage("", tool_calls=[tool_call("find_order", order_id="1042")]),
            AIMessage(
                "",
                tool_calls=[
                    tool_call("issue_refund", order_id="1042", amount=1499, reason="damaged")
                ],
            ),
            AIMessage("Refunded ₹1,499 for order #1042."),
        ]
    )
    agent = create_baseline_agent(
        model, runtime, system_prompt=BASE_PROMPT, checkpointer=InMemorySaver()
    )

    result = agent.invoke(
        {"messages": [HumanMessage("Order #1042 arrived cracked, refund please.")]},
        {"configurable": {"thread_id": "t1"}},
    )

    assert store.orders["1042"].refunded == 1499
    assert "1,499" in result["messages"][-1].content
    # Every single tool is bound from the very first call (and no skill meta-tools).
    assert set(model.bound_tools[0]) == {
        "find_order",
        "issue_refund",
        "create_ticket",
        "search_help_articles",
        "change_delivery_address",
    }
