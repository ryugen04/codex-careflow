import pytest

from careflow.state import Transition, transition_from_strings, validate_transition


def test_valid_case_transition():
    validate_transition(Transition("case", "C-1", "admitted", "triaged", "tester"))


def test_invalid_case_transition():
    with pytest.raises(ValueError):
        validate_transition(Transition("case", "C-1", "admitted", "executing", "tester"))


def test_transition_appends_event(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    path = transition_from_strings("assignment", "A-1", "created", "claimed", "tester")
    assert path.read_text(encoding="utf-8")
    assert path == tmp_path / "codex-careflow" / "event-log.jsonl"
