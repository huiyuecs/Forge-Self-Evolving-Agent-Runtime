import json

import pytest

from forge_runtime.session_memory import (
    build_openai_transcript,
    format_folded_memory,
    parse_folded_memory,
)


def test_parse_and_format_structured_memory():
    payload = {
        "episode_memory": {
            "task_description": "Fix the parser",
            "key_events": [{"step": "1", "description": "read code", "outcome": "found bug"}],
            "current_progress": "patch pending",
        },
        "working_memory": {
            "immediate_goal": "write test",
            "current_challenges": "none",
            "next_actions": [{"type": "tool_call", "description": "run pytest"}],
        },
        "tool_memory": {
            "tools_used": [{"tool_name": "read_file"}],
            "derived_rules": ["read before edit"],
        },
    }
    parsed = parse_folded_memory(f"```json\n{json.dumps(payload)}\n```")
    assert parsed["episode_memory"]["task_description"] == "Fix the parser"
    assert "<session-folded-memory>" in format_folded_memory(parsed)


def test_invalid_folded_memory_is_rejected():
    with pytest.raises(json.JSONDecodeError):
        parse_folded_memory("not json")


def test_openai_transcript_preserves_tool_state():
    transcript = build_openai_transcript(
        [
            {"role": "system", "content": "hidden"},
            {"role": "user", "content": "inspect app.py"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-1",
                        "function": {"name": "read_file", "arguments": '{"file_path":"app.py"}'},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "call-1", "content": "1 | print('ok')"},
        ]
    )
    assert "hidden" not in transcript
    assert "read_file" in transcript
    assert "call-1" in transcript
