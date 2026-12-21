# grok-bot-operating-kit

[![CI](https://github.com/esteves-pixel/grok-bot-operating-kit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/esteves-pixel/grok-bot-operating-kit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Release](https://img.shields.io/github/v/release/esteves-pixel/grok-bot-operating-kit?label=release)](https://github.com/esteves-pixel/grok-bot-operating-kit/releases/latest)

Open-source operating kit for a solo founder running a production multi-agent team on **Grok Bot** and **Grok Build**. Agents draft. A red-team judge scores. A human approval record unlocks every external send, post, or spend. Routines stay inside weekly cost guardrails.

Includes an installable Python CLI, a 60-test pytest suite, sanitized playbooks, and runnable sample manifests.

## Why human-gated teams stay reviewable

A specialized bot team stays safe when every outbound action has an owner. Without that owner, one bot emails a draft that still says `TODO`, another publishes because the prompt said to be helpful, a third polls every five minutes and burns the weekly usage pool, and a fourth reviews its own work and calls it done.

This kit splits the work:

- **Scout** bots research and brief.
- **Builder** bots draft code, copy, and applications.
- **Red-team judge** bots score drafts and cannot send or spend.
- **Ops** bots stage ledger entries and compile digests.
- **The human operator** is the only actor who can write an approval record.

A `PASS` from the adversarial gate is necessary. It is not permission to ship.

## Architecture

```mermaid
flowchart LR
  subgraph scouts [Scout]
    S1[Market Scout]
    S2[Docs Scout]
  end
  subgraph builders [Builder]
    B1[Code Builder]
    B2[Outreach Drafter]
  end
  subgraph judges [Red-team judge]
    J1[Adversarial Judge]
    J2[Privacy Judge]
  end
  subgraph ops [Ops]
    O1[Ledger Clerk]
    O2[Send Executor]
  end
  H[Human operator]
  L[(Append-only approval ledger)]
  X[External send / publish / spend]

  S1 --> B1
  S2 --> B2
  B1 --> J1
  B2 --> J1
  B2 --> J2
  J1 -->|PASS scorecard| O1
  J2 -->|PASS scorecard| O1
  O1 -->|stage draft| L
  H -->|approve or reject| L
  L -->|unlocked only if approved| O2
  O2 --> X
```

Policy lives in three runnable checks:

| Command | What it enforces |
| --- | --- |
| `grok-kit validate-roster` | Role separation, `human_approval: true` on send/spend bots, high-frequency routine warnings |
| `grok-kit gate-check` | Character limits, confidential-term blocklist, placeholders, optional live URL checks |
| `grok-kit approval-ledger` | Agents stage drafts; only a human approval record unlocks execution |

## Install

```bash
python3 -m pip install -e ".[dev]"
```

Requires Python 3.10+ and PyYAML.

## Quickstart

Validate the sample 19-bot org:

```bash
grok-kit validate-roster examples/multi-bot-org.yaml
```

Example output:

```text
# Roster validation: PASS

- Organization: `Northstar Studio`
- Bots: 19
- Roles present: builder, ops, red-team-judge, scout
- Errors: 0
- Warnings: 0

No findings. Role separation, approval gates, and cost policy look sound.
```

Run the Application Adversarial Gate:

```bash
grok-kit gate-check examples/sample-application.json
grok-kit gate-check examples/sample-application.json --format json
grok-kit gate-check examples/sample-application-fix-first.json
grok-kit gate-check examples/sample-application-blocked.json
```

`PASS` exits 0, `FIX-FIRST` exits 1, `BLOCKED` exits 2. Add `--check-urls` to probe live HTTP(S) links.

Stage a draft, prove execution is locked, then unlock it with a human record:

```bash
grok-kit approval-ledger --path /tmp/demo-ledger.jsonl init
grok-kit approval-ledger --path /tmp/demo-ledger.jsonl stage \
  --actor ops-ledger --action external_send \
  --payload @examples/sample-draft-payload.json --draft-id draft-workshop-001
grok-kit approval-ledger --path /tmp/demo-ledger.jsonl execute \
  --draft-id draft-workshop-001 --actor outreach-sender
# error: Draft `draft-workshop-001` is staged but not approved. Execution is locked.

grok-kit approval-ledger --path /tmp/demo-ledger.jsonl approve \
  --draft-id draft-workshop-001 --approver human-operator
grok-kit approval-ledger --path /tmp/demo-ledger.jsonl execute \
  --draft-id draft-workshop-001 --actor outreach-sender
grok-kit approval-ledger --path /tmp/demo-ledger.jsonl verify
```

See the failure roster (role collapse, ungated spend, 5-minute polling):

```bash
grok-kit validate-roster examples/multi-bot-org-unsafe.yaml
```

## Playbooks

- [`playbooks/application-adversarial-gate.md`](playbooks/application-adversarial-gate.md) — six-step adversarial review
- [`playbooks/human-approval-gates.md`](playbooks/human-approval-gates.md) — safety model for 15+ specialized bots
- [`playbooks/routine-cost-guardrails.md`](playbooks/routine-cost-guardrails.md) — stop 24/7 polling from burning weekly usage

## Tests

```bash
python3 -m pytest
```

CI runs the same suite on push and pull request (`.github/workflows/ci.yml`).

## Repository layout

```text
src/grok_kit/          installable package and CLI
tests/                 pytest suite for CLI, roster, gate, and ledger
examples/              sanitized manifests and submissions
playbooks/             operator playbooks
CONTRIBUTING.md        how to contribute and run the tests
SECURITY.md            security policy and private reporting
.github/workflows/     CI
```

## Privacy

Samples use generic studio names, `example.com` URLs, and role labels such as `human-operator`. Do not put real personal emails, phone numbers, API keys, vault IDs, or private client data in manifests or submissions. The gate blocklist is a backstop, not a license to paste secrets into drafts.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). To report a vulnerability privately, see [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).
