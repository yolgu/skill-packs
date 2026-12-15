# Beacon: context and goals for the retry and escalation policy

Owner: Dana Reyes (product manager, patient messaging)
Last updated: 2026-11-04

## What Beacon is

Beacon is the notification service of Quillmoor Pharmacy Group. It tells patients
when a prescription is ready, when a refill is due, and when a medicine that must
stay refrigerated has to be picked up soon. It serves 142 stores in three regions
(North Coast, Valley, Metro) from one deployment.

Beacon was built in 2023 as a thin wrapper around one SMS provider. It has grown
into the only path by which stores reach patients outside the counter, and it now
needs a real policy for what happens when a message does not get through.

## Message types and daily volume

Average over September and October 2026, all stores:

| Type | Share | Per day | Deadline that matters |
|---|---|---|---|
| READY_FOR_PICKUP | 68% | ~122,000 | none (courtesy) |
| REFILL_DUE | 24% | ~43,000 | none (courtesy) |
| PICKUP_EXPIRING | 4% | ~7,200 | day 14 return-to-stock |
| COLD_CHAIN_DEADLINE | 3% | ~5,400 | 48 h after ready |
| PHARMACIST_CALLBACK | 1% | ~1,800 | same business day |

Total: about 180,000 notifications per day, peaking between 10:00 and 13:00
local time when the morning fill batch completes.

- PICKUP_EXPIRING is sent on day 10 after the order became ready. On day 14 the
  store returns unclaimed items to stock and the insurer claim is reversed.
- COLD_CHAIN_DEADLINE covers insulin, several biologics, and some vaccines. If the
  patient has not picked up within 48 hours of the ready time, the store must move
  the item back to the audited fridge stock and record the cold-chain excursion
  check. Each such reversal costs the store about 25 minutes of pharmacist time.
- PHARMACIST_CALLBACK is created when a pharmacist needs to speak to the patient
  (interaction warning, dose change, prior authorization). It is the only type
  where the patient is expected to act the same day.

## Channels we have

- SMS through TextLane. Every patient with a mobile number on file can receive it.
  This is the primary channel today and the only one with automatic retries.
- Push notifications through the Quillmoor app (vendor: Pushwell). About 41% of
  active patients have the app installed and push enabled. Among patients aged 70
  and over it is 12%.
- Email through Mailcart. 77% of patients have a verified address. Open rates are
  low (about 18% within 24 hours).
- Voice. Today only by store staff from the store phone. TextLane also offers an
  automated voice call product that we have not enabled.

## Why this is coming up now

1. Incident INC-2291 on 2026-09-22 sent about 11,400 duplicate SMS in one morning
   (see the incident review).
2. Cold-chain reversals rose from 610 in Q2 to 790 in Q3 2026. The pharmacy
   operations team believes at least a third of them were patients who never
   received the message.
3. Compliance asked for a written rule on quiet hours after two complaints to the
   regional pharmacy board in October.
4. The SMS budget for 2027 is fixed at the 2026 level while volume is forecast to
   grow 9%.

## Goals for this work

- G1. A cold-chain or callback message either reaches the patient or becomes a
  task for a person, within a bounded time.
- G2. No patient receives the same message twice because of our retries.
- G3. Courtesy messages never cost more to retry than they are worth.
- G4. Store staff can see, per patient, what was sent, when, through which channel,
  and what happened.
- G5. The policy is written down once and the code follows it, so that store
  managers, on-call engineers, and compliance read the same rule.

## Out of scope

- Changing the content or wording of messages.
- Adding new message types.
- Replacing TextLane as the SMS provider (the contract runs to 2028-06-30).
- Patient-facing preference screens beyond what already exists (opt-out per
  channel).
