"""Which cached catalog entries a product change makes obsolete."""

import logging

from stockroom.cache import TTLCache
from stockroom.catalog import CacheSettings, listing_key, product_key, summary_key
from stockroom.models import Product

_log: logging.Logger = logging.getLogger("stockroom.invalidation")


class CatalogInvalidator:
    def __init__(self, cache: TTLCache, settings: CacheSettings) -> None:
        self._cache: TTLCache = cache
        self._settings: CacheSettings = settings

    def product_changed(self, before: Product, after: Product) -> None:
        """Drop everything derived from the product, in both its old and new category."""
        categories: list[str] = sorted({before.category, after.category})
        _log.debug("product %s changed; categories %s", after.sku, ",".join(categories))
        # Prime the entry with the row we just wrote rather than leaving the key cold,
        # so the next storefront read does not go back to the read connection for it.
        self._cache.put(product_key(after.sku), after, self._settings.product_ttl_seconds)
        for category in categories:
            self._cache.evict(listing_key(category))
            self._cache.evict(summary_key(category))
