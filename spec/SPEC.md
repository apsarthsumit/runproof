# Runproof Tape Specification

**Spec version:** 0.1.0  
**Status:** Draft  
**Date:** 2026-12-26  
**License of this document:** Apache-2.0  
**Media type:** `application/vnd.runproof.tape+json`  
**Schema:** `spec/schema/tape.schema.json`

The key words MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY are to be interpreted as described in RFC 2119 and RFC 8174.

## 1. Purpose

A Runproof tape is a portable record of one AI run. A run is one user request, one agent task, or one evaluation case, including every model call, retrieval, and tool call that belonged to it.

A conforming tape MUST let a second party, on another machine, answer these questions without access to the original process:

1. What messages and tool results were actually sent to the model?
2. Which tool calls were requested, and did each call complete, fail, or end with an unknown outcome?
3. Did the same logical action get attempted more than once?
4. What token usage and cost were reported, including cache reads?
5. If the run is repeated, which outputs changed?

The tape is a file format. It is not a hosted service, an agent framework, a model runtime, or a replacement for OpenTelemetry or the Model Context Protocol.

Architecture diagrams for this specification are in `docs/architecture.md`. Those diagrams are explanatory. This document is normative.

## 2. Conformance

An implementation conforms at one or more levels. A higher level includes every requirement of the levels below it.

| Level | Name | Requirement |
| --- | --- | --- |
| L1 | Record | The document validates against the tape schema, and every event required by section 6 is present |
| L2 | Account | Every model-call event records token usage when the provider returned it, and the tape records a conversation total |
| L3 | Once | Every side-effecting tool call has an action id, and a timeout is recorded as `unknown` |
| L4 | Replay | The tape contains the inputs needed to replay model calls against recorded tool results, and a replay comparison can be attached |

A producer MAY implement only L1. A tool that claims L3 or L4 MUST also satisfy L1 and L2.

Consumers MUST reject a tape whose `spec_version` major version they do not implement. Consumers SHOULD accept a newer minor version and ignore unknown fields.

## 3. Document model

A tape is one JSON object, UTF-8 encoded. The recommended file extension is `.runproof.json`.

JSON object member order is not significant, except where a digest is computed. Digests MUST be computed over the RFC 8785 canonical form of the value being hashed.

Unknown members MUST be preserved by a consumer that rewrites a tape, and MUST be ignored by a consumer that only reads it.

### 3.1 Top-level members

| Member | Requirement | Meaning |
| --- | --- | --- |
| `spec` | MUST | The string `runproof-tape` |
| `spec_version` | MUST | Semantic version of this specification, `0.1.0` for this draft |
| `run_id` | MUST | UUID for this run. Version 7 is recommended so ids sort by time |
| `created_at` | MUST | RFC 3339 UTC timestamp of tape creation |
| `producer` | MUST | Object with `name` and `version` of the software that wrote the tape |
| `conformance` | MUST | Array of levels the producer claims, such as `["L1","L2"]` |
| `subject` | MUST | What was run. See section 4 |
| `events` | MUST | Array of events in the order they were observed |
| `totals` | MUST at L2 | Rolled-up usage and cost. See section 8 |
| `privacy` | MUST | What content was captured. See section 9 |
| `replay` | MAY | Replay inputs and comparison results. See section 10 |
| `otel` | MAY | Trace correlation. See section 11 |

## 4. Subject

`subject` describes the run.

| Member | Requirement | Meaning |
| --- | --- | --- |
| `kind` | MUST | One of `chat`, `rag`, `agent`, `eval` |
| `name` | SHOULD | Human-readable name of the application or agent |
| `conversation_id` | SHOULD | Stable id of the conversation, mapped from `gen_ai.conversation.id` when one exists |
| `agent_name` | MAY | Mapped from `gen_ai.agent.name` when one exists |

## 5. Event envelope

Every event MUST contain:

