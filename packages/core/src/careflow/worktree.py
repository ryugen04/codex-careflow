from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yaml

from careflow.state import SCHEMA_VERSION, state_root


def branch_slug(branch: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "__", branch.strip())
    return slug.strip("._-") or "worktree"


@dataclass(frozen=True)
class WorktreePlan:
    repo_root: Path
    path: Path
    base_ref: str
    branch: str
    repo_key: str | None = None


def plan_worktree(repo_root: Path, branch: str, base_ref: str = "HEAD", repo_key: str | None = None) -> WorktreePlan:
    repo_root = repo_root.resolve()
    slug = branch_slug(branch)
    if repo_key:
        path = repo_root.parent / ".worktrees" / repo_key / slug
    else:
        path = repo_root / ".worktrees" / slug
    return WorktreePlan(repo_root=repo_root, path=path, base_ref=base_ref, branch=branch, repo_key=repo_key)


def worktree_index_path() -> Path:
    return state_root() / "worktrees" / "index.yaml"


def _load_index() -> dict[str, object]:
    path = worktree_index_path()
    if not path.exists():
        return {"schema_version": SCHEMA_VERSION, "worktrees": []}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"schema_version": SCHEMA_VERSION, "worktrees": []}
    data.setdefault("schema_version", SCHEMA_VERSION)
    data.setdefault("worktrees", [])
    return data


def _write_index(index: dict[str, object]) -> None:
    path = worktree_index_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(index, sort_keys=True), encoding="utf-8")


def record_worktree(plan: WorktreePlan) -> None:
    index = _load_index()
    worktrees = list(index.get("worktrees") or [])
    canonical = str(plan.path.resolve(strict=False))
    worktrees = [item for item in worktrees if not isinstance(item, dict) or item.get("path") != canonical]
    worktrees.append(
        {
            "path": canonical,
            "repo_root": str(plan.repo_root.resolve(strict=False)),
            "repo_key": plan.repo_key,
            "branch": plan.branch,
            "base_ref": plan.base_ref,
            "kind": "aidlc-managed",
        }
    )
    index["worktrees"] = worktrees
    _write_index(index)


def forget_worktree(path: Path) -> None:
    index = _load_index()
    canonical = str(path.resolve(strict=False))
    index["worktrees"] = [
        item for item in list(index.get("worktrees") or []) if not isinstance(item, dict) or item.get("path") != canonical
    ]
    _write_index(index)


def create_worktree(plan: WorktreePlan) -> Path:
    if plan.path.exists():
        raise FileExistsError(f"worktree path already exists: {plan.path}")
    plan.path.parent.mkdir(parents=True, exist_ok=True)
    # Detached worktrees avoid accidentally checking out the target branch in
    # multiple places; finish/branch publication will be explicit later.
    subprocess.run(
        ["git", "-C", str(plan.repo_root), "worktree", "add", "--detach", str(plan.path), plan.base_ref],
        check=True,
    )
    record_worktree(plan)
    return plan.path


def list_worktrees(repo_root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_root), "worktree", "list", "--porcelain"],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    return result.stdout


def worktree_status(path: Path) -> dict[str, object]:
    path = path.resolve(strict=False)
    exists = path.exists()
    dirty = False
    branch = None
    head = None
    if exists:
        dirty_result = subprocess.run(
            ["git", "-C", str(path), "status", "--porcelain"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        dirty = bool(dirty_result.stdout.strip())
        branch_result = subprocess.run(
            ["git", "-C", str(path), "branch", "--show-current"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        branch = branch_result.stdout.strip() or None
        head_result = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        head = head_result.stdout.strip() or None
    return {"path": str(path), "exists": exists, "dirty": dirty, "branch": branch, "head": head}


def remove_worktree(repo_root: Path, path: Path, force: bool = False) -> Path:
    status = worktree_status(path)
    if status["dirty"] and not force:
        raise ValueError(f"refusing to remove dirty worktree: {path}")
    command = ["git", "-C", str(repo_root), "worktree", "remove", str(path)]
    if force:
        command.append("--force")
    subprocess.run(command, check=True)
    forget_worktree(path)
    return path


def prune_worktrees(force: bool = False) -> list[str]:
    removed: list[str] = []
    index = _load_index()
    for item in list(index.get("worktrees") or []):
        if not isinstance(item, dict):
            continue
        raw_path = item.get("path")
        raw_repo = item.get("repo_root")
        if not isinstance(raw_path, str) or not isinstance(raw_repo, str):
            continue
        path = Path(raw_path)
        if not path.exists():
            forget_worktree(path)
            removed.append(raw_path)
            continue
        status = worktree_status(path)
        if status["dirty"] and not force:
            continue
        remove_worktree(Path(raw_repo), path, force=force)
        removed.append(raw_path)
    return removed


def gitignore_status(root: Path) -> dict[str, bool]:
    gitignore = root / ".gitignore"
    text = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    return {
        ".worktrees/": ".worktrees/" in text,
        ".aidlc/local/": ".aidlc/local/" in text,
    }


def ensure_gitignore(root: Path) -> Path:
    gitignore = root / ".gitignore"
    existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    additions = []
    for line in (".worktrees/", ".aidlc/local/"):
        if line not in existing:
            additions.append(line)
    if additions:
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        gitignore.write_text(existing + prefix + "\n".join(additions) + "\n", encoding="utf-8")
    return gitignore
