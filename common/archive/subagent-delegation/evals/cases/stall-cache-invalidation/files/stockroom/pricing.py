"""Supplier price lists.

A price list is applied in one transaction: if any row names an unknown product or
an invalid price, none of the rows are applied.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from stockroom.cache import TTLCache
from stockroom.inventory import InventoryService
from stockroom.models import Product

_log: logging.Logger = logging.getLogger("stockroom.pricing")


@dataclass(frozen=True)
class PriceListRow:
    sku: str
    price_cents: int


@dataclass(frozen=True)
class PriceListResult:
    changed: tuple[str, ...]
    unchanged: tuple[str, ...]


class PriceListImporter:
    def __init__(self, inventory: InventoryService, cache: TTLCache) -> None:
        self._inventory: InventoryService = inventory
        self._cache: TTLCache = cache

    def apply(self, rows: Sequence[PriceListRow], source: str) -> PriceListResult:
        changed: list[str] = []
        unchanged: list[str] = []
        with self._inventory.transaction() as tx:
            for row in rows:
                current: Product = self._inventory.product(tx, row.sku)
                if current.price_cents == row.price_cents:
                    unchanged.append(row.sku)
                    continue
                self._inventory.set_price(tx, row.sku, row.price_cents, source)
                changed.append(row.sku)
        _log.info("price list %s: %d changed, %d unchanged", source, len(changed), len(unchanged))
        # Flush after a bulk import: imported prices were showing up stale on the storefront.
        self._cache.clear()
        return PriceListResult(changed=tuple(changed), unchanged=tuple(unchanged))
