from __future__ import annotations

import os

import pytest

from skill_runtime import SkillParseError, SkillRegistry
from skill_runtime.discovery import SkillDiscovery
from skill_runtime.parsing import parse_skill_text

from conftest import EXAMPLE_SKILLS, write_skill


def test_example_skills_are_discovered():
    names = [s.name for s in SkillDiscovery(EXAMPLE_SKILLS).discover()]
    assert names == ["faq", "order-lookup", "refunds", "shipping-changes"]


def test_parse_ignores_dashes_inside_body():
    data, body = parse_skill_text("---\nname: x\n---\nintro\n---\nmore")
    assert data == {"name": "x"}
    assert body == "intro\n---\nmore"


@pytest.mark.parametrize("text", ["no frontmatter", "---\nname: x\n", "---\n- a\n- b\n---\n"])
def test_parse_rejects_malformed(text):
    with pytest.raises(SkillParseError):
        parse_skill_text(text)


def test_parse_rejects_invalid_yaml():
    with pytest.raises(SkillParseError, match="Invalid YAML"):
        parse_skill_text("---\nname: [unclosed\n---\nbody")


@pytest.mark.parametrize("bad", ["Upper", "two--hyphens", "-lead", "under_score"])
def test_invalid_names_rejected(tmp_path, bad):
    directory = tmp_path / bad
    directory.mkdir()
    (directory / "SKILL.md").write_text(f"---\nname: {bad}\ndescription: d\n---\n")
    with pytest.raises(SkillParseError, match="Invalid skill name"):
        SkillDiscovery(tmp_path).discover()


def test_name_must_match_directory(tmp_path):
    directory = tmp_path / "folder"
    directory.mkdir()
    (directory / "SKILL.md").write_text("---\nname: other\ndescription: d\n---\n")
    with pytest.raises(SkillParseError, match="must match"):
        SkillDiscovery(tmp_path).discover()


def test_include_tools_accepts_space_separated_string(tmp_path):
    directory = tmp_path / "s"
    directory.mkdir()
    (directory / "SKILL.md").write_text(
        "---\nname: s\ndescription: d\nmetadata:\n  include_tools: a b a\n---\n"
    )
    [skill] = SkillDiscovery(tmp_path).discover()
    assert skill.include_tools == ("a", "b")


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_symlinked_skill_directories_are_skipped(tmp_path):
    outside = tmp_path / "outside"
    write_skill(outside, "sneaky")
    root = tmp_path / "skills"
    root.mkdir()
    (root / "sneaky").symlink_to(outside / "sneaky")
    assert SkillDiscovery(root).discover() == []


def test_missing_directory_yields_no_skills(tmp_path):
    assert SkillDiscovery(tmp_path / "nope").discover() == []


def test_registry_loads_lazily_and_reloads_on_change(skills_root):
    registry = SkillRegistry(skills_root)
    assert registry.load("alpha").instructions == "ALPHA INSTRUCTIONS"
    assert registry.load("alpha") is registry.load("alpha")  # cached

    skill_file = skills_root / "alpha" / "SKILL.md"
    skill_file.write_text(skill_file.read_text().replace("ALPHA", "UPDATED"))
    stat = skill_file.stat()
    os.utime(skill_file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    assert registry.load("alpha").instructions == "UPDATED INSTRUCTIONS"
