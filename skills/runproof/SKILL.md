# Runproof

Use this skill when you need to record, check, or explain one AI or agent run.

The Python distribution is `runproof-tape`. The import package is `runproof`. The command is `runproof`. Software version is `0.1.1`. Spec version is `0.1.0`.

## Fetch

1. Read `llms.txt`.
2. Read `spec/SPEC.md` before emitting a tape.
3. Validate with `PYTHONPATH=src python -m runproof check <file>` or `node --experimental-strip-types ts/check.ts <file>`.
4. To see whether a later run drifted, replay with recorded tool results: `PYTHONPATH=src python -m runproof replay <file> --demo --out runs/replay.runproof.json`.

## Install

```bash
python -m pip install "runproof-tape @ git+https://github.com/apsarthsumit/runproof.git"
```

After the package is published: `python -m pip install runproof-tape`.

## Rules

- Record the messages actually sent to the model, after pruning or compaction.
- Record an empty retrieval. Do not omit it.
- If a side-effecting tool request was sent and the outcome is unknown, set `status` to `unknown`. Do not retry it as if it failed.
- An `edit` approval may run only after `confirm_edit` shows the edited call again.
- Sum cost across model calls. If any call has unknown cost, set `totals.cost.complete` to false.
- Do not capture prompt content unless the operator opted in.
- Replay with recorded tools. Do not call the original side-effecting tool again.

## Output

Write a `.runproof.json` tape that conforms to spec 0.1.0, then run a checker and fix every error before treating the tape as evidence.
