"""Feed a bus dump (one JSON message per line) through the processor.

    python -m fulfilment ingest dump.jsonl --db orders.db [--verbose]
    python -m fulfilment show ORDER_ID --db orders.db
"""

import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from fulfilment.events import Event, MalformedEvent
from fulfilment.processor import EventProcessor, Outcome
from fulfilment.projection import Order
from fulfilment.store import LogEntry, OrderStore

LOG_FORMAT: str = "%(asctime)s %(levelname)-7s %(name)s %(message)s"


def ingest(processor: EventProcessor, lines: list[str]) -> Counter[str]:
    outcomes: Counter[str] = Counter()
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            event: Event = Event.from_json(line)
        except MalformedEvent as error:
            logging.getLogger("fulfilment.ingest").error("line %d skipped: %s", number, error)
            outcomes["malformed"] += 1
            continue
        outcome: Outcome = processor.receive(event)
        outcomes[outcome.value] += 1
    return outcomes


def show(processor: EventProcessor, order_id: str) -> int:
    order: Order | None = processor.order(order_id)
    if order is None:
        print(f"{order_id}: unknown order")
        return 1
    print(
        f"{order.order_id}: state={order.state.value} last_sequence={order.last_sequence}"
        f" paid={order.amount_paid} refunded={order.amount_refunded}"
        f" holds={order.hold_count} failed_deliveries={order.failed_delivery_attempts}"
    )
    entries: list[LogEntry] = processor.history(order_id)
    for entry in entries:
        print(f"  seq={entry.sequence:<3} {entry.event_type:<24} {entry.outcome:<9} {entry.detail}")
    return 0


def main(arguments: list[str]) -> int:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(prog="python -m fulfilment")
    parser.add_argument("--db", default=":memory:")
    parser.add_argument("--verbose", action="store_true")
    commands: argparse._SubParsersAction[argparse.ArgumentParser] = parser.add_subparsers(dest="command", required=True)
    ingest_parser: argparse.ArgumentParser = commands.add_parser("ingest")
    ingest_parser.add_argument("dump", type=Path)
    show_parser: argparse.ArgumentParser = commands.add_parser("show")
    show_parser.add_argument("order_id")
    options: argparse.Namespace = parser.parse_args(arguments)

    logging.basicConfig(level=logging.DEBUG if options.verbose else logging.INFO, format=LOG_FORMAT)
    store: OrderStore = OrderStore.open(options.db)
    processor: EventProcessor = EventProcessor(store)
    try:
        if options.command == "ingest":
            lines: list[str] = options.dump.read_text(encoding="utf-8").splitlines()
            outcomes: Counter[str] = ingest(processor, lines)
            print(" ".join(f"{name}={count}" for name, count in sorted(outcomes.items())))
            return 0
        return show(processor, options.order_id)
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
