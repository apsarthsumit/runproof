"""Replay a tape by calling the model again and feeding recorded tool results."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Callable

from runproof.check import check_tape, digest_json
from runproof.recorder import ApprovalError, Run, ToolTimeout

Transport = Callable[..., dict[str, Any]]


class ReplayError(Exception):
    """The tape cannot be replayed under the requested mode."""


def replay_inputs_digest(tape: dict[str, Any]) -> str:
    inputs = []
    for event in tape.get("events") or []:
        if isinstance(event, dict) and event.get("type") == "model.call":
            inputs.append(
                {
                    "model": event.get("request_model"),
                    "messages": event.get("input_messages"),
                    "sampling": event.get("sampling") or {},
                }
            )
    return digest_json(inputs)


def replay_recorded_tools(
    tape: dict[str, Any],
    *,
    transport: Transport | None = None,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    claims_path: str | Path | None = None,
) -> dict[str, Any]:
    """Repeat model calls and return recorded tool results. Side effects are not invoked."""
    errors = check_tape(tape)
    if errors:
        raise ReplayError("source tape failed conformance: " + "; ".join(errors))
    privacy = tape.get("privacy") or {}
    if privacy.get("content_captured") is not True:
        raise ReplayError("recorded_tools replay needs a tape with content captured")

    subject = tape.get("subject") or {}
    owned_tmp = None
    if claims_path is None:
        owned_tmp = tempfile.TemporaryDirectory()
        claims_path = Path(owned_tmp.name) / "claims.sqlite"

    try:
        with Run(
            kind=str(subject.get("kind") or "agent"),
            name=subject.get("name"),
            conversation_id=subject.get("conversation_id"),
            agent_name=subject.get("agent_name"),
            capture_content=True,
            claims_path=claims_path,
        ) as run:
            comparisons: list[dict[str, Any]] = []
            for event in tape.get("events") or []:
                if not isinstance(event, dict):
                    continue
                kind = event.get("type")
                if kind == "model.call":
                    messages = event.get("input_messages")
                    if not isinstance(messages, list):
                        raise ReplayError("model.call is missing input_messages")
                    run.chat(
                        provider=provider or str(event.get("provider") or "replay"),
                        model=model or str(event.get("request_model")),
                        messages=messages,
                        base_url=base_url,
                        api_key=api_key,
                        sampling=event.get("sampling"),
                        transport=transport,
                        cost=event.get("cost") if isinstance(event.get("cost"), dict) else None,
                    )
                    replayed = run.events[-1]
                    left = digest_json(event.get("output_messages"))
                    right = digest_json(replayed.get("output_messages"))
                    comparisons.append(
                        {
                            "event_seq": replayed["seq"],
                            "field": "output_messages",
                            "equal": left == right,
                            "left_digest": left,
                            "right_digest": right,
                        }
                    )
                elif kind == "tool.call":
                    _replay_tool(run, event)
                elif kind == "retrieval":
                    run.retrieval(str(event.get("query") or ""), list(event.get("hits") or []))
                elif kind == "approval":
                    run.record_approval(
                        decision=str(event.get("decision")),
                        action=str(event.get("action_id")),
                        reviewed_digest=str(event.get("reviewed_digest")),
                        reviewer=event.get("reviewer"),
                        tool_name=event.get("tool_name"),
                    )
                elif kind == "eval.judge":
                    run.judge(
                        metric=str(event.get("metric")),
                        raw_output=str(event.get("raw_output") or ""),
                        score=event.get("score") if event.get("parse_status") == "ok" else None,
                        judge_model=event.get("judge_model"),
                    )
            replayed_tape = run.tape(redact=False)
    finally:
        if owned_tmp is not None:
            owned_tmp.cleanup()

    replayed_tape["conformance"] = ["L1", "L2", "L3", "L4"]
    replayed_tape["replay"] = {
        "mode": "recorded_tools",
        "inputs_digest": replay_inputs_digest(tape),
        "source_run_id": tape.get("run_id"),
        "comparisons": comparisons,
    }
    replay_errors = check_tape(replayed_tape)
    if replay_errors:
        raise ReplayError("replay tape failed conformance: " + "; ".join(replay_errors))
    return replayed_tape


def _replay_tool(run: Run, event: dict[str, Any]) -> None:
    name = str(event.get("tool_name"))
    arguments = event.get("arguments") if isinstance(event.get("arguments"), dict) else {}
    side_effect = bool(event.get("side_effect"))
    status = event.get("status")
    if status == "cancelled":
        error = event.get("error") if isinstance(event.get("error"), dict) else {}
        run.record_cancelled_tool(
            name,
            arguments,
            side_effect=side_effect,
            tool_call_id=event.get("tool_call_id"),
            message=str(error.get("message") or "recorded tool call was cancelled"),
        )
        return

    def recorded(**_kwargs: Any) -> Any:
        if status == "ok":
            return event.get("result")
        if status == "unknown":
            raise ToolTimeout("recorded tool outcome was unknown; live tool was not invoked")
        message = "recorded tool call failed"
        error = event.get("error")
        if isinstance(error, dict) and error.get("message"):
            message = str(error["message"])
        raise RuntimeError(message)

    try:
        run.tool(
            name,
            arguments,
            recorded,
            side_effect=side_effect,
            tool_call_id=event.get("tool_call_id"),
            executor="client",
        )
    except (ToolTimeout, RuntimeError, ApprovalError):
        return
