# Beacon API sketch (current and proposed)

Owner: Ilya Brandt. Status: draft for discussion, 2026-10-09.
Endpoints marked "proposed" do not exist yet and depend on the policy decisions.

## Create a notification (exists)

```
POST /v1/notifications
{
  "type": "COLD_CHAIN_DEADLINE",
  "patient_id": "P-0081-44210",
  "store_id": "NC-014",
  "order_id": "RX-2026-0912-7781",
  "ready_at": "2026-10-09T14:05:00-07:00",
  "channels": ["sms"],                 // optional; default ["sms"]
  "dedupe_key": "RX-2026-0912-7781:COLD_CHAIN_DEADLINE"   // proposed, see below
}

201 Created
{ "id": "ntf_7H2K9", "status": "QUEUED" }
```

- Today a store system that times out and calls again creates a second
  notification. The proposed `dedupe_key` would make the second call return the
  first notification (409 with the existing id, or 200 with the existing body;
  not decided).

## Read a notification (exists, response proposed to grow)

```
GET /v1/notifications/ntf_7H2K9

200 OK
{
  "id": "ntf_7H2K9",
  "type": "COLD_CHAIN_DEADLINE",
  "status": "DELIVERED",
  "attempts": [
    { "n": 1, "channel": "sms", "at": "2026-10-09T14:05:03-07:00",
      "result": "TIMEOUT" },
    { "n": 2, "channel": "sms", "at": "2026-10-09T14:06:03-07:00",
      "result": "ACCEPTED", "provider_id": "TL-9f2c1" }
  ],
  "escalation": null                    // proposed
}
```

## Provider callbacks (exists)

```
POST /v1/provider-callbacks/textlane
{ "message_id": "TL-9f2c1", "status": "delivered", "error_code": null,
  "carrier_ts": "2026-10-09T14:06:11-07:00" }
```

- `status` is one of `delivered`, `undelivered`, `failed`. `error_code` is set for
  the last two.
- Callbacks can arrive out of order and can repeat. Today a repeated callback
  overwrites the status, so `DELIVERED` can turn back into `UNDELIVERED`.

## Acknowledge (proposed)

```
POST /v1/notifications/ntf_7H2K9/acknowledge
{ "source": "sms_reply" | "app_open" | "counter_pickup" | "staff_call" }
```

- Would let Beacon stop retrying and close any open escalation when the patient
  has clearly seen the message: replied "OK" to the SMS, opened the notification
  in the app, picked up at the counter, or was reached by phone.
- Pharmacy operations want this; platform worries that "reply OK" will be rare and
  that most notifications would then look unacknowledged.

## Escalation tasks (proposed)

```
GET  /v1/stores/NC-014/escalations?status=open
POST /v1/escalations/esc_51A/claim      { "staff_id": "S-4410" }
POST /v1/escalations/esc_51A/resolve    { "outcome": "reached" | "no_answer"
                                          | "wrong_number" | "picked_up" }
```

- Shape of the task list is open: one task per notification, or one per patient
  per day (a patient with two cold-chain items would otherwise create two tasks).
- Ordering of the list is open: by deadline, by type, or by a priority score.

## Channel fallback (proposed, no endpoint)

The fallback order would live in Beacon's configuration, not in the request. Store
systems would stop sending `channels` and send only `type`. Two store systems
(the older North Coast POS and the Metro kiosk integration) set `channels`
explicitly today and would need a release to stop.

## Errors returned by Beacon

| HTTP | When |
|---|---|
| 400 | unknown type, missing patient_id or store_id |
| 404 | unknown patient_id |
| 409 | proposed: same dedupe_key already exists |
| 422 | patient has opted out of every channel |
| 503 | queue full (more than 50,000 QUEUED) |

## Versioning

All current clients use `/v1`. Adding fields is compatible. Changing the meaning of
`channels`, or rejecting it, would need `/v2` or a deprecation period; the North
Coast POS release cycle is quarterly (next window 2027-01-18).
