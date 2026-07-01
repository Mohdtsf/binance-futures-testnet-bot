"""
Order placement logic — the core business layer.

Handles MARKET, LIMIT, and STOP (stop-limit) orders.
This module is called by both the CLI and the Streamlit UI — no duplicated logic.

STOP order design:
  Since Dec 2025, Binance migrated conditional orders to /fapi/v1/algoOrder.
  We try the algo endpoint first; on connection/404 failure, fall back to the
  classic /fapi/v1/order with type=STOP. Both paths are logged.
"""

import logging
from typing import Optional

from bot.client import BinanceFuturesClient, BinanceAPIError, NetworkError
from bot.models import OrderRequest, OrderResponse
from bot.storage import OrderStorage
from bot.validators import validate_order_input, ValidationError

logger = logging.getLogger("trading_bot")


class OrderService:
    """
    High-level order service — validates, places, logs, and persists orders.
    """

    def __init__(self, client: BinanceFuturesClient, storage: OrderStorage) -> None:
        self._client = client
        self._storage = storage

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
    ) -> OrderResponse:
        """
        Validate inputs, place the order, persist to SQLite, return response.
        Raises ValidationError for bad input (before any network call).
        """
        # 1. Validate all inputs BEFORE touching the network
        validated = validate_order_input(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
        )

        # 2. Build the OrderRequest
        request = OrderRequest(
            symbol=validated["symbol"],
            side=validated["side"],
            order_type=validated["order_type"],
            quantity=validated["quantity"],
            price=validated["price"],
            stop_price=validated["stop_price"],
        )

        logger.info(
            "[%s] Placing %s %s order: %s qty=%s%s%s",
            request.correlation_id,
            request.side,
            request.order_type,
            request.symbol,
            request.quantity,
            f" price={request.price}" if request.price else "",
            f" stopPrice={request.stop_price}" if request.stop_price else "",
        )

        # 3. Route to the correct placement method
        try:
            if request.order_type == "MARKET":
                response = self._place_market(request)
            elif request.order_type == "LIMIT":
                response = self._place_limit(request)
            elif request.order_type == "STOP":
                response = self._place_stop_limit(request)
            else:
                raise ValidationError(f"Unsupported order type: {request.order_type}")

            # 4. Persist to SQLite
            self._storage.insert_order(request, response)

            if response.success:
                logger.info(
                    "[%s] ✅ Order placed — ID=%s status=%s execQty=%s avgPrice=%s",
                    request.correlation_id,
                    response.order_id, response.status,
                    response.executed_qty, response.avg_price,
                )
            else:
                logger.error(
                    "[%s] ❌ Order failed — code=%s msg=%s",
                    request.correlation_id,
                    response.error_code, response.error_message,
                )

            return response

        except (BinanceAPIError, NetworkError) as exc:
            # Persist the failure too
            fail_response = OrderResponse(
                success=False,
                error_code=getattr(exc, "code", None),
                error_message=str(exc),
            )
            self._storage.insert_order(request, fail_response)
            logger.error("[%s] ❌ %s", request.correlation_id, exc)
            raise

    # ------------------------------------------------------------------
    # Private: order type handlers
    # ------------------------------------------------------------------
    def _place_market(self, req: OrderRequest) -> OrderResponse:
        params = {
            "symbol": req.symbol,
            "side": req.side,
            "type": "MARKET",
            "quantity": req.quantity,
        }
        data = self._client.signed_request(
            "POST", "/fapi/v1/order", params, req.correlation_id
        )
        return self._parse_order_response(data, "/fapi/v1/order")

    def _place_limit(self, req: OrderRequest) -> OrderResponse:
        params = {
            "symbol": req.symbol,
            "side": req.side,
            "type": "LIMIT",
            "quantity": req.quantity,
            "price": req.price,
            "timeInForce": req.time_in_force,
        }
        data = self._client.signed_request(
            "POST", "/fapi/v1/order", params, req.correlation_id
        )
        return self._parse_order_response(data, "/fapi/v1/order")

    def _place_stop_limit(self, req: OrderRequest) -> OrderResponse:
        """
        Place a STOP (stop-limit) order.
        
        Strategy:
          1. Try classic /fapi/v1/order with type=STOP first (works on testnet).
          2. On -4120 error (conditional orders migrated), try /fapi/v1/algoOrder.
          3. Log which endpoint was actually used.
        """
        # Attempt 1: Classic endpoint (most testnet compatible)
        classic_params = {
            "symbol": req.symbol,
            "side": req.side,
            "type": "STOP",
            "quantity": req.quantity,
            "price": req.price,
            "stopPrice": req.stop_price,
            "timeInForce": req.time_in_force,
        }

        try:
            logger.debug(
                "[%s] Trying classic endpoint /fapi/v1/order for STOP order",
                req.correlation_id,
            )
            data = self._client.signed_request(
                "POST", "/fapi/v1/order", classic_params, req.correlation_id,
            )
            logger.info(
                "[%s] STOP order placed via classic endpoint /fapi/v1/order",
                req.correlation_id,
            )
            return self._parse_order_response(data, "/fapi/v1/order (classic)")

        except BinanceAPIError as exc:
            if exc.code == -4120:
                logger.info(
                    "[%s] Classic endpoint returned -4120 (conditional orders migrated). "
                    "Falling back to /fapi/v1/algoOrder…",
                    req.correlation_id,
                )
            else:
                raise  # Re-raise non-migration errors

        # Attempt 2: New algo order endpoint
        algo_params = {
            "symbol": req.symbol,
            "side": req.side,
            "algoType": "CONDITIONAL",
            "type": "STOP",
            "quantity": str(req.quantity),
            "price": str(req.price),
            "stopPrice": str(req.stop_price),
            "timeInForce": req.time_in_force,
        }

        logger.debug(
            "[%s] Trying algo endpoint /fapi/v1/algoOrder for STOP order",
            req.correlation_id,
        )
        data = self._client.signed_request(
            "POST", "/fapi/v1/algoOrder", algo_params, req.correlation_id,
        )
        logger.info(
            "[%s] STOP order placed via algo endpoint /fapi/v1/algoOrder",
            req.correlation_id,
        )
        return self._parse_order_response(data, "/fapi/v1/algoOrder (algo)")

    # ------------------------------------------------------------------
    # Response parsing
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_order_response(data: dict, endpoint: str) -> OrderResponse:
        """Parse Binance order response into our OrderResponse model."""
        # Handle both regular and algo order response formats
        order_id = str(
            data.get("orderId")
            or data.get("algoId")
            or data.get("clientOrderId", "N/A")
        )

        return OrderResponse(
            success=True,
            order_id=order_id,
            status=data.get("status", data.get("algoStatus", "UNKNOWN")),
            executed_qty=float(data.get("executedQty", 0)),
            avg_price=float(data.get("avgPrice", 0)),
            raw_response=data,
            endpoint_used=endpoint,
        )
