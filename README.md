# codex-careflow

Codex-first implementation of the AI-DLC Clinical OS workflow.

`codex-careflow` provides:

- `careflow` CLI and `aidlc` compatibility alias
- workspace resolver
- runtime state transitions
- managed worktree operations
- policy evaluation
- Codex hook dispatcher
- Codex plugin assets

Runtime state is never stored in this repository. The canonical state root is:

```text
~/.local/state/codex-careflow
```

## Local development

```bash
uv run --python python3.12 pytest
uv run --python python3.12 ruff check .
uv tool install -e . --python python3.12
```

Useful probes:

```bash
careflow doctor
careflow context --json --explain
careflow workspace init --kind monorepo
careflow workspace validate
careflow case create --case-id C-1 --title "Demo"
careflow plan create --case-id C-1 --plan-id P-1 --title "Demo plan"
careflow plan approve --case-id C-1 --plan-id P-1 --approver human
careflow assignment create --case-id C-1 --assignment-id A-1 --plan-id P-1 --scope 'src/**'
careflow assignment claim --case-id C-1 --assignment-id A-1
careflow lease issue --case-id C-1 --assignment-id A-1 --lease-id L-1
careflow lease activate --case-id C-1 --assignment-id A-1 --lease-id L-1
careflow worktree attach --case-id C-1 --assignment-id A-1 --path /path/to/.worktrees/demo --kind aidlc-managed --branch feature/demo --repo-key root
careflow incident open --case-id C-1 --incident-id I-1 --severity near_miss --situation "Example near miss"
careflow verification report --case-id C-1 --verification-id V-1 --assignment-id A-1 --status passed --summary "pytest passed" --evidence "pytest"
careflow evaluation report --case-id C-1 --evaluation-id E-1 --outcome accepted --summary "ready"
careflow discharge handoff --case-id C-1 --summary "ready for merge"
careflow discharge status --case-id C-1
careflow audit run --case-id C-1
careflow policy eval-command -- git status
```

## Docs

- [Architecture](docs/architecture.md)
- [State](docs/state.md)
- [Resolver](docs/resolver.md)
- [Policy and Hooks](docs/policy-and-hooks.md)
- [Verification and Discharge](docs/verification-discharge.md)
- [Audit and Improvement](docs/audit-improvement.md)
- [Dotfiles Integration](docs/dotfiles-integration.md)