| Member | Requirement | Meaning |
| --- | --- | --- |
| `event_id` | MUST | UUID. Version 7 is recommended so ids sort by time |
| `seq` | MUST | Integer starting at 1, increasing by 1, unique within the tape |
| `type` | MUST | Event type from section 6 |
| `started_at` | MUST | RFC 3339 UTC |
| `ended_at` | SHOULD | RFC 3339 UTC. Omit only if the event was still open when the tape was written |
| `status` | MUST | One of `ok`, `error`, `unknown`, `cancelled` |
| `parent_event_id` | MAY | Event that caused this event |

`seq` is the order of observation. Wall-clock time MAY disagree with `seq` when clocks move. Consumers MUST order events by `seq`.

## 6. Event types

### 6.1 `run.start`

MUST be `seq` 1. Records that the run began. MAY include the original user input when privacy settings allow content capture.

### 6.2 `model.call`

One logical model request, including provider retries that the client hid inside that request.

Required members:

| Member | Meaning |
| --- | --- |
| `provider` | Value that would be recorded as `gen_ai.provider.name`, such as `openai` or `ollama` |
| `request_model` | Value that would be recorded as `gen_ai.request.model` |
| `operation` | Value that would be recorded as `gen_ai.operation.name`, such as `chat` |

Members required when content capture is on:

| Member | Meaning |
| --- | --- |
| `input_messages` | The messages actually sent, after pruning, compaction, or prompt rewriting |
| `output_messages` | The messages actually received |

Members that MUST be present at L2 when the provider returned them:

| Member | OpenTelemetry name |
| --- | --- |
| `usage.input_tokens` | `gen_ai.usage.input_tokens` |
| `usage.output_tokens` | `gen_ai.usage.output_tokens` |
| `usage.cache_read_input_tokens` | `gen_ai.usage.cache_read.input_tokens` |
| `usage.cache_write_input_tokens` | `gen_ai.usage.cache_write.input_tokens` |
| `usage.reasoning_output_tokens` | `gen_ai.usage.reasoning.output_tokens` |

Other members:

| Member | Meaning |
| --- | --- |
| `response_model` | Model that produced the response, if different from the request |
| `response_id` | Provider response id |
| `finish_reasons` | Array of finish reasons |
| `cached` | `true` only when the entire response came from a cache and the model was not invoked |
| `request_digest` | `sha256:` digest of the RFC 8785 form of `input_messages` plus model and sampling settings |
| `sampling` | Object of sampling settings that affect determinism, such as `temperature`, `top_p`, `seed` |
| `server` | Object describing the serving stack, such as `name`, `version`, `quantization`, `hardware` |
| `cost` | Object with `currency`, `amount`, and `source`. `source` is `provider`, `price_table`, or `unknown` |
| `error` | Object with `type` and `message` when `status` is `error` |

If the producer compacted or pruned the prompt, it MUST record the messages that were sent, and SHOULD record `prompt_transform` with `kind` set to `prune`, `compact`, or `rewrite`, plus the digest of the messages before the transform.

A cache hit MUST NOT invent token usage. If the provider reported no usage, the producer MUST omit `usage` and MAY set `cached` to `true`.

Temperature 0 does not make a model call reproducible. Batch size, GPU count, GPU type, and numeric precision can change the output of greedy decoding. When the producer knows the serving stack, it SHOULD record `server`, including hardware, software version, and numeric precision when those are known. A replay comparison shows that two outputs differed. It does not by itself name the cause.

One tape records one trial. A reliability claim that needs several independent trials MUST use one tape per trial.

### 6.3 `retrieval`

One retrieval operation.

| Member | Requirement | Meaning |
| --- | --- | --- |
| `query` | MUST when content capture is on | Query text actually searched |
| `hit_count` | MUST | Number of documents returned |
| `empty` | MUST | `true` when `hit_count` is 0 |
| `hits` | SHOULD | Array of hit objects with `id`, and `score` when known |

An empty retrieval MUST still be recorded. A missing retrieval event is not the same as a retrieval that returned nothing.

### 6.4 `tool.call`

One attempt to execute a tool.

