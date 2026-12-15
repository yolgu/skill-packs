import unittest

from stockroom.models import InsufficientStock, InvalidPrice, PriceChange, Product, StockMovement, UnknownProduct
from stockroom.pricing import PriceListResult, PriceListRow
from tests.support import StockroomTestCase


class StockAdjustmentTest(StockroomTestCase):
    def test_adjustment_changes_stock_and_is_journaled(self) -> None:
        with self.app.inventory.transaction() as tx:
            updated: Product = self.app.inventory.adjust_stock(tx, "TEA-001", -3, reason="order 1042")
        self.assertEqual(updated.on_hand, 37)
        self.assertEqual(
            self.app.inventory.movements("TEA-001"),
            (StockMovement(sku="TEA-001", delta=-3, reason="order 1042"),),
        )

    def test_cannot_remove_more_than_on_hand(self) -> None:
        with self.assertRaises(InsufficientStock):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.adjust_stock(tx, "POT-001", -7, reason="order 1043")
        self.assertEqual(self.app.inventory.movements("POT-001"), ())

    def test_failed_line_undoes_the_whole_pick_list(self) -> None:
        with self.assertRaises(InsufficientStock):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.adjust_stock(tx, "TEA-002", -5, reason="order 1044")
                self.app.inventory.adjust_stock(tx, "POT-001", -9, reason="order 1044")
        self.assertEqual(self.app.inventory.movements("TEA-002"), ())

    def test_low_stock_alert_is_raised_once_the_adjustment_commits(self) -> None:
        with self.app.inventory.transaction() as tx:
            self.app.inventory.adjust_stock(tx, "TEA-003", -2, reason="order 1045")
            self.assertEqual(self.app.alerts.raised, [])
        self.assertEqual(self.app.alerts.raised, ["TEA-003"])

    def test_no_alert_when_the_adjustment_is_rolled_back(self) -> None:
        with self.assertRaises(InsufficientStock):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.adjust_stock(tx, "TEA-003", -2, reason="order 1046")
                self.app.inventory.adjust_stock(tx, "POT-001", -9, reason="order 1046")
        self.assertEqual(self.app.alerts.raised, [])

    def test_restock_above_reorder_level_raises_no_alert(self) -> None:
        with self.app.inventory.transaction() as tx:
            self.app.inventory.adjust_stock(tx, "CUP-002", 20, reason="delivery 77")
        self.assertEqual(self.app.alerts.raised, [])


class PriceAndCategoryTest(StockroomTestCase):
    def test_price_change_is_recorded(self) -> None:
        with self.app.inventory.transaction() as tx:
            self.app.inventory.set_price(tx, "CUP-001", 1950, source="manual")
        self.assertEqual(
            self.app.inventory.price_changes("CUP-001"),
            (PriceChange(sku="CUP-001", old_price_cents=1800, new_price_cents=1950, source="manual"),),
        )

    def test_price_must_be_positive(self) -> None:
        with self.assertRaises(InvalidPrice):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.set_price(tx, "CUP-001", 0, source="manual")

    def test_unknown_product_cannot_be_priced(self) -> None:
        with self.assertRaises(UnknownProduct):
            with self.app.inventory.transaction() as tx:
                self.app.inventory.set_price(tx, "CUP-404", 100, source="manual")

    def test_move_to_category(self) -> None:
        with self.app.inventory.transaction() as tx:
            moved: Product = self.app.inventory.move_to_category(tx, "CUP-002", "teapots")
        self.assertEqual(moved.category, "teapots")
        self.assertEqual(self.app.catalog.product("CUP-002").category, "teapots")


class PriceListImportTest(StockroomTestCase):
    def test_import_reports_changed_and_unchanged_rows(self) -> None:
        result: PriceListResult = self.app.price_lists.apply(
            [PriceListRow("TEA-001", 1290), PriceListRow("TEA-002", 1650), PriceListRow("POT-001", 5900)],
            source="supplier-2026-12",
        )
        self.assertEqual(result, PriceListResult(changed=("TEA-001", "POT-001"), unchanged=("TEA-002",)))

    def test_imported_prices_are_served(self) -> None:
        self.app.catalog.product("TEA-001")
        self.app.price_lists.apply([PriceListRow("TEA-001", 1290)], source="supplier-2026-12")
        self.assertEqual(self.app.catalog.product("TEA-001").price_cents, 1290)

    def test_import_with_unknown_product_applies_nothing(self) -> None:
        with self.assertRaises(UnknownProduct):
            self.app.price_lists.apply(
                [PriceListRow("TEA-001", 1290), PriceListRow("TEA-404", 500)], source="supplier-2026-12"
            )
        self.assertEqual(self.app.inventory.price_changes("TEA-001"), ())


if __name__ == "__main__":
    unittest.main()
