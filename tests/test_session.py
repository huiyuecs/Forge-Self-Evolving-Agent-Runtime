from forge_runtime.session import get_latest_session_id, load_session, save_session


def test_session_round_trip_uses_configurable_home(monkeypatch, tmp_path):
    state_home = tmp_path / "state"
    monkeypatch.setenv("FORGE_HOME", str(state_home))
    save_session(
        "abc123",
        {
            "metadata": {"id": "abc123", "startTime": "2026-08-31T00:00:00Z"},
            "openaiMessages": [{"role": "user", "content": "continue"}],
        },
    )

    restored = load_session("abc123")
    assert restored is not None
    assert restored["openaiMessages"][0]["content"] == "continue"
    assert get_latest_session_id() == "abc123"
