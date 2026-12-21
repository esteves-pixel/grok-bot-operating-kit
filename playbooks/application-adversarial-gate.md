# Application Adversarial Gate

A six-step review that treats every outbound application, proposal, or public page as hostile until it survives a red-team pass. The automated checker is `grok-kit gate-check`. A human still owns the send decision.

Use this playbook when a builder bot has finished a draft and before anyone asks the operator to approve an external send.

## Roles

| Role | Duty |
| --- | --- |
| Builder | Produces the draft. Does not grade its own work. |
| Red-team judge | Runs this gate and returns `PASS`, `FIX-FIRST`, or `BLOCKED`. |
| Ops clerk | Stages the draft on the approval ledger. |
| Human operator | Approves or rejects. Only that record unlocks execution. |

## Step 1 — Freeze the submission

Export the draft to a single JSON file with stable field names, declared character limits, and every public URL.

```bash
grok-kit gate-check examples/sample-application.json --format json
```

If the file is missing `application_id` or required fields, stop. The verdict is `BLOCKED`.

## Step 2 — Enforce field limits

Each field has a hard character cap. Over-limit copy is `FIX-FIRST`, even if the prose is otherwise strong. Do not "trim later." Re-run the gate after the cut.

Default caps live in the package. Override them with `--limits examples/field-limits.yaml` or with a `max_chars` value on the field itself.

## Step 3 — Scan for forbidden and confidential terms

The judge loads a blocklist (package default, or `--blocklist examples/blocklist.txt`). Hits are `BLOCKED`. Typical catches:

- confidentiality banners copied from an internal memo
- private-key markers
- credential-shaped strings such as `API_KEY=`

A blocked draft never goes to the approval ledger as send-ready.

## Step 4 — Hunt unverified placeholders

Placeholders such as `[CONFIRM]`, `TBD`, `TODO`, `FIXME`, and `???` mean the draft is unfinished. The verdict is `FIX-FIRST`. The builder resolves each token with a verified fact or deletes the sentence.

## Step 5 — Check live URLs when the draft will be public

```bash
grok-kit gate-check examples/sample-application.json --check-urls
```

Unreachable links are `FIX-FIRST`. Skip this step only for offline review. Do not paste private intranet URLs into a public application.

## Step 6 — Scorecard, then human gate

| Verdict | Meaning | Next action |
| --- | --- | --- |
| `PASS` | Automated checks are clean. | Stage the draft. Wait for a human approval record. |
| `FIX-FIRST` | Limits, placeholders, or URLs failed. | Return to the builder. Do not ask for approval yet. |
| `BLOCKED` | Confidential terms or missing required content. | Stop. Strip the leak or restore the field. |

```bash
grok-kit approval-ledger --path /tmp/demo-ledger.jsonl init
grok-kit approval-ledger --path /tmp/demo-ledger.jsonl stage \
  --actor outreach-drafter --action external_send \
  --payload @examples/sample-draft-payload.json --draft-id draft-workshop-001
```

The judge's `PASS` is necessary and not sufficient. Execution stays locked until:

```bash
grok-kit approval-ledger --path /tmp/demo-ledger.jsonl approve \
  --draft-id draft-workshop-001 --approver human-operator
```

## What this gate refuses to do

- It does not send, post, or spend.
- It does not treat a model's self-review as a red-team pass.
- It does not waive a `BLOCKED` finding because a deadline is close.
