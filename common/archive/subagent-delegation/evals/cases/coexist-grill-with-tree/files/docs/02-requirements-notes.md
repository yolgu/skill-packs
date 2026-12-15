# Requirements notes: retry and escalation

Collected by Dana Reyes from interviews with pharmacy operations, compliance,
finance, and the platform team, 2026-10-06 to 2026-10-20. These are the inputs as
people stated them. Several conflict; the conflicts are listed at the end.

## From pharmacy operations (Sunniva Holt, head of pharmacy operations)

- R1. Every COLD_CHAIN_DEADLINE message must either reach the patient or create an
  escalation task for the store pharmacist within 6 hours of the ready time,
  counting only store opening hours.
- R2. A PHARMACIST_CALLBACK that has not reached the patient within 2 hours must
  show up on the pharmacist's task list. The pharmacist then phones the patient.
- R3. Escalation tasks must name the patient, the item, the deadline, every
  attempt made so far, and the best phone number. Pharmacists should not need to
  open a second screen.
- R4. Stores must not be flooded. A store with more than 15 open escalation tasks
  at once cannot work them; Sunniva asked for a cap or a priority order.
- R5. "Reached" should mean the patient saw it, not that a phone company accepted
  it. (Sunniva's words: "Delivered to the handset is not the same as read.")

## From compliance (Laura Pike, privacy and compliance lead)

- R6. Quiet hours: no messages between 21:00 and 08:00 in the patient's local time
  zone, unless the patient has given urgent-contact consent. Urgent-contact consent
  exists as a flag on the patient record (`urgent_contact_ok`) and is set for 23%
  of patients.
- R7. An opt-out on a channel (STOP reply for SMS, unsubscribe for email, disabled
  push) must be honoured within 10 minutes and never retried around. Falling back
  to another channel after an opt-out is allowed only if the patient has not opted
  out of that channel too.
- R8. Every attempt, including failed ones and their provider error codes, must be
  kept for 2 years for audit.
- R9. Message bodies may not contain the drug name. The body already complies; this
  constrains any fallback channel that would need a different body (for example
  automated voice reading the item name aloud).

## From finance (Jun Ota, finance partner for digital)

- R10. SMS spend may not exceed USD 41,000 per month in 2027. Current run rate is
  USD 33,800 per month at about 4.28 million SMS segments.
- R11. Automated voice calls cost USD 0.09 per started minute. Finance will accept
  voice only for cold-chain and callback messages.
- R12. Retries of courtesy messages (READY_FOR_PICKUP, REFILL_DUE) should be the
  first thing cut if the budget is tight.

## From the platform team (Ilya Brandt, backend lead; Kofi Mensah, SRE)

- R13. Retries must be safe to repeat: a retry may never produce a second message
  that the patient sees, even when the provider timed out but actually delivered.
- R14. When TextLane is down, Beacon must not hammer it. During INC-2291 we sent
  about 3.1 retries per message into a provider that was already failing.
- R15. On-call must be paged when a provider is failing, not when a single patient
  is unreachable. Unreachable patients are a store matter.
- R16. Any delay we add must survive a deploy. Today retries live in process memory
  and are lost on restart.

## Known conflicts between the requirements above

- R1 (6 h, opening hours) against R2 (2 h) and against Sunniva's later remark in the
  2026-10-14 meeting that 6 hours is too long for insulin pickups late in the day.
- R5 (seen by the patient) against what we can observe: SMS gives a carrier
  delivery receipt only; push gives an open event only when the app is opened;
  email gives an open pixel that many clients block.
- R6 (quiet hours) against R1 when a cold-chain item becomes ready at 20:30.
- R10 and R11 against any policy that falls back to voice early.
- R4 (store cap) against R1 and R2: if a store is over its cap, which tasks wait?
- R13 against R16: making retries survive restarts makes duplicate sends more
  likely unless the provider call is idempotent.
