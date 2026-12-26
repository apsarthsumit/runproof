"""Record one run and write a Runproof tape."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from runproof.check import action_id, check_tape, digest_json
from runproof.claims import ClaimStore
from runproof.client import ModelError, chat_completions
from runproof.ids import new_id, now
from runproof.redact import redact_tape

ToolFn = Callable[..., Any]


class ToolTimeout(Exception):
    """Raised by a tool, or by the recorder, when the outcome after invoke is unknown."""


class ApprovalError(Exception):
    """Raised when a side-effecting call is refused by the approval gate."""


def _events_have_content(events: list[dict[str, Any]]) -> bool:
    fields = ("input_messages", "output_messages", "arguments", "result", "query", "hits", "raw_output")
    return any(field in event for event in events for field in fields)


def reviewed_digest(tool_name: str, arguments: Any) -> str:
    return digest_json({"tool_name": tool_name, "arguments": {} if arguments is None else arguments})


def _usage_from_provider(usage_in: dict[str, Any]) -> dict[str, int] | None:
    """Copy usage fields the provider returned. Do not invent zeros for omitted fields."""
    details = usage_in.get("prompt_tokens_details") if isinstance(usage_in.get("prompt_tokens_details"), dict) else {}
    completion = (
        usage_in.get("completion_tokens_details")
        if isinstance(usage_in.get("completion_tokens_details"), dict)
        else {}
    )
    usage: dict[str, int] = {}
    if "input_tokens" in usage_in or "prompt_tokens" in usage_in:
        _copy_token(usage, "input_tokens", usage_in.get("input_tokens", usage_in.get("prompt_tokens")))
    if "output_tokens" in usage_in or "completion_tokens" in usage_in:
        _copy_token(usage, "output_tokens", usage_in.get("output_tokens", usage_in.get("completion_tokens")))
    if "cache_read_input_tokens" in usage_in:
        _copy_token(usage, "cache_read_input_tokens", usage_in["cache_read_input_tokens"])
    elif "cached_tokens" in details:
        _copy_token(usage, "cache_read_input_tokens", details["cached_tokens"])
    if "cache_write_input_tokens" in usage_in:
        _copy_token(usage, "cache_write_input_tokens", usage_in["cache_write_input_tokens"])
    elif "cache_write_tokens" in details:
        _copy_token(usage, "cache_write_input_tokens", details["cache_write_tokens"])
    if "reasoning_output_tokens" in usage_in:
        _copy_token(usage, "reasoning_output_tokens", usage_in["reasoning_output_tokens"])
    elif "reasoning_tokens" in completion:
        _copy_token(usage, "reasoning_output_tokens", completion["reasoning_tokens"])
    return usage or None


def _copy_token(usage: dict[str, int], field: str, value: Any) -> None:
    if type(value) is int and value >= 0:
        usage[field] = value
    elif type(value) is float and value.is_integer() and value >= 0:
        usage[field] = int(value)


class Run:
    def __init__(
        self,
        *,
        kind: str,
        name: str | None = None,
        conversation_id: str | None = None,
        agent_name: str | None = None,
        capture_content: bool = False,
        claims_path: str | Path | None = None,
        producer_name: str = "runproof",
        producer_version: str = "0.1.0",
        trace_id: str | None = None,
        span_id: str | None = None,
    ) -> None:
        if kind not in {"chat", "rag", "agent", "eval"}:
            raise ValueError("kind must be chat, rag, agent, or eval")
        self.run_id = new_id()
        self.kind = kind
        self.name = name
        self.conversation_id = conversation_id
        self.agent_name = agent_name
        self.capture_content = capture_content
        self.producer_name = producer_name
        self.producer_version = producer_version
        self.trace_id = trace_id
        self.span_id = span_id
        self.claims = ClaimStore(claims_path or Path(".runproof") / "claims.sqlite")
        self.events: list[dict[str, Any]] = []
        self._attempts: dict[str, int] = {}
        self._approvals: dict[str, dict[str, Any]] = {}
        self._open = True
        self._append("run.start", status="ok")

    def __enter__(self) -> Run:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._open:
            self.end(status="error" if exc_type else None)
        self.claims.close()

    def chat(
        self,
        *,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 60,
        sampling: dict[str, Any] | None = None,
        transport: Callable[..., dict[str, Any]] | None = None,
        cost: dict[str, Any] | None = None,
        cached: bool = False,
        server: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Call an OpenAI-compatible endpoint, or a transport used by tests and demos."""
        started = now()
        sent = list(messages)
        try:
            if transport is not None:
                response = transport(model=model, messages=sent, sampling=sampling or {})
            else:
                if not base_url:
                    raise ValueError("base_url is required when no transport is provided")
                response = chat_completions(
                    base_url,
                    model,
                    sent,
                    api_key=api_key,
                    timeout=timeout,
                    extra=sampling,
                )
        except ModelError as exc:
            self._model_event(
                started=started,
                status="error",
                provider=provider,
                model=model,
                messages=sent,
                sampling=sampling,
                error={"type": "model_error", "message": str(exc)},
            )
            raise
        self._record_response(
            started=started,
            provider=provider,
            model=model,
            messages=sent,
            sampling=sampling,
            response=response,
            cost=cost,
            cached=cached or response.get("cached") is True,
            server=server,
        )
        return response

    def retrieval(self, query: str, hits: list[dict[str, Any]]) -> None:
        event = self._append(
            "retrieval",
            status="ok",
            hit_count=len(hits),
            empty=len(hits) == 0,
        )
        if self.capture_content:
            event["query"] = query
            event["hits"] = hits

    def decide(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        decision: str,
        *,
        reviewer: str | None = None,
    ) -> str:
        if decision not in {"approve", "reject", "edit"}:
            raise ValueError("decision must be approve, reject, or edit")
        digest = reviewed_digest(tool_name, arguments)
        action = action_id(self.run_id, tool_name, arguments)
        self.record_approval(
            decision=decision,
            action=action,
            reviewed_digest=digest,
            reviewer=reviewer,
            tool_name=tool_name,
        )
        return digest

    def record_approval(
        self,
        *,
        decision: str,
        action: str,
        reviewed_digest: str,
        reviewer: str | None = None,
        tool_name: str | None = None,
        shown: bool | None = None,
    ) -> None:
        event = self._append(
            "approval",
            status="ok" if decision in {"approve", "edit"} else "cancelled",
            decision=decision,
            action_id=action,
            reviewed_digest=reviewed_digest,
        )
        if reviewer:
            event["reviewer"] = reviewer
        if tool_name:
            event["tool_name"] = tool_name
        self._approvals[action] = {
            "decision": decision,
            "reviewed_digest": reviewed_digest,
            "tool_name": tool_name,
            "shown": decision != "edit" if shown is None else shown,
        }

    def confirm_edit(self, tool_name: str, arguments: dict[str, Any]) -> None:
        """Record that the edited call was shown again before it may run."""
        digest = reviewed_digest(tool_name, arguments)
        action = action_id(self.run_id, tool_name, arguments)
        approval = self._approvals.get(action)
        if (
            approval is None
            or approval.get("decision") != "edit"
            or approval.get("reviewed_digest") != digest
        ):
            raise ApprovalError("edited call was not the call recorded for this approval")
        approval["shown"] = True

    def tool(
        self,
        name: str,
        arguments: dict[str, Any],
        fn: ToolFn,
        *,
        side_effect: bool,
        tool_call_id: str | None = None,
        executor: str = "client",
        require_approval: bool = False,
    ) -> Any:
        started = now()
        recorded_args = arguments if self.capture_content else None
        digest = action_id(self.run_id, name, arguments) if side_effect else None
        attempt = 1
        if digest:
            attempt = self._attempts.get(digest, 0) + 1
            self._attempts[digest] = attempt
        else:
            key = f"read:{name}:{digest_json(arguments)}"
            attempt = self._attempts.get(key, 0) + 1
            self._attempts[key] = attempt

        if require_approval or self._tool_is_gated(name):
            self._enforce_approval(started, name, arguments, recorded_args, digest, attempt, tool_call_id, executor)

        if digest:
            claim = self.claims.begin_invoke(digest)
            if claim and claim["status"] == "completed":
                self._tool_event(
                    started=started,
                    status="ok",
                    name=name,
                    arguments=recorded_args,
                    side_effect=True,
                    digest=digest,
                    attempt=attempt,
                    tool_call_id=tool_call_id,
                    executor=executor,
                    result=claim["result"] if self.capture_content else None,
                    reused=True,
                )
                return claim["result"]
            if claim and claim["status"] in {"unknown", "in_flight"}:
                self._tool_event(
                    started=started,
                    status="unknown",
                    name=name,
                    arguments=recorded_args,
                    side_effect=True,
                    digest=digest,
                    attempt=attempt,
                    tool_call_id=tool_call_id,
                    executor=executor,
                    error={
                        "type": "unresolved",
                        "message": "previous attempt has no known outcome; tool was not invoked again",
                    },
                )
                raise ToolTimeout("previous tool attempt is unresolved")
            if claim and claim["status"] == "error":
                self.claims.put(digest, "in_flight")

        try:
            result = fn(**arguments)
        except (TimeoutError, ToolTimeout) as exc:
            if digest:
                self.claims.put(digest, "unknown")
            self._tool_event(
                started=started,
                status="unknown",
                name=name,
                arguments=recorded_args,
                side_effect=side_effect,
                digest=digest,
                attempt=attempt,
                tool_call_id=tool_call_id,
                executor=executor,
                error={"type": "timeout", "message": str(exc) or "tool call timed out after send"},
            )
            raise ToolTimeout(str(exc) or "tool call timed out after send") from exc
        except Exception as exc:
            if digest:
                self.claims.put(digest, "error")
            self._tool_event(
                started=started,
                status="error",
                name=name,
                arguments=recorded_args,
                side_effect=side_effect,
                digest=digest,
                attempt=attempt,
                tool_call_id=tool_call_id,
                executor=executor,
                error={"type": type(exc).__name__, "message": str(exc)},
            )
            raise

        try:
            json.dumps(result, allow_nan=False)
        except (TypeError, ValueError) as exc:
            if digest:
                self.claims.put(digest, "unknown")
            self._tool_event(
                started=started,
                status="unknown",
                name=name,
                arguments=recorded_args,
                side_effect=side_effect,
                digest=digest,
                attempt=attempt,
                tool_call_id=tool_call_id,
                executor=executor,
                error={
                    "type": "unserializable_result",
                    "message": f"tool completed but the result could not be stored: {exc}",
                },
            )
            raise ToolTimeout("tool completed but the result could not be stored") from exc
        if digest:
            self.claims.put(digest, "completed", result)
        self._tool_event(
            started=started,
            status="ok",
            name=name,
            arguments=recorded_args,
            side_effect=side_effect,
            digest=digest,
            attempt=attempt,
            tool_call_id=tool_call_id,
            executor=executor,
            result=result if self.capture_content else None,
        )
        return result

    def judge(
        self,
        *,
        metric: str,
        raw_output: str,
        score: float | str | None = None,
        judge_model: str | None = None,
        candidate_order: list[str] | None = None,
    ) -> None:
        parsed = score is not None
        event = self._append(
            "eval.judge",
            status="ok" if parsed else "error",
            metric=metric,
            parse_status="ok" if parsed else "error",
        )
        if judge_model:
            event["judge_model"] = judge_model
        if candidate_order:
            event["candidate_order"] = list(candidate_order)
        if self.capture_content:
            event["raw_output"] = raw_output
        if parsed:
            event["score"] = score
        else:
            event["error"] = {"type": "parse_error", "message": "judge output could not be parsed"}

    def end(self, status: str | None = None) -> None:
        if not self._open:
            return
        if status is None:
            statuses = {event.get("status") for event in self.events}
            if "unknown" in statuses:
                status = "unknown"
            elif "error" in statuses:
                status = "error"
            elif "cancelled" in statuses:
                status = "cancelled"
            else:
                status = "ok"
        self._append("run.end", status=status)
        self._open = False

    def tape(self, *, redact: bool = True) -> dict[str, Any]:
        if self._open:
            self.end()
        events = self.events
        model_calls = [event for event in events if event["type"] == "model.call"]
        tool_calls = [event for event in events if event["type"] == "tool.call"]
        input_tokens = 0
        output_tokens = 0
        cache_read = 0
        cost_amount = 0.0
        cost_complete = True
        accounting = "provider"
        currency = "USD"
        for event in model_calls:
            usage = event.get("usage")
            if isinstance(usage, dict):
                input_tokens += int(usage.get("input_tokens") or 0)
                output_tokens += int(usage.get("output_tokens") or 0)
                cache_read += int(usage.get("cache_read_input_tokens") or 0)
            elif event.get("status") == "ok":
                accounting = "unknown"
            cost = event.get("cost")
            if isinstance(cost, dict) and isinstance(cost.get("amount"), (int, float)):
                cost_amount += float(cost["amount"])
                currency = str(cost.get("currency") or currency)
            else:
                cost_complete = False
        subject: dict[str, Any] = {"kind": self.kind}
        if self.name:
            subject["name"] = self.name
        if self.conversation_id:
            subject["conversation_id"] = self.conversation_id
        if self.agent_name:
            subject["agent_name"] = self.agent_name
        tape = {
            "spec": "runproof-tape",
            "spec_version": "0.1.0",
            "run_id": self.run_id,
            "created_at": now(),
            "producer": {"name": self.producer_name, "version": self.producer_version},
            "conformance": ["L1", "L2", "L3"],
            "subject": subject,
            "privacy": {
                "content_captured": self.capture_content and _events_have_content(events),
                "redactions": [],
            },
            "events": events,
            "totals": {
                "model_calls": len(model_calls),
                "tool_calls": len(tool_calls),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cache_read_input_tokens": cache_read,
                "token_accounting": accounting,
                "cost": {
                    "currency": currency,
                    "amount": round(cost_amount, 8),
                    "complete": cost_complete,
                },
            },
        }
        if self.trace_id or self.span_id:
            otel: dict[str, str] = {}
            if self.trace_id:
                otel["trace_id"] = self.trace_id
            if self.span_id:
                otel["span_id"] = self.span_id
            tape["otel"] = otel
        if redact and self.capture_content:
            tape = redact_tape(tape)
        errors = check_tape(tape)
        if errors:
            raise RuntimeError("recorded tape failed conformance: " + "; ".join(errors))
        return tape

    def write(self, path: str | Path, *, redact: bool = True) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.tape(redact=redact), indent=2) + "\n", encoding="utf-8")
        return target

    def _tool_is_gated(self, name: str) -> bool:
        return any(item.get("tool_name") == name for item in self._approvals.values())

    def record_cancelled_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        side_effect: bool,
        tool_call_id: str | None = None,
        message: str = "call refused because it was not approved as shown",
    ) -> None:
        started = now()
        recorded_args = arguments if self.capture_content else None
        digest = action_id(self.run_id, name, arguments) if side_effect else None
        if digest:
            attempt = self._attempts.get(digest, 0) + 1
            self._attempts[digest] = attempt
        else:
            key = f"read:{name}:{digest_json(arguments)}"
            attempt = self._attempts.get(key, 0) + 1
            self._attempts[key] = attempt
        self._tool_event(
            started=started,
            status="cancelled",
            name=name,
            arguments=recorded_args,
            side_effect=side_effect,
            digest=digest,
            attempt=attempt,
            tool_call_id=tool_call_id,
            executor="client",
            error={"type": "approval", "message": message},
        )

    def _enforce_approval(
        self,
        started: str,
        name: str,
        arguments: dict[str, Any],
        recorded_args: dict[str, Any] | None,
        digest: str | None,
        attempt: int,
        tool_call_id: str | None,
        executor: str,
    ) -> None:
        current = reviewed_digest(name, arguments)
        approved = any(
            item.get("reviewed_digest") == current
            and item.get("tool_name") in {None, name}
            and (
                item.get("decision") == "approve"
                or (item.get("decision") == "edit" and item.get("shown") is True)
            )
            for item in self._approvals.values()
        )
        if not approved:
            self._tool_event(
                started=started,
                status="cancelled",
                name=name,
                arguments=recorded_args,
                side_effect=digest is not None,
                digest=digest,
                attempt=attempt,
                tool_call_id=tool_call_id,
                executor=executor,
                error={
                    "type": "approval",
                    "message": "call refused because it was not approved as shown",
                },
            )
            raise ApprovalError("call refused because it was not approved as shown")

    def _record_response(
        self,
        *,
        started: str,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        sampling: dict[str, Any] | None,
        response: dict[str, Any],
        cost: dict[str, Any] | None,
        cached: bool = False,
        server: dict[str, Any] | None = None,
    ) -> None:
        choice = (response.get("choices") or [{}])[0]
        message = choice.get("message") or {"role": "assistant", "content": ""}
        usage_in = response.get("usage") if isinstance(response.get("usage"), dict) else None
        usage = _usage_from_provider(usage_in) if usage_in is not None else None
        if cached and usage is None:
            usage = None
        finish = choice.get("finish_reason")
        self._model_event(
            started=started,
            status="ok",
            provider=provider,
            model=model,
            messages=messages,
            sampling=sampling,
            output=[message],
            usage=usage,
            response_id=response.get("id"),
            response_model=response.get("model"),
            finish_reasons=[finish] if finish else None,
            cost=cost,
            cached=cached,
            server=server,
        )

    def _model_event(self, **kwargs: Any) -> None:
        event = self._append(
            "model.call",
            status=kwargs["status"],
            provider=kwargs["provider"],
            request_model=kwargs["model"],
            operation="chat",
        )
        event["started_at"] = kwargs["started"]
        if self.capture_content:
            event["input_messages"] = kwargs["messages"]
            if kwargs.get("output") is not None:
                event["output_messages"] = kwargs["output"]
        if kwargs.get("sampling"):
            event["sampling"] = kwargs["sampling"]
        event["request_digest"] = digest_json(
            {
                "model": kwargs["model"],
                "messages": kwargs["messages"],
                "sampling": kwargs.get("sampling") or {},
            }
        )
        if kwargs.get("usage") is not None:
            event["usage"] = kwargs["usage"]
        if kwargs.get("cached"):
            event["cached"] = True
        if kwargs.get("response_id"):
            event["response_id"] = kwargs["response_id"]
        if kwargs.get("response_model"):
            event["response_model"] = kwargs["response_model"]
        if kwargs.get("finish_reasons"):
            event["finish_reasons"] = kwargs["finish_reasons"]
        if kwargs.get("cost"):
            event["cost"] = kwargs["cost"]
        if kwargs.get("server"):
            event["server"] = kwargs["server"]
        if kwargs.get("error"):
            event["error"] = kwargs["error"]

    def _tool_event(self, **kwargs: Any) -> None:
        event = self._append(
            "tool.call",
            status=kwargs["status"],
            tool_name=kwargs["name"],
            side_effect=kwargs["side_effect"],
            executor=kwargs["executor"],
            attempt=kwargs["attempt"],
        )
        event["started_at"] = kwargs["started"]
        if kwargs.get("tool_call_id"):
            event["tool_call_id"] = kwargs["tool_call_id"]
        if kwargs.get("arguments") is not None:
            event["arguments"] = kwargs["arguments"]
        if kwargs.get("digest"):
            event["action_id"] = kwargs["digest"]
        if kwargs.get("result") is not None:
            event["result"] = kwargs["result"]
        if kwargs.get("error"):
            event["error"] = kwargs["error"]
        if kwargs.get("reused"):
            event["reused"] = True

    def _append(self, event_type: str, **fields: Any) -> dict[str, Any]:
        stamp = now()
        event = {
            "event_id": new_id(),
            "seq": len(self.events) + 1,
            "type": event_type,
            "started_at": stamp,
            "ended_at": stamp,
            **fields,
        }
        self.events.append(event)
        return event
