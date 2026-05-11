import json
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parents[1] / "packages" / "codex-plugin"


def test_plugin_manifest_shape():
    manifest = json.loads((PLUGIN_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "codex-careflow"
    assert manifest["hooks"] == "./hooks/hooks.json"
    assert manifest["skills"] == "./skills"
    assert (PLUGIN_ROOT / "README.md").exists()


def test_hooks_delegate_to_careflow_only():
    hooks = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    for entries in hooks.values():
        for entry in entries:
            for hook in entry["hooks"]:
                assert hook["type"] == "command"
                assert hook["command"].startswith("careflow codex-hook ")


def test_required_skills_exist():
    expected = {
        "aidlc-intake",
        "aidlc-conference-plan",
        "aidlc-assignment",
        "aidlc-worktree-manager",
        "aidlc-verification",
        "aidlc-discharge",
        "aidlc-incident-report",
        "aidlc-rca2",
        "aidlc-policy-improvement",
    }
    actual = {path.parent.name for path in (PLUGIN_ROOT / "skills").glob("*/SKILL.md")}
    assert expected <= actual
