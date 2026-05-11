from careflow.manifest import default_workspace_manifest, load_workspace_manifest, validate_workspace_manifest


def test_default_manifest_valid(tmp_path):
    manifest = tmp_path / "workspace.yaml"
    manifest.write_text(default_workspace_manifest("monorepo", "sample"), encoding="utf-8")
    loaded = load_workspace_manifest(manifest)
    assert loaded.kind == "monorepo"
    assert loaded.workspace_key == "sample"
    assert loaded.repos[0].key == "root"


def test_invalid_manifest(tmp_path):
    manifest = tmp_path / "workspace.yaml"
    manifest.write_text("version: 1\nkind: monorepo\n", encoding="utf-8")
    ok, message = validate_workspace_manifest(manifest)
    assert not ok
    assert "workspace_key" in message
