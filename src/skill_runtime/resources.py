"""Sandboxed access to the files that ship inside a skill directory."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from skill_runtime.errors import ResourceAccessError

DEFAULT_MAX_BYTES = 256 * 1024


class SkillResources:
    """List and read skill files without ever leaving the skill directory.

    Every path is resolved (following symlinks) *before* the containment check, so
    ``../`` sequences, absolute paths and symlinks pointing outside are all rejected.
    """

    def __init__(self, max_bytes: int = DEFAULT_MAX_BYTES):
        self.max_bytes = max_bytes

    @staticmethod
    def _is_hidden(relative: Path) -> bool:
        return any(part.startswith(".") for part in relative.parts)

    def resolve(self, skill_directory: Path, resource_path: str) -> Path:
        if not resource_path or "\x00" in resource_path:
            raise ResourceAccessError("Resource path must be a non-empty relative path")
        if PurePosixPath(resource_path).is_absolute() or Path(resource_path).is_absolute():
            raise ResourceAccessError("Resource path must be relative to the skill directory")

        root = skill_directory.resolve(strict=True)
        candidate = (root / resource_path).resolve()
        if not candidate.is_relative_to(root):
            raise ResourceAccessError("Resource path escapes the skill directory")
        relative = candidate.relative_to(root)
        if self._is_hidden(relative):
            raise ResourceAccessError("Hidden files are not exposed as resources")
        if not candidate.is_file():
            raise ResourceAccessError(f"Resource not found: {resource_path}")
        return candidate

    def list(self, skill_directory: Path) -> list[str]:
        root = skill_directory.resolve(strict=True)
        names: list[str] = []
        for path in root.rglob("*"):
            relative = path.relative_to(root)
            if self._is_hidden(relative) or relative.as_posix() == "SKILL.md":
                continue
            if not path.is_file() or not path.resolve().is_relative_to(root):
                continue
            names.append(relative.as_posix())
        return sorted(names)

    def read(self, skill_directory: Path, resource_path: str) -> str:
        path = self.resolve(skill_directory, resource_path)
        size = path.stat().st_size
        if size > self.max_bytes:
            raise ResourceAccessError(
                f"Resource is {size} bytes; the limit is {self.max_bytes} bytes"
            )
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise ResourceAccessError(f"Resource is not UTF-8 text: {resource_path}") from None
