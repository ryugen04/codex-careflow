# State And Transitions

Codex Careflow stores canonical runtime state outside repositories:

```text
~/.local/state/codex-careflow
```

The first persistence primitive is `event-log.jsonl`. YAML artifacts and projections can be rebuilt or migrated later, but the event log records what happened and when.

## Lifecycles

Case:

```text
admitted -> triaged -> conference_planning -> plan_pending_review -> plan_approved -> orders_issued -> executing -> verification_pending -> evaluated -> discharge_ready -> discharged
```

Assignment:

```text
created -> claimed -> reported|blocked|failed -> released
```

Lease:

```text
none -> issued -> active -> expired|released|revoked
```

Incident:

```text
opened -> triaged -> contained -> rca_pending -> corrective_action_proposed -> corrective_action_approved -> resolved -> closed
```

Invalid transitions are rejected before an event is appended. All CLI and hook writes must pass through the same transition engine.

## Current CLI Surface

Cases:

```bash
careflow case create --case-id C-1 --title "Demo" --workspace-key demo
careflow case status --case-id C-1
```

Assignments:

```bash
careflow assignment create --case-id C-1 --assignment-id A-1 --repo-key root --scope 'src/**'
careflow assignment claim --case-id C-1 --assignment-id A-1
careflow assignment block --case-id C-1 --assignment-id A-1 --reason "Blocked by failing verification"
careflow assignment report --case-id C-1 --assignment-id A-1 --report "Implemented and tested."
careflow assignment release --case-id C-1 --assignment-id A-1
```

State writes use per-case lock files under `~/.local/state/codex-careflow/locks`.

Plans:

```bash
careflow plan create --case-id C-1 --plan-id P-1 --title "Implementation plan"
careflow plan approve --case-id C-1 --plan-id P-1 --approver human
careflow plan show --case-id C-1 --plan-id P-1
```

Approving a plan updates both the plan artifact and `chart.active_plan`. If another approved plan is active, it is marked `superseded` first. If the existing active plan reference is missing or has mismatched identity, approval is rejected rather than silently repairing state.

Leases:

```bash
careflow lease issue --case-id C-1 --assignment-id A-1 --lease-id L-1 --expires-at 2999-01-01T00:00:00+00:00
careflow lease activate --case-id C-1 --assignment-id A-1 --lease-id L-1
careflow lease release --case-id C-1 --assignment-id A-1 --lease-id L-1
careflow lease revoke --case-id C-1 --assignment-id A-1 --lease-id L-1
```

Allowed lease statuses are `none`, `issued`, `active`, `expired`, `released`, and `revoked`. Timestamps are timezone-aware ISO 8601 UTC strings. Naive or invalid timestamps are rejected as policy evidence.

Incidents:

```bash
careflow incident open --case-id C-1 --incident-id I-1 --severity near_miss --category wrong_workspace_mutation --situation "Mutation denied from parent workspace."
careflow incident report --case-id C-1 --incident-id I-1 --background "Parent is controller-only." --assessment "No harm; hook denied." --recommendation "Use managed worktree."
careflow incident triage --case-id C-1 --incident-id I-1
careflow incident resolve --case-id C-1 --incident-id I-1
careflow incident close --case-id C-1 --incident-id I-1
careflow rca create --case-id C-1 --rca-id R-1 --incident-id I-1 --analysis "Scope was unclear" --corrective-action "Tighten assignment template"
```

Incidents are stored under `cases/<case_id>/incidents/<incident_id>.yaml` and are also tracked in `chart.open_incidents`.
