"""Baseline agent: one big system prompt + all tools bound upfront.

Uses a standard LangGraph ReAct loop (``StateGraph`` + ``ToolNode``) so we can
compare it directly against ``create_skill_agent`` (progressive disclosure) on
the exact same skills, tools, and eval cases.
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from skill_runtime import SkillRuntime


def build_monolithic_prompt(runtime: SkillRuntime, base_prompt: str | None = None) -> str:
    """Combine the base prompt, every skill's instructions, and every reference file."""
    sections: list[str] = [base_prompt.strip()] if base_prompt else []

    for name in runtime.skills.names():
        skill = runtime.skills.load(name)
        parts = [f'<skill name="{name}">\n{skill.instructions}']

        for rel_path in runtime.resources.list(skill.metadata.directory):
            content = runtime.resources.read(skill.metadata.directory, rel_path)
            parts.append(f'<resource path="{rel_path}">\n{content.strip()}\n</resource>')

        parts.append("</skill>")
        sections.append("\n\n".join(parts))

    return "\n\n".join(sections)


def create_baseline_agent(
    model: BaseChatModel,
    runtime: SkillRuntime,
    *,
    system_prompt: str | None = None,
    checkpointer: Checkpointer = None,
):
    """Build a standard ReAct agent with all skill instructions and all tools loaded upfront."""
    all_tools = runtime.tools.resolve(runtime.tools.names())
    bound_model = model.bind_tools(all_tools)
    system_msg = SystemMessage(build_monolithic_prompt(runtime, system_prompt))

    def agent(state: MessagesState, config: RunnableConfig):
        return {"messages": [bound_model.invoke([system_msg, *state["messages"]], config)]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(all_tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer)
