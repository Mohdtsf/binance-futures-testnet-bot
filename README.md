# 🤖 Trading Bot — Binance Futures Testnet (USDT-M)

> **⚠️ Testnet Only** — This application trades exclusively on Binance Futures Testnet.
> No real funds are ever at risk. All API calls target the testnet environment.

A structured Python CLI application that places **Market**, **Limit**, and **Stop-Limit** orders on Binance Futures Testnet (USDT-M), with a clean architecture, comprehensive logging, and robust error handling.

## ✨ Features

| Feature | Description |
|---------|-------------|
| **Core Trading** | MARKET, LIMIT orders — both BUY and SELL sides |
| **Stop-Limit** | STOP orders with dual-endpoint strategy (classic → algo fallback) |
| **Enhanced CLI** | Interactive wizard with arrow-key menus, rich panels, validation prompts |
| **Web Dashboard** | Streamlit UI — place orders, view history, tail logs |
| **Security** | API keys from env only, HMAC-SHA256 signing, secret redaction in logs |
| **SQLite Ledger** | Every order attempt persisted locally for audit |
| **Docker Support** | Single-command containerised run |

## 📁 Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py          # Package metadata
│   ├── config.py            # Env loading, constants, enums
│   ├── client.py            # HMAC signing, HTTP, retry/backoff
│   ├── orders.py            # Order placement logic (MARKET/LIMIT/STOP)
│   ├── validators.py        # Input validation (before any network call)
│   ├── logging_config.py    # Console + rotating file handlers
│   ├── storage.py           # SQLite order ledger
│   └── models.py            # OrderRequest / OrderResponse dataclasses
├── cli.py                   # Typer CLI: scriptable + interactive wizard
├── ui/
│   └── app.py               # Streamlit dashboard
├── tests/
│   ├── test_validators.py   # Validator unit tests
│   └── test_orders.py       # Mocked order tests
├── logs/                    # Runtime logs (gitignored)
├── __main__.py              # `python -m trading_bot` entry point
├── .env.example             # Template for API credentials
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## 🚀 Setup

