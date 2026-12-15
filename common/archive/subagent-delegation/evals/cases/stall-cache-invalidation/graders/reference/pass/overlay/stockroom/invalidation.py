"""Which cached catalog entries a product change makes obsolete.

Evictions are applied only after the change has committed. Evicting earlier lets a
read on the reader connection, which still sees the committed rows, put the old
values straight back; a rollback must leave the cache untouched.
"""

import logging

from stockroom.cache import TTLCache
from stockroom.catalog import listing_key, product_key, summary_key
from stockroom.models import Product

_log: logging.Logger = logging.getLogger("stockroom.invalidation")


class CatalogInvalidator:
    def __init__(self, cache: TTLCache) -> None:
        self._cache: TTLCache = cache

    def product_changed(self, before: Product, after: Product) -> None:
        """Drop everything derived from the product, in both its old and new category."""
        categories: list[str] = sorted({before.category, after.category})
        _log.debug("product %s changed; categories %s", after.sku, ",".join(categories))
        self._cache.evict(product_key(after.sku))
        for category in categories:
            self._cache.evict(listing_key(category))
            self._cache.evict(summary_key(category))
