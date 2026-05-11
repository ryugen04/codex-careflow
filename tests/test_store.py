import pytest
import yaml

from careflow.store import (
    activate_lease,
    approve_plan,
    attach_worktree,
    block_assignment,
    create_assignment,
    create_case,
    create_plan,
    create_rca,
    discharge_status,
    issue_lease,
    load_assignment,
    load_case,
    load_evaluation,
    load_incident,
    load_plan,
    load_rca,
    load_verification,
    mark_discharge_ready,
    open_incident,
    plan_path,
    propose_policy_improvement,
    record_evaluation,
    record_handoff,
    record_tool_evidence,
    record_verification,
    release_assignment,
    release_lease,
    report_assignment,
    report_incident,
    run_audit,
    transition_incident,
    revoke_lease,
    transition_assignment,
)


def test_case_and_assignment_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    case = load_case("C-1")
    assert case["phase"] == "admitted"

    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    assert "A-1" in load_case("C-1")["open_assignments"]

    transition_assignment("C-1", "A-1", "claimed", "worker")
    assignment = load_assignment("C-1", "A-1")
    assert assignment["status"] == "claimed"

    report_assignment("C-1", "A-1", "done", "worker")
    assert load_assignment("C-1", "A-1")["status"] == "reported"

    release_assignment("C-1", "A-1", "controller")
    assert load_assignment("C-1", "A-1")["status"] == "released"
    assert "A-1" not in load_case("C-1")["open_assignments"]


def test_invalid_assignment_transition_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    with pytest.raises(ValueError):
        report_assignment("C-1", "A-1", "too early", "worker")


def test_assignment_block_adds_case_blocker(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    block_assignment("C-1", "A-1", "blocked", "worker")
    assert load_assignment("C-1", "A-1")["status"] == "blocked"
    assert "assignment:A-1" in load_case("C-1")["open_blockers"]


def test_plan_approval_supersedes_previous(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "One", "body", "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_plan("C-1", "P-2", "Two", "body", "tester")
    approve_plan("C-1", "P-2", "reviewer")
    assert load_plan("C-1", "P-1")["status"] == "superseded"
    assert load_case("C-1")["active_plan"]["plan_id"] == "P-2"


def test_plan_approval_rejects_corrupted_active_plan(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "One", "body", "tester")
    approve_plan("C-1", "P-1", "reviewer")
    plan = load_plan("C-1", "P-1")
    plan["case_id"] = "wrong"
    plan_path("C-1", "P-1").write_text(yaml.safe_dump(plan), encoding="utf-8")
    create_plan("C-1", "P-2", "Two", "body", "tester")
    with pytest.raises(ValueError):
        approve_plan("C-1", "P-2", "reviewer")


def test_lease_lifecycle_and_worktree_attach(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "One", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    issue_lease("C-1", "A-1", "L-1", "2999-01-01T00:00:00+00:00", "controller")
    activate_lease("C-1", "A-1", "L-1", "worker")
    attach_worktree("C-1", "A-1", str(tmp_path / "work"), "aidlc-managed", "feature/x", "root", "worker")
    assignment = load_assignment("C-1", "A-1")
    assert assignment["lease"]["status"] == "active"
    assert assignment["worktree"]["kind"] == "aidlc-managed"


def test_lease_release_and_revoke_from_issued(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    issue_lease("C-1", "A-1", "L-1", None, "controller")
    release_lease("C-1", "A-1", "L-1", "controller")
    assert load_assignment("C-1", "A-1")["lease"]["status"] == "released"
    issue_lease("C-1", "A-1", "L-2", None, "controller")
    revoke_lease("C-1", "A-1", "L-2", "controller")
    assert load_assignment("C-1", "A-1")["lease"]["status"] == "revoked"


def test_incident_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    open_incident("C-1", "I-1", "near_miss", ["wrong_workspace_mutation"], "Denied mutation", "hook")
    assert "I-1" in load_case("C-1")["open_incidents"]
    report_incident("C-1", "I-1", "Context", "Risk", "Recover", "safety")
    transition_incident("C-1", "I-1", "triaged", "safety")
    transition_incident("C-1", "I-1", "resolved", "safety")
    assert load_incident("C-1", "I-1")["status"] == "resolved"
    assert "I-1" not in load_case("C-1")["open_incidents"]


def test_rca_and_tool_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    open_incident("C-1", "I-1", "near_miss", ["scope"], "Denied", "hook")
    create_rca("C-1", "R-1", "I-1", "scope unclear", "tighten policy", "safety")
    assert load_rca("C-1", "R-1")["incident_id"] == "I-1"
    evidence = record_tool_evidence("C-1", "PostToolUse", "shell", ["git", "status"], "/tmp", "hook")
    assert "evidence" in str(evidence)


def test_verification_evaluation_and_discharge_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    report_assignment("C-1", "A-1", "done", "worker")
    release_assignment("C-1", "A-1", "controller")
    record_verification("C-1", "V-1", "A-1", "passed", "tests passed", ["pytest"], "verifier")
    assert load_verification("C-1", "V-1")["status"] == "passed"
    record_evaluation("C-1", "E-1", "accepted", "ready", "reviewer")
    record_handoff("C-1", "ready for handoff", "controller")
    assert load_evaluation("C-1", "E-1")["outcome"] == "accepted"
    status = discharge_status("C-1")
    assert status["ready"] is True
    assert "discharge.yaml" in str(mark_discharge_ready("C-1", "controller"))


def test_failed_verification_blocks_discharge(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    report_assignment("C-1", "A-1", "done", "worker")
    release_assignment("C-1", "A-1", "controller")
    record_verification("C-1", "V-1", "A-1", "failed", "tests failed", ["pytest"], "verifier")
    assert discharge_status("C-1")["ready"] is False
    with pytest.raises(ValueError):
        mark_discharge_ready("C-1", "controller")


def test_open_critical_incident_blocks_discharge(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    open_incident("C-1", "I-1", "adverse_event", ["scope_violation"], "Risk", "hook")
    status = discharge_status("C-1")
    assert status["ready"] is False
    assert status["blockers"]["open_critical_incidents"] == ["I-1"]


def test_audit_detects_incidents_and_stale_assignments(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    create_case("C-1", "Demo", "workspace", "tester")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], None, "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    open_incident("C-1", "I-1", "adverse_event", ["scope_violation"], "Risk", "hook")
    open_incident("C-1", "I-2", "near_miss", ["scope_violation"], "Risk", "hook")
    path = run_audit("auditor", "C-1")
    audit = yaml.safe_load(path.read_text(encoding="utf-8"))
    kinds = {finding["kind"] for finding in audit["findings"]}
    assert "stale_claimed_assignment" in kinds
    assert "open_critical_incident" in kinds
    assert "repeated_incident_categories" in kinds


def test_propose_policy_improvement_case(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    path = propose_policy_improvement("IMP-1", "Improve scope policy", "C-1", "Repeated blocks", "auditor")
    case = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert case["case_type"] == "policy_improvement"
    assert case["source_case_id"] == "C-1"
