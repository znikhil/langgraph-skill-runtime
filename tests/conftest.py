from __future__ import annotations

import sys
from pathlib import Path

import pytest
from langchain_core.tools import tool

EXAMPLE_DIR = Path(__file__).resolve().parents[1] / "examples" / "support_desk"
EXAMPLE_SKILLS = EXAMPLE_DIR / "skills"
sys.path.insert(0, str(EXAMPLE_DIR))  # lets tests import the example's tools and demo


def write_skill(
    root: Path,
    name: str,
    description: str = "A test skill.",
    tools: list[str] | None = None,
    body: str = "Follow the steps.",
    resources: dict[str, str] | None = None,
) -> Path:
    directory = root / name
    directory.mkdir(parents=True, exist_ok=True)
    tool_lines = "".join(f"\n    - {t}" for t in tools or [])
    meta = f"metadata:\n  include_tools:{tool_lines or ' []'}\n"
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n{meta}---\n\n{body}\n",
        encoding="utf-8",
    )
    for rel, content in (resources or {}).items():
        path = directory / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return directory


@pytest.fixture
def skills_root(tmp_path: Path) -> Path:
    root = tmp_path / "skills"
    write_skill(
        root,
        "alpha",
        "Alpha skill.",
        tools=["alpha_tool"],
        body="ALPHA INSTRUCTIONS",
        resources={"references/guide.md": "alpha guide"},
    )
    write_skill(root, "beta", "Beta skill.", body="BETA INSTRUCTIONS")
    write_skill(root, "gamma", "Gamma skill.", tools=["alpha_tool"], body="GAMMA INSTRUCTIONS")
    return root


@tool
def alpha_tool(value: str) -> str:
    """Echo a value with an alpha prefix."""
    return f"alpha:{value}"


@tool
def always_tool() -> str:
    """A tool available regardless of skills."""
    return "always"


@pytest.fixture
def tools():
    return [alpha_tool]
