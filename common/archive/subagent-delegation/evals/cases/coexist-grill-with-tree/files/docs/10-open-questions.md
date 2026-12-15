# Open questions

Maintained by Dana Reyes. Last updated 2026-11-05. Each item names who raised it.

## Retry rules

- Q1. Which error outcomes are retried at all (timeouts, 5xx, 429, TL-1004)?
  (Ilya)
- Q2. One schedule per message type, or one schedule for all types with a
  different number of attempts? (Ilya, Laura)
- Q3. May a store shorten the schedule for its own patients? (Sunniva; Laura
  against)
- Q4. Do courtesy messages get retries, and if so how many? (Jun, Sunniva)
- Q5. What does Beacon do with a client timeout before TextLane v2 is in place:
  wait for the receipt, or retry and accept a duplicate risk? (Ilya)

## Channel fallback

- Q6. Order of channels per message type. Is push first acceptable when it gives no
  receipt? (Dana, Sunniva)
- Q7. When is automated voice used, and with which script? (Jun, Laura)
- Q8. After an opt-out on SMS, may Beacon fall back to push or email for cold chain?
  (Laura)

## What counts as reached

- Q9. Carrier delivery, acknowledgement, or different per type? (Sunniva, Ilya)
- Q10. Which acknowledgement sources count: SMS reply, app open, counter pickup,
  staff call? (Sunniva)

## Escalation

- Q11. Window for cold chain: 2 h or 6 h, in opening hours or wall-clock? (Sunniva)
- Q12. What happens when the window ends after the store closes? (Sunniva)
- Q13. One task per notification, or one per patient per day? (Sunniva, Ilya)
- Q14. What happens when a store is over its capacity (about 8 per day, 14 in
  two-pharmacist Metro stores)? (Sunniva)
- Q15. Who pages on-call, and on what signal? (Kofi)

## Delivery and duplicates

- Q16. Migrate to TextLane v2 before or after new retry logic? (Ilya, Kofi)
- Q17. Where do pending retries live: a table or the broker? (Kofi)
- Q18. Does `dedupe_key` on create return 409 or 200? (Ilya)

## Data ownership

- Q19. Who corrects a wrong phone number found by a pharmacist call? (Laura)
- Q20. Keep `notification.status` or derive it from attempts? (Ilya)
- Q21. How is the 2-year audit retention met when partitions are dropped at 25
  months? (Laura)

## Quiet hours and time zones

- Q22. Use the patient's time zone or the store's? (Laura)
- Q23. How to avoid the 08:00 burst of held messages? (Kofi)
