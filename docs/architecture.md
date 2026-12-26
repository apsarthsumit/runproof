# Architecture

These diagrams describe Runproof spec 0.1.0. The normative rules are in [`spec/SPEC.md`](../spec/SPEC.md). If a diagram and the specification disagree, the specification wins.

## 1. System context

Runproof sits beside the systems that already run models and agents. It records a tape. It does not host models, orchestrate agents, or replace traces.

```mermaid
flowchart LR
  User[User or calling service]
  App[Application or agent]
  Gateway[Model gateway]
  Model[Model provider]
  Tools[Tools and MCP servers]
  Tape[(Runproof tape)]
  Checker[Conformance checker]
  Traces[OpenTelemetry traces]

  User --> App
  App --> Gateway
  Gateway --> Model
  App --> Tools
  App -->|writes| Tape
  Gateway -->|may write| Tape
  Tape --> Checker
  App -.->|optional spans| Traces
  Tape -.->|trace_id and span_id| Traces
```

## 2. What a company implements

A producer writes tapes. A consumer reads and checks them. Either side can be a different company.

```mermaid
flowchart TB
  subgraph Producer["Producer, any language"]
    Record[Record events in order]
    Redact[Redact if content capture is on]
    Digest[Compute digests]
    Write[Write .runproof.json]
    Record --> Redact --> Digest --> Write
  end

  subgraph TapeFile["Tape"]
    Header[spec, version, run_id, producer]
    Subject[subject]
    Events[events]
    Totals[totals]
    Privacy[privacy]
  end

  subgraph Consumer["Consumer, any language"]
    Read[Read tape]
    Schema[Check schema shape]
    Rules[Check behavioral rules]
    Answer[Answer what was sent, what ran, what it cost]
    Read --> Schema --> Rules --> Answer
  end

  Write --> TapeFile --> Read
```

## 3. Tape structure

```mermaid
flowchart TB
  Tape[runproof tape]
  Tape --> Meta[Identity: spec, spec_version, run_id, created_at, producer, conformance]
  Tape --> Subject[subject: kind, name, conversation_id, agent_name]
  Tape --> Events[events ordered by seq]
  Tape --> Totals[totals at L2: calls, tokens, cache reads, cost]
  Tape --> Privacy[privacy: content_captured, redactions]
  Tape --> Replay[replay at L4]
  Tape --> Otel[otel: trace_id, span_id]

  Events --> Start[run.start]
  Events --> Model[model.call]
  Events --> Retrieval[retrieval]
  Events --> Tool[tool.call]
  Events --> Approval[approval]
  Events --> Judge[eval.judge]
  Events --> End[run.end]
```

## 4. Life of one run

```mermaid
sequenceDiagram
  participant Caller
  participant Producer
  participant Model
  participant Tool
  participant Tape

  Caller->>Producer: start run
  Producer->>Tape: run.start
  Producer->>Model: send actual messages
  Model-->>Producer: output, usage, cost
  Producer->>Tape: model.call
  Producer->>Tool: claim action_id, then invoke
  alt completed
    Tool-->>Producer: result
    Producer->>Tape: tool.call status ok
  else timed out after send
    Tool-->>Producer: no outcome
    Producer->>Tape: tool.call status unknown
  end
  Producer->>Tape: run.end and totals
  Producer-->>Caller: tape
```

## 5. Event order inside a tape

`seq` is the order of observation. Consumers sort by `seq`, not by wall clock.

```mermaid
flowchart LR
  S[1 run.start] --> M1[2 model.call]
  M1 --> R[3 retrieval]
  R --> M2[4 model.call]
  M2 --> A[5 approval]
  A --> T[6 tool.call]
  T --> J[7 eval.judge]
  J --> E[8 run.end]
```

Not every run contains every event type. A chat run may contain only `run.start`, one or more `model.call` events, and `run.end`.

## 6. Model call

```mermaid
flowchart TB
  In[Messages after prune, compact, or rewrite]
  Call[model.call]
  Out[Output messages]
  Usage[usage tokens and cache reads]
  Cost[cost and source]
  Digest[request_digest]

  In --> Call
  Call --> Out
  Call --> Usage
  Call --> Cost
  In --> Digest
```

If the prompt was transformed, the tape stores the messages that were sent. The digest of the earlier messages is kept in `prompt_transform` when the producer can compute it.

## 7. Retrieval

An empty retrieval is still an event. A missing event means the producer did not record the search.

```mermaid
flowchart LR
  Q[query] --> Search[retrieval]
  Search --> Hits{hit_count}
  Hits -->|greater than 0| Found[empty = false, hits listed]
  Hits -->|0| Empty[empty = true]
```

## 8. Side-effecting tool call

This is the L3 path. A timeout after the request was sent is `unknown`. The producer does not retry that action as if it had failed.

```mermaid
flowchart TB
  Req[Model requests a tool]
  Side{side_effect?}
  Req --> Side
  Side -->|no| Run[Invoke tool]
  Side -->|yes| Id[Compute action_id]
  Id --> Claim{Durable claim exists?}
  Claim -->|completed| Reuse[Return stored result]
  Claim -->|in flight or unknown| Hold[Do not invoke again]
  Claim -->|none| Store[Write claim before invoke]
  Store --> Run
  Run --> Outcome{Outcome known?}
  Outcome -->|completed| Ok[status ok]
  Outcome -->|known failure| Err[status error]
  Outcome -->|timeout after send| Unk[status unknown]
```

## 9. Action id

