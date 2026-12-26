## Summary

## Spec impact

- [ ] No spec change
- [ ] Editorial spec fix
- [ ] New optional field
- [ ] Breaking change to a required field or behavioral rule

Spec version stays `0.1.0` unless this pull request changes conformance.

## Checks

- [ ] `PYTHONPATH=src python -m unittest discover -s tests`
- [ ] Valid example tapes pass `runproof check`
- [ ] `spec/examples/invalid-timeout-retry.runproof.json` still fails
- [ ] `node --experimental-strip-types --test tests/ts/check.test.ts`
- [ ] Docs that mention install use `runproof-tape`, not `pip install runproof`
