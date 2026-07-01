"""
Unit tests for bot.orders — mocked HTTP client, no real network calls.
"""

import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path
import tempfile

from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.config import Config
from bot.orders import OrderService
from bot.storage import OrderStorage
from bot.validators import ValidationError


@pytest.fixture
def mock_client():
    """A mocked BinanceFuturesClient that never touches the network."""
    client = MagicMock(spec=BinanceFuturesClient)
    return client


@pytest.fixture
def storage(tmp_path):
    """A real OrderStorage backed by a temp SQLite database."""
    return OrderStorage(tmp_path / "test_orders.db")


@pytest.fixture
def service(mock_client, storage):
    return OrderService(mock_client, storage)


class TestPlaceMarketOrder:
    def test_success(self, service, mock_client):
        mock_client.signed_request.return_value = {
            "orderId": 12345,
            "status": "FILLED",
            "executedQty": "0.01",
            "avgPrice": "60000.0",
        }

        response = service.place_order("BTCUSDT", "BUY", "MARKET", 0.01)

        assert response.success is True
        assert response.order_id == "12345"
        assert response.status == "FILLED"
        mock_client.signed_request.assert_called_once()

    def test_api_error_propagates(self, service, mock_client):
        mock_client.signed_request.side_effect = BinanceAPIError(-1021, "Timestamp outside recvWindow")

        with pytest.raises(BinanceAPIError):
            service.place_order("BTCUSDT", "BUY", "MARKET", 0.01)


class TestPlaceLimitOrder:
    def test_success(self, service, mock_client):
        mock_client.signed_request.return_value = {
            "orderId": 67890,
            "status": "NEW",
            "executedQty": "0",
            "avgPrice": "0",
        }

        response = service.place_order("ETHUSDT", "SELL", "LIMIT", 0.5, price=3000.0)

        assert response.success is True
        assert response.status == "NEW"

    def test_missing_price_raises_validation(self, service):
        with pytest.raises(ValidationError, match="required for LIMIT"):
            service.place_order("BTCUSDT", "BUY", "LIMIT", 0.01)


class TestPlaceStopLimitOrder:
    def test_classic_endpoint_success(self, service, mock_client):
        """STOP order succeeds on classic endpoint (no fallback needed)."""
        mock_client.signed_request.return_value = {
            "orderId": 99999,
            "status": "NEW",
            "executedQty": "0",
            "avgPrice": "0",
        }

        response = service.place_order(
            "BTCUSDT", "SELL", "STOP", 0.01, price=49000.0, stop_price=48000.0
        )

        assert response.success is True

    def test_fallback_to_algo_on_4120(self, service, mock_client):
        """If classic returns -4120, falls back to algoOrder."""
        # First call (classic) raises -4120, second call (algo) succeeds
        mock_client.signed_request.side_effect = [
            BinanceAPIError(-4120, "Conditional orders migrated"),
            {"algoId": "algo-001", "algoStatus": "WORKING", "executedQty": "0", "avgPrice": "0"},
        ]

        response = service.place_order(
            "BTCUSDT", "SELL", "STOP", 0.01, price=49000.0, stop_price=48000.0
        )

        assert response.success is True
        assert mock_client.signed_request.call_count == 2

    def test_missing_stop_price_raises_validation(self, service):
        with pytest.raises(ValidationError, match="stop_price"):
            service.place_order("BTCUSDT", "BUY", "STOP", 0.01, price=50000.0)


class TestInputValidation:
    def test_invalid_symbol(self, service):
        with pytest.raises(ValidationError, match="Invalid symbol"):
            service.place_order("BTC/USDT", "BUY", "MARKET", 0.01)

    def test_invalid_side(self, service):
        with pytest.raises(ValidationError, match="Invalid side"):
            service.place_order("BTCUSDT", "HOLD", "MARKET", 0.01)

    def test_invalid_quantity(self, service):
        with pytest.raises(ValidationError, match="positive"):
            service.place_order("BTCUSDT", "BUY", "MARKET", -1)

    def test_invalid_order_type(self, service):
        with pytest.raises(ValidationError, match="Invalid order type"):
            service.place_order("BTCUSDT", "BUY", "OCO", 0.01)


class TestOrderPersistence:
    def test_successful_order_persisted(self, service, mock_client, storage):
        mock_client.signed_request.return_value = {
            "orderId": 11111,
            "status": "FILLED",
            "executedQty": "0.01",
            "avgPrice": "60000.0",
        }

        service.place_order("BTCUSDT", "BUY", "MARKET", 0.01)

        orders = storage.recent_orders(limit=1)
        assert len(orders) == 1
        assert orders[0]["symbol"] == "BTCUSDT"
        assert orders[0]["status"] == "FILLED"

    def test_failed_order_persisted(self, service, mock_client, storage):
        mock_client.signed_request.side_effect = BinanceAPIError(-1000, "Test error")

        with pytest.raises(BinanceAPIError):
            service.place_order("BTCUSDT", "BUY", "MARKET", 0.01)

        orders = storage.recent_orders(limit=1)
        assert len(orders) == 1
        assert orders[0]["status"] == "FAILED"
