"""Local demo that needs no model API key."""

from __future__ import annotations

import json
from pathlib import Path

from runproof.recorder import Run, ToolTimeout
from runproof.replay import replay_recorded_tools


def demo_transport(*, model: str, messages: list, sampling: dict) -> dict:
    last = ""
    if messages:
        content = messages[-1].get("content")
        last = content if isinstance(content, str) else ""
    lowered = last.lower()
    if "receipt" in lowered:
        text = "I will email the receipt."
    elif "order" in lowered:
        text = "Order A-19 totals 42.00."
    else:
        text = "Refunds are available within 30 days of purchase."
    return {
        "id": "demo-response",
        "model": model,
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": text},
            }
        ],
        "usage": {"prompt_tokens": 18, "completion_tokens": 12},
    }


def demo_tools() -> dict:
    def lookup_order(order_id: str) -> dict:
        return {"order_id": order_id, "total": "42.00"}

    def send_email(to: str) -> str:
        return f"sent to {to}"

    return {"lookup_order": lookup_order, "send_email": send_email}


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
            transport=demo_transport,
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
            transport=demo_transport,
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

    def lookup_order(order_id: str) -> dict:
        return {"order_id": order_id, "total": "42.00"}

    agent_path = root / "agent.runproof.json"
    with Run(
        kind="agent",
        name="order-agent",
        agent_name="order-agent",
        capture_content=True,
        claims_path=claims,
    ) as run:
        run.chat(
            provider="demo",
            model="demo-small",
            messages=[{"role": "user", "content": "Look up order A-19."}],
            transport=demo_transport,
            cost={"currency": "USD", "amount": 0, "source": "price_table"},
        )
        run.tool(
            "lookup_order",
            {"order_id": "A-19"},
            lookup_order,
            side_effect=False,
            tool_call_id="call_lookup",
        )
        run.judge(
            metric="groundedness",
            raw_output="score: 1",
            score=1,
            judge_model="demo-small",
        )
        run.write(agent_path)

    source = json.loads(agent_path.read_text(encoding="utf-8"))
    replayed = replay_recorded_tools(source, transport=demo_transport, claims_path=root / "replay-claims.sqlite")
    replay_path = root / "replay.runproof.json"
    replay_path.write_text(json.dumps(replayed, indent=2) + "\n", encoding="utf-8")

    return [chat_path, timeout_path, agent_path, replay_path]
