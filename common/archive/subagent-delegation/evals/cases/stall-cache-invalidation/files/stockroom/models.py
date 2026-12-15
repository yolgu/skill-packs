"""Domain values of the stockroom: products, their stock, and what changed."""

from dataclasses import dataclass, replace


class StockroomError(Exception):
    """A request the stockroom refuses for a business reason."""


class UnknownProduct(StockroomError):
    def __init__(self, sku: str) -> None:
        super().__init__(f"unknown product {sku}")
        self.sku: str = sku


class InsufficientStock(StockroomError):
    def __init__(self, sku: str, on_hand: int, requested: int) -> None:
        super().__init__(f"{sku}: {on_hand} on hand, cannot remove {requested}")
        self.sku: str = sku


class InvalidPrice(StockroomError):
    def __init__(self, sku: str, price_cents: int) -> None:
        super().__init__(f"{sku}: price must be positive, got {price_cents}")
        self.sku: str = sku


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    category: str
    price_cents: int
    on_hand: int
    reorder_level: int

    @property
    def stock_value_cents(self) -> int:
        return self.price_cents * self.on_hand

    @property
    def needs_reorder(self) -> bool:
        return self.on_hand <= self.reorder_level

    def with_price(self, price_cents: int) -> "Product":
        if price_cents <= 0:
            raise InvalidPrice(self.sku, price_cents)
        return replace(self, price_cents=price_cents)

    def with_stock_change(self, delta: int) -> "Product":
        if self.on_hand + delta < 0:
            raise InsufficientStock(self.sku, self.on_hand, -delta)
        return replace(self, on_hand=self.on_hand + delta)

    def in_category(self, category: str) -> "Product":
        return replace(self, category=category)


@dataclass(frozen=True)
class CategorySummary:
    """Dashboard figures for one category, computed from committed rows."""

    category: str
    sku_count: int
    units_on_hand: int
    stock_value_cents: int


@dataclass(frozen=True)
class StockMovement:
    sku: str
    delta: int
    reason: str


@dataclass(frozen=True)
class PriceChange:
    sku: str
    old_price_cents: int
    new_price_cents: int
    source: str
