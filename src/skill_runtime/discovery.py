"""Find skill directories and validate their frontmatter (never the body)."""

from __future__ import annotations

import re
from pathlib import Path
from types import MappingProxyType
from typing import Any

from skill_runtime.errors import SkillParseError
from skill_runtime.models import SkillMetadata
from skill_runtime.parsing import parse_skill_file

NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 1024


def metadata_from_frontmatter(frontmatter: dict[str, Any], directory: Path) -> SkillMetadata:
    source = directory / "SKILL.md"

    name = frontmatter.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SkillParseError(f"Missing 'name' in {source}")
    if len(name) > MAX_NAME_LENGTH or not NAME_PATTERN.match(name):
        raise SkillParseError(
            f"Invalid skill name {name!r} in {source}: use lowercase letters, digits and "
            f"single hyphens (max {MAX_NAME_LENGTH} chars)"
        )
    if name != directory.name:
        raise SkillParseError(f"Skill name {name!r} must match its directory {directory.name!r}")

    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        raise SkillParseError(f"Missing 'description' in {source}")
    if len(description) > MAX_DESCRIPTION_LENGTH:
        raise SkillParseError(
            f"'description' exceeds {MAX_DESCRIPTION_LENGTH} characters in {source}"
        )

    metadata = frontmatter.get("metadata") or {}
    if not isinstance(metadata, dict):
        raise SkillParseError(f"'metadata' must be a mapping in {source}")

    include_tools = metadata.get("include_tools") or []
    if isinstance(include_tools, str):
        include_tools = include_tools.split()
    if not isinstance(include_tools, list) or not all(isinstance(t, str) for t in include_tools):
        raise SkillParseError(f"'metadata.include_tools' must be a list of strings in {source}")

    return SkillMetadata(
        name=name,
        description=" ".join(description.split()),
        directory=directory.resolve(),
        include_tools=tuple(dict.fromkeys(include_tools)),  # de-duplicate, keep order
        metadata=MappingProxyType(dict(metadata)),
    )


class SkillDiscovery:
    """Scan one directory level for ``<name>/SKILL.md``."""

    def __init__(self, skills_dir: str | Path):
        self.skills_dir = Path(skills_dir).resolve()

    def discover(self) -> list[SkillMetadata]:
        if not self.skills_dir.exists():
            return []
        if not self.skills_dir.is_dir():
            raise NotADirectoryError(self.skills_dir)

        found: list[SkillMetadata] = []
        for directory in sorted(self.skills_dir.iterdir()):
            # Symlinked skill folders could point anywhere on disk, so they are skipped.
            if directory.is_symlink() or not directory.is_dir():
                continue
            if directory.name.startswith("."):
                continue
            skill_file = directory / "SKILL.md"
            if not skill_file.is_file() or skill_file.is_symlink():
                continue
            frontmatter, _ = parse_skill_file(skill_file)
            found.append(metadata_from_frontmatter(frontmatter, directory))
        return found
