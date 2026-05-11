from careflow.resolver import resolve_workspace
from careflow.store import (
    approve_plan,
    attach_worktree,
    create_assignment,
    create_case,
    create_plan,
    transition_assignment,
)


def test_unknown_tmp_workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    resolved = resolve_workspace(tmp_path, {"CAREFLOW_RESOLVER_STOP_AT": str(tmp_path)})
    assert resolved.workspace_kind == "unknown"
    assert resolved.state_root.endswith("codex-careflow")


def test_manifest_workspace(tmp_path):
    aidlc = tmp_path / ".aidlc"
    aidlc.mkdir()
    (aidlc / "workspace.yaml").write_text(
        "version: 1\nkind: monorepo\nworkspace_key: demo\nrepos:\n  - key: root\n    path: .\n",
        encoding="utf-8",
    )
    resolved = resolve_workspace(tmp_path, {})
    assert resolved.workspace_kind == "monorepo"
    assert resolved.workspace_key == "demo"
    assert resolved.local_output_dir == str(aidlc / "local")


def test_polyrepo_parent_and_child(tmp_path):
    aidlc = tmp_path / ".aidlc"
    aidlc.mkdir()
    web = tmp_path / "web"
    web.mkdir()
    (aidlc / "workspace.yaml").write_text(
        "version: 1\n"
        "kind: polyrepo\n"
        "workspace_key: product\n"
        "repos:\n"
        "  - key: web\n"
        "    path: web\n",
        encoding="utf-8",
    )
    parent = resolve_workspace(tmp_path, {"CAREFLOW_RESOLVER_STOP_AT": str(tmp_path)})
    child = resolve_workspace(web, {"CAREFLOW_RESOLVER_STOP_AT": str(tmp_path)})
    assert parent.workspace_kind == "polyrepo_parent"
    assert parent.repo_key is None
    assert child.workspace_kind == "child_repo"
    assert child.repo_key == "web"
    assert child.repo_root == str(web)


def test_env_case_assignment_context(tmp_path):
    resolved = resolve_workspace(
        tmp_path,
        {
            "CAREFLOW_RESOLVER_STOP_AT": str(tmp_path),
            "CAREFLOW_CASE_ID": "C-1",
            "CAREFLOW_ASSIGNMENT_ID": "A-1",
            "CAREFLOW_PHASE": "executing",
            "CAREFLOW_ROLE": "dlc_repo_worker",
        },
    )
    assert resolved.case_id == "C-1"
    assert resolved.assignment_id == "A-1"
    assert resolved.phase == "executing"
    assert resolved.role == "dlc_repo_worker"


def test_attached_worktree_resolves_case_assignment_without_env(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    worktree = tmp_path / "work"
    create_case("C-1", "Demo", "workspace", "tester")
    create_plan("C-1", "P-1", "Plan", None, "tester")
    approve_plan("C-1", "P-1", "reviewer")
    create_assignment("C-1", "A-1", "root", "dlc_repo_worker", ["src/**"], "P-1", "tester")
    transition_assignment("C-1", "A-1", "claimed", "worker")
    attach_worktree("C-1", "A-1", str(worktree), "aidlc-managed", "feature/x", "root", "worker")

    resolved = resolve_workspace(worktree / "src", {"CAREFLOW_RESOLVER_STOP_AT": str(tmp_path)})
    assert resolved.case_id == "C-1"
    assert resolved.assignment_id == "A-1"
    assert resolved.plan_id == "P-1"
    assert resolved.role == "dlc_repo_worker"
