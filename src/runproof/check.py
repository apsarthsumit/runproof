"""Conformance checks for Runproof tape 0.1.0.

JSON Schema covers document shape. This module checks the behavioral rules
in spec/SPEC.md that a schema cannot express.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any

from runproof.jcs import canonical_json
from runproof.schema import validate_schema

UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
TIME_RE = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z$"
)
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
EVENT_TYPES = {
    "run.start",
    "model.call",
    "retrieval",
    "tool.call",
    "approval",
    "eval.judge",
    "run.end",
}
STATUSES = {"ok", "error", "unknown", "cancelled"}


def digest_json(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value)).hexdigest()


def action_id(run_id: str, tool_name: str, arguments: Any) -> str:
    return digest_json(
        {
            "run_id": run_id,
            "tool_name": tool_name,
            "arguments": {} if arguments is None else arguments,
        }
    )


def check_tape(tape: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(tape, dict):
        return ["tape must be a JSON object"]

    errors.extend(f"schema: {error}" for error in validate_schema(tape))

    if tape.get("spec") != "runproof-tape":
        errors.append("spec must be runproof-tape")
    version = tape.get("spec_version")
    if not isinstance(version, str) or not version.startswith("0.1."):
        errors.append("spec_version must be a 0.1.x version")
    if not UUID_RE.match(str(tape.get("run_id", ""))):
        errors.append("run_id must be a lowercase UUID")
    if not _valid_timestamp(tape.get("created_at")):
        errors.append("created_at must be an RFC 3339 UTC timestamp")

    producer = tape.get("producer")
    if not isinstance(producer, dict) or not producer.get("name") or not producer.get("version"):
        errors.append("producer.name and producer.version are required")

    conformance = tape.get("conformance")
    if not isinstance(conformance, list) or "L1" not in conformance:
        errors.append("conformance must include L1")
        conformance = []
    levels = set(conformance)

    subject = tape.get("subject")
    if not isinstance(subject, dict) or subject.get("kind") not in {"chat", "rag", "agent", "eval"}:
        errors.append("subject.kind must be chat, rag, agent, or eval")

    privacy = tape.get("privacy")
    if not isinstance(privacy, dict) or not isinstance(privacy.get("content_captured"), bool):
        errors.append("privacy.content_captured must be a boolean")
    elif not isinstance(privacy.get("redactions"), list):
        errors.append("privacy.redactions must be an array")

    events = tape.get("events")
    if not isinstance(events, list) or len(events) < 2:
        errors.append("events must contain at least run.start and run.end")
        return errors

    seen_ids: set[str] = set()
    for index, event in enumerate(events, start=1):
        prefix = f"events[{index - 1}]"
        if not isinstance(event, dict):
            errors.append(f"{prefix} must be an object")
            continue
        if event.get("seq") != index:
            errors.append(f"{prefix}.seq must be {index}")
        event_id = event.get("event_id")
        if not UUID_RE.match(str(event_id or "")):
            errors.append(f"{prefix}.event_id must be a lowercase UUID")
        elif event_id in seen_ids:
            errors.append(f"{prefix}.event_id is duplicated")
        else:
            seen_ids.add(event_id)
        if event.get("type") not in EVENT_TYPES:
            errors.append(f"{prefix}.type is not a known event type")
        if event.get("status") not in STATUSES:
            errors.append(f"{prefix}.status is not a known status")
        if not _valid_timestamp(event.get("started_at")):
            errors.append(f"{prefix}.started_at must be an RFC 3339 UTC timestamp")
        if "ended_at" in event and not _valid_timestamp(event.get("ended_at")):
            errors.append(f"{prefix}.ended_at must be an RFC 3339 UTC timestamp")

    if events[0].get("type") != "run.start":
        errors.append("the first event must be run.start")
    if events[-1].get("type") != "run.end":
        errors.append("the last event must be run.end")

    content_on = isinstance(privacy, dict) and privacy.get("content_captured") is True

    model_calls = 0
    tool_calls = 0
    input_tokens = 0
    output_tokens = 0
    cache_read = 0
    known_cost = 0.0
    cost_complete = True
    attempts: dict[str, int] = {}
    unresolved: set[str] = set()
    missing_usage = False
    redacted = isinstance(privacy, dict) and bool(privacy.get("redactions"))

    for index, event in enumerate(events):
        if not isinstance(event, dict):
            continue
        prefix = f"events[{index}]"
        kind = event.get("type")
        if kind == "model.call":
            model_calls += 1
            for field in ("provider", "request_model", "operation"):
                if not event.get(field):
                    errors.append(f"{prefix}.{field} is required on model.call")
            if content_on and "input_messages" not in event:
                errors.append(f"{prefix}.input_messages is required when content is captured")
            if content_on and event.get("status") == "ok" and "output_messages" not in event:
                errors.append(f"{prefix}.output_messages is required when content is captured")
            if "request_digest" in event and not DIGEST_RE.match(str(event.get("request_digest") or "")):
                errors.append(f"{prefix}.request_digest must be a sha256 digest")
            elif (
                "request_digest" in event
                and "input_messages" in event
                and not (isinstance(privacy, dict) and privacy.get("redactions"))
            ):
                try:
                    expected_digest = digest_json(
                        {
                            "model": event.get("request_model"),
                            "messages": event.get("input_messages"),
                            "sampling": event.get("sampling") or {},
                        }
                    )
                except (TypeError, ValueError) as exc:
                    errors.append(f"{prefix}.request_digest could not be recomputed: {exc}")
                else:
                    if event.get("request_digest") != expected_digest:
                        errors.append(f"{prefix}.request_digest does not match the recorded request")
            if event.get("status") == "ok" and "usage" not in event:
                missing_usage = True
            usage = event.get("usage")
            if isinstance(usage, dict):
                for field in (
                    "input_tokens",
                    "output_tokens",
                    "cache_read_input_tokens",
                    "cache_write_input_tokens",
                    "reasoning_output_tokens",
                ):
                    if field in usage and (type(usage.get(field)) is not int or usage.get(field) < 0):
                        errors.append(f"{prefix}.usage.{field} must be a non-negative integer")
            if isinstance(usage, dict):
                input_tokens += usage.get("input_tokens") if type(usage.get("input_tokens")) is int else 0
                output_tokens += usage.get("output_tokens") if type(usage.get("output_tokens")) is int else 0
                cache_read += (
                    usage.get("cache_read_input_tokens")
                    if type(usage.get("cache_read_input_tokens")) is int
                    else 0
                )
            cost = event.get("cost")
            amount = cost.get("amount") if isinstance(cost, dict) else None
            if isinstance(cost, dict) and isinstance(amount, (int, float)) and not isinstance(amount, bool):
                known_cost += float(amount)
            else:
                cost_complete = False
            if not content_on and any(field in event for field in ("input_messages", "output_messages")):
                errors.append(f"{prefix} contains model content while privacy.content_captured is false")
        elif kind == "retrieval":
            if type(event.get("hit_count")) is not int or event.get("hit_count") < 0:
                errors.append(f"{prefix}.hit_count must be a non-negative integer")
            if not content_on and any(field in event for field in ("query", "hits")):
                errors.append(f"{prefix} contains retrieval content while privacy.content_captured is false")
            if event.get("empty") is not (event.get("hit_count") == 0):
                errors.append(f"{prefix}.empty must be true exactly when hit_count is 0")
            if content_on and "query" not in event:
                errors.append(f"{prefix}.query is required when content is captured")
        elif kind == "tool.call":
            tool_calls += 1
            if not event.get("tool_name"):
                errors.append(f"{prefix}.tool_name is required")
            if content_on and "arguments" not in event:
                errors.append(f"{prefix}.arguments is required when content is captured")
            if not content_on and any(field in event for field in ("arguments", "result")):
                errors.append(f"{prefix} contains tool content while privacy.content_captured is false")
            if "L3" in levels:
                if not isinstance(event.get("side_effect"), bool):
                    errors.append(f"{prefix}.side_effect must be a boolean at L3")
                if type(event.get("attempt")) is not int or event.get("attempt") < 1:
                    errors.append(f"{prefix}.attempt must be an integer starting at 1 at L3")
                if event.get("side_effect") is True:
                    recorded_id = event.get("action_id")
                    if not DIGEST_RE.match(str(recorded_id or "")):
                        errors.append(f"{prefix}.action_id must be a sha256 digest")
                    elif "arguments" in event and not redacted:
                        try:
                            expected = action_id(
                                str(tape.get("run_id")),
                                str(event.get("tool_name")),
                                event.get("arguments"),
                            )
                        except (TypeError, ValueError) as exc:
                            errors.append(f"{prefix}.action_id could not be recomputed: {exc}")
                        else:
                            if recorded_id != expected:
                                errors.append(f"{prefix}.action_id does not match the canonical action digest")
                    attempt = event.get("attempt")
                    previous = attempts.get(str(recorded_id), 0)
                    if attempt != previous + 1:
                        errors.append(f"{prefix}.attempt must be {previous + 1} for this action_id")
                    attempts[str(recorded_id)] = previous + 1
                    if str(recorded_id) in unresolved and event.get("status") != "unknown":
                        errors.append(
                            f"{prefix} retries an action whose earlier outcome was unknown"
                        )
                    if event.get("status") == "unknown":
                        unresolved.add(str(recorded_id))
                    if event.get("status") != "unknown" and _looks_like_timeout(event):
                        errors.append(
                            f"{prefix} records a timeout as {event.get('status')}; a timeout after send must be unknown"
                        )
        elif kind == "approval":
            if event.get("decision") not in {"approve", "reject", "edit"}:
                errors.append(f"{prefix}.decision must be approve, reject, or edit")
            if not DIGEST_RE.match(str(event.get("action_id") or "")):
                errors.append(f"{prefix}.action_id must be a sha256 digest")
            if not DIGEST_RE.match(str(event.get("reviewed_digest") or "")):
                errors.append(f"{prefix}.reviewed_digest must be a sha256 digest")
            elif not redacted:
                reviewed = _reviewed_call(events, event.get("action_id"))
                if reviewed is not None:
                    try:
                        expected_review = digest_json(
                            {
                                "tool_name": reviewed.get("tool_name"),
                                "arguments": reviewed.get("arguments") if reviewed.get("arguments") is not None else {},
                            }
                        )
                    except (TypeError, ValueError) as exc:
                        errors.append(f"{prefix}.reviewed_digest could not be recomputed: {exc}")
                    else:
                        if event.get("reviewed_digest") != expected_review:
                            errors.append(f"{prefix}.reviewed_digest does not match the reviewed tool call")
        elif kind == "eval.judge":
            if not event.get("metric"):
                errors.append(f"{prefix}.metric is required")
            if event.get("parse_status") not in {"ok", "error"}:
                errors.append(f"{prefix}.parse_status must be ok or error")
            if event.get("parse_status") == "ok" and "score" not in event:
                errors.append(f"{prefix}.score is required when parse_status is ok")
            if "score" in event and not isinstance(event.get("score"), (int, float, str)):
                errors.append(f"{prefix}.score must be a number or a string")
            if isinstance(event.get("score"), bool):
                errors.append(f"{prefix}.score must be a number or a string")
            if event.get("parse_status") == "error" and "score" in event:
                errors.append(f"{prefix} must not include a score when parse_status is error")
            if content_on and "raw_output" not in event:
                errors.append(f"{prefix}.raw_output is required when content is captured")
            if not content_on and "raw_output" in event:
                errors.append(f"{prefix} contains judge content while privacy.content_captured is false")

    content_present = _content_present(events)
    if isinstance(privacy, dict) and isinstance(privacy.get("content_captured"), bool):
        if privacy.get("content_captured") is True and not content_present:
            errors.append("privacy.content_captured is true but the tape contains no captured content")
        if privacy.get("content_captured") is False and content_present:
            errors.append("privacy.content_captured is false but the tape contains captured content")

    totals = tape.get("totals")
    if "L2" in levels and not isinstance(totals, dict):
        errors.append("totals is required at L2")
    if isinstance(totals, dict):
        if totals.get("model_calls") != model_calls:
            errors.append("totals.model_calls does not match model.call events")
        if totals.get("tool_calls") != tool_calls:
            errors.append("totals.tool_calls does not match tool.call events")
        if totals.get("input_tokens") != input_tokens:
            errors.append("totals.input_tokens does not match model.call usage")
        if totals.get("output_tokens") != output_tokens:
            errors.append("totals.output_tokens does not match model.call usage")
        if totals.get("cache_read_input_tokens") != cache_read:
            errors.append("totals.cache_read_input_tokens does not match model.call usage")
        cost = totals.get("cost")
        if not isinstance(cost, dict):
            errors.append("totals.cost is required when totals are present")
        else:
            if bool(cost.get("complete")) != cost_complete:
                errors.append("totals.cost.complete does not match known model-call costs")
            if cost_complete and abs(float(cost.get("amount") or 0) - known_cost) > 1e-9:
                errors.append("totals.cost.amount does not match the sum of model-call costs")
        accounting = totals.get("token_accounting")
        if accounting is not None and accounting not in {"provider", "unknown"}:
            errors.append("totals.token_accounting must be provider or unknown")
        if cache_read and accounting not in {"provider", "unknown"}:
            errors.append("totals.token_accounting is required when cache-read tokens are present")
        if "L2" in levels and missing_usage and accounting != "unknown":
            errors.append("totals.token_accounting must be unknown when a successful model.call omitted usage")

    if events and isinstance(events[-1], dict) and events[-1].get("type") == "run.end":
        expected_status = _run_status(events[:-1])
        if events[-1].get("status") != expected_status:
            errors.append(f"run.end status must be {expected_status}")

    if "L3" in levels and "L2" not in levels:
        errors.append("L3 requires L2")
    if "L4" in levels:
        if "L3" not in levels:
            errors.append("L4 requires L3")
        if not isinstance(privacy, dict) or privacy.get("content_captured") is not True:
            errors.append("L4 requires privacy.content_captured to be true")
        replay = tape.get("replay")
        if not isinstance(replay, dict):
            errors.append("replay is required at L4")
        else:
            if replay.get("mode") not in {"recorded_tools", "live_tools"}:
                errors.append("replay.mode must be recorded_tools or live_tools")
            if not DIGEST_RE.match(str(replay.get("inputs_digest") or "")):
                errors.append("replay.inputs_digest must be a sha256 digest")
            comparisons = replay.get("comparisons")
            if not isinstance(comparisons, list):
                errors.append("replay.comparisons must be an array")
            else:
                for index, comparison in enumerate(comparisons):
                    cprefix = f"replay.comparisons[{index}]"
                    if not isinstance(comparison, dict):
                        errors.append(f"{cprefix} must be an object")
                        continue
                    if type(comparison.get("event_seq")) is not int:
                        errors.append(f"{cprefix}.event_seq must be an integer")
                    if not comparison.get("field"):
                        errors.append(f"{cprefix}.field is required")
                    if not isinstance(comparison.get("equal"), bool):
                        errors.append(f"{cprefix}.equal must be a boolean")
                    for digest_field in ("left_digest", "right_digest"):
                        if digest_field in comparison and not DIGEST_RE.match(str(comparison.get(digest_field) or "")):
                            errors.append(f"{cprefix}.{digest_field} must be a sha256 digest")

    otel = tape.get("otel")
    if isinstance(otel, dict):
        if "trace_id" in otel and not re.fullmatch(r"[0-9a-f]{32}", str(otel.get("trace_id"))):
            errors.append("otel.trace_id must be 32 lowercase hex characters")
        if "span_id" in otel and not re.fullmatch(r"[0-9a-f]{16}", str(otel.get("span_id"))):
            errors.append("otel.span_id must be 16 lowercase hex characters")

    return errors


def _content_present(events: list[Any]) -> bool:
    fields = {
        "run.start": ("input", "input_messages"),
        "model.call": ("input_messages", "output_messages"),
        "retrieval": ("query", "hits"),
        "tool.call": ("arguments", "result"),
        "eval.judge": ("raw_output",),
    }
    for event in events:
        if not isinstance(event, dict):
            continue
        for field in fields.get(str(event.get("type")), ()):
            if field in event:
                return True
    return False


def _reviewed_call(events: list[Any], action: Any) -> dict[str, Any] | None:
    for event in events:
        if (
            isinstance(event, dict)
            and event.get("type") == "tool.call"
            and event.get("action_id") == action
            and "arguments" in event
        ):
            return event
    return None


def _looks_like_timeout(event: dict[str, Any]) -> bool:
    error = event.get("error")
    if not isinstance(error, dict):
        return False
    blob = f"{error.get('type', '')} {error.get('message', '')}".lower()
    return any(token in blob for token in ("timeout", "timed out", "deadline exceeded"))


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or TIME_RE.match(value) is None:
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _run_status(events: list[Any]) -> str:
    statuses = {event.get("status") for event in events if isinstance(event, dict)}
    if "unknown" in statuses:
        return "unknown"
    if "error" in statuses:
        return "error"
    if "cancelled" in statuses:
        return "cancelled"
    return "ok"
