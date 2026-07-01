"""
Data models for order requests and responses.
Uses dataclasses for clean, type-safe structures without external dependencies.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
import uuid


@dataclass
class OrderRequest:
    """Represents a validated order before submission to Binance."""

    symbol: str
    side: str          # BUY or SELL
    order_type: str    # MARKET, LIMIT, or STOP
    quantity: float
    price: Optional[float] = None       # Required for LIMIT and STOP
    stop_price: Optional[float] = None  # Required for STOP only
    time_in_force: str = "GTC"

    # Auto-generated metadata
    correlation_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def summary_dict(self) -> dict:
        """Return a clean dict for display — no internal metadata."""
        d = {
            "Symbol": self.symbol,
            "Side": self.side,
            "Type": self.order_type,
            "Quantity": self.quantity,
        }
        if self.price is not None:
            d["Price"] = self.price
        if self.stop_price is not None:
            d["Stop Price"] = self.stop_price
        if self.order_type != "MARKET":
            d["Time In Force"] = self.time_in_force
        return d


@dataclass
class OrderResponse:
    """Parsed Binance order response with relevant fields extracted."""

    success: bool
    order_id: Optional[str] = None
    status: Optional[str] = None
    executed_qty: Optional[float] = None
    avg_price: Optional[float] = None
    error_code: Optional[int] = None
    error_message: Optional[str] = None
    raw_response: Optional[dict] = None
    endpoint_used: Optional[str] = None  # Which API path actually succeeded

    def summary_dict(self) -> dict:
        """Return a clean dict for display."""
        if self.success:
            return {
                "Order ID": self.order_id or "N/A",
                "Status": self.status or "N/A",
                "Executed Qty": self.executed_qty if self.executed_qty is not None else "N/A",
                "Avg Price": self.avg_price if self.avg_price is not None else "N/A",
                "Endpoint": self.endpoint_used or "N/A",
            }
        else:
            return {
                "Error Code": self.error_code or "N/A",
                "Error Message": self.error_message or "Unknown error",
                "Endpoint": self.endpoint_used or "N/A",
            }
