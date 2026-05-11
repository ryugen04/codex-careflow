from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError


class RepoManifest(BaseModel):
    key: str
    path: str
    default_base: str = "main"
    test_command: str | None = None
    lint_command: str | None = None


class WorkspaceManifest(BaseModel):
    version: int = 1
    kind: str
    workspace_key: str
    repos: list[RepoManifest] = Field(min_length=1)


def load_workspace_manifest(path: Path) -> WorkspaceManifest:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"workspace manifest must be a mapping: {path}")
    return WorkspaceManifest.model_validate(data)


def validate_workspace_manifest(path: Path) -> tuple[bool, str]:
    try:
        load_workspace_manifest(path)
    except (OSError, ValidationError, ValueError) as exc:
        return False, str(exc)
    return True, "workspace manifest is valid"


def default_workspace_manifest(kind: str, workspace_key: str) -> str:
    return (
        "version: 1\n"
        f"kind: {kind}\n"
        f"workspace_key: {workspace_key}\n"
        "\n"
        "repos:\n"
        "  - key: root\n"
        "    path: .\n"
        "    default_base: main\n"
        "\n"
        "worktrees:\n"
        "  strategy: aidlc-managed\n"
        "  checkout_mode: detached_until_finish\n"
        "  strict_branch_singleton: true\n"
        "\n"
        "state:\n"
        "  canonical_root: ${XDG_STATE_HOME}/codex-careflow\n"
        "  local_output_dir: .aidlc/local\n"
        "  local_output_gitignored: true\n"
    )
