from __future__ import annotations

import pytest

from skill_runtime import SkillConfigError, SkillRuntime


def test_strict_mode_reports_missing_tools(skills_root):
    with pytest.raises(SkillConfigError, match="alpha_tool"):
        SkillRuntime.from_directory(skills_root)


def test_unknown_pinned_skill_rejected(skills_root, tools):
    with pytest.raises(SkillConfigError, match="pinned"):
        SkillRuntime.from_directory(skills_root, tools, pinned=["nope"])


def test_non_strict_allows_partial_tool_sets(skills_root):
    runtime = SkillRuntime.from_directory(skills_root, strict=False)
    assert len(runtime.catalog()) == 3


def test_system_prompt_discloses_progressively(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools)
    idle = runtime.system_prompt([], base="BASE")
    assert idle.startswith("BASE")
    assert "- alpha: Alpha skill." in idle
    assert "ALPHA INSTRUCTIONS" not in idle

    active = runtime.system_prompt(["alpha"])
    assert "ALPHA INSTRUCTIONS" in active
    assert "references/guide.md" in active
    assert "BETA INSTRUCTIONS" not in active


def test_tools_are_disclosed_once_even_if_shared(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools)
    assert runtime.tools_for([]) == []
    assert [t.name for t in runtime.tools_for(["alpha", "gamma"])] == ["alpha_tool"]
    # Removing one skill keeps a tool another active skill still declares.
    after = runtime.deactivate(["alpha", "gamma"], "alpha").active
    assert [t.name for t in runtime.tools_for(after)] == ["alpha_tool"]


def test_actions_return_model_friendly_messages(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools, mode="bounded", max_active=1)
    first = runtime.activate([], "alpha")
    assert first.ok and "alpha_tool" in first.message and first.active == ["alpha"]

    second = runtime.activate(first.active, "beta")
    assert "Deactivated to make room: alpha" in second.message

    unknown = runtime.activate([], "zeta")
    assert not unknown.ok and "alpha, beta, gamma" in unknown.message


def test_resources_require_an_active_skill(skills_root, tools):
    runtime = SkillRuntime.from_directory(skills_root, tools)
    assert not runtime.read_resource([], "alpha", "references/guide.md").ok
    assert runtime.read_resource(["alpha"], "alpha", "references/guide.md").message == "alpha guide"
    assert not runtime.read_resource(["alpha"], "alpha", "../beta/SKILL.md").ok