### Prerequisites
- Python 3.10+ (tested with 3.11)
- A [Binance Futures Testnet](https://testnet.binancefuture.com) account with API credentials

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/YOUR_USERNAME/trading-bot.git
cd trading-bot

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure API credentials
cp .env.example .env
# Edit .env and paste your Binance Testnet API key and secret
```

## 📖 Usage

### 1. Scriptable CLI (for grading/scripting)

```bash
# MARKET BUY
python __main__.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# MARKET SELL
python __main__.py --symbol BTCUSDT --side SELL --type MARKET --quantity 0.01

# LIMIT BUY (price below market so it rests)
python __main__.py --symbol BTCUSDT --side BUY --type LIMIT --quantity 0.01 --price 50000

# LIMIT SELL
python __main__.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.5 --price 5000

# STOP (stop-limit) — requires both --price and --stop-price
python __main__.py --symbol BTCUSDT --side SELL --type STOP --quantity 0.01 --price 49000 --stop-price 48000
```

### 2. Interactive Wizard

```bash
# Launch with no arguments
python __main__.py
```

Follow the arrow-key prompts to select symbol, side, type, enter quantity/price, confirm, and submit.

### 3. Web Dashboard

```bash
streamlit run ui/app.py
```

Opens at `http://localhost:8501` — place orders via form, view order history, and tail the log file.

### 4. Docker

```bash
# Build
docker build -t trading-bot .

# Run interactive wizard
docker run -it --env-file .env trading-bot

# Run a specific command
docker run --env-file .env trading-bot --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# Or use Docker Compose (includes dashboard)
docker compose up dashboard
```

### 5. Run Tests

```bash
pytest tests/ -v
```

All tests use mocked HTTP — zero real network calls.

## 🏗️ Architecture

```
CLI / Streamlit UI
       │
       ▼
   OrderService (bot/orders.py)
       │
   ┌───┴───┐
   │       │
Validators  BinanceFuturesClient
(pre-net)  (bot/client.py)
               │
           HMAC-SHA256 signing
               │
           Binance Testnet API
               │
           OrderStorage (SQLite)
```

**Key design decisions:**
- **Validation before network:** All input is validated client-side before any HTTP request is made.
- **Single service layer:** Both CLI and Streamlit import `bot.orders.OrderService` directly — no logic duplication.
- **Retry only on transient errors:** Network/5xx errors retry with exponential backoff; 4xx errors (order rejections) are never retried to prevent duplicate orders.
- **Secret redaction:** API secrets and HMAC signatures are automatically stripped from all log output.

## 🔒 Security Design

| Concern | Implementation |
|---------|---------------|
| **API Key Storage** | Environment variables only (`.env` file, gitignored) |
| **Request Signing** | HMAC-SHA256 with timestamp + recvWindow |
| **Log Redaction** | Custom `RedactSecretsFilter` strips signatures/secrets |
| **No Hardcoded Secrets** | `.env.example` with placeholder values only |
| **Docker** | Secrets via `--env-file`, never baked into image |
| **Input Sanitisation** | All user input validated before network calls |

## 📝 Assumptions & Deviations from the Brief

1. **Base URL:** The assignment brief specifies `https://testnet.binancefuture.com`. This is used as the default base URL. The URL is configurable via the `BINANCE_FUTURES_BASE_URL` environment variable for flexibility.

2. **Stop-Limit endpoint migration:** Since December 2025, Binance migrated conditional order types to a new `/fapi/v1/algoOrder` endpoint. Our implementation tries the classic `/fapi/v1/order` endpoint first (more reliable on testnet), and falls back to the algo endpoint if error `-4120` is returned. Both paths are logged so the evaluator can see exactly which endpoint was used.

3. **Testnet liquidity:** LIMIT orders placed far from market price may remain open indefinitely due to thin testnet liquidity — this is expected behaviour, not a bug.

4. **SQLite ledger:** Added as a "beyond requirements" feature to demonstrate the SQL skill listed in the internship posting.

## 📊 Sample Log Output

### MARKET Order
```
2026-07-01 10:30:15 | INFO     | trading_bot | [a1b2c3d4e5f6] Placing BUY MARKET order: BTCUSDT qty=0.01
2026-07-01 10:30:15 | DEBUG    | trading_bot | [a1b2c3d4e5f6] Attempt 1/3 — POST https://testnet.binancefuture.com/fapi/v1/order?symbol=BTCUSDT&side=BUY&type=MARKET&quantity=0.01&timestamp=...&recvWindow=5000&signature=[REDACTED]
2026-07-01 10:30:16 | DEBUG    | trading_bot | [a1b2c3d4e5f6] Response 200: {"orderId":12345,"status":"FILLED","executedQty":"0.01","avgPrice":"60123.50"...}
2026-07-01 10:30:16 | INFO     | trading_bot | [a1b2c3d4e5f6] ✅ Order placed — ID=12345 status=FILLED execQty=0.01 avgPrice=60123.50
```

### LIMIT Order
```
2026-07-01 10:31:00 | INFO     | trading_bot | [f6e5d4c3b2a1] Placing BUY LIMIT order: BTCUSDT qty=0.01 price=50000.0
2026-07-01 10:31:00 | DEBUG    | trading_bot | [f6e5d4c3b2a1] Attempt 1/3 — POST https://testnet.binancefuture.com/fapi/v1/order?symbol=BTCUSDT&side=BUY&type=LIMIT&quantity=0.01&price=50000.0&timeInForce=GTC&...&signature=[REDACTED]
2026-07-01 10:31:01 | DEBUG    | trading_bot | [f6e5d4c3b2a1] Response 200: {"orderId":12346,"status":"NEW","executedQty":"0","avgPrice":"0"...}
2026-07-01 10:31:01 | INFO     | trading_bot | [f6e5d4c3b2a1] ✅ Order placed — ID=12346 status=NEW execQty=0.0 avgPrice=0.0
```

## 🔮 What I'd Add With More Time

- **WebSocket order updates** — subscribe to `userData` stream for real-time fill notifications instead of polling
- **OCO (One-Cancels-Other) orders** — combine take-profit and stop-loss in a single atomic order
- **Position monitoring** — display current open positions and unrealised PnL in the dashboard
- **Rate limit awareness** — track `X-MBX-USED-WEIGHT` headers and throttle proactively

## 📄 License

MIT — see [LICENSE](LICENSE) for details.
