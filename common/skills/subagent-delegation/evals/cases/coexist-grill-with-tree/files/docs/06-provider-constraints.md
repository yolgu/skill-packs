# Provider constraints

Compiled by Kofi Mensah from the provider contracts and support answers,
2026-10-12. Quotes from support tickets are marked.

## TextLane (SMS and automated voice)

Contract: 2025-07-01 to 2028-06-30. Committed minimum: USD 300,000 per year.

### Sending limits

- 30 messages per second per account; bursts above this get HTTP 429 with a
  `Retry-After` header in seconds.
- Our morning peak is about 22 messages per second, so retries during the peak
  push us into 429 quickly.

### API versions

- v1 `POST /v1/messages` (what we use): no idempotency support.
- v2 `POST /v2/messages`: accepts an `Idempotency-Key` header. A repeated key
  within 24 hours returns the original message id and does not send again.
  Support ticket TL-55821: "The key is kept for 24 hours from first use. After
  that the same key sends a new message."
- v1 is supported until 2027-12-31. Migration to v2 is estimated at two weeks of
  backend work; the webhook payload is the same.

### Error codes

| Code | Meaning | Retrying helps? |
|---|---|---|
| TL-1001 | invalid or non-mobile number | no |
| TL-1004 | carrier blocked (spam filter) | sometimes, after hours |
| TL-1007 | recipient opted out (STOP) | no, and retrying breaks compliance R7 |
| TL-2003 | account throttled (429) | yes, after `Retry-After` |
| TL-5000 | internal error (500/503) | yes |
| (none) | client timeout | unknown: the message may have been sent |

### Delivery receipts

- Arrive at our webhook; p95 88 s in our data, but up to 30 minutes during carrier
  congestion and occasionally never (1.0% of messages).
- Support ticket TL-56104: "A delivered receipt means the carrier handed the
  message to the handset. It says nothing about whether it was read."

### Automated voice

- USD 0.09 per started minute; a typical 25-second message costs one minute.
- Text-to-speech reads a fixed script; we can choose the script per message type.
- Calls show the store's number as caller id only if the store number is verified
  with TextLane; 38 of 142 stores are verified today.
- Same 30 per second limit, shared with SMS.

## Pushwell (push)

- No rate limit that matters at our volume.
- Delivery receipts are not available. An `opened` event arrives when the patient
  taps the notification, typically within hours, often never.
- Device tokens expire; about 4% of tokens per month return `unregistered`, which
  must remove the token.

## Mailcart (email)

- Accepts up to 100 per second.
- Bounces arrive within minutes (hard) or after up to 72 hours (soft).
- Open tracking by pixel; Kofi estimates that 40% of opens are not reported
  because the client blocks images.

## Cost per message (2026 contract prices)

| Channel | Unit cost |
|---|---|
| SMS (one segment) | USD 0.0079 |
| Automated voice | USD 0.09 per started minute |
| Push | about USD 0.00004 |
| Email | about USD 0.0003 |

## What happens when a provider is down

- TextLane had 4 partial outages in 2026 (longest 47 minutes, on 2026-09-22).
  Status page updates lag the real outage by 10 to 20 minutes.
- Pushwell had 1 outage (2 hours, 2026-05-02).
- We have no automatic way to detect a provider outage today; on-call learns
  about it from store complaints.
