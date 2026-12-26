# Governance

Runproof is maintained as a shared specification. Companies can implement the tape format without joining this repository.

## Roles

- Contributors propose changes.
- Maintainers merge changes, cut spec versions, and decide conformance breaks.

Until additional maintainers are named, the repository owner acts as maintainer.

## Decisions

A specification change is accepted when:

1. The pull request states which conformance level it affects.
2. Examples and the checker agree with the new text.
3. A maintainer merges it.

A breaking change stays in draft until at least one implementation besides the reference checker can read the new tapes, or the maintainers record why that is not yet possible.

## Independence

No single vendor's trace format is normative. OpenTelemetry and MCP names are reused where they already exist. A company may store tapes in its own system. Interoperability is defined by the tape, not by a hosted account.
