# Contributing to grok-bot-operating-kit

Thanks for your interest in improving the kit. Contributions that keep agent teams reviewable, human-gated, and free of leaked secrets are welcome.

## Set up a development environment

Requires Python 3.10 or newer.

```bash
git clone https://github.com/esteves-pixel/grok-bot-operating-kit.git
cd grok-bot-operating-kit
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e ".[dev]"
```

## Run the tests

```bash
python3 -m pytest
```

Also smoke-test the CLI before opening a pull request, as CI does:

```bash
grok-kit validate-roster examples/multi-bot-org.yaml
grok-kit gate-check examples/sample-application.json
grok-kit approval-ledger --help
```

## Pull request checklist

- [ ] `python3 -m pytest` passes locally (CI runs it on Python 3.10, 3.11, and 3.12).
- [ ] New behavior or bug fixes include tests.
- [ ] README, playbooks, and CLI help are updated if behavior or flags change.
- [ ] Changes preserve the human-approval model: no code path lets an agent approve its own send, publish, or spend.
- [ ] The approval ledger stays append-only and verifiable (`grok-kit approval-ledger verify`).
- [ ] No secrets, real personal emails, phone numbers, API keys, vault IDs, or private client data are added to code, tests, examples, or docs.
- [ ] The pull request description explains what changed and why.

## Scope

**In scope**

- The `grok-kit` CLI: roster validation, adversarial gate checks, and the approval ledger.
- Tests, sanitized example manifests, and operator playbooks.
- Clearer error messages, safer defaults, and documentation improvements.

**Out of scope**

- Features that let an agent bypass, self-issue, or auto-approve a human approval record.
- Integrations that send, post, or spend on behalf of a user without a human gate.
- Real operational data, credentials, or private client material in examples.

## Standards

- **Human in the loop.** Agents may research, draft, score, and stage. Only a human approval record unlocks execution. A gate `PASS` is necessary but is not permission to ship.
- **Zero secret leaks.** Keep examples generic: use studio names like `Northstar Studio`, `example.com` URLs, and role labels such as `human-operator`. The gate blocklist is a backstop, not a substitute for keeping secrets out of drafts.

## Reporting security issues

Please do not open public issues for vulnerabilities. See [SECURITY.md](SECURITY.md).

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
