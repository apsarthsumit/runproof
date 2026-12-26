# Runproof

Portable records of one AI or agent run: what was sent, what ran, and what it cost.

[![test](https://github.com/apsarthsumit/runproof/actions/workflows/test.yml/badge.svg)](https://github.com/apsarthsumit/runproof/actions/workflows/test.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![Spec](https://img.shields.io/badge/spec-0.1.0--draft-orange.svg)](spec/SPEC.md)

Runproof is an open specification and a Python toolkit for a portable record of one AI or agent run.

A tape answers these questions after something feels wrong:

1. What did the model actually see?
2. Did this tool call finish, fail, or end with an unknown outcome?
3. Did the same action run twice?
4. What did the run cost, including cache reads?
5. If the run is repeated, which outputs changed?

The format is meant to be emitted by a company's own agent, gateway, or evaluation job, and checked by anyone else. The reference implementation is Python. The tape itself is JSON, so other languages can implement it.

## Status

Spec `0.1.0` is a draft. This repository includes the specification, recorder, conformance checker, replay, diff, redaction, and a local viewer.

## Install

```bash
git clone https://github.com/apsarthsumit/runproof.git
cd runproof
python -m pip install .
```

Runproof needs Python 3.11 or later and has no third-party runtime dependencies.

From a checkout, the same commands work with `PYTHONPATH=src python -m runproof`. If the install succeeded but `runproof` is not on `PATH`, use `python -m runproof`.

## Record and inspect a run

```bash
runproof demo --out runs
runproof check runs/timeout.runproof.json
runproof show runs/replay.runproof.json
runproof diff runs/agent.runproof.json runs/replay.runproof.json
runproof replay runs/agent.runproof.json --demo --out runs/replay-again.runproof.json
runproof redact runs/chat.runproof.json --out runs/chat-redacted.runproof.json
runproof view --dir runs --port 43127
python -m unittest discover -s tests
```

The demo needs no API key. It writes a chat tape, an agent tape whose email tool times out and is not sent again, an order-lookup tape, and a replay of that lookup that reuses the recorded tool result.

To record a live OpenAI-compatible call, create a `Run` and pass `base_url`. Content capture stays off until you set `capture_content=True`. Captured tapes are redacted before they are written.

```python
from runproof import Run

with Run(kind="chat", name="support-reply", capture_content=True) as run:
    run.chat(
        provider="openai",
        model="gpt-4.1-mini",
        messages=[{"role": "user", "content": "Summarize the refund policy."}],
        base_url="https://api.openai.com/v1",
        api_key=None,  # pass the key from your own environment
    )
    run.write("runs/live.runproof.json")
```

`Run.chat` records one model call. `Run.tool` records one tool attempt. `Run.decide` records an approval. `Run.write` writes the tape.

A side-effecting tool can be gated on an approval. If the call that is about to run does not match what was approved, Runproof refuses it and does not invoke the tool.

```python
run.decide("send_email", {"to": "a@example.com"}, "approve", reviewer="ops")
run.tool("send_email", {"to": "a@example.com"}, send_email, side_effect=True, require_approval=True)
```

Replay calls the model again and feeds tool results from the tape. It does not repeat side effects. A live replay reads the API key from `RUNPROOF_API_KEY` when that variable is set.

```bash
runproof replay runs/live.runproof.json \
  --base-url https://api.openai.com/v1 \
  --model gpt-4.1-mini \
  --out runs/live-replay.runproof.json
```

## What this repository contains

| Path | Contents |
| --- | --- |
| `spec/SPEC.md` | Normative tape format and conformance levels L1 to L4 |
| `spec/schema/tape.schema.json` | JSON Schema for spec `0.1.0` |
| `spec/examples/` | Valid tapes and one tape the checker must reject |
| `src/runproof/` | Recorder, checker, replay, diff, redaction, and viewer |
| `docs/architecture.md` | Diagrams for the tape, retries, cost, replay, and checking |
| `llms.txt` | Entry point for agents |

## For agents

Start at [`llms.txt`](llms.txt). The machine-readable entry point is [`agent/discovery.json`](agent/discovery.json).

## Documents

- [Architecture diagrams](docs/architecture.md)
- [Specification](spec/SPEC.md)
- [Schema](spec/schema/tape.schema.json)
- [Evidence](docs/research/evidence.md)
- [Papers](docs/research/papers.md)
- [Standards](docs/research/standards.md)
- [Security](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Governance](GOVERNANCE.md)
- [Changelog](CHANGELOG.md)

## License

Apache License 2.0. See [LICENSE](LICENSE).

## Citation

If you use this specification, cite it as described in [CITATION.cff](CITATION.cff).
