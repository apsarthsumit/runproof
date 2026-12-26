"""Local demo that needs no model API key."""

from __future__ import annotations

from pathlib import Path

from runproof.recorder import Run, ToolTimeout


def _transport(*, model: str, messages: list, sampling: dict) -> dict:
    last = messages[-1]["content"] if messages else ""
    if "receipt" in last.lower():
        content = "I will email the receipt."
    else:
        content = "Refunds are available within 30 days of purchase."
    return {
        "id": "demo-response",
        "model": model,
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": {"prompt_tokens": 18, "completion_tokens": 12},
    }


def write_demo(directory: str | Path) -> list[Path]:
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    claims = root / "claims.sqlite"
    if claims.exists():
        claims.unlink()

    chat_path = root / "chat.runproof.json"
    with Run(
        kind="chat",
        name="support-reply",
        capture_content=True,
        claims_path=claims,
    ) as run:
        run.chat(
            provider="demo",
            model="demo-small",
            messages=[{"role": "user", "content": "Summarize the refund policy in one sentence."}],
            transport=_transport,
            cost={"currency": "USD", "amount": 0.00002, "source": "price_table"},
        )
        run.write(chat_path)

    sends = {"count": 0}

    def send_email(to: str) -> str:
        sends["count"] += 1
        if sends["count"] == 1:
            raise ToolTimeout("tool call timed out after send")
        return f"sent to {to}"

    timeout_path = root / "timeout.runproof.json"
    with Run(
        kind="agent",
        name="mail-agent",
        agent_name="mail-agent",
        capture_content=True,
        claims_path=claims,
    ) as run:
        run.chat(
            provider="demo",
            model="demo-small",
            messages=[{"role": "user", "content": "Email the receipt to a@example.com"}],
            transport=_transport,
            cost={"currency": "USD", "amount": 0, "source": "price_table"},
        )
        try:
            run.tool(
                "send_email",
                {"to": "a@example.com"},
                send_email,
                side_effect=True,
                tool_call_id="call_1",
            )
        except ToolTimeout:
            pass
        try:
            run.tool(
                "send_email",
                {"to": "a@example.com"},
                send_email,
                side_effect=True,
                tool_call_id="call_1",
            )
        except ToolTimeout:
            pass
        run.retrieval("refund policy", [])
        run.write(timeout_path)

    return [chat_path, timeout_path]
