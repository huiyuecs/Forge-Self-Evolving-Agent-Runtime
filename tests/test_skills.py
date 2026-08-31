from forge_runtime import skills


def test_discovers_and_resolves_project_skill(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    skill_dir = tmp_path / ".forge" / "skills" / "review"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        """---
name: review
description: Review a patch
when-to-use: Use for code reviews
context: fork
allowed-tools: read_file, grep_search
---

Review this target: $ARGUMENTS
"""
    )
    skills._cached_skills = None
    try:
        found = skills.get_skill_by_name("review")
        assert found is not None
        assert found.context == "fork"
        assert found.allowed_tools == ["read_file", "grep_search"]
        assert skills.resolve_skill_prompt(found, "src/app.py").endswith("src/app.py")
    finally:
        skills._cached_skills = None
