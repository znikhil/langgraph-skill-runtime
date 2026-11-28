"""The customer-support example: tool guardrails and the full scripted conversation."""

from __future__ import annotations

import pytest
from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from skill_runtime.langgraph import create_skill_agent
from skill_runtime.testing import ScriptedChatModel

import demo
from tools import SupportStore, make_support_tools


@pytest.fixture
def store():
    return SupportStore.sample()


@pytest.fixture
def tools(store):
    return {t.name: t for t in make_support_tools(store)}


def refund(tools, order_id, amount, reason="damaged"):
    return tools["issue_refund"].invoke({"order_id": order_id, "amount": amount, "reason": reason})


def test_refund_within_limit_is_issued_once(store, tools):
    assert refund(tools, "#1042", 1499).startswith("REFUNDED")
    assert store.orders["1042"].refunded == 1499
    assert "between 1 and ₹0" in refund(tools, "1042", 1)  # nothing left to refund


@pytest.mark.parametrize(
    ("order_id", "amount", "reason", "expected"),
    [
        ("1043", 42000, "defective", "APPROVAL REQUIRED"),  # over the automatic limit
        ("1045", 899, "damaged", "window"),  # delivered too long ago
        ("1044", 3200, "damaged", "only delivered"),  # not delivered yet
        ("1042", 1499, "changed_mind", "reason must be"),
        ("1042", 99999, "damaged", "between 1 and"),
        ("9999", 10, "damaged", "no order"),
    ],
)
def test_refund_guardrails(tools, order_id, amount, reason, expected):
    assert expected in refund(tools, order_id, amount, reason)


def test_address_change_only_before_shipping(store, tools):
    change = tools["change_delivery_address"]
    assert "updated" in change.invoke({"order_id": "1044", "new_address": "5 Park St"})
    assert store.orders["1044"].address == "5 Park St"
    assert "REFUSED" in change.invoke({"order_id": "1042", "new_address": "x"})


def test_help_search_ranks_relevant_article(tools):
    result = tools["search_help_articles"].invoke({"query": "refund bank timeline"})
    assert result.startswith("## Refund timelines")
    assert tools["search_help_articles"].invoke({"query": "xyzzy"}) == "No matching articles."


def test_tickets_get_sequential_ids(tools):
    create = tools["create_ticket"]
    assert "TCK-1001" in create.invoke({"order_id": "1", "summary": "a"})
    assert "TCK-1002" in create.invoke({"order_id": "2", "summary": "b"})


def test_scripted_conversation_end_to_end(store):
    runtime = demo.build_runtime(store)
    model = ScriptedChatModel(responses=demo.SCRIPT)
    agent = create_skill_agent(model, runtime, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}

    results = [agent.invoke({"messages": [HumanMessage(t)]}, config) for t in demo.TURNS]

    assert "issue_refund" not in model.bound_tools[0]  # nothing unlocked up front
    assert "issue_refund" in model.bound_tools[3]  # unlocked by the refunds skill
    assert [r["active_skills"] for r in results] == [
        ["order-lookup", "refunds"],
        ["order-lookup", "refunds"],
        ["refunds", "faq"],  # bounded: order-lookup was evicted
    ]
    assert store.orders["1042"].refunded == 1499
    assert store.orders["1043"].refunded == 0  # blocked by the guardrail
    assert list(store.tickets) == ["TCK-1001"]
    errors = [
        m for m in results[-1]["messages"] if isinstance(m, ToolMessage) and m.status == "error"
    ]
    assert errors == []


def test_demo_runs(capsys):
    demo.main()
    out = capsys.readouterr().out
    assert "Deactivated to make room: order-lookup" in out
    assert "never loaded   : shipping-changes" in out
