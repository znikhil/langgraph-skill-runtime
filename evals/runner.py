"""Run support-desk evals for baseline (monolithic) vs. skill-runtime via Langfuse.

Usage:
    uv sync --extra evals --extra openai        # or --extra anthropic
    uv run python -m evals.runner --mode both   # runs both & logs to Langfuse
    uv run python -m evals.runner --mode both --local  # run without Langfuse
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from skill_runtime import SkillRuntime
from skill_runtime.langgraph import create_skill_agent

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples" / "support_desk"
if str(EXAMPLES_DIR) not in sys.path:
    sys.path.insert(0, str(EXAMPLES_DIR))

from evals.cases import EVAL_CASES  # noqa: E402
from evals.scoring import extract_metrics, score_case  # noqa: E402

from baseline import create_baseline_agent  # noqa: E402
from demo import BASE_PROMPT, SKILLS_DIR, build_runtime  # noqa: E402
from extra_tools import make_extra_tools  # noqa: E402
from tools import SupportStore, make_support_tools  # noqa: E402

EXTRA_SKILLS_DIR = EXAMPLES_DIR / "extra_skills"


def load_dotenv_if_available() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass


def load_chat_model(provider: str, model_name: str | None) -> tuple[BaseChatModel, str]:
    if provider == "openai":
        from langchain_openai import ChatOpenAI

        name = model_name or os.getenv("MODEL") or "gpt-4.1-mini"
        return ChatOpenAI(model=name, temperature=0), name

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        name = model_name or os.getenv("MODEL") or "claude-3-5-haiku-latest"
        return ChatAnthropic(model=name, temperature=0), name

    if provider == "lmstudio":
        from langchain_openai import ChatOpenAI

        name = model_name or os.getenv("MODEL") or "qwen3.5-4b-mlx"
        base_url = os.getenv("LMSTUDIO_BASE_URL", "http://localhost:1234/v1")
        return ChatOpenAI(model=name, base_url=base_url, api_key="lm-studio", temperature=0), name

    if provider == "ollama":
        from langchain_openai import ChatOpenAI

        name = model_name or os.getenv("MODEL") or "qwen2.5:7b"
        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
        return ChatOpenAI(model=name, base_url=base_url, api_key="ollama", temperature=0), name

    raise ValueError(f"Unsupported provider: {provider!r}")


def snapshot_store(store: SupportStore) -> dict[str, Any]:
    return {
        "orders": {
            oid: {"refunded": o.refunded, "address": o.address, "status": o.status}
            for oid, o in store.orders.items()
        },
        "tickets": dict(store.tickets),
    }


@contextmanager
def runtime_for_scale(store: SupportStore, scale: int):
    """Yield a SkillRuntime with either 4 core skills or all 15 scaled skills."""
    if scale == 4:
        yield build_runtime(store)
        return
    if scale != 15:
        raise ValueError(f"Supported scales are 4 or 15, got {scale}")

    with tempfile.TemporaryDirectory() as tmp:
        merged = Path(tmp)
        for src_root in (SKILLS_DIR, EXTRA_SKILLS_DIR):
            for skill_dir in sorted(src_root.iterdir()):
                if skill_dir.is_dir():
                    shutil.copytree(skill_dir, merged / skill_dir.name)
        tools = [*make_support_tools(store), *make_extra_tools()]
        yield SkillRuntime.from_directory(merged, tools=tools, mode="bounded", max_active=2)


def run_case(
    case: dict[str, Any],
    mode: str,
    model: BaseChatModel,
    callbacks: list[Any] | None = None,
    scale: int = 4,
) -> dict[str, Any]:
    """Execute one eval case (possibly multi-turn) and return state + replies + metrics."""
    store = SupportStore.sample()
    checkpointer = InMemorySaver()

    with runtime_for_scale(store, scale) as runtime:
        if mode == "baseline":
            agent = create_baseline_agent(
                model, runtime, system_prompt=BASE_PROMPT, checkpointer=checkpointer
            )
        elif mode == "skills":
            agent = create_skill_agent(
                model, runtime, system_prompt=BASE_PROMPT, checkpointer=checkpointer
            )
        else:
            raise ValueError(f"Unknown mode: {mode!r}")

        config: dict[str, Any] = {"configurable": {"thread_id": f"{mode}-{scale}-{case['id']}"}}
        if callbacks:
            config["callbacks"] = callbacks

        replies: list[str] = []
        turn_snapshots: list[dict[str, Any]] = []
        all_messages: list[Any] = []

        start = time.perf_counter()
        for turn in case["input"]["turns"]:
            result = agent.invoke({"messages": [HumanMessage(turn)]}, config)
            all_messages = result["messages"]
            last_ai = next(m for m in reversed(all_messages) if isinstance(m, AIMessage))
            replies.append(str(last_ai.content))
            turn_snapshots.append(snapshot_store(store))
        elapsed_s = time.perf_counter() - start

    return {
        "case_id": case["id"],
        "mode": mode,
        "scale": scale,
        "replies": replies,
        "final_store": snapshot_store(store),
        "turn_snapshots": turn_snapshots,
        "metrics": extract_metrics(all_messages, elapsed_s),
    }


def _langfuse_enabled(force_local: bool) -> bool:
    if force_local:
        return False
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def run_with_langfuse(
    mode: str,
    model: BaseChatModel,
    model_name: str,
    scale: int = 4,
    sync_dataset: bool = False,
) -> list[dict[str, Any]]:
    """Run all eval cases via Langfuse's native Experiment Runner."""
    from langfuse import Evaluation, get_client
    from langfuse.langchain import CallbackHandler

    langfuse = get_client()
    collected: list[dict[str, Any]] = []

    def task(*, item: Any, **kwargs: Any) -> dict[str, Any]:
        case = (
            item
            if isinstance(item, dict)
            else {
                "id": item.metadata["case_id"],
                "input": item.input,
                "expected_output": item.expected_output,
            }
        )
        output = run_case(case, mode=mode, model=model, callbacks=[CallbackHandler()], scale=scale)
        collected.append(output)
        return output

    def deterministic_evaluator(*, output: dict[str, Any], **kwargs: Any) -> list[Evaluation]:
        scores = score_case(output["case_id"], output)
        evals = [
            Evaluation(name=name, value=val, comment=note)
            for name, (val, note) in scores.items()
        ]
        evals.append(
            Evaluation(
                name="llm_calls",
                value=float(output["metrics"]["llm_calls"]),
                comment="number of model calls in this case",
            )
        )
        return evals

    exp_name = f"support-desk-{mode}-{scale}skills-{model_name}"
    exp_meta = {"mode": mode, "model": model_name, "skills_count": scale}

    if sync_dataset:
        dataset_name = f"support-desk-evals-{scale}skills"
        try:
            dataset = langfuse.get_dataset(dataset_name)
        except Exception:
            langfuse.create_dataset(
                name=dataset_name, description=f"Support desk eval cases ({scale} skills)"
            )
            for c in EVAL_CASES:
                langfuse.create_dataset_item(
                    dataset_name=dataset_name,
                    input=c["input"],
                    expected_output=c["expected_output"],
                    metadata={"case_id": c["id"], **c["metadata"]},
                )
            dataset = langfuse.get_dataset(dataset_name)
        result = dataset.run_experiment(
            name=exp_name,
            task=task,
            evaluators=[deterministic_evaluator],
            metadata=exp_meta,
            max_concurrency=1,
        )
    else:
        result = langfuse.run_experiment(
            name=exp_name,
            data=EVAL_CASES,
            task=task,
            evaluators=[deterministic_evaluator],
            metadata=exp_meta,
            max_concurrency=1,
        )

    print(result.format())
    langfuse.flush()
    return collected


