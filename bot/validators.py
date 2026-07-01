"""
Input validation — all checks happen BEFORE any network call.

Design:
  - Each validator raises ValidationError with a specific, actionable message.
  - Validators are pure functions (no side effects, no network) → fully unit-testable.
"""

import re
from typing import Optional


class ValidationError(Exception):
    """Raised when user input fails client-side validation."""
    pass


# ---------------------------------------------------------------------------
# Individual validators
# ---------------------------------------------------------------------------

# Valid Binance Futures symbols: uppercase letters + digits, 3–20 chars
_SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{3,20}$")

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP"}


def validate_symbol(symbol: str) -> str:
    """Validate and normalise a trading symbol (e.g., 'BTCUSDT')."""
    symbol = symbol.strip().upper()
    if not _SYMBOL_PATTERN.match(symbol):
        raise ValidationError(
            f"Invalid symbol '{symbol}'. "
            f"Must be 3–20 uppercase alphanumeric characters (e.g., BTCUSDT)."
        )
    return symbol


def validate_side(side: str) -> str:
    """Validate order side (BUY or SELL)."""
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValidationError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )
    return side


def validate_order_type(order_type: str) -> str:
    """Validate order type (MARKET, LIMIT, or STOP)."""
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValidationError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    return order_type


def validate_quantity(quantity: float) -> float:
    """Validate order quantity — must be positive."""
    if quantity <= 0:
        raise ValidationError(
            f"Invalid quantity {quantity}. Must be a positive number."
        )
    if quantity > 1_000_000:
        raise ValidationError(
            f"Quantity {quantity} seems unreasonably large. Max allowed: 1,000,000."
        )
    return quantity


def validate_price(price: Optional[float], order_type: str, field_name: str = "price") -> Optional[float]:
    """
    Validate price field.
    - Required for LIMIT and STOP orders.
    - Must be positive if provided.
    """
    if order_type in ("LIMIT", "STOP") and (price is None or price <= 0):
        raise ValidationError(
            f"{field_name} is required for {order_type} orders and must be positive. "
            f"Got: {price}"
        )
    if price is not None and price < 0:
        raise ValidationError(
            f"{field_name} must be non-negative. Got: {price}"
        )
    return price


def validate_stop_price(stop_price: Optional[float], order_type: str) -> Optional[float]:
    """
    Validate stop price — required for STOP orders only.
    """
    if order_type == "STOP" and (stop_price is None or stop_price <= 0):
        raise ValidationError(
            f"stop_price is required for STOP (stop-limit) orders and must be positive. "
            f"Got: {stop_price}"
        )
    return stop_price


# ---------------------------------------------------------------------------
# Unified validation
# ---------------------------------------------------------------------------
def validate_order_input(
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: Optional[float] = None,
    stop_price: Optional[float] = None,
) -> dict:
    """
    Validate all order inputs in one call.

    Returns a dict of validated, normalised values.
    Raises ValidationError with a specific message on the first failure.
    """
    validated_type = validate_order_type(order_type)
    return {
        "symbol": validate_symbol(symbol),
        "side": validate_side(side),
        "order_type": validated_type,
        "quantity": validate_quantity(quantity),
        "price": validate_price(price, validated_type),
        "stop_price": validate_stop_price(stop_price, validated_type),
    }
