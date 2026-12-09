# Patch 1: flush the catalog cache after a supplier price list import

Date: 2026-12-08, late morning
Change: `stockroom/pricing.py`, `PriceListImporter.apply` clears the cache after the import

## Symptom

Support reported that after this month's supplier price list went in, the cast iron
teapot (POT-001) kept showing 54.00 on the product page although the import had
set it to 59.00. Restarting the web process fixed it, which already pointed at the
in-process cache.

`test_storefront_read_during_price_change` started failing the same morning
(`logs/2026-12-08_0940_unittest.txt`, `AssertionError: 1200 != 1350`).

## Reproduction

Replayed the morning's recorded traffic against a copy of the database
(`logs/2026-12-08_1002_replay.log`). Phase 5 is the supplier price list.

* 10:02:40.200 `commit tx#5`, `price list supplier-2026-12: 3 changed, 1 unchanged`
* 10:02:40.600 `audit MISMATCH product:POT-001 served price_cents=5400 ... committed price_cents=5900`
* 10:03:45.200 same mismatch again, more than a minute later

So the import commits fine (the audit connection sees 5900) but the catalog keeps
serving the old row from the cache.

## Hypothesis

The importer is the only writer that changes many products in a single long
transaction, and it reads each product (`inventory.product`) before writing it.
Per-row invalidation does run (`evict product:POT-001` at 10:02:38.300), but with
several rows touching the same categories the per-row evictions are evidently not
enough to keep the cache consistent across a bulk change. A bulk operation should
just start from a clean cache.

## Fix

After the import transaction completes, clear the whole catalog cache. Price list
imports run a few times a month, so the cost of a cold cache afterwards is
negligible.

## Result

Re-ran phase 5 of the replay locally: POT-001 is served at 5900 right after the
import, no mismatch. Confirmed again in the afternoon replay
(`logs/2026-12-08_1620_replay.log`, 16:20:34.200 `clear 6 entries`, then
16:20:34.600 `loaded product:POT-001 price_cents=5900`).

The unit test still fails, but it does not go through the importer, so that is a
separate issue: the manual price change path (phase 3, TEA-001) is still showing
the old price. Next: look at how long entries live.
