# Changelog

## 0.1.0 - 2026-12-26

- First draft of the Runproof tape specification.
- JSON Schema, example tapes, and a Python conformance checker.
- Agent discovery files: `llms.txt`, `llms-full.txt`, `agent/discovery.json`, and an MCP tool catalog.
- Architecture diagrams in `docs/architecture.md`.
- Python recorder, demo command, and local tape viewer.
- Approvals, judge events, secret redaction, tape diff, and recorded-tool replay.
- Approval now gates only the reviewed tool, redaction keeps approval and tool action ids aligned, and a cancelled call ends the run as cancelled.
