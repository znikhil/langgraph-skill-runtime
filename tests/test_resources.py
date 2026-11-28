from __future__ import annotations

import os

import pytest

from skill_runtime import ResourceAccessError, SkillResources

from conftest import write_skill


@pytest.fixture
def skill_dir(tmp_path):
    (tmp_path / "secret.txt").write_text("top secret")
    return write_skill(
        tmp_path / "skills",
        "demo",
        resources={
            "references/a.md": "A",
            "scripts/b.py": "print('b')",
            ".hidden/c.md": "hidden",
        },
    )


def test_lists_resources_excluding_skill_md_and_hidden(skill_dir):
    assert SkillResources().list(skill_dir) == ["references/a.md", "scripts/b.py"]


def test_reads_resource(skill_dir):
    assert SkillResources().read(skill_dir, "references/a.md") == "A"


@pytest.mark.parametrize(
    "path", ["../../secret.txt", "references/../../../secret.txt", "/etc/passwd", ""]
)
def test_rejects_paths_outside_skill(skill_dir, path):
    with pytest.raises(ResourceAccessError):
        SkillResources().read(skill_dir, path)


def test_rejects_hidden_and_missing(skill_dir):
    with pytest.raises(ResourceAccessError, match="Hidden"):
        SkillResources().read(skill_dir, ".hidden/c.md")
    with pytest.raises(ResourceAccessError, match="not found"):
        SkillResources().read(skill_dir, "references/missing.md")


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_rejects_symlink_escape(skill_dir, tmp_path):
    (skill_dir / "link.txt").symlink_to(tmp_path / "secret.txt")
    with pytest.raises(ResourceAccessError, match="escapes"):
        SkillResources().read(skill_dir, "link.txt")
    assert "link.txt" not in SkillResources().list(skill_dir)


def test_enforces_size_limit(skill_dir):
    (skill_dir / "big.txt").write_text("x" * 100)
    with pytest.raises(ResourceAccessError, match="limit"):
        SkillResources(max_bytes=10).read(skill_dir, "big.txt")
