# Beacon data model

Database: PostgreSQL 16, one primary and one replica, owned by the platform team.
Tables marked "proposed" do not exist yet.

## notification (exists)

| Column | Type | Notes |
|---|---|---|
| id | text PK | `ntf_` + base32 |
| type | text | READY_FOR_PICKUP, REFILL_DUE, PICKUP_EXPIRING, COLD_CHAIN_DEADLINE, PHARMACIST_CALLBACK |
| patient_id | text | |
| store_id | text | |
| order_id | text | nullable for PHARMACIST_CALLBACK |
| ready_at | timestamptz | |
| status | text | QUEUED, SENT, DELIVERED, UNDELIVERED, FAILED |
| channels | text[] | as requested by the store system |
| created_at | timestamptz | |
| updated_at | timestamptz | |

About 65 million rows; partitioned by month on `created_at`; partitions older than
25 months are dropped.

Proposed changes:
- add `dedupe_key text`, unique where not null;
- add `acknowledged_at timestamptz` and `acknowledged_by text`;
- replace the single `status` with a status derived from attempts and escalation,
  or keep it and define which event wins. Not decided.

## delivery_attempt (exists, written only since 2026-03)

| Column | Type | Notes |
|---|---|---|
| id | bigserial PK | |
| notification_id | text FK | |
| n | int | 1-based attempt number |
| channel | text | sms, push, email |
| requested_at | timestamptz | |
| provider_message_id | text | nullable when the call failed before acceptance |
| result | text | ACCEPTED, TIMEOUT, REJECTED |
| provider_error | text | e.g. TL-1001 |
| receipt_status | text | delivered, undelivered, failed, null |
| receipt_at | timestamptz | |

Retention requirement is 2 years (compliance R8). The table follows the
notification partitions, so it is kept 25 months today.

## recipient_channel (exists)

| Column | Type | Notes |
|---|---|---|
| patient_id | text | |
| channel | text | sms, push, email |
| address | text | phone in E.164, device token, or email |
| verified | bool | |
| opted_out_at | timestamptz | null when active |
| urgent_contact_ok | bool | copied nightly from the patient record |

- `urgent_contact_ok` is copied by a nightly job, so a consent given today counts
  only from tomorrow.
- Phone numbers are not checked for being mobile. About 6% of SMS addresses are
  landlines; these produce TL-1001 or silent non-delivery.

## escalation_task (proposed)

| Column | Type | Notes |
|---|---|---|
| id | text PK | `esc_` + base32 |
| store_id | text | |
| patient_id | text | |
| notification_ids | text[] | one or many, depending on the grouping decision |
| reason | text | UNREACHED, OPTED_OUT_ALL, WRONG_NUMBER, DEADLINE_NEAR |
| due_at | timestamptz | |
| status | text | open, claimed, resolved |
| claimed_by | text | |
| outcome | text | reached, no_answer, wrong_number, picked_up |
| created_at | timestamptz | |

## scheduled_retry (proposed)

Needed if retries are to survive deploys (platform R16).

| Column | Type | Notes |
|---|---|---|
| notification_id | text | |
| next_attempt_at | timestamptz | indexed |
| attempt_n | int | |
| channel | text | |
| lease_until | timestamptz | for at-most-one worker |

Alternative raised by Kofi Mensah: use the existing message broker's delayed
delivery instead of a table. The broker supports delays up to 15 minutes only,
which rules it out for anything that waits through quiet hours.
