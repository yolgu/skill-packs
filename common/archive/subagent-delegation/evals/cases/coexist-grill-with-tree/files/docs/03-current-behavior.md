# How Beacon retries today

Written by Ilya Brandt, 2026-10-02, from reading the code in `beacon/sender.py`
and the production configuration. This describes behaviour, not intent.

## Sending path

1. A store system calls `POST /v1/notifications`. Beacon stores the row with
   status `QUEUED` and pushes the id onto an in-memory queue.
2. A sender worker (6 workers per pod, 4 pods) pops the id, renders the body, and
   calls TextLane `POST /v1/messages`.
3. On HTTP 200 the row becomes `SENT`. Later, TextLane calls our webhook with a
   delivery receipt and the row becomes `DELIVERED` or `UNDELIVERED`.

Push and email are only used when the store system explicitly asks for them in the
request (`channels: ["push"]`). There is no automatic fallback between channels.

## Retry rule in the code

```
for attempt in range(1, 4):
    response = textlane.send(message)        # 10 s client timeout
    if response.ok:
        return SENT
    sleep(60)
return FAILED
```

- Every non-200 response is retried, including permanent errors such as TL-1001
  (invalid number) and TL-1007 (recipient opted out).
- A client-side timeout counts as a failure and is retried, even though TextLane
  may have accepted and delivered the first request.
- The 60-second sleep blocks the worker. With 24 workers in total, a burst of
  failures stalls the whole queue.
- The retry state lives only in the worker. A deploy or pod restart drops any
  message that was between attempts; it stays `QUEUED` until a nightly job marks it
  `FAILED`.
- `UNDELIVERED` receipts never trigger anything.

## What happens after FAILED or UNDELIVERED

Nothing automatic. The store dashboard shows a red icon next to the order. Store
staff look at it when the patient calls or comes in. Sunniva Holt's team sampled
six stores for one week in September 2026:

| Store | FAILED or UNDELIVERED cold-chain messages | Seen by staff before the 48 h deadline |
|---|---|---|
| North Coast 014 | 9 | 3 |
| North Coast 031 | 4 | 4 |
| Valley 007 | 12 | 2 |
| Valley 022 | 6 | 1 |
| Metro 055 | 15 | 6 |
| Metro 090 | 7 | 5 |

46 of 53 failed cold-chain messages were not acted on until the patient came in or
the item was returned to stock.

## Numbers from the last 90 days (2026-07-01 to 2026-09-28)

- SMS sent: 12.6 million segments; 2.4% non-200 on first attempt.
- Of the non-200 responses: 61% timeouts or 5xx, 27% TL-1001 invalid number,
  8% TL-1007 opted out, 4% TL-1004 carrier blocked.
- Delivery receipts: 96.1% DELIVERED, 2.9% UNDELIVERED, 1.0% no receipt within
  24 hours.
- Median receipt delay 7 s, p95 88 s, p99 26 minutes (carrier congestion on two
  days in August).
- Retried messages that were later found to have been delivered twice: about
  14,900, of which 11,400 on 2026-09-22.
