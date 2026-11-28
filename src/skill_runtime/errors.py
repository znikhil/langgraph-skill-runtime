"""Exception hierarchy for the skill runtime."""

from __future__ import annotations


class SkillError(Exception):
    """Base class for every error raised by the runtime."""


class SkillParseError(SkillError, ValueError):
    """A SKILL.md file is malformed or has invalid frontmatter."""


class SkillNotFoundError(SkillError, LookupError):
    """A skill name is not present in the registry."""


class ToolNotFoundError(SkillError, LookupError):
    """A tool name is not present in the tool registry."""


class ResourceAccessError(SkillError, ValueError):
    """A skill resource is missing, too large, or outside the skill directory."""


class SkillLimitError(SkillError):
    """A lifecycle rule prevents activating or deactivating a skill."""


class SkillConfigError(SkillError):
    """The runtime was configured inconsistently (e.g. a skill needs an unregistered tool)."""
