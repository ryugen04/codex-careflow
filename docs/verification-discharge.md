# Verification And Discharge

Verification and discharge are stateful. A case is not complete because an agent says it is complete; it must have inspectable reports and no open safety blockers.

## Verification

Record verification with:

```bash
careflow verification report \
  --case-id C-1 \
  --verification-id V-1 \
  --assignment-id A-1 \
  --status passed \
  --summary "pytest and ruff passed" \
  --evidence "uv run --python python3.12 pytest" \
  --evidence "uv run --python python3.12 ruff check ."
```

`--status failed` records a verification report and adds a case blocker.

## Evaluation

Record evaluation with:

```bash
careflow evaluation report \
  --case-id C-1 \
  --evaluation-id E-1 \
  --outcome accepted \
  --summary "Implementation matches the approved plan"
```

`rework_required` adds a blocker.

## Discharge Readiness

Check readiness with:

```bash
careflow discharge status --case-id C-1
```

Readiness requires no open assignments, blockers, or incidents, plus at least one passed verification report and one accepted evaluation report.
It also requires an approved active plan and a discharge handoff.

Record handoff with:

```bash
careflow discharge handoff --case-id C-1 --summary "Ready for merge and ownership transfer"
```

Record readiness with:

```bash
careflow discharge ready --case-id C-1
```

The Stop hook checks this same status when `CAREFLOW_CASE_ID` is present.
