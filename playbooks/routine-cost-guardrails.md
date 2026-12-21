# Routine cost guardrails

A practical guide to keeping scheduled Grok Bot routines from burning a weekly usage pool. The roster validator flags the expensive patterns; this playbook is how you design around them.

## The failure pattern

A founder adds "just check every five minutes" to several bots. Each wake looks cheap. A week later the pool is gone:

- 5-minute polling = 12 runs/hour = 288 runs/day = **2,016 runs/week**
- 15-minute polling = **672 runs/week**
- hourly polling = **168 runs/week**

`grok-kit validate-roster` warns when estimated `runs_per_week` exceeds 50 (override with `cost_policy.max_runs_per_week`). It also warns on polling intervals of 15 minutes or less, and on polling schedules that declare neither a weekly count nor an interval.

```bash
grok-kit validate-roster examples/multi-bot-org.yaml
grok-kit validate-roster examples/multi-bot-org-unsafe.yaml --strict
```

## Design rules

1. **Prefer events over polls.** Wake a bot when a draft is staged, a review is requested, or a human records approval.
2. **Cap weekly runs in the manifest.** Put `runs_per_week` on every schedule so the validator can see the load.
3. **Keep a weekly budget per bot, not only per org.** One runaway poller is enough.
4. **Batch digests.** One weekday digest beats 24 hourly status pings.
5. **Separate watchers from actors.** A spend watcher may run on a Friday cron. A spend executor runs only after approval.
6. **Treat `--strict` as the production switch.** Warnings are acceptable while drafting a roster. They are not acceptable on the roster you actually run.

## Suggested weekly ceilings

| Bot kind | Typical cadence | Weekly runs |
| --- | --- | --- |
| Scout | weekday morning | 5 |
| Builder | event-driven | under 10 |
| Red-team judge | per submission | under 10 |
| Ops digest | weekday evening | 5 |
| Cost review | Monday morning | 1 |
| Polling heartbeat | avoid; if required, hourly at most and only during work hours | under 50 |

These are starting guardrails, not product quotas. Tighten them when the weekly pool is small.

## What to put in the manifest

```yaml
cost_policy:
  max_runs_per_week: 50
schedule:
  kind: cron
  expression: "0 8 * * 1-5"
  runs_per_week: 5
```

Avoid:

```yaml
schedule:
  kind: polling
  interval_minutes: 5
```

## Weekly operator checklist

- Re-run `validate-roster` after any schedule edit.
- Read the cost judge's Monday scorecard before adding a routine.
- If a bot woke more often than its `runs_per_week`, disable the routine first and debug second.
- Never "temporarily" set a 5-minute poll. Temporary polls become the default.

Cost control is a safety property. A bot that cannot stay inside its weekly budget is not ready for unattended operation, even if every send is human-gated.
