"""Application-owned registry of executable tools."""

from __future__ import annotations

from collections.abc import Iterable

from langchain_core.tools import BaseTool

from skill_runtime.errors import ToolNotFoundError


class ToolRegistry:
    """Skills may only *name* tools; the host decides which tools exist.

    This is the security boundary: installing a skill never adds executable code.
    """

    def __init__(self, tools: Iterable[BaseTool] = ()):
        self._tools: dict[str, BaseTool] = {}
        for tool in tools:
            self.register(tool)

    def register(self, tool: BaseTool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool:
        try:
            return self._tools[name]
        except KeyError:
            raise ToolNotFoundError(f"Unknown tool: {name!r}") from None

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def names(self) -> list[str]:
        return sorted(self._tools)

    def resolve(self, names: Iterable[str]) -> list[BaseTool]:
        return [self.get(name) for name in names]