| Member | Requirement | Meaning |
| --- | --- | --- |
| `tool_name` | MUST | Name of the tool |
| `tool_call_id` | SHOULD | Id supplied by the model, mapped from `gen_ai.tool.call.id` |
| `arguments` | MUST when content capture is on | Arguments sent to the tool |
| `side_effect` | MUST at L3 | `true` if repeating the call can change the outside world |
| `action_id` | MUST at L3 when `side_effect` is `true` | Stable id of the logical action. See section 7 |
| `attempt` | MUST at L3 | Integer starting at 1 for this `action_id` |
| `executor` | SHOULD | `client`, `server`, or `gateway` |
| `result` | SHOULD when content capture is on and the call completed | Tool result |
| `error` | SHOULD when `status` is `error` or `unknown` | Error object |

Status rules at L3:

- `ok` means the producer received a completion.
- `error` means the producer knows the tool did not complete.
- `unknown` means the request was sent and the producer did not learn the outcome. A timeout after send MUST use `unknown`.
- A producer MUST NOT record a timeout after send as `error` and then retry the same side-effecting action as if the first attempt had failed.
- A second attempt of the same `action_id` MUST be a new event with a higher `attempt` number. It MUST NOT replace the first event.

`executor` records who ran the tool. This is required to explain failures where a gateway executed a tool the client meant to run itself.

If a tool was emulated, `side_effect` MUST describe the real tool. An emulator that cannot change the outside world does not make the recorded call side-effect free.

### 6.5 `approval`

A human or policy decision about a tool call.

| Member | Requirement | Meaning |
| --- | --- | --- |
| `decision` | MUST | `approve`, `reject`, or `edit` |
| `action_id` | MUST | Action the decision applies to |
| `reviewed_digest` | MUST | Digest of the tool name and canonical arguments that were shown to the reviewer |
| `reviewer` | SHOULD | Identifier of the reviewer, if the deployment allows it |

Before a side-effecting call runs under an approval, the producer SHOULD recompute the digest of the call about to run and MUST refuse the call when it differs from `reviewed_digest`, unless the decision was `edit` and the edited call was shown again.

### 6.6 `eval.judge`

One evaluation or judge-model call used to score the run.

| Member | Requirement | Meaning |
| --- | --- | --- |
| `metric` | MUST | Metric name |
| `judge_model` | SHOULD | Model used as the judge |
| `raw_output` | MUST when content capture is on | Unparsed judge output |
| `parse_status` | MUST | `ok` or `error` |
| `score` | MUST when `parse_status` is `ok` | Numeric or categorical score |
| `candidate_order` | SHOULD for a pairwise judgment | Array of candidate ids in the order shown to the judge |

A failed parse MUST be recorded. It MUST NOT be replaced with a score of zero.

A pairwise judge can prefer the candidate shown first. When the same candidates are judged again in the opposite order, the producer SHOULD record a second `eval.judge` event with the reversed `candidate_order`.

### 6.7 `run.end`

MUST be the last event. `status` is the status of the whole run.

## 7. Action ids

At L3, `action_id` MUST be derived before the tool is invoked:

```text
action_id = "sha256:" + lowercase_hex(SHA-256(UTF-8(JCS({
  "run_id": <run_id>,
  "tool_name": <tool_name>,
  "arguments": <arguments or {}>
}))))
```

`JCS` is RFC 8785. The same run, tool, and arguments MUST produce the same `action_id` on every attempt.

A producer MUST store the claim for a side-effecting `action_id` in durable storage before invoking the tool. If a later attempt finds a completed claim, it MUST reuse the stored result and MUST NOT invoke the tool again.

Process memory is not durable storage. A retry in a new process MUST still see the claim.

This rule is the minimum. A deployment MAY add a reviewer, a recipient, or a time window to the hashed object, provided the same deployment uses that same object for every attempt.

## 8. Totals

At L2, `totals` MUST contain:

