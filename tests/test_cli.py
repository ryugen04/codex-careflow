from careflow.cli import main


def test_version(capsys):
    assert main(["--version"]) == 0
    assert "0.1.0" in capsys.readouterr().out


def test_doctor(capsys):
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "careflow:" in out
    assert "state_root:" in out


def test_workspace_init_and_validate(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["workspace", "init", "--kind", "monorepo", "--workspace-key", "demo"]) == 0
    assert (tmp_path / ".aidlc" / "workspace.yaml").exists()
    assert main(["workspace", "validate"]) == 0
    assert "valid" in capsys.readouterr().out


def test_state_transition_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert (
        main(
            [
                "state",
                "transition",
                "--entity-type",
                "case",
                "--entity-id",
                "C-1",
                "--from-state",
                "admitted",
                "--to-state",
                "triaged",
            ]
        )
        == 0
    )
    assert "event-log.jsonl" in capsys.readouterr().out


def test_plan_lease_and_worktree_attach_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert main(["case", "create", "--case-id", "C-1", "--title", "Demo"]) == 0
    assert main(["plan", "create", "--case-id", "C-1", "--plan-id", "P-1", "--title", "Plan"]) == 0
    assert main(["plan", "approve", "--case-id", "C-1", "--plan-id", "P-1", "--approver", "tester"]) == 0
    assert (
        main(
            [
                "assignment",
                "create",
                "--case-id",
                "C-1",
                "--assignment-id",
                "A-1",
                "--plan-id",
                "P-1",
                "--scope",
                "src/**",
            ]
        )
        == 0
    )
    assert main(["assignment", "claim", "--case-id", "C-1", "--assignment-id", "A-1"]) == 0
    assert main(["lease", "issue", "--case-id", "C-1", "--assignment-id", "A-1", "--lease-id", "L-1"]) == 0
    assert main(["lease", "activate", "--case-id", "C-1", "--assignment-id", "A-1", "--lease-id", "L-1"]) == 0
    assert (
        main(
            [
                "worktree",
                "attach",
                "--case-id",
                "C-1",
                "--assignment-id",
                "A-1",
                "--path",
                str(tmp_path / "work"),
                "--kind",
                "aidlc-managed",
                "--branch",
                "feature/demo",
                "--repo-key",
                "root",
            ]
        )
        == 0
    )
    assert "A-1.yaml" in capsys.readouterr().out


def test_verification_evaluation_discharge_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert main(["case", "create", "--case-id", "C-1", "--title", "Demo"]) == 0
    assert main(["plan", "create", "--case-id", "C-1", "--plan-id", "P-1", "--title", "Plan"]) == 0
    assert main(["plan", "approve", "--case-id", "C-1", "--plan-id", "P-1", "--approver", "tester"]) == 0
    assert (
        main(
            [
                "assignment",
                "create",
                "--case-id",
                "C-1",
                "--assignment-id",
                "A-1",
                "--plan-id",
                "P-1",
                "--scope",
                "src/**",
            ]
        )
        == 0
    )
    assert main(["assignment", "claim", "--case-id", "C-1", "--assignment-id", "A-1"]) == 0
    assert (
        main(
            [
                "assignment",
                "report",
                "--case-id",
                "C-1",
                "--assignment-id",
                "A-1",
                "--report",
                "done",
            ]
        )
        == 0
    )
    assert main(["assignment", "release", "--case-id", "C-1", "--assignment-id", "A-1"]) == 0
    assert (
        main(
            [
                "verification",
                "report",
                "--case-id",
                "C-1",
                "--verification-id",
                "V-1",
                "--assignment-id",
                "A-1",
                "--status",
                "passed",
                "--summary",
                "tests passed",
                "--evidence",
                "pytest",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "evaluation",
                "report",
                "--case-id",
                "C-1",
                "--evaluation-id",
                "E-1",
                "--outcome",
                "accepted",
                "--summary",
                "ready",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "discharge",
                "handoff",
                "--case-id",
                "C-1",
                "--summary",
                "ready for handoff",
            ]
        )
        == 0
    )
    assert main(["discharge", "status", "--case-id", "C-1"]) == 0
    assert '"ready": true' in capsys.readouterr().out
    assert main(["discharge", "ready", "--case-id", "C-1"]) == 0


def test_audit_and_improvement_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert main(["case", "create", "--case-id", "C-1", "--title", "Demo"]) == 0
    assert main(["audit", "run", "--case-id", "C-1"]) == 0
    assert "audit-" in capsys.readouterr().out
    assert (
        main(
            [
                "improvement",
                "propose",
                "--improvement-id",
                "IMP-1",
                "--title",
                "Improve policy",
                "--source-case-id",
                "C-1",
                "--finding",
                "Audit finding",
            ]
        )
        == 0
    )
    assert "IMP-1" in capsys.readouterr().out


def test_assignment_block_and_rca_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert main(["case", "create", "--case-id", "C-1", "--title", "Demo"]) == 0
    assert (
        main(
            [
                "assignment",
                "create",
                "--case-id",
                "C-1",
                "--assignment-id",
                "A-1",
                "--scope",
                "src/**",
            ]
        )
        == 0
    )
    assert main(["assignment", "claim", "--case-id", "C-1", "--assignment-id", "A-1"]) == 0
    assert (
        main(["assignment", "block", "--case-id", "C-1", "--assignment-id", "A-1", "--reason", "blocked"])
        == 0
    )
    assert (
        main(
            [
                "incident",
                "open",
                "--case-id",
                "C-1",
                "--incident-id",
                "I-1",
                "--severity",
                "near_miss",
                "--situation",
                "blocked",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "rca",
                "create",
                "--case-id",
                "C-1",
                "--rca-id",
                "R-1",
                "--incident-id",
                "I-1",
                "--analysis",
                "scope unclear",
                "--corrective-action",
                "tighten policy",
            ]
        )
        == 0
    )
    assert "R-1.yaml" in capsys.readouterr().out
