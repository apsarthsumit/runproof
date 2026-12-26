# Contributing

Runproof accepts changes to the specification, schema, examples, Python checker, and TypeScript checker.

## Before you open a change

1. Read `spec/SPEC.md`.
2. If you change a required field or a behavioral rule, update the spec version according to sections 13 and 16 of the specification.
3. Update or add an example tape.
4. Run:

```bash
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m runproof check spec/examples/replay.runproof.json
node --experimental-strip-types ts/check.ts spec/examples/replay.runproof.json
node --experimental-strip-types --test tests/ts/check.test.ts
```

The Python distribution name is `runproof-tape`. Do not document `pip install runproof`.

## Developer Certificate of Origin

Contributions are accepted under the Developer Certificate of Origin 1.1. By contributing, you certify that you have the right to submit the work under Apache-2.0.

Sign your commits with:

```text
Signed-off-by: Your Name <your-email@example.com>
```

## Specification changes

Editorial fixes that do not change conformance may land as patch updates. New optional fields need a minor version. A change that makes a previously valid tape invalid needs a major version. Spec `0.1.0` is independent of software version `0.1.2`.
