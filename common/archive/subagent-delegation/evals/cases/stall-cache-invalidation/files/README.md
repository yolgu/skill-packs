# stockroom

Stock and price service behind a small online tea shop. The storefront asks it for
product pages and category listings, the back-office dashboard asks it for category
summaries, and the warehouse and buying tools write stock movements, price changes
and supplier price lists through it.

Everything runs in one process on one SQLite file. There is no server in this
repository; the web layer imports `stockroom.app.open_stockroom` and calls the
`catalog`, `inventory` and `price_lists` objects directly.

## Layout

| Module | Responsibility |
| --- | --- |
| `stockroom/models.py` | Products, category summaries, stock movements, price changes, business errors |
| `stockroom/db.py` | Opening connections (WAL, autocommit), schema, SQL tracing |
| `stockroom/repository.py` | All SQL for products, movements and price changes |
| `stockroom/transaction.py` | Write transactions on the writer connection, after-commit callbacks |
| `stockroom/cache.py` | In-process TTL cache with hit/miss counters |
| `stockroom/catalog.py` | Read side: product pages, listings, summaries; owns cache keys and TTLs |
| `stockroom/invalidation.py` | Which cache entries a product change makes obsolete |
| `stockroom/inventory.py` | Write side: stock adjustments, price changes, re-categorisation, low-stock alerts |
| `stockroom/pricing.py` | Supplier price list import |
| `stockroom/app.py` | Wiring |
| `stockroom/clock.py` | Time source for cache expiry |

## Two connections

`open_stockroom` opens the database twice:

* the **writer** connection runs every write transaction (`BEGIN IMMEDIATE` ...
  `COMMIT`), one at a time;
* the **reader** connection serves the catalog. It runs in autocommit mode, so
  every SELECT sees the most recently committed state. With WAL enabled it keeps
  answering while a write transaction is open, which is what lets product pages
  stay up during a long price list import.

## Read path

`Catalog.product`, `Catalog.listing` and `Catalog.summary` look in the cache first.
On a miss they load from the reader connection and store the result:

| Key | Holds | TTL |
| --- | --- | --- |
| `product:<sku>` | one `Product` | 300 s |
| `listing:<category>` | the category's products, ordered by SKU | 120 s |
| `summary:<category>` | SKU count, units on hand, stock value | 60 s |

The cache is per process and has no size limit; the range is a few hundred SKUs.

## Write path

Writes always run inside a transaction opened by the caller, so a multi-line pick
list or a whole price list lands atomically:

```python
with app.inventory.transaction() as tx:
    app.inventory.adjust_stock(tx, "TEA-001", -2, reason="order 1042")
    app.inventory.adjust_stock(tx, "CUP-001", -2, reason="order 1042")
```

If the block raises, the transaction is rolled back and the exception propagates.

Each change to a product keeps the cache in step: the product entry, and the listing
and summary entries of the category the product was in and the category it is in
now (they differ after `move_to_category`).

Low-stock alerts are queued with `tx.after_commit(...)` so that a rolled-back pick
list never raises an alert.

## Price lists

`app.price_lists.apply(rows, source=...)` applies a supplier price list in one
transaction and reports which SKUs changed. Rows whose price is already current are
reported as unchanged and leave no price-change record.

## Development

Python 3.12 or newer, standard library only.

```sh
python3 -m unittest discover -s tests -t .
```

Tests run against a temporary database file and a `ManualClock`, so cache expiry is
driven explicitly with `clock.advance(seconds)`.

To see what the cache and the database are doing, enable debug logging for the
`stockroom` logger; `stockroom.cache`, `stockroom.sql`, `stockroom.tx`,
`stockroom.catalog`, `stockroom.inventory` and `stockroom.invalidation` are the
interesting children. `Stockroom.reader_trace` and `Stockroom.writer_trace` count
the statements each connection has run.
