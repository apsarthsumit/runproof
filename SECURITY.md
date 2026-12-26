# Security policy

## Reporting a vulnerability

Report vulnerabilities privately at https://github.com/apsarthsumit/runproof/security/advisories/new. Do not open a public issue for a vulnerability.

Include the affected spec version or checker version, the impact, and a reproduction that does not contain real user prompts or credentials.

## Response

Maintainers aim to acknowledge a report within 7 days and to publish a fix or a mitigation plan within 90 days, sooner when the issue is being exploited.

## Scope

This policy covers the specification text, the schema, the example tapes, the Python and TypeScript checkers, the recorder, replay, and the local viewer.

A tape can contain prompts, tool arguments, and personal data. That content is sensitive even when the checker itself is not vulnerable. Do not attach real tapes to public reports.

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x draft | Yes |
