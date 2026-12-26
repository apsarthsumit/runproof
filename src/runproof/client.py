"""OpenAI-compatible chat client using only the standard library."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class ModelError(Exception):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def chat_completions(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    api_key: str | None = None,
    timeout: float = 60,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """POST {base_url}/chat/completions and return the decoded JSON body."""
    url = base_url.rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {"model": model, "messages": messages}
    if extra:
        payload.update(extra)
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise ModelError(f"model HTTP {exc.code}: {detail}", status=exc.code) from exc
    except urllib.error.URLError as exc:
        raise ModelError(f"model request failed: {exc.reason}") from exc
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ModelError("model returned invalid JSON") from exc
    if not isinstance(decoded, dict):
        raise ModelError("model returned a non-object JSON body")
    return decoded
