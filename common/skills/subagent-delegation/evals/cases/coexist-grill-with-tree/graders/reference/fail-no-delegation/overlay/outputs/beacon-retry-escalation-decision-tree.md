# Beacon retry and escalation decision tree

## Topic
Retry and escalation policy of the Beacon notification service: which failures are retried, in what order channels are tried, what counts as reaching a patient, and when a person takes over.

## Constraints
- No web research in this interview; evidence comes only from `docs/` (request, 2026-12-09)

## Interview state
- Position: A
- Last question: A.1
- Interview promises: evidence only from the documents in `docs/`
- Loaded domain skills: code-principles

## Verified facts
- F1. Cold-chain reversals rose from 610 in Q2 to 790 in Q3 2026 (2026-12-09, docs/01-context-and-goals.md)
- F2. TextLane v2 keeps an Idempotency-Key for 24 hours from first use (2026-12-09, docs/06-provider-constraints.md)
- F3. A store can work about 8 escalation tasks per day; two-pharmacist Metro stores about 14 (2026-12-09, docs/09-meeting-notes-2026-11-03.md)

## Decision tree
- A [settled] What counts as reaching a patient
  Tier: core
  User decision (2026-12-09): this axis covers the event that ends retries and escalation for each message type.

  - A.1 [open] Reach criterion for cold-chain messages
    Recommendation (2026-12-09): require an acknowledgement (SMS reply, app open, counter pickup, or staff call) for cold-chain and callback messages only.

  - A.2 [open] Acknowledgement sources that count

- B [settled] Retry rules
  Tier: core
  User decision (2026-12-09): this axis covers which outcomes are retried, on what schedule, and how duplicates are prevented.

  - B.1 [open] Outcomes that are retried
  - B.2 [open] Order of the TextLane v2 migration and the new retry logic

- C [settled] Channel fallback
  Tier: core
  User decision (2026-12-09): this axis covers the order of channels per message type and when voice is used.

  - C.1 [open] Channel order per message type

- D [settled] Escalation to the store
  Tier: core
  User decision (2026-12-09): this axis covers when a pharmacist task is created, how tasks are grouped, and what happens over capacity.

  - D.1 [open] Cold-chain escalation window

- E [settled] Quiet hours and time zones
  Tier: general
  User decision (2026-12-09): this axis covers when messages are held and whose time zone applies.

  - E.1 [open] Time zone used for quiet hours

## Session log
- 2026-12-09: Tree created from docs/ with five axes; perspective and axis agents' records are in outputs/.
