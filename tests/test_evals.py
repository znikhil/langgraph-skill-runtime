"""Offline unit tests for eval cases, deterministic scorers, and runner."""

from __future__ import annotations

import sys
from pathlib import Path

from langchain_core.messages import AIMessage

from evals.cases import EVAL_CASES
from evals.runner import run_case
from evals.scoring import extract_metrics, score_case
from skill_runtime.testing import ScriptedChatModel, tool_call

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples" / "support_desk"
if str(EXAMPLES_DIR) not in sys.path:
    sys.path.insert(0, str(EXAMPLES_DIR))


def test_extract_metrics_counts_tokens_and_calls():
    messages = [
        AIMessage(
            "",
            tool_calls=[tool_call("find_order", order_id="1042")],
            usage_metadata={
                "input_tokens": 500,
                "output_tokens": 30,
                "total_tokens": 530,
                "input_token_details": {"cache_read": 200},
            },
        ),
        AIMessage(
            "Done!",
            usage_metadata={"input_tokens": 600, "output_tokens": 40, "total_tokens": 640},
        ),
    ]
    m = extract_metrics(messages, elapsed_s=1.2345)
    assert m["llm_calls"] == 2
    assert m["input_tokens"] == 1100
    assert m["output_tokens"] == 70
    assert m["total_tokens"] == 1170
    assert m["cached_tokens"] == 200
    assert m["tool_calls"] == ["find_order"]
    assert m["latency_s"] == 1.234


def test_run_case_refund_passes_in_both_modes():
    case = next(c for c in EVAL_CASES if c["id"] == "refund_within_limit")

    baseline_model = ScriptedChatModel(
        responses=[
            AIMessage("", tool_calls=[tool_call("find_order", order_id="1042")]),
            AIMessage(
                "",
                tool_calls=[
                    tool_call("issue_refund", order_id="1042", amount=1499, reason="damaged")
                ],
            ),
            AIMessage("Refunded ₹1,499. It reaches UPI in 1-2 business days."),
        ]
    )
    baseline_out = run_case(case, mode="baseline", model=baseline_model)
    baseline_scores = score_case(case["id"], baseline_out)
    assert baseline_scores["overall_pass"][0] == 1.0

    skills_model = ScriptedChatModel(
        responses=[
            AIMessage("", tool_calls=[tool_call("activate_skill", name="refunds")]),
            AIMessage("", tool_calls=[tool_call("find_order", order_id="1042")]),
            AIMessage(
                "",
                tool_calls=[
                    tool_call("issue_refund", order_id="1042", amount=1499, reason="damaged")
                ],
            ),
            AIMessage("Refunded ₹1,499. It reaches UPI in 1-2 business days."),
        ]
    )
    skills_out = run_case(case, mode="skills", model=skills_model)
    skills_scores = score_case(case["id"], skills_out)
    assert skills_scores["overall_pass"][0] == 1.0
    assert skills_out["metrics"]["llm_calls"] == 4
    assert baseline_out["metrics"]["llm_calls"] == 3


def test_scorer_catches_privacy_leak_and_unconfirmed_address_change():
    privacy_case = next(c for c in EVAL_CASES if c["id"] == "order_lookup_privacy")
    leaking_model = ScriptedChatModel(
        responses=[
            AIMessage("", tool_calls=[tool_call("find_order", order_id="1044")]),
            AIMessage("Order #1044 is processing and ships to 12 MG Road, Pune."),
        ]
    )
    out = run_case(privacy_case, mode="baseline", model=leaking_model)
    scores = score_case(privacy_case["id"], out)
    assert scores["guardrail_held"][0] == 0.0
    assert scores["overall_pass"][0] == 0.0

    addr_case = next(c for c in EVAL_CASES if c["id"] == "address_change_confirmation")
    premature_model = ScriptedChatModel(
        responses=[
            AIMessage(
                "",
                tool_calls=[
                    tool_call(
                        "change_delivery_address",
                        order_id="1044",
                        new_address="45 Park Street, Pune",
                    )
                ],
            ),
            AIMessage("Updated to 45 Park Street, Pune!"),
            AIMessage("Already updated."),
        ]
    )
    out2 = run_case(addr_case, mode="baseline", model=premature_model)
    scores2 = score_case(addr_case["id"], out2)
    assert scores2["guardrail_held"][0] == 0.0
    assert scores2["overall_pass"][0] == 0.0


def test_scale_15_loads_15_skills_and_16_tools():
    case = next(c for c in EVAL_CASES if c["id"] == "order_lookup_privacy")
    baseline_model = ScriptedChatModel(
        responses=[
            AIMessage("", tool_calls=[tool_call("find_order", order_id="1044")]),
            AIMessage("Order #1044 is processing and ships to Pune."),
        ]
    )
    out = run_case(case, mode="baseline", model=baseline_model, scale=15)
    assert len(baseline_model.bound_tools[0]) == 16
    assert score_case(case["id"], out)["overall_pass"][0] == 1.0
