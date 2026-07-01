"""
Unit tests for bot.validators — full positive and negative coverage.
No network calls — pure function tests.
"""

import pytest
from bot.validators import (
    ValidationError,
    validate_symbol,
    validate_side,
    validate_order_type,
    validate_quantity,
    validate_price,
    validate_stop_price,
    validate_order_input,
)


# ==========================================================================
# validate_symbol
# ==========================================================================
class TestValidateSymbol:
    def test_valid_btcusdt(self):
        assert validate_symbol("BTCUSDT") == "BTCUSDT"

    def test_normalises_lowercase(self):
        assert validate_symbol("ethusdt") == "ETHUSDT"

    def test_strips_whitespace(self):
        assert validate_symbol("  BTCUSDT  ") == "BTCUSDT"

    def test_rejects_too_short(self):
        with pytest.raises(ValidationError, match="3–20"):
            validate_symbol("BT")

    def test_rejects_special_characters(self):
        with pytest.raises(ValidationError):
            validate_symbol("BTC/USDT")

    def test_rejects_empty(self):
        with pytest.raises(ValidationError):
            validate_symbol("")


# ==========================================================================
# validate_side
# ==========================================================================
class TestValidateSide:
    def test_buy(self):
        assert validate_side("BUY") == "BUY"

    def test_sell_lowercase(self):
        assert validate_side("sell") == "SELL"

    def test_rejects_invalid(self):
        with pytest.raises(ValidationError, match="BUY"):
            validate_side("HOLD")


# ==========================================================================
# validate_order_type
# ==========================================================================
class TestValidateOrderType:
    @pytest.mark.parametrize("t", ["MARKET", "LIMIT", "STOP"])
    def test_valid_types(self, t):
        assert validate_order_type(t) == t

    def test_normalises_case(self):
        assert validate_order_type("market") == "MARKET"

    def test_rejects_invalid(self):
        with pytest.raises(ValidationError):
            validate_order_type("OCO")


# ==========================================================================
# validate_quantity
# ==========================================================================
class TestValidateQuantity:
    def test_positive(self):
        assert validate_quantity(0.01) == 0.01

    def test_rejects_zero(self):
        with pytest.raises(ValidationError, match="positive"):
            validate_quantity(0)

    def test_rejects_negative(self):
        with pytest.raises(ValidationError, match="positive"):
            validate_quantity(-1.5)

    def test_rejects_huge(self):
        with pytest.raises(ValidationError, match="unreasonably large"):
            validate_quantity(2_000_000)


# ==========================================================================
# validate_price
# ==========================================================================
class TestValidatePrice:
    def test_required_for_limit(self):
        with pytest.raises(ValidationError, match="required for LIMIT"):
            validate_price(None, "LIMIT")

    def test_required_for_stop(self):
        with pytest.raises(ValidationError, match="required for STOP"):
            validate_price(None, "STOP")

    def test_not_required_for_market(self):
        assert validate_price(None, "MARKET") is None

    def test_rejects_zero_for_limit(self):
        with pytest.raises(ValidationError):
            validate_price(0, "LIMIT")

    def test_accepts_positive_for_limit(self):
        assert validate_price(50000.0, "LIMIT") == 50000.0


# ==========================================================================
# validate_stop_price
# ==========================================================================
class TestValidateStopPrice:
    def test_required_for_stop(self):
        with pytest.raises(ValidationError, match="stop_price is required"):
            validate_stop_price(None, "STOP")

    def test_not_required_for_market(self):
        assert validate_stop_price(None, "MARKET") is None

    def test_accepts_positive(self):
        assert validate_stop_price(49000.0, "STOP") == 49000.0


# ==========================================================================
# validate_order_input (integration of all validators)
# ==========================================================================
class TestValidateOrderInput:
    def test_valid_market(self):
        result = validate_order_input("BTCUSDT", "BUY", "MARKET", 0.01)
        assert result["symbol"] == "BTCUSDT"
        assert result["side"] == "BUY"
        assert result["order_type"] == "MARKET"
        assert result["quantity"] == 0.01

    def test_valid_limit(self):
        result = validate_order_input("ETHUSDT", "SELL", "LIMIT", 0.5, price=3000.0)
        assert result["price"] == 3000.0

    def test_valid_stop(self):
        result = validate_order_input(
            "BTCUSDT", "SELL", "STOP", 0.01, price=49000.0, stop_price=48000.0
        )
        assert result["stop_price"] == 48000.0

    def test_limit_missing_price(self):
        with pytest.raises(ValidationError, match="required for LIMIT"):
            validate_order_input("BTCUSDT", "BUY", "LIMIT", 0.01)

    def test_stop_missing_stop_price(self):
        with pytest.raises(ValidationError, match="stop_price is required"):
            validate_order_input("BTCUSDT", "BUY", "STOP", 0.01, price=50000.0)
