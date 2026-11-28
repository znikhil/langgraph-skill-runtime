"""A deterministic chat model for tests and offline demos."""

from __future__ import annotations

import uuid
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolCall
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field, PrivateAttr


def tool_call(tool_name: str, /, **args: Any) -> ToolCall:
    return ToolCall(name=tool_name, args=args, id=f"call_{uuid.uuid4().hex[:8]}", type="tool_call")


class ScriptedChatModel(BaseChatModel):
    """Replays a fixed list of responses and records what it was shown.

    ``bound_tools[i]`` and ``prompts[i]`` describe the i-th model call, which makes it
    easy to assert that tools appear only after their skill was activated.
    """

    responses: list[AIMessage]
    bound_tools: list[list[str]] = Field(default_factory=list)
    prompts: list[list[BaseMessage]] = Field(default_factory=list)
    _pending_tools: list[str] = PrivateAttr(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> ScriptedChatModel:
        self._pending_tools = [t.name for t in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        index = len(self.prompts)
        if index >= len(self.responses):
            raise RuntimeError("ScriptedChatModel ran out of responses")
        self.bound_tools.append(list(self._pending_tools))
        self.prompts.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=self.responses[index])])
