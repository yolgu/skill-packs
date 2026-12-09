import unittest

from stockroom.models import CategorySummary, Product, UnknownProduct
from tests.support import StockroomTestCase


class CatalogReadTest(StockroomTestCase):
    def test_product_page_shows_stored_product(self) -> None:
        product: Product = self.app.catalog.product("TEA-002")
        self.assertEqual(product, self.seeded("TEA-002"))

    def test_unknown_product_is_reported(self) -> None:
        with self.assertRaises(UnknownProduct):
            self.app.catalog.product("TEA-999")

    def test_listing_is_ordered_by_sku(self) -> None:
        skus: list[str] = [product.sku for product in self.app.catalog.listing("tea")]
        self.assertEqual(skus, ["TEA-001", "TEA-002", "TEA-003"])

    def test_empty_category_lists_nothing(self) -> None:
        self.assertEqual(self.app.catalog.listing("gift cards"), ())

    def test_summary_adds_up_units_and_value(self) -> None:
        summary: CategorySummary = self.app.catalog.summary("cups")
        self.assertEqual(
            summary,
            CategorySummary(category="cups", sku_count=2, units_on_hand=38, stock_value_cents=30 * 1800 + 8 * 1400),
        )

    def test_summary_of_empty_category_is_zero(self) -> None:
        summary: CategorySummary = self.app.catalog.summary("gift cards")
        self.assertEqual((summary.sku_count, summary.units_on_hand, summary.stock_value_cents), (0, 0, 0))

    def test_repeated_reads_return_the_same_product(self) -> None:
        first: Product = self.app.catalog.product("POT-001")
        second: Product = self.app.catalog.product("POT-001")
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
