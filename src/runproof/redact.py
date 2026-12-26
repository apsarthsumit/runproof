"""Redact secrets from a captured tape before it is written."""

from __future__ import annotations

import copy
import re
from typing import Any

from runproof.check import action_id, digest_json

SENSITIVE_KEYS = {
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "access_token",
    "refresh_token",
}
SECRET_RE = re.compile(
    r"(?i)(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-+=/]+|AKIA[0-9A-Z]{16})"
)
REPLACEMENT = "[redacted]"


def redact_tape(tape: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with secret-looking values replaced.

    Action ids are recomputed from the redacted arguments so the tape stays
    internally consistent. The original secret is not recoverable from the file.
    """
    cleaned = copy.deepcopy(tape)
    paths: list[str] = []
    cleaned["events"] = _walk(cleaned.get("events"), "events", paths)
    privacy = cleaned.setdefault("privacy", {})
    existing = privacy.get("redactions") if isinstance(privacy.get("redactions"), list) else []
    privacy["redactions"] = list(existing) + paths
    run_id = str(cleaned.get("run_id") or "")
    rewritten: dict[str, dict[str, Any]] = {}
    for event in cleaned.get("events") or []:
        if not isinstance(event, dict):
            continue
        if event.get("type") == "tool.call" and event.get("side_effect") is True and "arguments" in event:
            previous = event.get("action_id")
            event["action_id"] = action_id(run_id, str(event.get("tool_name")), event.get("arguments"))
            if isinstance(previous, str):
                rewritten[previous] = event
    for event in cleaned.get("events") or []:
        if not isinstance(event, dict) or event.get("type") != "approval":
            continue
        tool = rewritten.get(str(event.get("action_id") or ""))
        if tool is None:
            continue
        event["action_id"] = tool["action_id"]
        event["reviewed_digest"] = digest_json(
            {"tool_name": tool.get("tool_name"), "arguments": tool.get("arguments") or {}}
        )
    return cleaned


def _walk(value: Any, path: str, paths: list[str]) -> Any:
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            child = f"{path}.{key}"
            if str(key).lower() in SENSITIVE_KEYS and item not in (None, "", REPLACEMENT):
                out[key] = REPLACEMENT
                paths.append(child)
            else:
                out[key] = _walk(item, child, paths)
        return out
    if isinstance(value, list):
        return [_walk(item, f"{path}[{index}]", paths) for index, item in enumerate(value)]
    if isinstance(value, str) and SECRET_RE.search(value):
        paths.append(path)
        return SECRET_RE.sub(REPLACEMENT, value)
    return value