```mermaid
flowchart LR
  Obj["{ run_id, tool_name, arguments }"]
  JCS[RFC 8785 canonical JSON]
  Hash[SHA-256]
  Id["sha256: lowercase hex"]

  Obj --> JCS --> Hash --> Id
```

The same run, tool name, and arguments produce the same `action_id` on every attempt. Each attempt is a separate event with the same `action_id` and a higher `attempt` number.

## 10. Approval

```mermaid
sequenceDiagram
  participant Agent
  participant Reviewer
  participant Tape
  participant Tool

  Agent->>Tape: approval with reviewed_digest
  Reviewer-->>Agent: approve, reject, or edit
  Agent->>Agent: digest the call about to run
  alt digest matches
    Agent->>Tool: invoke
    Agent->>Tape: tool.call
  else digest differs
    Agent->>Tape: refuse the call
  end
```

## 11. Cost rollup

```mermaid
flowchart TB
  C1[model.call cost]
  C2[model.call cost]
  C3[model.call cost unknown]
  Sum[totals.cost.amount]
  Flag[totals.cost.complete]

  C1 --> Sum
  C2 --> Sum
  C3 --> Flag
  Sum --> Flag
  Flag -->|any unknown cost| Incomplete[complete = false]
  Flag -->|every call priced| Complete[complete = true]
```

Cache-read tokens are recorded separately. They are not added again when the provider already included them in input tokens.

## 12. Privacy

```mermaid
flowchart TB
  Op{Operator opted in to content capture?}
  Op -->|no| MetaOnly[Record metadata, digests, status, usage]
  Op -->|yes| Capture[Record prompts, arguments, results]
  Capture --> Redact[Redact secrets]
  Redact --> Tape[Write tape]
  MetaOnly --> Tape
```

A tape that leaves the machine that produced it is as sensitive as the prompts it contains.

## 13. Replay

```mermaid
flowchart TB
  Tape[Original tape]
  Mode{replay.mode}
  Tape --> Mode
  Mode -->|recorded_tools| ReplayModel[Call the model again]
  ReplayModel --> Feed[Feed tool results from the tape]
  Feed --> Compare[Compare output digests]
  Mode -->|live_tools| Live[Run tools again]
  Live --> Guard{Side-effecting tool?}
  Guard -->|yes| Stop[Refuse unless the operator asked]
  Guard -->|no| LiveRun[Invoke tool]
```

`recorded_tools` measures model and server drift without repeating side effects.

## 14. Conformance levels

```mermaid
flowchart LR
  L1[L1 Record] --> L2[L2 Account]
  L2 --> L3[L3 Once]
  L3 --> L4[L4 Replay]
```

A producer may stop at L1. A claim of L3 or L4 includes every level below it.

## 15. Checker

The reference checker is Python. A TypeScript checker is in `ts/`. Any language can implement the same rules.

```mermaid
flowchart TB
  File[.runproof.json]
  Parse[Parse JSON]
  Shape[Check required fields, seq, event types]
  Level{Claimed levels}
  L2[Check totals against model.call events]
  L3[Check action_id, attempt, timeout status]
  L4[Check replay object]
  Ok[Accept]
  Bad[Reject with errors]

  File --> Parse --> Shape --> Level
  Level -->|totals present, or L2 and higher| L2
  Level -->|L1 and no totals| Ok
  L2 -->|L3 claimed| L3
  L2 -->|L2 only| Ok
  L3 -->|L4 claimed| L4
  L3 -->|L3 only| Ok
  L4 --> Ok
  Parse -->|invalid| Bad
  Shape -->|invalid| Bad
  L2 -->|mismatch| Bad
  L3 -->|mismatch| Bad
  L4 -->|missing replay| Bad
```

Command:

```bash
PYTHONPATH=src python -m runproof check spec/examples/tool-timeout.runproof.json
node --experimental-strip-types ts/check.ts spec/examples/tool-timeout.runproof.json
```

## 16. OpenTelemetry and MCP

```mermaid
flowchart LR
  Run[One run]
  Tape[Runproof tape]
  Span[OpenTelemetry GenAI spans]
  Mcp[MCP tool call]

  Run --> Tape
  Run --> Span
  Run --> Mcp
  Tape -.->|otel.trace_id| Span
  Tape -.->|tool_name and tool_call_id| Mcp
```

The tape keeps content under the privacy rules. Spans follow OpenTelemetry content-capture settings. MCP remains the protocol for calling tools.

## 17. How an agent finds the spec

```mermaid
flowchart TB
  Agent[AI agent]
  Llms[llms.txt]
  Full[llms-full.txt]
  Spec[spec/SPEC.md]
  Schema[spec/schema/tape.schema.json]
  Disc[agent/discovery.json]
  Tools[agent/mcp-tools.json]
  Skill[skills/runproof/SKILL.md]
  Check[runproof check]

  Agent --> Llms
  Agent --> Disc
  Llms --> Full
  Llms --> Spec
  Llms --> Schema
  Llms --> Tools
  Llms --> Skill
  Skill --> Check
```

## 18. Repository map

```mermaid
flowchart TB
  Root[Runproof repository]
  Root --> Spec[spec/SPEC.md]
  Root --> Schema[spec/schema]
  Root --> Examples[spec/examples]
  Root --> Checker[src/runproof recorder, checker, replay]
  Root --> Ts[ts TypeScript checker]
  Root --> Site[site GitHub Pages]
  Root --> Tests[tests]
  Root --> Research[docs/research]
  Root --> Arch[docs/architecture.md]
  Root --> Agents[llms.txt, AGENTS.md, agent/, skills/]
  Root --> Oss[LICENSE, SECURITY.md, CONTRIBUTING.md, GOVERNANCE.md]
```
