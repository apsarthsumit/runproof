# Runproof

Runproof is an open specification for a portable record of one AI or agent run.

A tape answers four questions after something feels wrong:

1. What did the model actually see?
2. Did this tool call finish, fail, or end with an unknown outcome?
3. Did the same action run twice?
4. What did the run cost, including cache reads?

The format is meant to be emitted by a company's own agent, gateway, or evaluation job, and checked by anyone else. The reference checker is Python. The tape itself is JSON, so other languages can implement it.

## Status

Spec `0.1.0` is a draft. The repository contains the specification, schema, examples, discovery files for agents, and a conformance checker. It does not yet contain a recorder that wraps live model calls.

## Check a tape

```bash
PYTHONPATH=src python -m runproof check spec/examples/minimal-chat.runproof.json
PYTHONPATH=src python -m unittest discover -s tests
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
