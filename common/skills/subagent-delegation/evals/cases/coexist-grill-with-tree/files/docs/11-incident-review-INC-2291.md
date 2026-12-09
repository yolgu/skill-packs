# Incident review: INC-2291 duplicate SMS during TextLane outage

Date of incident: 2026-09-22, 09:41-10:28 Pacific
Review written by Kofi Mensah, 2026-09-26. Blameless format.

## Summary

TextLane's API slowed down and then failed partially for 47 minutes. Beacon's
sender workers hit their 10-second client timeout on many calls that TextLane had
in fact accepted, and retried them up to three times. Patients received the same
message two, three, or four times. About 11,400 duplicate SMS were delivered, and
the morning queue fell about 70 minutes behind.

## Timeline (Pacific)

- 09:30 Morning fill batch starts; queue at 31,000.
- 09:41 TextLane p50 latency rises from 0.3 s to 8 s. First client timeouts.
- 09:44 Timeouts exceed 30% of calls. Each timed-out message is retried after a
  blocking 60-second sleep; all 24 workers are soon sleeping.
- 09:52 TextLane status page changes to "degraded" (11 minutes after our first
  timeouts).
- 09:58 First store calls the IT service desk: a patient complained of four texts.
- 10:06 On-call paged by the service desk.
- 10:15 On-call scales sender pods from 4 to 8, which doubles retry pressure.
- 10:28 TextLane recovers. Queue drains by 11:40.

## Impact

- About 11,400 duplicate SMS delivered (about 7,900 patients).
- 212 STOP replies that day, against a usual 40. Those patients are now opted out
  of SMS for every message type, including cold chain.
- 38 cold-chain messages were delayed beyond 2 hours; 4 of those items were later
  returned to stock.
- SMS cost for the day was about USD 95 above normal.

## Contributing factors

1. A client timeout is treated as a failure, but the provider often accepted the
   message.
2. The provider API we use (v1) has no idempotency key.
3. Retries block workers, so slow responses stall the queue.
4. No detection of provider failure; on-call learned from a store.
5. Scaling up during a provider outage increased load on the provider.

## What went well

- The receipts webhook kept working, so we could later count the duplicates.
- Store staff explained the duplicates to patients at the counter.

## Follow-ups (owners and status as of 2026-11-05)

| # | Action | Owner | Status |
|---|---|---|---|
| 1 | Stop retrying client timeouts until v2 is in place | Ilya | waiting on policy |
| 2 | Plan TextLane v2 migration | Ilya | estimated, not scheduled |
| 3 | Error-rate alert for TextLane | Kofi | draft alert in staging |
| 4 | Non-blocking retries | Ilya | waiting on policy |
| 5 | Re-consent path for the 212 patients who sent STOP | Laura | not started |

## Open question raised by this review

The 212 patients who opted out after the incident will now get no cold-chain SMS.
Compliance says the opt-out stands. Pharmacy operations want those patients to be
reachable some other way; see open question Q8.
