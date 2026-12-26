# AGENTS.md

Runproof is a draft open specification for portable AI run records, plus a Python recorder, checker, replay, and viewer.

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
```

## Rules

- Do not change a required tape field without a spec version change.
- Keep OpenTelemetry GenAI attribute names unchanged when mapping them.
- A timeout after a side-effecting tool request was sent is `unknown`, never a silent retry.
- Replay with `recorded_tools` must not invoke the original tools.
- Example tapes under `spec/examples/` must match the checker. The invalid example must keep failing.
- Do not add a hosted service, model runtime, or agent framework in this repository unless the task asks for it.
- License is Apache-2.0. Do not add dependencies with incompatible licenses.
