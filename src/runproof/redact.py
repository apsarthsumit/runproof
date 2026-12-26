"""Redact secrets from a captured tape before it is written."""

from __future__ import annotations

import copy
import re
from typing import Any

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

    Action ids and reviewed digests stay as recorded, so a redacted tape still
    names the same action. The original secret is not recoverable from the file.
    """
    cleaned = copy.deepcopy(tape)
    paths: list[str] = []
    cleaned["events"] = _walk(cleaned.get("events"), "events", paths)
    privacy = cleaned.setdefault("privacy", {})
    existing = privacy.get("redactions") if isinstance(privacy.get("redactions"), list) else []
    privacy["redactions"] = list(existing) + paths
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
