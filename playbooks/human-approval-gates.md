# Human approval gates

Production safety model for a solo founder running a specialized multi-bot team. The rule is simple: agents draft, humans unlock.

This kit assumes 15 or more bots with narrow jobs. Scale without gates becomes unapproved sends, posts, and spend. Scale with gates stays reviewable.

## Safety model

1. **Role separation.** Scout, builder, red-team judge, and ops are different bots. The judge does not build, and the judge does not send.
2. **Capability gates.** Any bot that can `external_send`, `publish`, or `spend` must declare `human_approval: true` in the roster.
3. **Draft-then-approve.** Agents write to an append-only ledger as `draft_staged`. They cannot write `human_approved`.
4. **Explicit unlock.** Execution checks for a human approval record on that draft id. A chat message that "sounds like yes" is not a record.
5. **Adversarial review.** A `PASS` from `grok-kit gate-check` is required before a send draft is even staged as ready.

Validate the org before turning routines on:

```bash
grok-kit validate-roster examples/multi-bot-org.yaml
```

## What requires a human

| Capability | Examples | Gate |
| --- | --- | --- |
| External send | email, SMS, outbound webhook | `human_approval: true` plus ledger approval |
| Publish | social post, public page, store listing | same |
| Spend | payment, purchase, budget change, campaign unpause | same |
| Internal draft | research brief, code patch, scorecard | no send gate; still no silent publish |

If a capability can leave the workspace or move money, it is gated. When in doubt, gate it.

## Ledger protocol

```text
agent  -> stage draft
judge  -> gate-check scorecard
human  -> approve or reject
agent  -> execute only if status is approved
```

```bash
grok-kit approval-ledger init
grok-kit approval-ledger stage --actor ops-ledger --action external_send \
  --payload @examples/sample-draft-payload.json --draft-id draft-001
grok-kit approval-ledger execute --draft-id draft-001 --actor outreach-sender
# error: staged but not approved. Execution is locked.

grok-kit approval-ledger approve --draft-id draft-001 --approver human-operator
grok-kit approval-ledger execute --draft-id draft-001 --actor outreach-sender
grok-kit approval-ledger verify
```

Agents that try to approve are rejected:

```bash
grok-kit approval-ledger approve --draft-id draft-001 --approver builder-code --kind agent
```

## Operating a 15+ bot team

- Give each bot one role and a short purpose line in the roster.
- Keep senders few. Drafters can be many.
- Put the red-team judge on every outbound artifact, not only on "important" ones.
- Have ops compile a digest of staged drafts. The human reviews the digest, not a flood of chat pings.
- Re-validate the roster after every new bot or capability change.

## Failure modes this model is built to stop

- A builder bot emails a half-finished application because the prompt said "be helpful."
- A social bot publishes a draft that still contains `TODO`.
- A finance bot changes a budget because a routine woke up at 03:00.
- A single "do everything" bot reviews and ships its own work.

The ledger does not replace judgment. It makes the unlock step explicit, attributable, and hard to skip.
