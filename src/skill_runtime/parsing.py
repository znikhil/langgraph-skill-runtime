"""SKILL.md parsing: YAML frontmatter followed by a Markdown body."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from skill_runtime.errors import SkillParseError

# Delimiters must sit on their own lines, so a "---" inside the body or a YAML
# value does not split the document.
_FRONTMATTER = re.compile(
    r"\A---[ \t]*\r?\n(?P<yaml>.*?)\r?\n---[ \t]*(?:\r?\n|\Z)(?P<body>.*)\Z",
    re.DOTALL,
)


def parse_skill_text(text: str, source: str = "<string>") -> tuple[dict[str, Any], str]:
    match = _FRONTMATTER.match(text.lstrip("﻿"))
    if match is None:
        raise SkillParseError(f"SKILL.md must start with a '---' YAML frontmatter block: {source}")
    try:
        data = yaml.safe_load(match["yaml"]) or {}
    except yaml.YAMLError as exc:
        raise SkillParseError(f"Invalid YAML frontmatter in {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise SkillParseError(f"Frontmatter must be a YAML mapping: {source}")
    return data, match["body"].strip()


def parse_skill_file(path: Path) -> tuple[dict[str, Any], str]:
    return parse_skill_text(path.read_text(encoding="utf-8"), source=str(path))
