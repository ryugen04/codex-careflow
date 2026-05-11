import yaml

from careflow.policy import evaluate_command, evaluate_command_for_context, extract_touched_paths
from careflow.policy_matrix import load_policy_matrices
from careflow.resolver import ResolvedWorkspace
from careflow.resolver import resolve_workspace
from careflow.store import (
    activate_lease,
    approve_plan,
    attach_worktree,
    assignment_path,
    create_assignment,
    create_case,
    create_plan,
    issue_lease,
    load_assignment,
    release_lease,
)


def _ready_assignment(tmp_path, monkeypatch, *, expires_at="2999-01-01T00:00:00+00:00", worktree_kind="aidlc-managed"):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    worktree = tmp_path / "work"
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    from careflow.store import transition_assignment

    transition_assignment("C-1", "A-1", "claimed", "worker")
    issue_lease("C-1", "A-1", "L-1", expires_at, "controller")
    activate_lease("C-1", "A-1", "L-1", "worker")
    attach_worktree("C-1", "A-1", str(worktree), worktree_kind, "feature/x", "root", "worker")
    return worktree


def test_read_only_allowed():
    decision = evaluate_command(["git", "status"])
    assert decision.decision == "allow"


def test_mutating_read_only_forms_are_not_allowed_as_read_only():
    assert evaluate_command(["sed", "-i", "s/a/b/", "src/file.py"]).decision == "deny"
    assert evaluate_command(["find", ".", "-delete"]).decision == "deny"


def test_mutation_without_assignment_denied():
    decision = evaluate_command(["python", "script.py"])
    assert decision.decision == "deny"
    assert decision.recovery


def test_destructive_denied():
    decision = evaluate_command(["rm", "-rf", "/"])
    assert decision.decision == "deny"


def test_recursive_rm_denied_even_with_non_root_target():
    decision = evaluate_command(["rm", "-rf", "."])
    assert decision.decision == "deny"


def test_recovery_commands_allowed():
    assert evaluate_command(["careflow", "assignment", "report"]).decision == "allow"
    assert evaluate_command(["careflow", "incident", "open"]).decision == "allow"
    assert evaluate_command(["careflow", "case", "create"]).decision == "allow"
    assert evaluate_command(["careflow", "worktree", "attach"]).decision == "allow"


def test_policy_matrices_load():
    matrices = load_policy_matrices()
    assert ("git", "status") in matrices.command.read_only_prefixes
    assert "path_rules" in matrices.path


def test_extract_touched_paths_from_payload_and_argv():
    assert extract_touched_paths(["touch", "src/a.py"]) == ("src/a.py",)
    assert extract_touched_paths(["apply_patch"], {"paths": ["src/b.py"]}) == ("src/b.py",)


def test_context_mutation_denied_without_evidence(tmp_path):
    ctx = resolve_workspace(tmp_path, {"CAREFLOW_RESOLVER_STOP_AT": str(tmp_path)})
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "case" in decision.reason


