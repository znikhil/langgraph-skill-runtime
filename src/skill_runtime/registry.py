"""In-memory skill index with lazy, cached loading of instruction bodies."""

from __future__ import annotations

from pathlib import Path

from skill_runtime.discovery import SkillDiscovery, metadata_from_frontmatter
from skill_runtime.errors import SkillNotFoundError, SkillParseError
from skill_runtime.models import Skill, SkillMetadata
from skill_runtime.parsing import parse_skill_file


class SkillRegistry:
    """Discovery is cheap (frontmatter only); bodies are read on first ``load``.

    Loaded skills are cached and re-read automatically when SKILL.md changes on disk,
    so editing a skill during development does not need a restart.
    """

    def __init__(self, skills_dir: str | Path):
        self._discovery = SkillDiscovery(skills_dir)
        self._skills: dict[str, SkillMetadata] = {}
        self._loaded: dict[str, tuple[int, Skill]] = {}
        self.refresh()

    @property
    def skills_dir(self) -> Path:
        return self._discovery.skills_dir

    def refresh(self) -> list[SkillMetadata]:
        self._skills = {skill.name: skill for skill in self._discovery.discover()}
        self._loaded = {k: v for k, v in self._loaded.items() if k in self._skills}
        return self.list()

    def list(self) -> list[SkillMetadata]:
        return sorted(self._skills.values(), key=lambda skill: skill.name)

    def names(self) -> list[str]:
        return sorted(self._skills)

    def get(self, name: str) -> SkillMetadata:
        try:
            return self._skills[name]
        except KeyError:
            raise SkillNotFoundError(f"Unknown skill: {name!r}") from None

    def __contains__(self, name: object) -> bool:
        return name in self._skills

    def __len__(self) -> int:
        return len(self._skills)

    def load(self, name: str) -> Skill:
        metadata = self.get(name)
        mtime = metadata.skill_file.stat().st_mtime_ns
        cached = self._loaded.get(name)
        if cached is not None and cached[0] == mtime:
            return cached[1]

        frontmatter, body = parse_skill_file(metadata.skill_file)
        fresh = metadata_from_frontmatter(frontmatter, metadata.directory)
        if fresh.name != name:
            raise SkillParseError(f"Skill {name!r} was renamed on disk to {fresh.name!r}")
        skill = Skill(metadata=fresh, instructions=body)
        self._skills[name] = fresh
        self._loaded[name] = (mtime, skill)
        return skill
