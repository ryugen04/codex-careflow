# Audit And Improvement

Audit is read-only and safe to run from blocked contexts. It turns stale workflow state and repeated incidents into concrete findings.

## Audit

Run:

```bash
careflow audit run
careflow audit run --case-id C-1
```

The audit report is written under `${XDG_STATE_HOME:-$HOME/.local/state}/codex-careflow/audits`.

Current findings include claimed assignments without an active lease, open critical incidents, open blockers, and repeated incident categories.

## Policy Improvement

Create an improvement case from an audit or incident:

```bash
careflow improvement propose \
  --improvement-id IMP-1 \
  --title "Tighten path-scope documentation" \
  --source-case-id C-1 \
  --finding "Repeated path-scope denials"
```

Improvement cases use `case_type: policy_improvement`.
