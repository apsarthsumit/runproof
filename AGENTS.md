# AGENTS.md

Runproof is a draft open specification for portable AI run records, plus a Python recorder, Python and TypeScript checkers, replay, and viewer. Spec version is `0.1.0`. Software version is `0.1.2`. The PyPI distribution is `runproof-tape`.

## Read first

- `llms.txt` for the file map
- `docs/architecture.md` for the diagrams
- `spec/SPEC.md` for the normative rules
- `docs/research/standards.md` before renaming any OpenTelemetry attribute

## Commands

```bash
PYTHONPATH=src python -m runproof demo --out runs
PYTHONPATH=src python -m runproof check runs/timeout.runproof.json
PYTHONPATH=src python -m runproof replay runs/agent.runproof.json --demo --out runs/replay-again.runproof.json
PYTHONPATH=src python -m unittest discover -s tests
node --experimental-strip-types ts/check.ts spec/examples/tool-timeout.runproof.json
node --experimental-strip-types --test tests/ts/check.test.ts
```

## Rules

- Do not change a required tape field without a spec version change.
- Keep OpenTelemetry GenAI attribute names unchanged when mapping them.
- A timeout after a side-effecting tool request was sent is `unknown`, never a silent retry.
- Replay with `recorded_tools` must not invoke the original tools.
- Example tapes under `spec/examples/` must match both checkers. The invalid example must keep failing.
- Keep TypeScript digests aligned with the Python RFC 8785 implementation.
- Do not add a hosted service, model runtime, or agent framework in this repository unless the task asks for it.
- License is Apache-2.0. Do not add dependencies with incompatible licenses.
- Do not tell people to `pip install runproof`. Install `runproof-tape`.
