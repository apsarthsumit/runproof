"""Compare two tapes and report what changed."""

from __future__ import annotations

from typing import Any

from runproof.check import digest_json


def diff_tapes(left: dict[str, Any], right: dict[str, Any]) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    left_events = [event for event in left.get("events") or [] if isinstance(event, dict)]
    right_events = [event for event in right.get("events") or [] if isinstance(event, dict)]
    limit = max(len(left_events), len(right_events))
    for index in range(limit):
        left_event = left_events[index] if index < len(left_events) else None
        right_event = right_events[index] if index < len(right_events) else None
        seq = index + 1
        if left_event is None or right_event is None:
            changes.append(
                {
                    "event_seq": seq,
                    "field": "event",
                    "equal": False,
                    "left": None if left_event is None else left_event.get("type"),
                    "right": None if right_event is None else right_event.get("type"),
                }
            )
            continue
        for field in ("type", "status", "tool_name", "request_model"):
            if left_event.get(field) != right_event.get(field):
                changes.append(
                    {
                        "event_seq": seq,
                        "field": field,
                        "equal": False,
                        "left": left_event.get(field),
                        "right": right_event.get(field),
                    }
                )
        for field in ("input_messages", "output_messages", "arguments", "result"):
            if field in left_event or field in right_event:
                left_digest = digest_json(left_event.get(field))
                right_digest = digest_json(right_event.get(field))
                if left_digest != right_digest:
                    changes.append(
                        {
                            "event_seq": seq,
                            "field": field,
                            "equal": False,
                            "left_digest": left_digest,
                            "right_digest": right_digest,
                        }
                    )
    left_cost = (left.get("totals") or {}).get("cost")
    right_cost = (right.get("totals") or {}).get("cost")
    if left_cost != right_cost:
        changes.append({"event_seq": 0, "field": "totals.cost", "equal": False, "left": left_cost, "right": right_cost})
    return changes
