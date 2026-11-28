"""Framework-neutral facade: catalog, prompts, tool disclosure and skill actions.

Every method that depends on conversation state takes the list of active skill
names explicitly and returns a new list. The runtime itself holds no per-
conversation state, so one instance can safely serve many concurrent threads.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from langchain_core.tools import BaseTool

from skill_runtime.errors import (
    ResourceAccessError,
    SkillConfigError,
    SkillLimitError,
    SkillNotFoundError,
)
from skill_runtime.lifecycle import LifecycleMode, LifecyclePolicy
from skill_runtime.registry import SkillRegistry
from skill_runtime.resources import SkillResources
from skill_runtime.tools import ToolRegistry

CATALOG_PREAMBLE = """\
You can use skills: packaged instructions for specialised tasks. Only each skill's
name and description are shown below. When a request matches a skill, call
`activate_skill` first; its full instructions and tools then become available.
Use `read_skill_resource` to read a reference file of an active skill."""


@dataclass(frozen=True)
class ActionResult:
    """Outcome of a skill action, ready to be returned to the model as a tool result."""

    message: str
    active: list[str]
    ok: bool = True


class SkillRuntime:
    def __init__(
        self,
        skills: SkillRegistry,
        tools: ToolRegistry | None = None,
        lifecycle: LifecyclePolicy | None = None,
        resources: SkillResources | None = None,
        *,
        strict: bool = True,
    ):
        self.skills = skills
        self.tools = tools or ToolRegistry()
        self.lifecycle = lifecycle or LifecyclePolicy()
        self.resources = resources or SkillResources()
        if strict:
            self.validate()

    @classmethod
    def from_directory(
        cls,
        skills_dir: str | Path,
        tools: Iterable[BaseTool] = (),
        *,
        mode: LifecycleMode | str = LifecycleMode.PERSISTENT,
        max_active: int = 5,
        pinned: Iterable[str] = (),
        strict: bool = True,
    ) -> SkillRuntime:
        return cls(
            SkillRegistry(skills_dir),
            ToolRegistry(tools),
            LifecyclePolicy(mode=mode, max_active=max_active, pinned=pinned),
            strict=strict,
        )

    # ---------------------------------------------------------------- validation
    def validate(self) -> None:
        """Fail fast at startup instead of mid-conversation."""
        problems: list[str] = []
        for name in sorted(self.lifecycle.pinned):
            if name not in self.skills:
                problems.append(f"pinned skill {name!r} does not exist")
        for skill in self.skills.list():
            missing = [t for t in skill.include_tools if t not in self.tools]
            if missing:
                problems.append(f"skill {skill.name!r} needs unregistered tools {missing}")
        if problems:
            raise SkillConfigError("Invalid skill runtime configuration: " + "; ".join(problems))

    # ------------------------------------------------------------------- prompts
    def catalog(self) -> list[dict[str, str]]:
        return [{"name": s.name, "description": s.description} for s in self.skills.list()]

    def system_prompt(self, active: Sequence[str], base: str | None = None) -> str:
        """Base prompt + skill catalog + full instructions of the active skills only.

        Instructions live here rather than in tool results on purpose: messages in the
        history can never be unloaded, but the system prompt is rebuilt every call, so
        an evicted skill really leaves the context.
        """
        sections = [base.strip()] if base else []
        if len(self.skills):
            lines = [f"- {s['name']}: {s['description']}" for s in self.catalog()]
            sections.append(
                f"{CATALOG_PREAMBLE}\n\n<available_skills>\n"
                + "\n".join(lines)
                + "\n</available_skills>"
            )
        for name in active:
            skill = self.skills.load(name)
            resources = self.resources.list(skill.metadata.directory)
            block = f'<active_skill name="{name}">\n{skill.instructions}'
            if resources:
                block += "\n\nResources (read with read_skill_resource):\n" + "\n".join(
                    f"- {r}" for r in resources
                )
            sections.append(block + "\n</active_skill>")
        return "\n\n".join(sections)

    # --------------------------------------------------------------------- tools
    def disclosed_tool_names(self, active: Sequence[str]) -> list[str]:
        names: dict[str, None] = {}
        for skill_name in active:
            names.update(dict.fromkeys(self.skills.get(skill_name).include_tools))
        return list(names)

    def tools_for(self, active: Sequence[str]) -> list[BaseTool]:
        return self.tools.resolve(self.disclosed_tool_names(active))

    # ------------------------------------------------------------------- actions
    def initial_active(self) -> list[str]:
        return self.lifecycle.initial()

    def end_turn(self, active: Sequence[str]) -> list[str]:
        return self.lifecycle.end_turn(active)

    def _unknown(self, name: str, active: Sequence[str]) -> ActionResult:
        return ActionResult(
            f"Unknown skill {name!r}. Available skills: {', '.join(self.skills.names())}",
            list(active),
            ok=False,
        )

    def activate(self, active: Sequence[str], name: str) -> ActionResult:
        if name not in self.skills:
            return self._unknown(name, active)
        try:
            change = self.lifecycle.activate(active, name)
        except SkillLimitError as exc:
            return ActionResult(str(exc), list(active), ok=False)

        if change.already_active:
            return ActionResult(f"Skill {name!r} is already active.", change.active)

        skill = self.skills.load(name)
        parts = [f"Activated skill {name!r}. Its instructions are now in your system prompt."]
        if skill.metadata.include_tools:
            parts.append("Tools now available: " + ", ".join(skill.metadata.include_tools))
        resources = self.resources.list(skill.metadata.directory)
        if resources:
            parts.append("Resources: " + ", ".join(resources))
        if change.evicted:
            parts.append("Deactivated to make room: " + ", ".join(change.evicted))
        return ActionResult("\n".join(parts), change.active)

    def deactivate(self, active: Sequence[str], name: str) -> ActionResult:
        if name not in active:
            return ActionResult(f"Skill {name!r} is not active.", list(active), ok=False)
        try:
            remaining = self.lifecycle.deactivate(active, name)
        except SkillLimitError as exc:
            return ActionResult(str(exc), list(active), ok=False)
        return ActionResult(f"Deactivated skill {name!r}.", remaining)

    def read_resource(self, active: Sequence[str], name: str, path: str) -> ActionResult:
        if name not in self.skills:
            return self._unknown(name, active)
        if name not in active:
            return ActionResult(
                f"Skill {name!r} is not active. Activate it before reading its resources.",
                list(active),
                ok=False,
            )
        try:
            content = self.resources.read(self.skills.get(name).directory, path)
        except (ResourceAccessError, SkillNotFoundError) as exc:
            return ActionResult(str(exc), list(active), ok=False)
        return ActionResult(content, list(active))
