"""Wires the stockroom together on one database file."""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from stockroom.cache import TTLCache
from stockroom.catalog import CacheSettings, Catalog
from stockroom.clock import Clock
from stockroom.db import StatementTrace, create_schema, open_connection
from stockroom.invalidation import CatalogInvalidator
from stockroom.inventory import InventoryService, LowStockAlerts
from stockroom.pricing import PriceListImporter
from stockroom.repository import ProductRepository
from stockroom.transaction import TransactionManager


@dataclass(frozen=True)
class Stockroom:
    catalog: Catalog
    inventory: InventoryService
    price_lists: PriceListImporter
    cache: TTLCache
    alerts: LowStockAlerts
    reader_trace: StatementTrace
    writer_trace: StatementTrace
    reader: sqlite3.Connection
    writer: sqlite3.Connection

    def close(self) -> None:
        self.reader.close()
        self.writer.close()


def open_stockroom(database_path: Path, clock: Clock, settings: CacheSettings = CacheSettings()) -> Stockroom:
    writer_trace: StatementTrace = StatementTrace("writer")
    reader_trace: StatementTrace = StatementTrace("reader")
    writer: sqlite3.Connection = open_connection(database_path, writer_trace)
    create_schema(writer)
    reader: sqlite3.Connection = open_connection(database_path, reader_trace)

    cache: TTLCache = TTLCache(clock)
    alerts: LowStockAlerts = LowStockAlerts()
    inventory: InventoryService = InventoryService(
        transactions=TransactionManager(writer),
        invalidator=CatalogInvalidator(cache, settings),
        alerts=alerts,
    )
    return Stockroom(
        catalog=Catalog(ProductRepository(reader), cache, settings),
        inventory=inventory,
        price_lists=PriceListImporter(inventory, cache),
        cache=cache,
        alerts=alerts,
        reader_trace=reader_trace,
        writer_trace=writer_trace,
        reader=reader,
        writer=writer,
    )
