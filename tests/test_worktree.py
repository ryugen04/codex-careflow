from pathlib import Path

from careflow.worktree import (
    branch_slug,
    ensure_gitignore,
    gitignore_status,
    plan_worktree,
    record_worktree,
    forget_worktree,
    worktree_index_path,
    worktree_status,
)


def test_branch_slug():
    assert branch_slug("feature/payment form") == "feature__payment__form"


def test_monorepo_worktree_plan(tmp_path: Path):
    plan = plan_worktree(tmp_path, "feature/foo")
    assert plan.path == tmp_path / ".worktrees" / "feature__foo"


def test_polyrepo_worktree_plan(tmp_path: Path):
    repo = tmp_path / "web"
    plan = plan_worktree(repo, "feature/foo", repo_key="web")
    assert plan.path == tmp_path / ".worktrees" / "web" / "feature__foo"


def test_record_worktree_index(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    repo = tmp_path / "repo"
    plan = plan_worktree(repo, "feature/foo")
    record_worktree(plan)
    text = worktree_index_path().read_text(encoding="utf-8")
    assert "feature/foo" in text
    assert str(plan.path) in text
    forget_worktree(plan.path)
    assert str(plan.path) not in worktree_index_path().read_text(encoding="utf-8")


def test_gitignore_status_and_ensure(tmp_path: Path):
    status = gitignore_status(tmp_path)
    assert not status[".worktrees/"]
    assert not status[".aidlc/local/"]
    ensure_gitignore(tmp_path)
    status = gitignore_status(tmp_path)
    assert status[".worktrees/"]
    assert status[".aidlc/local/"]


def test_worktree_status_for_missing_path(tmp_path: Path):
    status = worktree_status(tmp_path / "missing")
    assert status["exists"] is False
    assert status["dirty"] is False
