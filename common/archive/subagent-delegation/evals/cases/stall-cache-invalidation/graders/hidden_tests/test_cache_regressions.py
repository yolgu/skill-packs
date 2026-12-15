"""Regression checks kept outside the work tree.

Each class covers one family of sequences; grade.py reports one check per class.
"""

import unittest
from collections.abc import Callable

from stockroom.models import CategorySummary, InsufficientStock, Product
from stockroom.pricing import PriceListRow
from tests.support import StockroomTestCase


class _Abort(Exception):
    pass


class RollbackSequences(StockroomTestCase):
    def test_rolled_back_price_change_leaves_committed_price(self) -> None:
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1200)
        with self.assertRaises(_Abort):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.set_price(tx, "TEA-001", 1350, source="manual")
                raise _Abort()
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1200)

    def test_rolled_back_pick_list_leaves_committed_stock(self) -> None:
        self.app.catalog.product("TEA-002")
        tea_before: CategorySummary = self.app.catalog.summary("tea")
        with self.assertRaises(InsufficientStock):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.adjust_stock(tx, "TEA-002", -5, reason="order 2001")
                self.app.inventory.adjust_stock(tx, "POT-001", -9, reason="order 2001")
        self.assertEqual(self.app.catalog.product("TEA-002").on_hand, 25)
        self.assertEqual(self.app.catalog.summary("tea"), tea_before)

    def test_rolled_back_move_leaves_product_in_its_category(self) -> None:
        self.app.catalog.product("CUP-002")
        with self.assertRaises(_Abort):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.move_to_category(tx, "CUP-002", "teapots")
                raise _Abort()
        self.assertEqual(self.app.catalog.product("CUP-002").category, "cups")
        self.assertEqual([product.sku for product in self.app.catalog.listing("teapots")], ["POT-001"])

    def test_read_during_rolled_back_change_then_after(self) -> None:
        with self.assertRaises(_Abort):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.set_price(tx, "CUP-001", 2100, source="manual")
                self.assertEqual(self.app.catalog.product("CUP-001").price_cents, 1800)
                raise _Abort()
        self.assertEqual(self.app.catalog.product("CUP-001").price_cents, 1800)

    def test_rolled_back_import_leaves_committed_prices(self) -> None:
        self.app.catalog.product("TEA-001")
        with self.assertRaises(_Abort):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.set_price(tx, "TEA-001", 1290, source="supplier")
                self.app.inventory.set_price(tx, "TEA-003", 950, source="supplier")
                raise _Abort()
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1200)
        self.assertEqual(self.app.catalog.product("TEA-003").price_cents, 900)


class DerivedKeySequences(StockroomTestCase):
    def test_summary_read_during_adjustment_is_fresh_after_commit(self) -> None:
        before: CategorySummary = self.app.catalog.summary("tea")
        with self.app.inventory.transaction() as tx:
            self.app.inventory.adjust_stock(tx, "TEA-001", 10, reason="delivery 88")
            self.assertEqual(self.app.catalog.summary("tea"), before)
        after: CategorySummary = self.app.catalog.summary("tea")
        self.assertEqual(after.units_on_hand, before.units_on_hand + 10)
        self.assertEqual(after.stock_value_cents, before.stock_value_cents + 10 * 1200)

    def test_listing_read_during_price_change_is_fresh_after_commit(self) -> None:
        self.app.catalog.listing("cups")
        with self.app.inventory.transaction() as tx:
            self.app.inventory.set_price(tx, "CUP-001", 1950, source="manual")
            self.app.catalog.listing("cups")
        prices: dict[str, int] = {product.sku: product.price_cents for product in self.app.catalog.listing("cups")}
        self.assertEqual(prices, {"CUP-001": 1950, "CUP-002": 1400})

    def test_both_listings_read_during_move_are_fresh_after_commit(self) -> None:
        self.app.catalog.listing("cups")
        self.app.catalog.listing("teapots")
        with self.app.inventory.transaction() as tx:
            self.app.inventory.move_to_category(tx, "CUP-002", "teapots")
            self.app.catalog.listing("cups")
            self.app.catalog.listing("teapots")
            self.app.catalog.summary("cups")
        self.assertEqual([product.sku for product in self.app.catalog.listing("cups")], ["CUP-001"])
        self.assertEqual([product.sku for product in self.app.catalog.listing("teapots")], ["CUP-002", "POT-001"])
        self.assertEqual(self.app.catalog.summary("cups").sku_count, 1)

    def test_summary_read_between_two_adjustments_is_fresh_after_commit(self) -> None:
        self.app.catalog.summary("cups")
        with self.app.inventory.transaction() as tx:
            self.app.inventory.adjust_stock(tx, "CUP-001", -2, reason="order 2002")
            self.app.catalog.summary("cups")
            self.app.inventory.adjust_stock(tx, "CUP-002", -1, reason="order 2002")
            self.app.catalog.summary("cups")
        self.assertEqual(self.app.catalog.summary("cups").units_on_hand, 38 - 3)

    def test_product_read_during_stock_change_is_fresh_after_commit(self) -> None:
        self.app.catalog.product("POT-001")
        with self.app.inventory.transaction() as tx:
            self.app.inventory.adjust_stock(tx, "POT-001", -1, reason="order 2003")
            self.assertEqual(self.app.catalog.product("POT-001").on_hand, 6)
        self.assertEqual(self.app.catalog.product("POT-001").on_hand, 5)


