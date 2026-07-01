"""
SQLite order ledger — every order attempt (success or failure) gets a row.
Uses stdlib sqlite3 — no extra dependency.
"""

import json
import logging
import sqlite3
from pathlib import Path
from typing import List, Optional

from bot.models import OrderRequest, OrderResponse

logger = logging.getLogger("trading_bot")

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    correlation_id  TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    symbol          TEXT NOT NULL,
    side            TEXT NOT NULL,
    order_type      TEXT NOT NULL,
    quantity        REAL NOT NULL,
    price           REAL,
    stop_price      REAL,
    binance_order_id TEXT,
    status          TEXT,
    executed_qty    REAL,
    avg_price       REAL,
    raw_response    TEXT
);
"""


class OrderStorage:
    """Thread-safe SQLite storage for the order ledger."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(str(self._db_path)) as conn:
            conn.execute(_CREATE_TABLE)
            conn.commit()
        logger.debug("Order ledger initialised at %s", self._db_path)

    def insert_order(self, request: OrderRequest, response: Optional[OrderResponse] = None) -> None:
        raw_json = json.dumps(response.raw_response) if response and response.raw_response else None
        with sqlite3.connect(str(self._db_path)) as conn:
            conn.execute(
                """INSERT INTO orders (
                    correlation_id, created_at, symbol, side, order_type,
                    quantity, price, stop_price, binance_order_id, status,
                    executed_qty, avg_price, raw_response
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    request.correlation_id, request.created_at, request.symbol,
                    request.side, request.order_type, request.quantity,
                    request.price, request.stop_price,
                    response.order_id if response else None,
                    (response.status if response else None) or "FAILED",
                    response.executed_qty if response else None,
                    response.avg_price if response else None,
                    raw_json,
                ),
            )
            conn.commit()

    def recent_orders(self, limit: int = 50) -> List[dict]:
        with sqlite3.connect(str(self._db_path)) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,),
            )
            return [dict(row) for row in cursor.fetchall()]
