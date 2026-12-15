"""Read side of the stockroom: product pages, category listings, dashboard summaries.

Every read goes through the cache first and falls back to the reader connection,
which only ever sees committed rows. The catalog owns the cache layout: the key
functions below are the only place cache keys are spelled out.
"""

import logging
from dataclasses import dataclass

from stockroom.cache import CacheKey, TTLCache
from stockroom.models import CategorySummary, Product
from stockroom.repository import ProductRepository

_log: logging.Logger = logging.getLogger("stockroom.catalog")


@dataclass(frozen=True)
class CacheSettings:
    product_ttl_seconds: float = 5.0  # was 300; stale prices were lingering for minutes after updates
    listing_ttl_seconds: float = 120.0
    summary_ttl_seconds: float = 60.0


def product_key(sku: str) -> CacheKey[Product]:
    return CacheKey("product", sku)


def listing_key(category: str) -> CacheKey[tuple[Product, ...]]:
    return CacheKey("listing", category)


def summary_key(category: str) -> CacheKey[CategorySummary]:
    return CacheKey("summary", category)


class Catalog:
    def __init__(self, products: ProductRepository, cache: TTLCache, settings: CacheSettings) -> None:
        self._products: ProductRepository = products
        self._cache: TTLCache = cache
        self._settings: CacheSettings = settings

    def product(self, sku: str) -> Product:
        key: CacheKey[Product] = product_key(sku)
        cached: Product | None = self._cache.get(key)
        if cached is not None:
            return cached
        product: Product = self._products.get(sku)
        _log.debug("loaded %s price_cents=%d on_hand=%d", key, product.price_cents, product.on_hand)
        self._cache.put(key, product, self._settings.product_ttl_seconds)
        return product

    def listing(self, category: str) -> tuple[Product, ...]:
        key: CacheKey[tuple[Product, ...]] = listing_key(category)
        cached: tuple[Product, ...] | None = self._cache.get(key)
        if cached is not None:
            return cached
        products: tuple[Product, ...] = self._products.in_category(category)
        _log.debug("loaded %s skus=%s", key, ",".join(product.sku for product in products) or "-")
        self._cache.put(key, products, self._settings.listing_ttl_seconds)
        return products

    def summary(self, category: str) -> CategorySummary:
        key: CacheKey[CategorySummary] = summary_key(category)
        cached: CategorySummary | None = self._cache.get(key)
        if cached is not None:
            return cached
        summary: CategorySummary = self._products.summarize_category(category)
        _log.debug(
            "loaded %s skus=%d units=%d value_cents=%d",
            key,
            summary.sku_count,
            summary.units_on_hand,
            summary.stock_value_cents,
        )
        self._cache.put(key, summary, self._settings.summary_ttl_seconds)
        return summary
