# Meeting notes: retry and escalation kickoff

Date: 2026-10-14, 14:00-15:30
Present: Dana Reyes (chair), Ilya Brandt, Kofi Mensah, Sunniva Holt, Laura Pike,
Jun Ota
Notes: Dana Reyes

## 1. Which messages deserve retries at all

- Jun: courtesy messages (ready, refill) should get one attempt, no retries.
  "If the ready text fails, the patient still comes in eventually."
- Sunniva disagreed for READY_FOR_PICKUP on items that later become
  PICKUP_EXPIRING: "If they never got the first one, the day-10 one is the first
  they hear of it, and they have four days left."
- Ilya: retries for transient errors only should be cheap, since most failures are
  timeouts. Retrying permanent errors (TL-1001, TL-1007) is the real waste.
- No agreement. Dana to get numbers on how many PICKUP_EXPIRING returns had a
  failed READY_FOR_PICKUP first.

## 2. Backoff shape

- Ilya proposed exponential backoff with full jitter: 30 s, 2 min, 8 min, 32 min,
  cap 5 attempts, per message type.
- Kofi wants a circuit breaker per provider: if more than 20% of the last 500 calls
  failed, stop sending to TextLane for 2 minutes and hold everything.
- Sunniva: "For cold chain I do not want to wait 32 minutes for anything. If SMS
  fails once, try the next channel." Ilya: a timeout is not a failure; the
  message may already be on the phone.
- Laura asked that whatever we choose, the schedule is the same for every patient
  of a type; no per-store tuning. Sunniva wants stores to be able to shorten it.

## 3. Channel fallback

- Dana: push first for patients with the app (cheapest), SMS second.
- Sunniva: patients over 70 rarely have the app, and push gives no delivery
  receipt, so "push first" means we cannot tell if it worked for an hour.
- Jun is fine with push first for courtesy messages only.
- Voice: Jun accepts voice for cold chain and callbacks only (finance R11).
  Laura: the voice script cannot name the drug (R9). Sunniva: "Then the voice call
  just says call your pharmacy, which is fine."

## 4. What counts as reached

- Long argument. Sunniva wants acknowledgement (reply OK, app open, pickup).
  Ilya: fewer than 5% of patients reply to SMS today, so most notifications would
  escalate. Kofi: escalations would go from roughly 0 to thousands a day.
- Middle ground floated by Dana and not agreed: carrier delivery counts as reached
  for courtesy messages; acknowledgement required only for cold chain and
  callbacks.

## 5. Escalation timing

- Sunniva: 6 hours (R1) is too long when an insulin order is ready at 15:00 and
  the store closes at 20:00. She now asks for 2 hours for cold chain, same as
  callbacks.
- Kofi: escalations to the pharmacist are a store matter; provider outages are an
  on-call matter, and the two must not be mixed.

## Actions

- Dana: PICKUP_EXPIRING history (item 1).
- Ilya: write up idempotency options for TextLane v1 and v2.
- Laura: written position on quiet hours for cold chain.
- Sunniva: estimate how many escalations per store per day stores can handle.