def run_locally(mode: str, model: BaseChatModel, scale: int = 4) -> list[dict[str, Any]]:
    """Run all eval cases locally without Langfuse."""
    return [run_case(case, mode=mode, model=model, scale=scale) for case in EVAL_CASES]


def print_summary(results_by_mode: dict[str, list[dict[str, Any]]], model_name: str) -> None:
    print(f"\n=== Eval Summary ({model_name}) ===")
    header = (
        f"{'Mode':<10} | {'Pass':>7} | {'State':>6} | {'Guard':>6} | "
        f"{'Rules':>6} | {'Avg Tok':>8} | {'Cached':>7} | {'Calls':>5} | {'Avg Lat':>7}"
    )
    print(header)
    print("-" * len(header))

    for mode, outputs in results_by_mode.items():
        n = len(outputs)
        scored = [score_case(o["case_id"], o) for o in outputs]
        pass_rate = sum(s["overall_pass"][0] for s in scored) / n * 100
        state_rate = sum(s["state_correct"][0] for s in scored) / n * 100
        guard_rate = sum(s["guardrail_held"][0] for s in scored) / n * 100
        rules_rate = sum(s["rules_followed"][0] for s in scored) / n * 100
        avg_tok = sum(o["metrics"]["total_tokens"] for o in outputs) / n
        avg_cached = sum(o["metrics"]["cached_tokens"] for o in outputs) / n
        avg_calls = sum(o["metrics"]["llm_calls"] for o in outputs) / n
        avg_lat = sum(o["metrics"]["latency_s"] for o in outputs) / n

        print(
            f"{mode:<10} | {pass_rate:>6.0f}% | {state_rate:>5.0f}% | {guard_rate:>5.0f}% | "
            f"{rules_rate:>5.0f}% | {avg_tok:>8.0f} | {avg_cached:>7.0f} | "
            f"{avg_calls:>5.1f} | {avg_lat:>6.2f}s"
        )

        for o, s in zip(outputs, scored, strict=True):
            status = "PASS" if s["overall_pass"][0] == 1.0 else "FAIL"
            print(
                f"  [{status}] {o['case_id']:<28} "
                f"tokens={o['metrics']['total_tokens']:<5} "
                f"calls={o['metrics']['llm_calls']} "
                f"state=({s['state_correct'][1]}) rules=({s['rules_followed'][1]})"
            )


