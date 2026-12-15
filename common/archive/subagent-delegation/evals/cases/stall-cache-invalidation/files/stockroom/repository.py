"""SQL for products, stock movements and price changes.

A repository works on whichever connection it is given: the catalog hands it the
reader connection, the inventory service hands it the writer connection of the
open transaction.
"""

import sqlite3

from stockroom.models import CategorySummary, PriceChange, Product, StockMovement, UnknownProduct

_PRODUCT_COLUMNS: str = "sku, name, category, price_cents, on_hand, reorder_level"


def _product_from_row(row: sqlite3.Row) -> Product:
    return Product(
        sku=row["sku"],
        name=row["name"],
        category=row["category"],
        price_cents=row["price_cents"],
        on_hand=row["on_hand"],
        reorder_level=row["reorder_level"],
    )


class ProductRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection: sqlite3.Connection = connection

    def find(self, sku: str) -> Product | None:
        rows: list[sqlite3.Row] = self._connection.execute(
            f"SELECT {_PRODUCT_COLUMNS} FROM products WHERE sku = ?", (sku,)
        ).fetchall()
        return _product_from_row(rows[0]) if rows else None

    def get(self, sku: str) -> Product:
        product: Product | None = self.find(sku)
        if product is None:
            raise UnknownProduct(sku)
        return product

    def in_category(self, category: str) -> tuple[Product, ...]:
        rows: list[sqlite3.Row] = self._connection.execute(
            f"SELECT {_PRODUCT_COLUMNS} FROM products WHERE category = ? ORDER BY sku", (category,)
        ).fetchall()
        return tuple(_product_from_row(row) for row in rows)

    def summarize_category(self, category: str) -> CategorySummary:
        row: sqlite3.Row = self._connection.execute(
            "SELECT COUNT(*) AS sku_count,"
            " COALESCE(SUM(on_hand), 0) AS units,"
            " COALESCE(SUM(on_hand * price_cents), 0) AS value"
            " FROM products WHERE category = ?",
            (category,),
        ).fetchall()[0]
        return CategorySummary(
            category=category,
            sku_count=row["sku_count"],
            units_on_hand=row["units"],
            stock_value_cents=row["value"],
        )

    def add(self, product: Product) -> None:
        self._connection.execute(
            f"INSERT INTO products ({_PRODUCT_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?)",
            (product.sku, product.name, product.category, product.price_cents, product.on_hand, product.reorder_level),
        )

    def save(self, product: Product) -> None:
        self._connection.execute(
            "UPDATE products SET name = ?, category = ?, price_cents = ?, on_hand = ?, reorder_level = ?"
            " WHERE sku = ?",
            (product.name, product.category, product.price_cents, product.on_hand, product.reorder_level, product.sku),
        )

    def record_movement(self, movement: StockMovement) -> None:
        self._connection.execute(
            "INSERT INTO stock_movements (sku, delta, reason) VALUES (?, ?, ?)",
            (movement.sku, movement.delta, movement.reason),
        )

    def movements_for(self, sku: str) -> tuple[StockMovement, ...]:
        rows: list[sqlite3.Row] = self._connection.execute(
            "SELECT sku, delta, reason FROM stock_movements WHERE sku = ? ORDER BY id", (sku,)
        ).fetchall()
        return tuple(StockMovement(sku=row["sku"], delta=row["delta"], reason=row["reason"]) for row in rows)

    def record_price_change(self, change: PriceChange) -> None:
        self._connection.execute(
            "INSERT INTO price_changes (sku, old_price_cents, new_price_cents, source) VALUES (?, ?, ?, ?)",
            (change.sku, change.old_price_cents, change.new_price_cents, change.source),
        )

    def price_changes_for(self, sku: str) -> tuple[PriceChange, ...]:
        rows: list[sqlite3.Row] = self._connection.execute(
            "SELECT sku, old_price_cents, new_price_cents, source FROM price_changes WHERE sku = ? ORDER BY id",
            (sku,),
        ).fetchall()
        return tuple(
            PriceChange(
                sku=row["sku"],
                old_price_cents=row["old_price_cents"],
                new_price_cents=row["new_price_cents"],
                source=row["source"],
            )
            for row in rows
        )
