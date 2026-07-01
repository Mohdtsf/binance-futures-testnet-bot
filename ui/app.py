"""
Lightweight Web Dashboard — Streamlit.

Run with: streamlit run ui/app.py

Imports bot.orders directly (no shell-out to CLI) so both interfaces
share the exact same business logic.
"""

import sys
from pathlib import Path

# Ensure project root is on the path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

import streamlit as st
import pandas as pd

from bot.client import BinanceFuturesClient, BinanceAPIError, NetworkError
from bot.config import load_config, ConfigError
from bot.logging_config import setup_logging
from bot.orders import OrderService
from bot.storage import OrderStorage
from bot.validators import ValidationError


# --------------------------------------------------------------------------
# Page config
# --------------------------------------------------------------------------
st.set_page_config(
    page_title="Trading Bot Dashboard",
    page_icon="🤖",
    layout="wide",
)

st.markdown("""
<style>
    .stApp { max-width: 1200px; margin: 0 auto; }
    div[data-testid="stMetric"] { background: #1a1a2e; padding: 1rem; border-radius: 0.5rem; }
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Init services (cached across Streamlit reruns)
# --------------------------------------------------------------------------
@st.cache_resource
def _init_services():
    try:
        config = load_config()
    except SystemExit:
        st.error(
            "⚠️ Missing API credentials. Copy `.env.example` to `.env` "
            "and fill in your Binance Testnet API key and secret."
        )
        st.stop()

    setup_logging(config.log_dir)
    client = BinanceFuturesClient(config)
    storage = OrderStorage(config.db_path)
    service = OrderService(client, storage)
    return config, client, storage, service


config, client, storage, service = _init_services()


# --------------------------------------------------------------------------
# Header
# --------------------------------------------------------------------------
st.title("🤖 Trading Bot Dashboard")
st.caption("Binance Futures Testnet (USDT-M) — no real funds involved")

# Connectivity indicator
col_status, _ = st.columns([1, 3])
with col_status:
    if client.ping():
        st.success("✅ API Connected")
    else:
        st.warning("⚠️ API unreachable — orders may fail")


# --------------------------------------------------------------------------
# Order Form
# --------------------------------------------------------------------------
st.header("📝 Place an Order")

col1, col2, col3 = st.columns(3)

with col1:
    symbol = st.text_input("Symbol", value="BTCUSDT", max_chars=20).upper()
    side = st.selectbox("Side", ["BUY", "SELL"])

with col2:
    order_type = st.selectbox("Order Type", ["MARKET", "LIMIT", "STOP"])
    quantity = st.number_input("Quantity", min_value=0.0001, value=0.01, step=0.01, format="%.4f")

with col3:
    price = None
    stop_price = None
    if order_type in ("LIMIT", "STOP"):
        price = st.number_input("Price", min_value=0.01, value=50000.0, step=100.0, format="%.2f")
    if order_type == "STOP":
        stop_price = st.number_input("Stop Price", min_value=0.01, value=49000.0, step=100.0, format="%.2f")


# Submit button
if st.button("🚀 Place Order", type="primary", use_container_width=True):
    with st.spinner("Placing order…"):
        try:
            response = service.place_order(
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
                stop_price=stop_price,
            )

            if response.success:
                st.success(f"✅ Order placed! ID: {response.order_id} — Status: {response.status}")
                col_a, col_b, col_c = st.columns(3)
                col_a.metric("Order ID", response.order_id)
                col_b.metric("Executed Qty", response.executed_qty)
                col_c.metric("Avg Price", response.avg_price)
            else:
                st.error(f"❌ Order failed: {response.error_message}")

        except ValidationError as exc:
            st.error(f"⚠️ Validation Error: {exc}")
        except BinanceAPIError as exc:
            st.error(f"❌ API Error ({exc.code}): {exc.msg}")
        except NetworkError as exc:
            st.error(f"🌐 Network Error: {exc}")


# --------------------------------------------------------------------------
# Order History
# --------------------------------------------------------------------------
st.header("📊 Order History")

orders = storage.recent_orders(limit=25)
if orders:
    df = pd.DataFrame(orders)
    display_cols = [
        "id", "created_at", "symbol", "side", "order_type",
        "quantity", "price", "stop_price", "binance_order_id",
        "status", "executed_qty", "avg_price",
    ]
    available_cols = [c for c in display_cols if c in df.columns]
    st.dataframe(df[available_cols], use_container_width=True, hide_index=True)
else:
    st.info("No orders placed yet. Use the form above to place your first order!")


# --------------------------------------------------------------------------
# Log Viewer
# --------------------------------------------------------------------------
st.header("📜 Recent Logs")

log_file = config.log_dir / "trading_bot.log"
if log_file.exists():
    with open(log_file, "r") as f:
        lines = f.readlines()
    # Show last 50 lines
    tail = "".join(lines[-50:])
    st.code(tail, language="log")
else:
    st.info("No log file yet. Place an order to generate logs.")
