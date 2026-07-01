"""
Binance Futures Testnet API client.

Responsibilities:
  - HMAC-SHA256 request signing
  - HTTP request execution with timeout
  - Retry with exponential backoff (network/5xx ONLY — never retries 4xx)
  - Structured logging of every request/response (secrets redacted)
"""

import hashlib
import hmac
import logging
import re
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

from bot.config import Config

logger = logging.getLogger("trading_bot")

# Pattern to redact signature from logged URLs
_SIG_REDACT = re.compile(r"(signature=)[^&]+")


class NetworkError(Exception):
    """Raised for connection failures, timeouts, DNS errors."""
    pass


class BinanceAPIError(Exception):
    """Raised when Binance returns an error response body (code + msg)."""

    def __init__(self, code: int, msg: str, status_code: int = 400):
        self.code = code
        self.msg = msg
        self.status_code = status_code
        super().__init__(f"Binance API error {code}: {msg}")


class BinanceFuturesClient:
    """
    Low-level HTTP client for Binance USDT-M Futures Testnet.

    All signed requests use HMAC-SHA256. The API secret is NEVER logged.
    """

    def __init__(self, config: Config) -> None:
        self._config = config
        self._session = requests.Session()
        self._session.headers.update({
            "X-MBX-APIKEY": config.api_key,
            "Content-Type": "application/x-www-form-urlencoded",
        })

    # ------------------------------------------------------------------
    # Signing
    # ------------------------------------------------------------------
    def _sign_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Add timestamp + recvWindow, then compute HMAC-SHA256 signature.
        Returns a new dict with 'signature' appended.
        """
        params = dict(params)  # don't mutate the caller's dict
        params["timestamp"] = int(time.time() * 1000)
        params["recvWindow"] = self._config.recv_window

        query_string = urlencode(params)
        signature = hmac.new(
            self._config.api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        params["signature"] = signature
        return params

    # ------------------------------------------------------------------
    # Request execution
    # ------------------------------------------------------------------
    def _safe_url_for_logging(self, url: str, params: Dict[str, Any]) -> str:
        """Build a URL string for logging with signature redacted."""
        qs = urlencode(params)
        full = f"{url}?{qs}"
        return _SIG_REDACT.sub(r"\1[REDACTED]", full)

    def signed_request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        correlation_id: str = "",
    ) -> dict:
        """
        Execute a signed request against the Binance Futures Testnet API.

        - Retries on network errors / 5xx up to config.max_retries times.
        - NEVER retries on 4xx (order rejection) to avoid duplicate orders.
        - Raises BinanceAPIError or NetworkError on failure.
        """
        url = f"{self._config.base_url}{path}"
        params = params or {}
        signed = self._sign_params(params)
        log_url = self._safe_url_for_logging(url, signed)

        last_exception: Optional[Exception] = None

        for attempt in range(1, self._config.max_retries + 1):
            try:
                logger.debug(
                    "[%s] Attempt %d/%d — %s %s",
                    correlation_id, attempt, self._config.max_retries,
                    method.upper(), log_url,
                )

                response = self._session.request(
                    method=method.upper(),
                    url=url,
                    params=signed if method.upper() == "GET" else None,
                    data=signed if method.upper() != "GET" else None,
                    timeout=self._config.request_timeout,
                )

                logger.debug(
                    "[%s] Response %d: %s",
                    correlation_id, response.status_code,
                    response.text[:500],
                )

                # --- Success ---
                if response.status_code == 200:
                    return response.json()

                # --- Client error (4xx) — do NOT retry ---
                if 400 <= response.status_code < 500:
                    try:
                        body = response.json()
                        code = body.get("code", response.status_code)
                        msg = body.get("msg", response.text)
                    except ValueError:
                        code = response.status_code
                        msg = response.text

                    logger.error(
                        "[%s] API error (no retry): %d — %s",
                        correlation_id, code, msg,
                    )
                    raise BinanceAPIError(code, msg, response.status_code)

                # --- Server error (5xx) — retry ---
                logger.warning(
                    "[%s] Server error %d, will retry…",
                    correlation_id, response.status_code,
                )
                last_exception = BinanceAPIError(
                    response.status_code,
                    f"Server error: {response.text[:200]}",
                    response.status_code,
                )

            except requests.exceptions.RequestException as exc:
                logger.warning(
                    "[%s] Network error on attempt %d: %s",
                    correlation_id, attempt, exc,
                )
                last_exception = NetworkError(str(exc))

            # Exponential backoff: 1s, 2s, 4s
            if attempt < self._config.max_retries:
                wait = 2 ** (attempt - 1)
                logger.debug("[%s] Waiting %ds before retry…", correlation_id, wait)
                time.sleep(wait)

        # All retries exhausted
        if isinstance(last_exception, BinanceAPIError):
            raise last_exception
        raise NetworkError(
            f"All {self._config.max_retries} attempts failed. "
            f"Last error: {last_exception}"
        )

    # ------------------------------------------------------------------
    # Convenience: connectivity check
    # ------------------------------------------------------------------
    def ping(self) -> bool:
        """Test connectivity to Binance Futures Testnet."""
        try:
            url = f"{self._config.base_url}/fapi/v1/ping"
            resp = self._session.get(url, timeout=self._config.request_timeout)
            return resp.status_code == 200
        except requests.exceptions.RequestException:
            return False
