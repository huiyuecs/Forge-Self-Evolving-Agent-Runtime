import asyncio
import json
import sys
from unittest.mock import AsyncMock

import pytest

from forge_runtime.agent import Agent
from forge_runtime.evaluation import load_jsonl, score
from forge_runtime.mcp_client import McpConnection
from forge_runtime.session import load_session, save_session
from forge_runtime.tools import tool_definitions


@pytest.fixture
def agent(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FORGE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("FORGE_WORKSPACE", str(tmp_path))
    (tmp_path / "a.txt").write_text("fixture")
    return Agent(api_base="https://example.invalid/v1", api_key="test",
                 custom_system_prompt="Test", is_sub_agent=True)


def calls(*names):
    return {"choices": [{"message": {"role": "assistant", "content": None,
        "tool_calls": [{"id": f"call-{i}", "type": "function", "function": {
            "name": name, "arguments": json.dumps({"file_path": "a.txt"})}}
            for i, name in enumerate(names)]}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


@pytest.mark.asyncio
async def test_multi_tool_round_executes_each_once(agent):
    agent._call_openai_stream = AsyncMock(side_effect=[calls("read_file", "read_file"),
        {"choices": [{"message": {"role": "assistant", "content": "done"}}]}])
    agent._execute_tool_call = AsyncMock(return_value="read")
    await agent._chat_openai("read twice")
    assert agent._execute_tool_call.await_count == 2
    assert [m["tool_call_id"] for m in agent._openai_messages if m["role"] == "tool"] == ["call-0", "call-1"]
    await agent.aclose()


@pytest.mark.asyncio
async def test_denied_tools_still_have_protocol_results(agent):
    agent.permission_mode = "plan"
    agent._call_openai_stream = AsyncMock(side_effect=[calls("write_file"),
        {"choices": [{"message": {"role": "assistant", "content": "denied"}}]}])
    agent._execute_tool_call = AsyncMock()
    await agent._chat_openai("write")
    agent._execute_tool_call.assert_not_awaited()
    result = next(m for m in agent._openai_messages if m["role"] == "tool")
    assert result["tool_call_id"] == "call-0"
    assert "denied" in result["content"].lower()
    await agent.aclose()


@pytest.mark.asyncio
async def test_budget_exit_preserves_tool_call_pair(agent):
    agent.max_turns = 1
    agent._call_openai_stream = AsyncMock(return_value=calls("read_file"))
    agent._execute_tool_call = AsyncMock()
    await agent._chat_openai("read")
    agent._execute_tool_call.assert_not_awaited()
    assert agent._openai_messages[-1]["role"] == "tool"
    assert "skipped" in agent._openai_messages[-1]["content"]
    await agent.aclose()


@pytest.mark.asyncio
async def test_model_cannot_invoke_unadvertised_tool(agent):
    agent.tools = [t for t in tool_definitions if t["name"] == "read_file"]
    assert "not available" in await agent._execute_tool_call("run_shell", {"command": "touch surprise"})
    await agent.aclose()


def test_resume_restores_identity_and_budget(agent):
    agent.restore_session({"metadata": {"id": "original", "startTime": "2026-01-01"},
                           "usage": {"input": 123, "output": 45, "turns": 2}})
    agent._auto_save()
    assert agent.session_id == "original"
    assert load_session("original")["usage"] == {"input": 123, "output": 45, "turns": 2}
    asyncio.run(agent.aclose())


def test_session_rejects_path_traversal(monkeypatch, tmp_path):
    monkeypatch.setenv("FORGE_HOME", str(tmp_path))
    with pytest.raises(ValueError):
        save_session("../../escape", {})


@pytest.mark.asyncio
async def test_mcp_immediate_response_and_exit():
    script = ('import sys,json\nfor line in sys.stdin:\n'
              ' m=json.loads(line); print(json.dumps({"jsonrpc":"2.0","id":m["id"],"result":{"ok":True}}),flush=True)')
    conn = McpConnection("test", sys.executable, ["-u", "-c", script])
    await conn.connect()
    assert await asyncio.wait_for(conn._send_request("ping"), 2) == {"ok": True}
    conn.close()
    await asyncio.sleep(0.02)


@pytest.mark.asyncio
async def test_mcp_timeout_cleans_pending():
    conn = McpConnection("silent", sys.executable, ["-c", "import time; time.sleep(10)"])
    conn.request_timeout = 0.03
    await conn.connect()
    with pytest.raises(TimeoutError):
        await conn._send_request("ping")
    assert not conn._pending
    conn.close()
    await asyncio.sleep(0.02)


def test_replay_denominator_includes_missing_and_failed_tasks():
    tasks = {str(i): {"expected": "42", "dataset": "smoke"} for i in range(3)}
    result = score(tasks, {"0": {"answer": "42"}, "1": {"answer": "42", "error": "timeout"}})
    assert result["datasets"]["smoke"] == {"passed": 1, "total": 3, "pass_at_1": 33.3333}
    assert result["tasks"][2]["missing"]


def test_replay_rejects_duplicate_ids(tmp_path):
    source = tmp_path / "predictions.jsonl"
    source.write_text('{"task_id":"one"}\n{"task_id":"one"}\n')
    with pytest.raises(ValueError, match="Duplicate"):
        load_jsonl(source, "task_id")


@pytest.mark.asyncio
async def test_delegation_preserves_permissions_credentials_and_tool_scope(agent, monkeypatch):
    from types import SimpleNamespace

    import forge_runtime.agent as module
    captured = {}
    child = SimpleNamespace(total_input_tokens=5, total_output_tokens=2, current_turns=3,
                            run_once=AsyncMock(return_value={"text": "done"}), aclose=AsyncMock())
    def factory(**kwargs):
        captured.update(kwargs)
        return child
    agent.permission_mode = "dontAsk"
    agent.tools = [tool for tool in tool_definitions if tool["name"] == "read_file"]
    monkeypatch.setattr(module, "Agent", factory)
    assert await agent._execute_agent_tool({"type": "general", "prompt": "read"}) == "done"
    assert captured["permission_mode"] == "dontAsk"
    assert captured["api_key"] == "test"
    assert [tool["name"] for tool in captured["custom_tools"]] == ["read_file"]
    assert agent.current_turns == 3
    assert agent.total_input_tokens == 5
    await agent.aclose()


@pytest.mark.asyncio
async def test_evaluation_initialization_failure_restores_environment(tmp_path, monkeypatch):
    import os
    from pathlib import Path

    import forge_runtime.agent as module
    from forge_runtime.evaluation import run_tasks
    monkeypatch.setenv("FORGE_WORKSPACE", "original")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    original = Path.cwd()
    def factory(**kwargs):
        raise ValueError("missing credential")
    monkeypatch.setattr(module, "Agent", factory)
    predictions = await run_tasks({"one": {"question": "test"}}, tmp_path, "test", None, 2, 1, True)
    assert "missing credential" in json.loads(predictions.read_text())["error"]
    assert Path.cwd() == original
    assert os.environ["FORGE_WORKSPACE"] == "original"


def test_plan_rejects_mutating_mcp_even_with_allow_rule(monkeypatch):
    from forge_runtime import tools
    monkeypatch.setattr(tools, "_check_permission_rules", lambda *args: "allow")
    assert tools.check_permission("mcp__db__delete", {}, mode="plan")["action"] == "deny"
    assert tools.check_permission("run_shell", {"command": "touch changed"}, mode="plan")["action"] == "deny"


def test_dataset_import_excludes_solution_metadata(tmp_path):
    from forge_runtime.datasets import prepare
    for dataset, filename in [("GAIA", "all.json"), ("HLE", "all_500.json")]:
        directory = tmp_path / "source" / "data" / dataset
        directory.mkdir(parents=True)
        (directory / filename).write_text(json.dumps([{"id": "1", "question": "Question", "answer": "Answer",
            "problem_type": "text", "rationale": "SECRET SOLUTION", "Annotator Metadata": "SECRET STEPS"}]))
    output = tmp_path / "manifest"
    result = prepare(tmp_path / "source", output)
    assert result["selected_tasks"] == 2
    assert "SECRET" not in (output / "tasks.jsonl").read_text()
    assert "GAIA:1" in (output / "tasks.jsonl").read_text()


def test_provider_uses_anthropic_protocol_and_custom_endpoint(monkeypatch):
    from forge_runtime.evaluation import provider_config
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://example.invalid/anthropic")
    config = provider_config("auto", None)
    assert config == {"api_key": "test", "anthropic_base_url": "https://example.invalid/anthropic"}
    assert "api_base" not in config


def test_provider_requires_explicit_selection_with_two_keys(monkeypatch):
    from forge_runtime.evaluation import provider_config
    monkeypatch.setenv("OPENAI_API_KEY", "first")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "second")
    with pytest.raises(ValueError, match="exactly one"):
        provider_config("auto", None)
    assert provider_config("openai", "https://example.invalid/v1")["api_base"] == "https://example.invalid/v1"
