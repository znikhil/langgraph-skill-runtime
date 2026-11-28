"""Immutable data models shared across the runtime."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True, slots=True)
class SkillMetadata:
    """What discovery knows about a skill: just enough to list it in a catalog."""

    name: str
    description: str
    directory: Path
    include_tools: tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    @property
    def skill_file(self) -> Path:
        return self.directory / "SKILL.md"


@dataclass(frozen=True, slots=True)
class Skill:
    """A fully loaded skill: metadata plus the instruction body of SKILL.md."""

    metadata: SkillMetadata
    instructions: str

    @property
    def name(self) -> str:
        return self.metadata.name
