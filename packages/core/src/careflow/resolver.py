from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Mapping

from pydantic import BaseModel, Field

from careflow.manifest import WorkspaceManifest, load_workspace_manifest
from careflow.state import state_root
from careflow.store import find_assignment_by_worktree


class ResolvedWorkspace(BaseModel):
    cwd: str
    workspace_root: str | None = None
    workspace_key: str | None = None
    workspace_kind: str = "unknown"
    repo_root: str | None = None
    repo_key: str | None = None
    git_root: str | None = None
    current_branch: str | None = None
    head_sha: str | None = None
    worktree_root: str | None = None
    worktree_kind: str = "none"
    case_id: str | None = None
    plan_id: str | None = None
    assignment_id: str | None = None
    phase: str | None = None
    role: str | None = None
    state_root: str
    local_output_dir: str | None = None
    distribution_root: str | None = None
    trust_status: str = "unknown"
    explain: list[str] = Field(default_factory=list)


def _parents_from(cwd: Path, stop_at: Path | None = None) -> list[Path]:
    parents = [cwd, *cwd.parents]
    if stop_at is None:
        return parents
    stop_at = stop_at.resolve()
    bounded: list[Path] = []
    for parent in parents:
        bounded.append(parent)
        if parent == stop_at:
            break
    return bounded


def _run_git(cwd: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip() or None


def _resolve_stop_at(env: Mapping[str, str]) -> Path | None:
    raw = env.get("CAREFLOW_RESOLVER_STOP_AT")
    return Path(raw).resolve() if raw else None


def _repo_for_cwd(workspace_root: Path, manifest: WorkspaceManifest, cwd: Path) -> tuple[str | None, Path | None]:
    matches: list[tuple[int, str, Path]] = []
    for repo in manifest.repos:
        repo_root = (workspace_root / repo.path).resolve()
        if cwd == repo_root or repo_root in cwd.parents:
            matches.append((len(repo_root.parts), repo.key, repo_root))
    if not matches:
        return None, None
    _, repo_key, repo_root = sorted(matches, reverse=True)[0]
    return repo_key, repo_root


def resolve_workspace(cwd: Path, env: Mapping[str, str]) -> ResolvedWorkspace:
    cwd = cwd.resolve()
    explain: list[str] = [f"cwd={cwd}"]
    stop_at = _resolve_stop_at(env)
    if stop_at:
        explain.append(f"resolver_stop_at={stop_at}")
    workspace_root: Path | None = None
    workspace_kind = "unknown"
    workspace_key: str | None = None
    repo_key: str | None = None
    manifest_repo_root: Path | None = None
    manifest_data: WorkspaceManifest | None = None
    local_output_dir: Path | None = None

    # Resolver precedence is intentionally local-first. Hooks must be able to
    # decide safely without trusting a user-level allowlist or a stale state index.
    for parent in _parents_from(cwd, stop_at):
        manifest = parent / ".aidlc" / "workspace.yaml"
        if manifest.exists():
            workspace_root = parent
            try:
                manifest_data = load_workspace_manifest(manifest)
                workspace_kind = manifest_data.kind
                workspace_key = manifest_data.workspace_key
            except ValueError as exc:
                workspace_kind = "invalid_manifest"
                explain.append(f"invalid manifest {manifest}: {exc}")
            local_output_dir = parent / ".aidlc" / "local"
            explain.append(f"found manifest {manifest}")
            break

    if workspace_root is None:
        for parent in _parents_from(cwd, stop_at):
            manifest = parent / "aidlc.workspace.yaml"
            if manifest.exists():
                workspace_root = parent
                try:
                    manifest_data = load_workspace_manifest(manifest)
                    workspace_kind = manifest_data.kind
                    workspace_key = manifest_data.workspace_key
                except ValueError as exc:
                    workspace_kind = "invalid_manifest"
                    explain.append(f"invalid manifest {manifest}: {exc}")
                local_output_dir = parent / ".aidlc" / "local"
                explain.append(f"found manifest {manifest}")
                break

    if workspace_root and manifest_data:
        repo_key, manifest_repo_root = _repo_for_cwd(workspace_root, manifest_data, cwd)
        if repo_key:
            explain.append(f"manifest_repo={repo_key}:{manifest_repo_root}")
        if manifest_data.kind == "polyrepo" and cwd == workspace_root:
            workspace_kind = "polyrepo_parent"
        elif manifest_data.kind == "polyrepo" and repo_key:
            workspace_kind = "child_repo"
        elif manifest_data.kind == "monorepo":
            workspace_kind = "monorepo"

    git_root_text = _run_git(cwd, "rev-parse", "--show-toplevel")
    git_root = Path(git_root_text).resolve() if git_root_text else None
    if git_root:
        explain.append(f"git_root={git_root}")
    elif workspace_root is None:
        explain.append("no git root found")

    if workspace_root and git_root and ".worktrees" in git_root.parts:
        worktrees_root = workspace_root / ".worktrees"
        if git_root == worktrees_root or worktrees_root in git_root.parents:
            manifest_repo_root = git_root
            repo_key = git_root.name
            explain.append(f"sango_worktree_repo={repo_key}:{manifest_repo_root}")

    branch = _run_git(cwd, "branch", "--show-current")
    head_sha = _run_git(cwd, "rev-parse", "HEAD")

    effective_repo_root = manifest_repo_root or git_root
    worktree_root = git_root
    worktree_kind = "main_working_tree" if git_root else "none"
    # The first implementation uses path/env detection only. Later phases can
    # attach case/assignment metadata from state indexes once those are stable.
    if ".worktrees" in cwd.parts:
        worktree_kind = "aidlc_managed"
        explain.append("cwd is under .worktrees")
    elif env.get("CODEX_WORKTREE") or env.get("CODEX_WORKTREE_ROOT"):
        worktree_kind = "codex_managed"
        explain.append("Codex worktree environment detected")

    if workspace_root is None and git_root is not None:
        workspace_root = git_root
        workspace_kind = "plain_repo"
        explain.append("using git root as plain repo fallback")

    if workspace_root is None:
        explain.append("unknown workspace; read-only/bootstrap behavior applies")

    case_id = env.get("CAREFLOW_CASE_ID")
    assignment_id = env.get("CAREFLOW_ASSIGNMENT_ID")
    plan_id = env.get("CAREFLOW_PLAN_ID")
    role = env.get("CAREFLOW_ROLE")
    if case_id is None or assignment_id is None:
        attached = find_assignment_by_worktree(cwd)
        if attached:
            case_id = case_id or attached.get("case_id")
            assignment_id = assignment_id or attached.get("assignment_id")
            plan_id = plan_id or attached.get("plan_id")
            role = role or attached.get("role")
            explain.append(f"attached_assignment={case_id}/{assignment_id}")

    return ResolvedWorkspace(
        cwd=str(cwd),
        workspace_root=str(workspace_root) if workspace_root else None,
        workspace_key=workspace_key,
        workspace_kind=workspace_kind,
        repo_root=str(effective_repo_root) if effective_repo_root else None,
        repo_key=repo_key,
        git_root=str(git_root) if git_root else None,
        current_branch=branch,
        head_sha=head_sha,
        worktree_root=str(worktree_root) if worktree_root else None,
        worktree_kind=worktree_kind,
        case_id=case_id,
        plan_id=plan_id,
        assignment_id=assignment_id,
        phase=env.get("CAREFLOW_PHASE"),
        role=role,
        state_root=str(state_root()),
        local_output_dir=str(local_output_dir) if local_output_dir else None,
        distribution_root=str(Path(__file__).resolve().parents[3]),
        explain=explain,
    )