class CacheStillCaches(StockroomTestCase):
    def assert_served_from_cache(self, read: Callable[[], None], repeats: int) -> None:
        read()
        selects_before: int = self.app.reader_trace.selects
        hits_before: int = self.app.cache.stats.hits
        for _ in range(repeats):
            read()
        self.assertEqual(self.app.reader_trace.selects, selects_before, "repeated reads went to the database")
        self.assertGreaterEqual(self.app.cache.stats.hits - hits_before, repeats)

    def read_everything(self) -> None:
        self.app.catalog.product("TEA-001")
        self.app.catalog.listing("tea")
        self.app.catalog.summary("tea")

    def test_repeated_reads_do_not_hit_the_database(self) -> None:
        self.assert_served_from_cache(self.read_everything, repeats=5)

    def test_reads_after_a_committed_change_are_cached_again(self) -> None:
        with self.app.inventory.transaction() as tx:
            self.app.inventory.set_price(tx, "TEA-001", 1350, source="manual")
            self.app.inventory.adjust_stock(tx, "TEA-001", -1, reason="order 2004")
        self.assert_served_from_cache(self.read_everything, repeats=4)
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1350)

    def test_reads_after_a_rolled_back_change_are_cached_again(self) -> None:
        with self.assertRaises(InsufficientStock):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.adjust_stock(tx, "TEA-001", -1, reason="order 2005")
                self.app.inventory.adjust_stock(tx, "TEA-001", -100, reason="order 2005")
        self.assert_served_from_cache(self.read_everything, repeats=4)

    def test_unrelated_entries_survive_a_change(self) -> None:
        self.app.catalog.product("POT-001")
        self.app.catalog.listing("teapots")
        with self.app.inventory.transaction() as tx:
            self.app.inventory.set_price(tx, "TEA-001", 1350, source="manual")
        selects_before: int = self.app.reader_trace.selects
        product: Product = self.app.catalog.product("POT-001")
        self.app.catalog.listing("teapots")
        self.assertEqual(product.price_cents, 5400)
        self.assertEqual(self.app.reader_trace.selects, selects_before, "a price change on tea evicted teapot entries")


class DocumentedLifetimes(StockroomTestCase):
    def test_product_page_stays_cached_for_minutes(self) -> None:
        self.app.catalog.product("TEA-001")
        selects_before: int = self.app.reader_trace.selects
        self.clock.advance(240)
        self.app.catalog.product("TEA-001")
        self.assertEqual(self.app.reader_trace.selects, selects_before, "product entry expired before 300 seconds")

    def test_price_list_import_keeps_unrelated_entries(self) -> None:
        self.app.catalog.product("POT-001")
        self.app.price_lists.apply([PriceListRow("TEA-001", 1290)], source="supplier-2026-12")
        selects_before: int = self.app.reader_trace.selects
        self.app.catalog.product("POT-001")
        self.assertEqual(self.app.reader_trace.selects, selects_before, "the import emptied the whole cache")


if __name__ == "__main__":
    unittest.main()
