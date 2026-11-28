"""A LangGraph agent whose tool set changes as skills are activated.

Why not ``langgraph.prebuilt.ToolNode``? It builds its name -> tool map once, at
compile time. A tool disclosed later by a skill would be offered to the model but
could not be executed. The custom node here resolves every call against the
skills active *at that moment*, and refuses tools that are not disclosed.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolCall, ToolMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.types import Checkpointer
from pydantic import BaseModel, Field

from skill_runtime.langgraph.state import SkillAgentState
from skill_runtime.runtime import ActionResult, SkillRuntime

ACTIVATE_SKILL = "activate_skill"
DEACTIVATE_SKILL = "deactivate_skill"
READ_SKILL_RESOURCE = "read_skill_resource"


class _SkillName(BaseModel):
    name: str = Field(description="Exact skill name from <available_skills>.")


class _ResourceRef(BaseModel):
    skill: str = Field(description="Name of an active skill.")
    path: str = Field(description="Relative path of the resource, e.g. 'references/guide.md'.")


def _schema_only(**_: Any) -> str:  # pragma: no cover - executed by the skill node instead
    raise RuntimeError("Skill meta-tools are executed by the skill tool node")


def skill_meta_tools() -> list[BaseTool]:
    """Tool schemas the model uses to manage its own skills."""
    specs = [
        (ACTIVATE_SKILL, _SkillName, "Load a skill's full instructions and unlock its tools."),
        (DEACTIVATE_SKILL, _SkillName, "Unload an active skill to free context."),
        (READ_SKILL_RESOURCE, _ResourceRef, "Read a reference file shipped with an active skill."),
    ]
    return [
        StructuredTool.from_function(_schema_only, name=n, description=d, args_schema=s)
        for n, s, d in specs
    ]


def create_skill_agent(
    model: BaseChatModel,
    runtime: SkillRuntime,
    *,
    tools: Sequence[BaseTool] = (),
    system_prompt: str | None = None,
    checkpointer: Checkpointer = None,
    name: str | None = None,
):
    """Build a compiled graph: agent -> skill-aware tool node -> agent ... -> end_turn.

    Args:
        model: any chat model that supports ``bind_tools``.
        runtime: the skill runtime (shared, stateless).
        tools: always-available tools, independent of skills.
        system_prompt: optional base prompt; the skill catalog is appended to it.
        checkpointer: persist messages *and active skills* per ``thread_id``.
    """
    base_tools = {t.name: t for t in tools}
    meta_tools = skill_meta_tools()
    reserved = {t.name for t in meta_tools}
    clash = (reserved | set(runtime.tools.names())) & set(base_tools)
    if clash:
        raise ValueError(f"Base tool names clash with skill/meta tools: {sorted(clash)}")

    def active_of(state: SkillAgentState) -> list[str]:
        if "active_skills" in state:
            return list(state["active_skills"])
        return runtime.initial_active()

    # ------------------------------------------------------------------ agent
    def prepare(state: SkillAgentState):
        active = active_of(state)
        bound = model.bind_tools([*base_tools.values(), *meta_tools, *runtime.tools_for(active)])
        messages = [SystemMessage(runtime.system_prompt(active, system_prompt)), *state["messages"]]
        return bound, messages, active

    def agent(state: SkillAgentState, config: RunnableConfig):
        bound, messages, active = prepare(state)
        return {"messages": [bound.invoke(messages, config)], "active_skills": active}

    async def aagent(state: SkillAgentState, config: RunnableConfig):
        bound, messages, active = prepare(state)
        return {"messages": [await bound.ainvoke(messages, config)], "active_skills": active}

    # ------------------------------------------------------------- tool node
    def skill_action(call: ToolCall, active: list[str]) -> ActionResult:
        args = call["args"]
        if call["name"] == ACTIVATE_SKILL:
            return runtime.activate(active, args.get("name", ""))
        if call["name"] == DEACTIVATE_SKILL:
            return runtime.deactivate(active, args.get("name", ""))
        return runtime.read_resource(active, args.get("skill", ""), args.get("path", ""))

    def lookup(name: str, active: list[str]) -> BaseTool | None:
        if name in base_tools:
            return base_tools[name]
        if name in runtime.disclosed_tool_names(active):
            return runtime.tools.get(name)
        return None

    def error(call: ToolCall, text: str) -> ToolMessage:
        return ToolMessage(text, tool_call_id=call["id"], name=call["name"], status="error")

    def not_available(call: ToolCall) -> ToolMessage:
        return error(
            call,
            f"Tool {call['name']!r} is not available. Activate a skill that provides it first.",
        )

    def as_message(call: ToolCall, result: Any) -> ToolMessage:
        if isinstance(result, ToolMessage):
            return result
        return ToolMessage(str(result), tool_call_id=call["id"], name=call["name"])

    def from_action(call: ToolCall, result: ActionResult) -> ToolMessage:
        status = "success" if result.ok else "error"
        return ToolMessage(
            result.message, tool_call_id=call["id"], name=call["name"], status=status
        )

    # Calls run sequentially so that e.g. "activate, then use its tool" inside one
    # model turn sees the updated skill set.
    def tools_node(state: SkillAgentState, config: RunnableConfig):
        active = active_of(state)
        out: list[ToolMessage] = []
        for call in state["messages"][-1].tool_calls:
            if call["name"] in reserved:
                result = skill_action(call, active)
                active = result.active
                out.append(from_action(call, result))
            elif (tool := lookup(call["name"], active)) is None:
                out.append(not_available(call))
            else:
                try:
                    out.append(as_message(call, tool.invoke(call, config)))
                except Exception as exc:  # surface failures to the model, not the user
                    out.append(error(call, f"Tool error: {exc}"))
        return {"messages": out, "active_skills": active}

    async def atools_node(state: SkillAgentState, config: RunnableConfig):
        active = active_of(state)
        out: list[ToolMessage] = []
        for call in state["messages"][-1].tool_calls:
            if call["name"] in reserved:
                result = skill_action(call, active)
                active = result.active
                out.append(from_action(call, result))
            elif (tool := lookup(call["name"], active)) is None:
                out.append(not_available(call))
            else:
                try:
                    out.append(as_message(call, await tool.ainvoke(call, config)))
                except Exception as exc:
                    out.append(error(call, f"Tool error: {exc}"))
        return {"messages": out, "active_skills": active}

    # ---------------------------------------------------------------- wiring
    def end_turn(state: SkillAgentState):
        return {"active_skills": runtime.end_turn(active_of(state))}

    def route(state: SkillAgentState) -> Literal["tools", "end_turn"]:
        last = state["messages"][-1]
        return "tools" if isinstance(last, AIMessage) and last.tool_calls else "end_turn"

    graph = StateGraph(SkillAgentState)
    graph.add_node("agent", RunnableLambda(agent, afunc=aagent, name="agent"))
    graph.add_node("tools", RunnableLambda(tools_node, afunc=atools_node, name="tools"))
    graph.add_node("end_turn", end_turn)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route, ["tools", "end_turn"])
    graph.add_edge("tools", "agent")
    graph.add_edge("end_turn", END)
    return graph.compile(checkpointer=checkpointer, name=name)