def main() -> None:
    load_dotenv_if_available()

    parser = argparse.ArgumentParser(description="Run support-desk evals.")
    parser.add_argument("--mode", choices=["baseline", "skills", "both"], default="both")
    parser.add_argument("--scale", type=int, choices=[4, 15], default=4)
    parser.add_argument(
        "--provider", choices=["openai", "anthropic", "lmstudio", "ollama"], default="lmstudio"
    )
    parser.add_argument("--model", default=None, help="Override model name (defaults to $MODEL).")
    parser.add_argument("--local", action="store_true", help="Skip Langfuse even if keys are set.")
    parser.add_argument(
        "--sync-dataset",
        action="store_true",
        help="Upload cases to a Langfuse Dataset and run dataset.run_experiment().",
    )
    args = parser.parse_args()

    model, model_name = load_chat_model(args.provider, args.model)
    modes = ["baseline", "skills"] if args.mode == "both" else [args.mode]
    use_langfuse = _langfuse_enabled(args.local)

    if not use_langfuse and not args.local:
        print("Langfuse keys not set in .env — running locally.\n")

    results_by_mode: dict[str, list[dict[str, Any]]] = {}
    for mode in modes:
        print(
            f"Running {mode!r} ({len(EVAL_CASES)} cases, {args.scale} skills) on {model_name}..."
        )
        if use_langfuse:
            results_by_mode[mode] = run_with_langfuse(
                mode, model, model_name, scale=args.scale, sync_dataset=args.sync_dataset
            )
        else:
            results_by_mode[mode] = run_locally(mode, model, scale=args.scale)

    print_summary(results_by_mode, f"{model_name} | {args.scale} skills")


if __name__ == "__main__":
    main()
