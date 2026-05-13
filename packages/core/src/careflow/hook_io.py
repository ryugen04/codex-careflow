from __future__ import annotations

import json
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class HookInput:
    event: str
    payload: dict[str, Any] = field(default_factory=dict)
    malformed: bool = False

    @property
    def cwd(self) -> Path:
        raw = self.payload.get("cwd")
        return Path(raw) if isinstance(raw, str) else Path.cwd()

    @property
    def argv(self) -> list[str] | None:
        argv = self.payload.get("argv")
        if isinstance(argv, list) and all(isinstance(item, str) for item in argv):
            return argv
        command = self.payload.get("command")
        if isinstance(command, str):
            try:
                return shlex.split(command)
            except ValueError:
                return None
        tool_input = self.payload.get("tool_input") or self.payload.get("toolInput")
        if isinstance(tool_input, dict):
            for key in ("cmd", "command", "shell_command"):
                command = tool_input.get(key)
                if isinstance(command, str):
                    try:
                        return shlex.split(command)
                    except ValueError:
                        return None
        return None


def parse_hook_input(event: str, stdin_text: str) -> HookInput:
    if not stdin_text.strip():
        return HookInput(event=event)
    try:
        payload = json.loads(stdin_text)
    except json.JSONDecodeError:
        return HookInput(event=event, malformed=True)
    if not isinstance(payload, dict):
        return HookInput(event=event, malformed=True)
    return HookInput(event=event, payload=payload)


def hook_response(
    event: str,
    decision: str,
    message: str,
    *,
    recovery: str | None = None,
    payload_seen: bool = False,
    context: dict[str, Any] | None = None,
    malformed: bool = False,
) -> dict[str, Any]:
    details = message if recovery is None else f"{message}. {recovery}"

    if event == "PreToolUse":
        if decision == "deny":
            return {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "permissionDecision": "deny",
                    "permissionDecisionReason": details,
                }
            }
        return {}

    if event == "PermissionRequest":
        behavior = "deny" if decision == "deny" else "allow"
        output: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": event,
                "decision": {"behavior": behavior},
            }
        }
        if behavior == "deny":
            output["hookSpecificOutput"]["decision"]["message"] = details
        return output

    if event == "UserPromptSubmit":
        if decision == "deny":
            return {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "decision": "block",
                    "reason": details,
                }
            }
        if context is not None:
            return {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "additionalContext": json.dumps(context, sort_keys=True),
                }
            }
        return {}

    if event == "SessionStart":
        return {
            "hookSpecificOutput": {
                "hookEventName": event,
                "additionalContext": json.dumps(context or {"message": message}, sort_keys=True),
            }
        }

    if event == "PostToolUse":
        if context is not None:
            return {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "additionalContext": json.dumps(context, sort_keys=True),
                }
            }
        return {}

    if event == "Stop":
        if decision == "continue":
            return {
                "hookSpecificOutput": {
                    "hookEventName": event,
                    "decision": "block",
                    "reason": details,
                }
            }
        return {}

    return {}
