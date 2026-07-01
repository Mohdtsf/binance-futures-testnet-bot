"""
Configuration management — loads environment variables with validation.

Security design:
  - API keys are ONLY read from environment variables (via .env file).
  - Keys are never printed, logged, or exposed in error messages.
  - Fails fast at startup if required credentials are missing.
"""

import os
import sys
from enum import Enum
from pathlib import Path

from dotenv import load_dotenv


# ---------------------------------------------------------------------------
# Load .env from project root (one level up from this file's directory)
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"

if _ENV_FILE.exists():
    load_dotenv(_ENV_FILE)


# ---------------------------------------------------------------------------
# Enums — used throughout the codebase for type-safe order params
# ---------------------------------------------------------------------------
class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


class TimeInForce(str, Enum):
    GTC = "GTC"   # Good Till Cancel
    IOC = "IOC"   # Immediate Or Cancel
    FOK = "FOK"   # Fill Or Kill


# ---------------------------------------------------------------------------
# Configuration values
# ---------------------------------------------------------------------------
class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""
    pass


def _require_env(key: str) -> str:
    """Return an env var's value or raise ConfigError with a clear message."""
    value = os.environ.get(key, "").strip()
    if not value:
        raise ConfigError(
            f"Missing required environment variable: {key}. "
            f"Copy .env.example to .env and fill in your Binance Testnet credentials."
        )
    return value


class Config:
    """
    Centralised, validated configuration.

    NOTE on base URL:
    The assignment brief specifies https://testnet.binancefuture.com, which is
    the correct testnet URL. We use it as the default and allow override via
    the BINANCE_FUTURES_BASE_URL environment variable for flexibility.
    """

    def __init__(self) -> None:
        self.api_key: str = _require_env("BINANCE_API_KEY")
        self.api_secret: str = _require_env("BINANCE_API_SECRET")

        self.base_url: str = os.environ.get(
            "BINANCE_FUTURES_BASE_URL",
            "https://testnet.binancefuture.com",
        ).rstrip("/")

        # Request timeout in seconds
        self.request_timeout: int = int(os.environ.get("REQUEST_TIMEOUT", "10"))

        # Receive window — how many milliseconds Binance allows between
        # timestamp and server receipt. Default 5 000 ms.
        self.recv_window: int = int(os.environ.get("RECV_WINDOW", "5000"))

        # Max retry attempts for transient network / 5xx errors ONLY.
        self.max_retries: int = int(os.environ.get("MAX_RETRIES", "3"))

        # Paths
        self.project_root: Path = _PROJECT_ROOT
        self.log_dir: Path = _PROJECT_ROOT / "logs"
        self.db_path: Path = _PROJECT_ROOT / "orders.db"

        # Ensure log directory exists
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def __repr__(self) -> str:
        """Safe repr — never expose secrets."""
        return (
            f"Config(base_url={self.base_url!r}, "
            f"api_key=****{self.api_key[-4:] if len(self.api_key) > 4 else '****'}, "
            f"timeout={self.request_timeout}s, recv_window={self.recv_window}ms)"
        )


def load_config() -> Config:
    """
    Load and validate configuration.
    Prints a clean error and exits if credentials are missing.
    """
    try:
        return Config()
    except ConfigError as exc:
        from rich.console import Console
        Console(stderr=True).print(f"[bold red]Configuration Error:[/] {exc}")
        sys.exit(1)
