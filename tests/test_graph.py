from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from skill_runtime import SkillRuntime
from skill_runtime.langgraph import create_skill_agent
from skill_runtime.testing import ScriptedChatModel, tool_call

from conftest import always_tool

META = ["activate_skill", "deactivate_skill", "read_skill_resource"]


def ai(*calls, content=""):
    return AIMessage(content, tool_calls=list(calls))


def tool_messages(result):
    return [m for m in result["messages"] if isinstance(m, ToolMessage)]


def test_tools_appear_only_after_activation_and_execute(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools)
    model = ScriptedChatModel(
        responses=[
            ai(tool_call("activate_skill", name="alpha")),
            ai(tool_call("alpha_tool", value="x")),
            AIMessage("done"),
        ]
    )
    agent = create_skill_agent(model, runtime, tools=[always_tool])
    result = agent.invoke({"messages": [HumanMessage("go")]})

    assert model.bound_tools[0] == ["always_tool", *META]
    assert model.bound_tools[1] == ["always_tool", *META, "alpha_tool"]
    assert tool_messages(result)[1].content == "alpha:x"
    assert result["active_skills"] == ["alpha"]

    first_prompt, second_prompt = model.prompts[0][0], model.prompts[1][0]
    assert isinstance(first_prompt, SystemMessage)
    assert "ALPHA INSTRUCTIONS" not in first_prompt.content
    assert "ALPHA INSTRUCTIONS" in second_prompt.content


def test_activate_and_use_in_same_turn(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools)
    model = ScriptedChatModel(
        responses=[
            ai(tool_call("activate_skill", name="alpha"), tool_call("alpha_tool", value="y")),
            AIMessage("ok"),
        ]
    )
    result = create_skill_agent(model, runtime).invoke({"messages": [HumanMessage("go")]})
    assert [m.status for m in tool_messages(result)] == ["success", "success"]


def test_undisclosed_tool_is_refused(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools)
    model = ScriptedChatModel(responses=[ai(tool_call("alpha_tool", value="z")), AIMessage("ok")])
    result = create_skill_agent(model, runtime).invoke({"messages": [HumanMessage("go")]})
    [refusal] = tool_messages(result)
    assert refusal.status == "error"
    assert "not available" in refusal.content


def test_tool_exceptions_become_error_messages(skills_root):
    @tool
    def alpha_tool(value: str) -> str:
        """Always fails."""
        raise RuntimeError("boom")

    runtime = SkillRuntime.from_directory(skills_root, [alpha_tool], pinned=["alpha"])
    model = ScriptedChatModel(responses=[ai(tool_call("alpha_tool", value="z")), AIMessage("ok")])
    result = create_skill_agent(model, runtime).invoke({"messages": [HumanMessage("go")]})
    [failure] = tool_messages(result)
    assert failure.status == "error" and "boom" in failure.content


def test_active_skills_persist_per_thread(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools)
    model = ScriptedChatModel(
        responses=[
            ai(tool_call("activate_skill", name="alpha")),
            AIMessage("activated"),
            AIMessage("still here"),
            AIMessage("other thread"),
        ]
    )
    agent = create_skill_agent(model, runtime, checkpointer=InMemorySaver())
    one = {"configurable": {"thread_id": "one"}}
    two = {"configurable": {"thread_id": "two"}}

    agent.invoke({"messages": [HumanMessage("activate")]}, one)
    assert agent.invoke({"messages": [HumanMessage("again")]}, one)["active_skills"] == ["alpha"]
    assert "alpha_tool" in model.bound_tools[2]

    assert agent.invoke({"messages": [HumanMessage("hi")]}, two)["active_skills"] == []
    assert "alpha_tool" not in model.bound_tools[3]


def test_ephemeral_mode_clears_after_turn(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools, mode="ephemeral")
    model = ScriptedChatModel(
        responses=[ai(tool_call("activate_skill", name="alpha")), AIMessage("done")]
    )
    result = create_skill_agent(model, runtime).invoke({"messages": [HumanMessage("go")]})
    assert result["active_skills"] == []
    assert "alpha_tool" in model.bound_tools[1]


def test_base_tool_name_clash_rejected(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools)

    @tool
    def activate_skill(name: str) -> str:
        """Clash."""
        return name

    with pytest.raises(ValueError, match="clash"):
        create_skill_agent(ScriptedChatModel(responses=[]), runtime, tools=[activate_skill])


async def test_async_execution(skills_root):
    @tool
    async def alpha_tool(value: str) -> str:
        """Async tool."""
        return f"async:{value}"

    runtime = SkillRuntime.from_directory(skills_root, [alpha_tool])
    model = ScriptedChatModel(
        responses=[
            ai(tool_call("activate_skill", name="alpha")),
            ai(tool_call("read_skill_resource", skill="alpha", path="references/guide.md")),
            ai(tool_call("alpha_tool", value="v")),
            AIMessage("done"),
        ]
    )
    result = await create_skill_agent(model, runtime).ainvoke({"messages": [HumanMessage("go")]})
    assert [m.content for m in tool_messages(result)][1:] == ["alpha guide", "async:v"]