def test_context_mutation_allowed_with_full_evidence(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    cwd = worktree / "src"
    ctx = resolve_workspace(
        cwd,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["touch", "src/file.py"], ctx)
    assert decision.decision == "allow"


def test_context_mutation_denied_when_paths_are_unknown(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "touched paths" in decision.reason


def test_context_mutation_allowed_inside_writable_scope(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["touch", "src/file.py"], ctx)
    assert decision.decision == "allow"
    assert decision.touched_paths == ("src/file.py",)


def test_context_mutation_denied_for_non_mutating_role(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    assignment = load_assignment("C-1", "A-1")
    assignment["role"] = "dlc_verifier"
    assignment_path("C-1", "A-1").write_text(yaml.safe_dump(assignment), encoding="utf-8")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["touch", "src/file.py"], ctx)
    assert decision.decision == "deny"
    assert "role" in decision.reason


def test_context_mutation_denied_outside_writable_scope(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["touch", "docs/file.md"], ctx)
    assert decision.decision == "deny"
    assert "writable scope" in decision.reason


def test_context_mutation_denied_for_forbidden_scope(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    assignment = load_assignment("C-1", "A-1")
    assignment["scope"]["forbidden"] = ["src/secrets/**"]
    assignment_path("C-1", "A-1").write_text(yaml.safe_dump(assignment), encoding="utf-8")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["touch", "src/secrets/key.txt"], ctx)
    assert decision.decision == "deny"
    assert "forbidden" in decision.reason


def test_context_mutation_denied_for_immutable_path(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    assignment = load_assignment("C-1", "A-1")
    assignment["scope"]["writable"] = ["**"]
    assignment_path("C-1", "A-1").write_text(yaml.safe_dump(assignment), encoding="utf-8")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["touch", ".aidlc/workspace.yaml"], ctx)
    assert decision.decision == "deny"
    assert "immutable" in decision.reason


def test_context_mutation_denied_from_polyrepo_parent():
    ctx = ResolvedWorkspace(
        cwd="/tmp/workspace",
        workspace_root="/tmp/workspace",
        workspace_kind="polyrepo_parent",
        state_root="/tmp/state",
    )
    decision = evaluate_command_for_context(["touch", "repo/file.py"], ctx)
    assert decision.decision == "deny"
    assert "polyrepo parent" in decision.reason


def test_context_mutation_denied_for_expired_lease(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch, expires_at="2000-01-01T00:00:00+00:00")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "lease" in decision.reason


def test_context_mutation_denied_for_missing_lease(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    worktree = tmp_path / "work"
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    from careflow.store import transition_assignment

    transition_assignment("C-1", "A-1", "claimed", "worker")
    attach_worktree("C-1", "A-1", str(worktree), "aidlc-managed", "feature/x", "root", "worker")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "lease" in decision.reason


def test_context_mutation_denied_for_released_lease(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    release_lease("C-1", "A-1", "L-1", "controller")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    assert evaluate_command_for_context(["python", "script.py"], ctx).decision == "deny"


def test_context_mutation_allowed_for_attached_codex_managed_worktree(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch, worktree_kind="codex-managed")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["touch", "src/file.py"], ctx)
    assert decision.decision == "allow"


def test_context_mutation_denied_for_unknown_worktree_kind(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch, worktree_kind="foreign-managed")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "worktree" in decision.reason


def test_context_mutation_denied_for_missing_worktree(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    assignment = load_assignment("C-1", "A-1")
    assignment["worktree"] = None
    from careflow.store import assignment_path
    import yaml

    assignment_path("C-1", "A-1").write_text(yaml.safe_dump(assignment), encoding="utf-8")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "worktree" in decision.reason


def test_context_mutation_denied_for_sibling_prefix_path(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    sibling = tmp_path / f"{worktree.name}2"
    ctx = resolve_workspace(
        sibling,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "worktree" in decision.reason


def test_context_mutation_denied_for_plan_mismatch(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    assignment = load_assignment("C-1", "A-1")
    assignment["plan_id"] = "P-other"
    from careflow.store import assignment_path
    import yaml

    assignment_path("C-1", "A-1").write_text(yaml.safe_dump(assignment), encoding="utf-8")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "plan" in decision.reason


def test_context_mutation_denied_for_invalid_or_naive_expires_at(tmp_path, monkeypatch):
    worktree = _ready_assignment(tmp_path, monkeypatch)
    assignment = load_assignment("C-1", "A-1")
    assignment["lease"]["expires_at"] = "2999-01-01T00:00:00"
    from careflow.store import assignment_path
    import yaml

    assignment_path("C-1", "A-1").write_text(yaml.safe_dump(assignment), encoding="utf-8")
    ctx = resolve_workspace(
        worktree,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
        },
    )
    decision = evaluate_command_for_context(["python", "script.py"], ctx)
    assert decision.decision == "deny"
    assert "lease" in decision.reason
