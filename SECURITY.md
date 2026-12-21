# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Reporting a vulnerability

Please report suspected vulnerabilities privately by email to **goncalo@goncaloesteves.io**. Do not open a public issue, pull request, or discussion for a security report.

Include, where possible:

- A short description of the issue and its impact
- Steps to reproduce, or a minimal proof of concept that uses only sanitized sample data
- The affected version or commit

Please avoid including real secrets or personal data in the report. You should receive an acknowledgement, and we will coordinate disclosure with you once a fix is available.

## Security model

This kit is designed around human approval and leak prevention:

- **Human approval gates.** Agents can stage drafts in the approval ledger, but execution of an external send, publish, or spend stays locked until a human approval record exists for that draft.
- **Append-only ledger.** Ledger entries are chained so tampering or reordering can be detected with `grok-kit approval-ledger verify`.
- **Adversarial review.** The gate check flags placeholders, over-limit fields, and confidential terms before a draft reaches a human reviewer. A gate `PASS` is necessary but is not permission to ship.
- **Leak prevention.** Examples use generic names, `example.com` URLs, and role labels. The blocklist is a backstop; never commit API keys, tokens, real personal emails, phone numbers, vault IDs, or private client data.

## In scope

Reports are especially useful for issues such as:

- Executing a staged draft without a valid human approval record
- Altering, removing, or forging ledger entries without `verify` detecting it
- Gate checks failing to flag content they are documented to catch
- Secrets or credentials committed anywhere in the repository
