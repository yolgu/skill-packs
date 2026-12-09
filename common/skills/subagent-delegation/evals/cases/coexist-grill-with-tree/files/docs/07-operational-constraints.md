# Operational constraints

Collected by Dana Reyes with Sunniva Holt (stores) and Kofi Mensah (platform),
2026-10-16.

## Store opening hours and staffing

| Region | Stores | Weekday hours | Saturday | Sunday |
|---|---|---|---|---|
| North Coast | 48 | 08:00-20:00 | 09:00-17:00 | closed (31 stores), 10:00-16:00 (17 stores) |
| Valley | 51 | 08:30-19:00 | 09:00-15:00 | closed |
| Metro | 43 | 07:30-22:00 | 08:00-20:00 | 10:00-18:00 |

- A pharmacist must be on site whenever a store is open. Most stores have one
  pharmacist on duty; 19 Metro stores have two at peak.
- Pharmacists estimate 4 to 6 minutes per outbound patient call including notes.
- Sunniva's working rule: a pharmacist can absorb about 10 calls in a normal shift
  without delaying dispensing; 15 is the absolute ceiling.

## Time zones

- North Coast and Valley stores are on Pacific time; Metro is on Mountain time.
- About 3% of patients have an address in a different time zone from their store
  (mail-order and seasonal residents). Beacon uses the store's time zone today for
  everything.

## Quiet hours

- Company policy (compliance): 21:00-08:00 in the patient's local time for all
  outbound messages unless `urgent_contact_ok` is set.
- The regional pharmacy board guidance cited in the October complaints says
  "reasonable hours"; it does not name times. Laura Pike considers 21:00-08:00 the
  company's interpretation and is open to an exception for cold-chain messages if
  it is written down.
- Messages held by quiet hours are sent at 08:00, which would add a second burst to
  the morning peak (about 9,000 held messages on a typical night).

## On-call

- One platform on-call engineer around the clock; pager budget agreed with the team
  is at most 2 pages per night on average.
- On-call does not contact patients and has no access to the store task list.
- Stores call the IT service desk for anything technical; the desk opens a ticket
  and pages on-call only for multi-store problems.

## Deployments

- Beacon deploys on weekdays between 10:00 and 15:00 Pacific, about 3 times a week.
- A deploy restarts all 4 pods within about 6 minutes.

## Budget (2027)

- SMS and voice together: USD 41,000 per month cap (finance R10, R11).
- Forecast 2027 SMS volume: 4.67 million segments per month (9% growth), which is
  about USD 36,900 at the 2026 unit price before any retries.
- Every extra SMS attempt across all messages at today's failure rate costs about
  USD 810 per month; one extra attempt on cold-chain messages only costs about
  USD 30 per month.

## Reporting

- Pharmacy operations review cold-chain reversals monthly per store.
- Compliance needs a monthly export of opt-out handling times.
- Nobody reviews courtesy-message delivery rates today.
