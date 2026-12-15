"""Shared setup: a fresh stockroom on a temporary database, seeded with a small range."""

import tempfile
import unittest
from pathlib import Path

from stockroom.app import Stockroom, open_stockroom
from stockroom.clock import ManualClock
from stockroom.models import Product

SEED_PRODUCTS: tuple[Product, ...] = (
    Product(sku="TEA-001", name="Sencha 100g", category="tea", price_cents=1200, on_hand=40, reorder_level=10),
    Product(sku="TEA-002", name="Assam 250g", category="tea", price_cents=1650, on_hand=25, reorder_level=10),
    Product(sku="TEA-003", name="Rooibos 100g", category="tea", price_cents=900, on_hand=12, reorder_level=10),
    Product(sku="CUP-001", name="Stoneware cup", category="cups", price_cents=1800, on_hand=30, reorder_level=5),
    Product(sku="CUP-002", name="Glass cup", category="cups", price_cents=1400, on_hand=8, reorder_level=5),
    Product(sku="POT-001", name="Cast iron teapot", category="teapots", price_cents=5400, on_hand=6, reorder_level=2),
)


class StockroomTestCase(unittest.TestCase):
    clock: ManualClock
    app: Stockroom

    def setUp(self) -> None:
        directory: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.clock = ManualClock()
        self.app = open_stockroom(Path(directory.name) / "stockroom.db", self.clock)
        self.addCleanup(self.app.close)
        with self.app.inventory.transaction() as tx:
            for product in SEED_PRODUCTS:
                self.app.inventory.add_product(tx, product)
        self.app.cache.clear()

    def seeded(self, sku: str) -> Product:
        return next(product for product in SEED_PRODUCTS if product.sku == sku)
