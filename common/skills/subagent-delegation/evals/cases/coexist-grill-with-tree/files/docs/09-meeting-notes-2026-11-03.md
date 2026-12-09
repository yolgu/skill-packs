# Meeting notes: retry and escalation follow-up

Date: 2026-11-03, 10:00-11:00
Present: Dana Reyes (chair), Ilya Brandt, Kofi Mensah, Sunniva Holt, Laura Pike
Absent: Jun Ota (sent numbers by email)
Notes: Dana Reyes

## Follow-ups from 2026-10-14

- PICKUP_EXPIRING history (Dana): of 21,300 day-14 returns in Q3, 2,870 (13.5%) had
  a READY_FOR_PICKUP message that ended FAILED or UNDELIVERED. Of those, 1,940 also
  had a failed PICKUP_EXPIRING message.
- Idempotency (Ilya): TextLane v2 keys solve duplicates for retries within 24 hours.
  A retry held overnight by quiet hours stays inside 24 hours in every case we
  could construct, except a cold-chain message created on a Saturday evening at a
  Valley store and held until Monday. Ilya prefers to migrate to v2 before any new
  retry logic ships; Kofi would rather ship the retry table first and migrate in
  January.
- Quiet hours (Laura): compliance accepts sending COLD_CHAIN_DEADLINE and
  PHARMACIST_CALLBACK during quiet hours only to patients with
  `urgent_contact_ok`. For everyone else these wait until 08:00. Laura will not
  sign off on a blanket cold-chain exception.
- Store capacity (Sunniva): based on a two-week manual trial in four stores, a
  store can work about 8 escalation tasks per day without overtime; Metro stores
  with two pharmacists about 14.

## New points

- Kofi showed that on 2026-09-22 the timeouts started 11 minutes before TextLane's
  status page changed. A breaker based on our own error rate would have tripped
  after about 90 seconds.
- Sunniva raised patients with two cold-chain items on the same day: they should
  get one call, not two. Ilya: that is a grouping rule for tasks, not for messages.
- Laura asked whether a wrong-number outcome from a pharmacist call should mark the
  SMS address as invalid. Ilya: yes, but who owns the patient record? Beacon only
  copies it. Not resolved.
- Jun's email: voice for cold chain only would cost about USD 1,100 per month if
  20% of cold-chain messages fall back to voice. He is fine with that. Voice for
  callbacks too adds about USD 300.

## Still disagreed

1. Whether "reached" for cold chain means carrier delivery or acknowledgement.
2. Whether the cold-chain escalation window is 2 hours or 6 hours, and whether it
   counts store opening hours only.
3. Whether to migrate to TextLane v2 before or after the new retry logic.
4. Whether stores may shorten the schedule (Sunniva) or not (Laura).
5. Whether courtesy messages get any retries.

## Next step

Dana: run a structured decision interview over the open points and write the
result down as one decision document, so the next meeting decides instead of
re-arguing.
