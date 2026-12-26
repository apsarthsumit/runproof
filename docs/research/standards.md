# Standards this specification adopts

Checked 26 December 2026 against the primary sources named below.
Runproof reuses these standards. It does not redefine them.

| Concern | Standard | How Runproof uses it |
| --- | --- | --- |
| Requirement words | [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174) | MUST, SHOULD, and MAY have their RFC meanings only when written in capitals |
| Trace correlation | [W3C Trace Context](https://www.w3.org/TR/trace-context/) | `trace_id` and `span_id` use the W3C hex forms when a trace exists |
| GenAI telemetry names | [OpenTelemetry GenAI semantic conventions v0.1.0](https://github.com/open-telemetry/semantic-conventions-genai/releases/tag/v0.1.0), published 21 November 2026 | Attribute names such as `gen_ai.request.model` and `gen_ai.usage.input_tokens` are copied, not renamed. Those conventions are still Development stability |
| Content capture caution | Same OpenTelemetry GenAI documents | Prompts and tool payloads are sensitive. Capture is explicit. Default exporters must be able to omit content |
| Tool interoperability | [Model Context Protocol 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28) | A tool event may carry the MCP tool name and call id. Runproof does not replace MCP |
| Hash input | [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) JSON Canonicalization Scheme | Action ids and content digests hash the RFC 8785 canonical UTF-8 bytes |
| Digest | SHA-256, lowercase hex, prefixed `sha256:` | One encoding for every digest field |
| Time | [RFC 3339](https://www.rfc-editor.org/rfc/rfc3339) | Timestamps are UTC with a `Z` suffix |
| Identifiers | [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562) UUID | Run ids and event ids are UUIDs. Version 7 is recommended so ids sort by time |
| Schema language | [JSON Schema 2020-12](https://json-schema.org/draft/2020-12/schema) | The schema checks document shape, including fields required by event type. Behavioral rules stay in the specification and the checker |
| Media type | Vendor tree, to be registered if the format is published on the web | `application/vnd.runproof.tape+json` |
| Agent discovery | [llms.txt v2.1](https://llmstxt.org/) | `/llms.txt` is the short file an agent fetches first |
| Coding-agent instructions | [AGENTS.md](https://agents.md/) | Repository root instructions for agents that edit this project |
| License | [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) | Patent grant included, which companies need before they can adopt a shared format |
| Vulnerability reporting | [OpenSSF baseline](https://baseline.openssf.org/) expectation of a security policy | `SECURITY.md` |
| Versioning of the spec | Semantic Versioning 2.0.0 | The spec version is independent of any future package version |

## OpenTelemetry names used by Runproof

These names are taken from the GenAI registry of semantic conventions v0.1.0:

- `gen_ai.operation.name`
- `gen_ai.provider.name`
- `gen_ai.request.model`
- `gen_ai.response.model`
- `gen_ai.response.id`
- `gen_ai.response.finish_reasons`
- `gen_ai.response.cached`
- `gen_ai.conversation.id`
- `gen_ai.agent.name`
- `gen_ai.tool.name`
- `gen_ai.tool.call.id`
- `gen_ai.usage.input_tokens`
- `gen_ai.usage.output_tokens`
- `gen_ai.usage.cache_read.input_tokens`
- `gen_ai.usage.cache_write.input_tokens`
- `gen_ai.usage.reasoning.output_tokens`

OpenTelemetry says instrumentations must not record prompt and tool content unless content capture is enabled. A Runproof tape is an explicit capture. A producer that also exports OpenTelemetry spans SHOULD keep content off the span unless the operator opted in, and SHOULD put the content reference on the tape instead.

## What this specification does not claim

- It is not an OpenTelemetry specification.
- It is not an MCP extension. MCP 2026-07-28 has a formal extension process. Runproof stays outside that process until a working group asks for it.
- It is not a registered `/.well-known/` URI. RFC 8615 registration is a later step, after the format has independent implementations.
- JSON Schema checks shape, including the fields each event type must carry. Behavioral rules, such as "a timeout is unknown", are stated in `spec/SPEC.md` and checked by `python -m runproof check`.
- Research notes that affect what a tape should keep are in `docs/research/papers.md`.
