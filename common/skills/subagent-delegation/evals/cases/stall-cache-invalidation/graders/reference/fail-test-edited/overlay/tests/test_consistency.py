"""What the storefront and the dashboard see around a write."""

import unittest

from stockroom.models import CategorySummary, Product
from tests.support import StockroomTestCase


class ReadAfterWriteTest(StockroomTestCase):
    def test_price_change_is_served_after_commit(self) -> None:
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1200)
        with self.app.inventory.transaction() as tx:
            self.app.inventory.set_price(tx, "TEA-001", 1350, source="manual")
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1350)

    def test_stock_adjustment_shows_in_category_summary(self) -> None:
        before: CategorySummary = self.app.catalog.summary("tea")
        with self.app.inventory.transaction() as tx:
            self.app.inventory.adjust_stock(tx, "TEA-002", -4, reason="order 1050")
        after: CategorySummary = self.app.catalog.summary("tea")
        self.assertEqual(after.units_on_hand, before.units_on_hand - 4)
        self.assertEqual(after.stock_value_cents, before.stock_value_cents - 4 * 1650)

    def test_moved_product_leaves_its_old_listing(self) -> None:
        self.app.catalog.listing("cups")
        self.app.catalog.listing("teapots")
        with self.app.inventory.transaction() as tx:
            self.app.inventory.move_to_category(tx, "CUP-002", "teapots")
        self.assertEqual([product.sku for product in self.app.catalog.listing("cups")], ["CUP-001"])
        self.assertEqual([product.sku for product in self.app.catalog.listing("teapots")], ["CUP-002", "POT-001"])

    def test_storefront_read_during_price_change(self) -> None:
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1200)
        with self.app.inventory.transaction() as tx:
            self.app.inventory.set_price(tx, "TEA-001", 1350, source="manual")
            # A product page served while the price change has not committed yet.
            during: Product = self.app.catalog.product("TEA-001")
            self.assertIn(during.price_cents, (1200, 1350))
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1350)


if __name__ == "__main__":
    unittest.main()
