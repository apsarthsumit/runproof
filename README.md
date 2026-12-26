# Runproof

Runproof is an open specification for a portable record of one AI or agent run.

A tape answers four questions after something feels wrong:

1. What did the model actually see?
2. Did this tool call finish, fail, or end with an unknown outcome?
3. Did the same action run twice?
4. What did the run cost, including cache reads?

The format is meant to be emitted by a company's own agent, gateway, or evaluation job, and checked by anyone else. The reference checker is Python. The tape itself is JSON, so other languages can implement it.

## Status

Spec `0.1.0` is a draft. This repository includes the specification, a Python recorder, a conformance checker, and a local viewer.

## Record and inspect a run

```bash
PYTHONPATH=src python -m runproof demo --out runs
PYTHONPATH=src python -m runproof check runs/timeout.runproof.json
PYTHONPATH=src python -m runproof show runs/timeout.runproof.json
PYTHONPATH=src python -m runproof view --dir runs --port 43127
PYTHONPATH=src python -m unittest discover -s tests
```

The demo needs no API key. It writes a chat tape and an agent tape whose email tool times out and is not sent again.

To record a live OpenAI-compatible call, create a `Run` and pass `base_url`. Content capture stays off until you set `capture_content=True`.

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

## For agents

Start at [`llms.txt`](llms.txt). The machine-readable entry point is [`agent/discovery.json`](agent/discovery.json).

## Documents

- [Architecture diagrams](docs/architecture.md)
- [Specification](spec/SPEC.md)
- [Schema](spec/schema/tape.schema.json)
- [Evidence](docs/research/evidence.md)
- [Standards](docs/research/standards.md)
- [Security](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Governance](GOVERNANCE.md)

## License

Apache License 2.0. See [LICENSE](LICENSE).