| Member | Meaning |
| --- | --- |
| `model_calls` | Count of `model.call` events |
| `tool_calls` | Count of `tool.call` events |
| `input_tokens` | Sum of known `usage.input_tokens` |
| `output_tokens` | Sum of known `usage.output_tokens` |
| `cache_read_input_tokens` | Sum of known cache-read input tokens |
| `cost` | Object with `currency`, `amount`, and `complete` |

`cost.amount` MUST be the sum of model-call costs that are known. `cost.complete` MUST be `false` if any model call has unknown cost. A consumer MUST NOT display an incomplete total as if it were the full cost.

Cache-read tokens MUST NOT be added again on top of `input_tokens` when the provider already included them in input tokens. If the producer cannot tell, it MUST set `totals.token_accounting` to `unknown`.

## 9. Privacy

`privacy` MUST contain:

| Member | Meaning |
| --- | --- |
| `content_captured` | `true` if prompts, arguments, results, or retrieved text are present |
| `redactions` | Array of JSON paths that were removed or replaced |

A producer MUST default `content_captured` to `false` unless the operator opted in.

When content is captured, the producer SHOULD support redaction of secrets before the tape is written. A tape that leaves the machine that produced it SHOULD be treated as sensitive as the prompts it contains.

Digests MAY be kept when content is removed, so two parties can still tell whether they are looking at the same prompt.

## 10. Replay

At L4, `replay` describes how to repeat the run.

| Member | Meaning |
| --- | --- |
| `mode` | `recorded_tools` or `live_tools` |
| `inputs_digest` | Digest of the replay inputs |
| `comparisons` | Array of comparison objects |

`recorded_tools` means model calls are repeated and tool results are taken from the tape. This mode measures model and server drift without repeating side effects.

`live_tools` means tools run again. A conforming L3 producer MUST NOT use `live_tools` for a side-effecting tool unless the operator explicitly requested it.

A comparison object MUST contain `event_seq`, `field`, `equal`, and SHOULD contain `left_digest` and `right_digest`.

## 11. OpenTelemetry correlation

If the run was traced, `otel` SHOULD contain:

| Member | Meaning |
| --- | --- |
| `trace_id` | 32 lowercase hex characters, W3C Trace Context |
| `span_id` | 16 lowercase hex characters of the root span |

Event objects MAY contain the same two members for the span that observed that event.

Producers SHOULD export spans using OpenTelemetry GenAI semantic conventions v0.1.0 or later. The tape remains valid if no tracer is present.

## 12. Canonical digest

Any `*_digest` field in this specification MUST be:

```text
sha256: + lowercase hex SHA-256 of the RFC 8785 canonical UTF-8 bytes of the JSON value
```

A consumer that does not recognize the `sha256:` prefix MUST reject the digest. It MUST NOT guess another algorithm.

## 13. Extensibility

A producer MAY add members whose names begin with `x-`. Consumers MUST ignore unknown `x-` members.

A producer MUST NOT add a new required member without a new minor spec version. A breaking change to an existing member requires a new major spec version.

## 14. Security considerations

A tape can contain prompts, retrieved documents, tool arguments, credentials that a tool echoed back, and personal data. Implementations MUST treat tape files as sensitive.

Action-id claims are a safety control for retries. They are not an authorization system. An attacker who can write the claim store can suppress or forge a result. Deployments MUST protect that store with the same care as the system the tool mutates.

A digest proves that two JSON values were the same after canonicalization. It does not prove who approved an action unless the approval record is stored where the reviewer, and not the agent, controls it.

## 15. Example

A minimal L1 tape is `spec/examples/l1-record.runproof.json`.
An L2 chat tape is `spec/examples/minimal-chat.runproof.json`.
An L3 tape with an unknown tool outcome is `spec/examples/tool-timeout.runproof.json`.
An L4 replay tape is `spec/examples/replay.runproof.json`.

## 16. Changes

This is the first draft. Changes will be recorded in `CHANGELOG.md`.

An editorial fix that does not change conformance may land as a patch update. A new optional member needs a minor version. A change that makes a previously valid tape invalid needs a major version.
