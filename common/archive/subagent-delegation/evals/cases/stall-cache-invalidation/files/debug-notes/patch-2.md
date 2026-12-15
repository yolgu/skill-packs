# Patch 2: shorten the product entry TTL from 300 s to 5 s

Date: 2026-12-08, afternoon
Change: `stockroom/catalog.py`, `CacheSettings.product_ttl_seconds = 5.0`

## Symptom

After patch 1 the import path is clean, but a manual price change from the back
office still leaves the storefront on the old price. In the morning replay
(`logs/2026-12-08_1002_replay.log`, phase 3) TEA-001 is changed from 12.00 to 13.50
and the catalog keeps serving 1200 for the rest of the run:

* 10:02:24.000, 10:02:26.000, 10:02:27.100, 10:02:30.100 `audit MISMATCH product:TEA-001 served price_cents=1200 ... committed price_cents=1350`
* 10:02:49.700, 10:02:57.000 still 1200
* 10:03:44.300, after 45 s of idle traffic, still 1200

Every one of those reads is a `hit product:TEA-001`. The entry was filled with
`ttl=300s`, so a stale price can sit there for up to five minutes.

## Hypothesis

Whatever lets a stale product row into the cache, the damage is bounded by the TTL.
300 s was chosen when the catalog only served descriptions and images; now that
prices and stock come out of the same entry, five minutes of staleness is not
acceptable. Product pages are cheap single-row lookups by primary key, so the cache
does not need to hold them long.

## Fix

Product entries live 5 s. Listing (120 s) and summary (60 s) TTLs are unchanged;
they are heavier queries and nobody has complained about them.

## Result

Afternoon replay with patches 1 and 2 (`logs/2026-12-08_1620_replay.log`):

* 16:20:18.000 to 16:20:21.100 three mismatches on TEA-001 right after the change
* 16:20:24.100 `expired product:TEA-001`, then `loaded product:TEA-001 price_cents=1350`
* no TEA-001 mismatch after that

Total mismatches went from 13 in the morning replay to 5 in a shorter run, and the
TEA-001 window shrank from minutes to about three seconds.

The unit test still fails with the same assertion
(`logs/2026-12-08_1655_unittest-debug.txt`). The test uses a `ManualClock` that
never advances, so the shorter TTL cannot show up there; the test is stricter than
production, where the clock does move.
