"""Write side of the stockroom: stock movements, price changes, re-categorisation.

Callers open a transaction and run one or more operations inside it, so a pick
list or a price list either lands completely or not at all:

    with inventory.transaction() as tx:
        inventory.adjust_stock(tx, "TEA-001", -2, reason="order 1042")
        inventory.adjust_stock(tx, "CUP-001", -2, reason="order 1042")
"""

import logging
from contextlib import AbstractContextManager
from functools import partial

from stockroom.invalidation import CatalogInvalidator
from stockroom.models import PriceChange, Product, StockMovement
from stockroom.repository import ProductRepository
from stockroom.transaction import Transaction, TransactionManager

_log: logging.Logger = logging.getLogger("stockroom.inventory")


class LowStockAlerts:
    """Reorder alerts for products that dropped to their reorder level."""

    def __init__(self) -> None:
        self.raised: list[str] = []

    def raise_for(self, product: Product) -> None:
        _log.info("low stock: %s has %d left (reorder level %d)", product.sku, product.on_hand, product.reorder_level)
        self.raised.append(product.sku)


class InventoryService:
    def __init__(
        self,
        transactions: TransactionManager,
        invalidator: CatalogInvalidator,
        alerts: LowStockAlerts,
    ) -> None:
        self._transactions: TransactionManager = transactions
        self._invalidator: CatalogInvalidator = invalidator
        self._alerts: LowStockAlerts = alerts

    def transaction(self) -> AbstractContextManager[Transaction]:
        return self._transactions.begin()

    def product(self, tx: Transaction, sku: str) -> Product:
        """The product as this transaction sees it, including its own uncommitted changes."""
        return ProductRepository(tx.connection).get(sku)

    def add_product(self, tx: Transaction, product: Product) -> None:
        products: ProductRepository = ProductRepository(tx.connection)
        products.add(product)
        _log.debug("add_product %s category=%s", product.sku, product.category)
        tx.after_commit(partial(self._invalidator.product_changed, product, product))

    def adjust_stock(self, tx: Transaction, sku: str, delta: int, reason: str) -> Product:
        products: ProductRepository = ProductRepository(tx.connection)
        before: Product = products.get(sku)
        after: Product = before.with_stock_change(delta)
        _log.debug("adjust_stock %s on_hand %d -> %d (%s)", sku, before.on_hand, after.on_hand, reason)
        self._store(tx, products, before, after)
        products.record_movement(StockMovement(sku=sku, delta=delta, reason=reason))
        if after.needs_reorder and not before.needs_reorder:
            tx.after_commit(partial(self._alerts.raise_for, after))
        return after

    def set_price(self, tx: Transaction, sku: str, price_cents: int, source: str) -> Product:
        products: ProductRepository = ProductRepository(tx.connection)
        before: Product = products.get(sku)
        after: Product = before.with_price(price_cents)
        _log.debug("set_price %s %d -> %d (%s)", sku, before.price_cents, after.price_cents, source)
        self._store(tx, products, before, after)
        products.record_price_change(
            PriceChange(sku=sku, old_price_cents=before.price_cents, new_price_cents=price_cents, source=source)
        )
        return after

    def move_to_category(self, tx: Transaction, sku: str, category: str) -> Product:
        products: ProductRepository = ProductRepository(tx.connection)
        before: Product = products.get(sku)
        after: Product = before.in_category(category)
        _log.debug("move_to_category %s %s -> %s", sku, before.category, after.category)
        self._store(tx, products, before, after)
        return after

    def movements(self, sku: str) -> tuple[StockMovement, ...]:
        with self.transaction() as tx:
            return ProductRepository(tx.connection).movements_for(sku)

    def price_changes(self, sku: str) -> tuple[PriceChange, ...]:
        with self.transaction() as tx:
            return ProductRepository(tx.connection).price_changes_for(sku)

    def _store(self, tx: Transaction, products: ProductRepository, before: Product, after: Product) -> None:
        products.save(after)
        tx.after_commit(partial(self._invalidator.product_changed, before, after))
