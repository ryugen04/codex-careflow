import json
from pathlib import Path

from careflow.hooks import run_codex_hook
from careflow.store import (
    activate_lease,
    approve_plan,
    attach_worktree,
    create_assignment,
    create_case,
    create_plan,
    issue_lease,
    record_evaluation,
    record_handoff,
    record_verification,
    release_assignment,
    report_assignment,
    transition_assignment,
)


def test_pre_tool_read_only_allowed(capsys):
    assert run_codex_hook("PreToolUse", json.dumps({"argv": ["git", "status"]})) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "allow"


def test_session_start_includes_context(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("CAREFLOW_RESOLVER_STOP_AT", str(tmp_path))
    assert run_codex_hook("SessionStart", json.dumps({"cwd": str(tmp_path)})) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "allow"
    assert payload["context"]["workspace_kind"] == "unknown"


def test_pre_tool_mutation_denied_with_recovery(capsys, tmp_path):
    assert (
        run_codex_hook(
            "PreToolUse",
            json.dumps({"argv": ["python", "script.py"], "cwd": str(tmp_path)}),
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "deny"
    assert "recovery" in payload


def test_pre_tool_mutation_allowed_with_full_evidence(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("CAREFLOW_RESOLVER_STOP_AT", str(tmp_path))
    monkeypatch.setenv("CAREFLOW_CASE_ID", "C-1")
    monkeypatch.setenv("CAREFLOW_ASSIGNMENT_ID", "A-1")
    worktree = tmp_path / "work"
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    issue_lease("C-1", "A-1", "L-1", "2999-01-01T00:00:00+00:00", "controller")
    activate_lease("C-1", "A-1", "L-1", "worker")
    attach_worktree("C-1", "A-1", str(worktree), "aidlc-managed", "feature/x", "root", "worker")

    assert (
        run_codex_hook(
            "PreToolUse",
            json.dumps({"argv": ["touch", "src/file.py"], "cwd": str(worktree)}),
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "allow"


def test_pre_tool_fixture_payload_allowed(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("CAREFLOW_RESOLVER_STOP_AT", str(tmp_path))
    monkeypatch.setenv("CAREFLOW_CASE_ID", "C-1")
    monkeypatch.setenv("CAREFLOW_ASSIGNMENT_ID", "A-1")
    worktree = tmp_path / "work"
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    issue_lease("C-1", "A-1", "L-1", "2999-01-01T00:00:00+00:00", "controller")
    activate_lease("C-1", "A-1", "L-1", "worker")
    attach_worktree("C-1", "A-1", str(worktree), "aidlc-managed", "feature/x", "root", "worker")
    fixture = Path(__file__).parent / "fixtures" / "hooks" / "pre_tool_touch_src.json"
    payload_text = fixture.read_text(encoding="utf-8").replace("__WORKTREE__", str(worktree))

    assert run_codex_hook("PreToolUse", payload_text) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "allow"


def test_pre_tool_denies_out_of_scope_path(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("CAREFLOW_RESOLVER_STOP_AT", str(tmp_path))
    monkeypatch.setenv("CAREFLOW_CASE_ID", "C-1")
    monkeypatch.setenv("CAREFLOW_ASSIGNMENT_ID", "A-1")
    worktree = tmp_path / "work"
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    issue_lease("C-1", "A-1", "L-1", "2999-01-01T00:00:00+00:00", "controller")
    activate_lease("C-1", "A-1", "L-1", "worker")
    attach_worktree("C-1", "A-1", str(worktree), "aidlc-managed", "feature/x", "root", "worker")

    assert (
        run_codex_hook(
            "PreToolUse",
            json.dumps({"command": "touch docs/file.md", "cwd": str(worktree)}),
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "deny"
    assert "writable scope" in payload["message"]


def test_permission_request_uses_policy(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("CAREFLOW_RESOLVER_STOP_AT", str(tmp_path))
    assert (
        run_codex_hook(
            "PermissionRequest",
            json.dumps({"argv": ["python", "script.py"], "cwd": str(tmp_path)}),
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "deny"


def test_blocking_hook_denies_malformed_payload(capsys):
    assert run_codex_hook("PreToolUse", "{not json") == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "deny"
    assert payload["malformed"] is True


def test_user_prompt_submit_allows_prompt_payload(capsys):
    assert run_codex_hook("UserPromptSubmit", "{}") == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "allow"


def test_user_prompt_submit_denies_secret(capsys):
    assert run_codex_hook("UserPromptSubmit", json.dumps({"prompt": "token=abcdef1234567890"})) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "deny"


def test_post_tool_use_records_evidence(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("CAREFLOW_CASE_ID", "C-1")
    create_case("C-1", "Demo", "workspace", "tester")
    assert (
        run_codex_hook(
            "PostToolUse",
            json.dumps({"cwd": str(tmp_path), "tool_name": "shell", "argv": ["git", "status"]}),
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "allow"
    assert "evidence_path" in payload["context"]


def test_stop_requests_continuation(capsys):
    assert run_codex_hook("Stop", "{}") == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "continue"


def test_stop_continues_when_case_not_discharge_ready(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("CAREFLOW_CASE_ID", "C-1")
    create_case("C-1", "Demo", "workspace", "tester")
    assert run_codex_hook("Stop", json.dumps({"cwd": str(tmp_path)})) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "continue"
    assert payload["context"]["ready"] is False


def test_stop_allows_when_case_discharge_ready(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("CAREFLOW_CASE_ID", "C-1")
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    report_assignment("C-1", "A-1", "done", "worker")
    release_assignment("C-1", "A-1", "controller")
    record_verification("C-1", "V-1", "A-1", "passed", "tests passed", ["pytest"], "verifier")
    record_evaluation("C-1", "E-1", "accepted", "ready", "reviewer")
    record_handoff("C-1", "ready for handoff", "controller")
    assert run_codex_hook("Stop", json.dumps({"cwd": str(tmp_path)})) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["decision"] == "allow"
