# Changelog

## 0.1.2 - 2026-12-26

- Documentation now treats PyPI as the primary install path: `python -m pip install runproof-tape`. A GitHub git install remains available for people installing from a checkout.
- Software version is `0.1.2`. Spec version stays `0.1.0`. Tape fields are unchanged.

## 0.1.1 - 2026-12-26

- The Python distribution is `runproof-tape`. The import package remains `runproof` and the command remains `runproof`. The name `runproof` on PyPI belongs to a different project.
- The package is published as `runproof-tape`. Install with `python -m pip install runproof-tape`. From a GitHub checkout, install with `python -m pip install "runproof-tape @ git+https://github.com/apsarthsumit/runproof.git"`.
- A TypeScript checker in `ts/` accepts the valid example tapes, rejects `spec/examples/invalid-timeout-retry.runproof.json`, and computes RFC 8785 digests that match the Python checker.
- The README shows a one-command install, real demo output, the invalid-tape checker failure, viewer and CLI images, and how a tape differs from an OpenTelemetry trace and from dashboards such as Langfuse and Phoenix.
- A static documentation site is in `site/` for GitHub Pages at https://apsarthsumit.github.io/runproof/.
- Issue templates, a pull request template, and the GitHub security advisory URL were added.

## 0.1.0 - 2026-12-26

- First draft of the Runproof tape specification.
- JSON Schema, example tapes, and a Python conformance checker.
- Agent discovery files: `llms.txt`, `llms-full.txt`, `agent/discovery.json`, and an MCP tool catalog.
- Architecture diagrams in `docs/architecture.md`.
- Python recorder, demo command, and local tape viewer.
- Approvals, judge events, secret redaction, tape diff, and recorded-tool replay.
- Approval now gates only the reviewed tool, redaction keeps approval and tool action ids aligned, and a cancelled call ends the run as cancelled.
- Checker validates the tape schema and RFC 8785 digests. Recorder keeps returned cache-write and reasoning tokens, omits invented cache-hit usage, and can run an edited approval after the edited call is shown. Replay supports `live_tools` and preserves unknown members.
- Checker rejects boolean counters, negative token counts, content that disagrees with `privacy.content_captured`, judge events without a metric or score, and totals that do not match the events. A tool result that cannot be stored is recorded as `unknown` and is not invoked again. CLI commands report unreadable tapes without a traceback.
- Schema now requires the fields each event type must carry. The recorder writes UUID version 7. The draft documents temperature 0 nondeterminism, one tape per trial, pairwise judge order, and emulated tools. Research notes are in `docs/research/papers.md`.
- The README names the public repository, shows the test, license, Python, and spec badges, and lists what each directory contains. `CITATION.cff` records how to cite the draft.
- The checker now rejects an L2 tape that omits usage without marking token accounting unknown, a timeout recorded as anything other than unknown, a retry after an unknown side effect, a `run.end` status that does not match the events, and a timestamp that is not a real date. An edited approval runs only after `confirm_edit`. Redaction keeps the original action id. The claim store records an in-flight claim in one transaction. The L4 example uses UUID version 7. `runproof show` no longer calls an L1 tape's missing cost incomplete.
