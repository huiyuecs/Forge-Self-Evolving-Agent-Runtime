
import pytest

from forge_runtime import tools


@pytest.fixture(autouse=True)
def reset_permission_state(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FORGE_WORKSPACE", str(tmp_path))
    monkeypatch.delenv("FORGE_ADDITIONAL_READ_ROOTS", raising=False)
    tools._cached_rules = None
    yield tmp_path
    tools._cached_rules = None


def test_plan_mode_blocks_edits(reset_permission_state):
    target = reset_permission_state / "existing.txt"
    target.write_text("before")
    decision = tools.check_permission("edit_file", {"file_path": str(target)}, mode="plan")
    assert decision["action"] == "deny"


def test_plan_mode_allows_only_its_plan_file(reset_permission_state):
    plan = reset_permission_state / "plan.md"
    decision = tools.check_permission(
        "write_file",
        {"file_path": str(plan)},
        mode="plan",
        plan_file_path=str(plan),
    )
    assert decision["action"] == "allow"


def test_write_cannot_escape_workspace(reset_permission_state):
    outside = reset_permission_state.parent / "outside.txt"
    decision = tools.check_permission(
        "write_file", {"file_path": str(outside)}, mode="bypassPermissions"
    )
    assert decision["action"] == "deny"
    assert "outside" in decision["message"].lower()


def test_explicit_extra_root_is_read_only(reset_permission_state, monkeypatch):
    extra = reset_permission_state.parent / "reference"
    extra.mkdir(exist_ok=True)
    reference = extra / "notes.txt"
    reference.write_text("evidence")
    monkeypatch.setenv("FORGE_ADDITIONAL_READ_ROOTS", str(extra))

    assert tools.check_permission("read_file", {"file_path": str(reference)})["action"] == "allow"
    assert tools.check_permission(
        "write_file", {"file_path": str(reference)}, mode="bypassPermissions"
    )["action"] == "deny"


def test_dangerous_shell_requires_confirmation():
    decision = tools.check_permission("run_shell", {"command": "git reset --hard"})
    assert decision == {"action": "confirm", "message": "git reset --hard"}
