from __future__ import annotations

import json
import os
import re

from careflow.hook_io import hook_response, parse_hook_input
from careflow.policy import evaluate_command_for_context
from careflow.resolver import resolve_workspace
from careflow.store import discharge_status, record_tool_evidence


ADVISORY_EVENTS = {"SessionStart", "PostToolUse", "Stop"}
BLOCKING_EVENTS = {"UserPromptSubmit", "PreToolUse", "PermissionRequest"}
SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[A-Za-z0-9_./+=-]{12,}"),
)


def _emit(payload: dict[str, object]) -> int:
    print(json.dumps(payload, sort_keys=True))
    return 0


def _prompt_text(payload: dict[str, object]) -> str:
    parts: list[str] = []
    for key in ("prompt", "input", "text", "message"):
        value = payload.get(key)
        if isinstance(value, str):
            parts.append(value)
    messages = payload.get("messages")
    if isinstance(messages, list):
        for message in messages:
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                parts.append(message["content"])
    return "\n".join(parts)


def _contains_secret(text: str) -> bool:
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def run_codex_hook(event: str, stdin_text: str) -> int:
    hook_input = parse_hook_input(event, stdin_text)
    payload = hook_input.payload

    if event == "SessionStart":
        ctx = resolve_workspace(hook_input.cwd, os.environ)
        return _emit(
            hook_response(
                event,
                "allow",
                f"careflow context: {ctx.workspace_kind}",
                context=ctx.model_dump(mode="json"),
                payload_seen=bool(payload),
                malformed=hook_input.malformed,
            )
        )

    if hook_input.malformed and event in BLOCKING_EVENTS:
        return _emit(
            hook_response(
                event,
                "deny",
                "malformed blocking hook payload",
                recovery="Retry the command after Codex emits a valid hook payload.",
                malformed=True,
            )
        )

    if event == "PreToolUse":
        argv = hook_input.argv
        if argv:
            ctx = resolve_workspace(hook_input.cwd, os.environ)
            decision = evaluate_command_for_context(argv, ctx, payload)
            return _emit(
                hook_response(
                    event,
                    decision.decision,
                    decision.reason,
                    recovery=decision.recovery,
                    payload_seen=bool(payload),
                )
            )

    if event == "PermissionRequest":
        argv = hook_input.argv
        if argv:
            ctx = resolve_workspace(hook_input.cwd, os.environ)
            decision = evaluate_command_for_context(argv, ctx, payload)
            return _emit(
                hook_response(
                    event,
                    decision.decision,
                    decision.reason,
                    recovery=decision.recovery,
                    payload_seen=bool(payload),
                )
            )

    if event == "UserPromptSubmit":
        prompt_text = _prompt_text(payload)
        if _contains_secret(prompt_text):
            return _emit(
                hook_response(
                    event,
                    "deny",
                    "prompt appears to contain a secret or credential",
                    recovery="Remove the secret from the prompt and rotate it if it was exposed.",
                    payload_seen=bool(payload),
                    malformed=hook_input.malformed,
                )
            )
        return _emit(
            hook_response(
                event,
                "allow",
                "prompt accepted for careflow triage",
                payload_seen=bool(payload),
                malformed=hook_input.malformed,
            )
        )

    if event == "Stop":
        ctx = resolve_workspace(hook_input.cwd, os.environ)
        if ctx.case_id:
            try:
                status = discharge_status(ctx.case_id)
            except (OSError, ValueError) as exc:
                return _emit(
                    hook_response(
                        event,
                        "continue",
                        f"careflow discharge checkpoint could not load case: {exc}",
                        payload_seen=bool(payload),
                        malformed=hook_input.malformed,
                    )
                )
            if not status["ready"]:
                return _emit(
                    hook_response(
                        event,
                        "continue",
                        "careflow discharge checkpoint is not ready",
                        context=status,
                        payload_seen=bool(payload),
                        malformed=hook_input.malformed,
                    )
                )
        return _emit(
            hook_response(
                event,
                "allow" if ctx.case_id else "continue",
                "careflow discharge checkpoint is ready"
                if ctx.case_id
                else "careflow checkpoint has no active case context",
                payload_seen=bool(payload),
                malformed=hook_input.malformed,
            )
        )

    if event == "PostToolUse":
        ctx = resolve_workspace(hook_input.cwd, os.environ)
        evidence = None
        if ctx.case_id:
            argv = hook_input.argv or []
            tool_name = payload.get("tool_name")
            evidence = record_tool_evidence(
                ctx.case_id,
                event,
                tool_name if isinstance(tool_name, str) else None,
                argv,
                str(hook_input.cwd),
                "careflow-hook",
            )
        return _emit(
            hook_response(
                event,
                "allow",
                "careflow evidence captured" if evidence else "careflow evidence capture skipped without active case",
                context={"evidence_path": str(evidence)} if evidence else None,
                payload_seen=bool(payload),
                malformed=hook_input.malformed,
            )
        )

    if event in BLOCKING_EVENTS:
        return _emit(
            hook_response(
                event,
                "deny",
                "blocking hook payload did not include an evaluable command",
                recovery="Retry with argv or command in the hook payload.",
                payload_seen=bool(payload),
                malformed=hook_input.malformed,
            )
        )

    return _emit(
        hook_response(
            event,
            "allow",
            "unknown hook event treated as advisory",
            payload_seen=bool(payload),
            malformed=hook_input.malformed,
        )
    )
