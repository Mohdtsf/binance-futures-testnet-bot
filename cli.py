"""
CLI entry point — both scriptable commands and interactive wizard.

Usage:
  Scriptable:   python __main__.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
  Interactive:  python __main__.py   (launches menu wizard)
"""

import sys
from typing import Optional

import questionary
import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from bot.client import BinanceFuturesClient, BinanceAPIError, NetworkError
from bot.config import load_config
from bot.logging_config import setup_logging
from bot.models import OrderResponse
from bot.orders import OrderService
from bot.storage import OrderStorage
from bot.validators import ValidationError

console = Console()
app = typer.Typer(
    name="trading_bot",
    help="🤖 Binance Futures Testnet Trading Bot — MARKET, LIMIT & STOP orders",
    no_args_is_help=False,
    invoke_without_command=True,
)


# --------------------------------------------------------------------------
# Rich display helpers
# --------------------------------------------------------------------------
def _render_request_summary(data: dict) -> None:
    """Display order request as a rich panel."""
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Field", style="cyan bold")
    table.add_column("Value", style="white")
    for k, v in data.items():
        table.add_row(k, str(v))
    console.print(Panel(table, title="📋 Order Request", border_style="blue"))


def _render_response(response: OrderResponse) -> None:
    """Display order response as a rich panel."""
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Field", style="cyan bold")
    table.add_column("Value", style="green" if response.success else "red")
    for k, v in response.summary_dict().items():
        table.add_row(k, str(v))

    if response.success:
        console.print(Panel(table, title="✅ Order Placed Successfully", border_style="green"))
    else:
        console.print(Panel(table, title="❌ Order Failed", border_style="red"))


# --------------------------------------------------------------------------
# Shared order execution (used by both CLI command and wizard)
# --------------------------------------------------------------------------
def _execute_order(
    service: OrderService,
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: Optional[float] = None,
    stop_price: Optional[float] = None,
) -> None:
    """Validate, display summary, place order, display result."""
    from bot.models import OrderRequest

    # Show request summary
    preview = {
        "Symbol": symbol.upper(),
        "Side": side.upper(),
        "Type": order_type.upper(),
        "Quantity": quantity,
    }
    if price:
        preview["Price"] = price
    if stop_price:
        preview["Stop Price"] = stop_price
    _render_request_summary(preview)

    try:
        response = service.place_order(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
        )
        _render_response(response)
        if not response.success:
            raise typer.Exit(code=1)

    except ValidationError as exc:
        console.print(f"[bold red]Validation Error:[/] {exc}")
        raise typer.Exit(code=1)
    except BinanceAPIError as exc:
        console.print(f"[bold red]API Error ({exc.code}):[/] {exc.msg}")
        raise typer.Exit(code=1)
    except NetworkError as exc:
        console.print(f"[bold red]Network Error:[/] {exc}")
        raise typer.Exit(code=1)


# --------------------------------------------------------------------------
# Scriptable CLI command
# --------------------------------------------------------------------------
@app.command()
def order(
    symbol: Optional[str] = typer.Option(None, "--symbol", "-s", help="Trading pair (e.g., BTCUSDT)"),
    side: Optional[str] = typer.Option(None, "--side", help="BUY or SELL"),
    order_type: Optional[str] = typer.Option(None, "--type", "-t", help="MARKET, LIMIT, or STOP"),
    quantity: Optional[float] = typer.Option(None, "--quantity", "-q", help="Order quantity"),
    price: Optional[float] = typer.Option(None, "--price", "-p", help="Limit/Stop price"),
    stop_price: Optional[float] = typer.Option(None, "--stop-price", help="Stop trigger price (STOP orders only)"),
) -> None:
    """Place an order on Binance Futures Testnet."""
    # If no args provided, launch the interactive wizard
    if all(v is None for v in [symbol, side, order_type, quantity]):
        _interactive_wizard()
        return

    # Scriptable mode — all required args must be present
    missing = []
    if not symbol:
        missing.append("--symbol")
    if not side:
        missing.append("--side")
    if not order_type:
        missing.append("--type")
    if quantity is None:
        missing.append("--quantity")
    if missing:
        console.print(f"[bold red]Missing required options:[/] {', '.join(missing)}")
        console.print("Run [cyan]python -m trading_bot --help[/] for usage.")
        raise typer.Exit(code=1)

    config = load_config()
    setup_logging(config.log_dir)
    client = BinanceFuturesClient(config)
    storage = OrderStorage(config.db_path)
    service = OrderService(client, storage)

    _execute_order(service, symbol, side, order_type, quantity, price, stop_price)


# --------------------------------------------------------------------------
# Interactive wizard
# --------------------------------------------------------------------------
def _interactive_wizard() -> None:
    """Arrow-key driven order wizard with validation at each step."""
    console.print(
        Panel(
            "[bold cyan]🤖 Binance Futures Testnet Trading Bot[/]\n"
            "[dim]Interactive order wizard — follow the prompts below.[/]",
            border_style="cyan",
        )
    )

    config = load_config()
    setup_logging(config.log_dir)

    # Test connectivity first
    client = BinanceFuturesClient(config)
    console.print("[dim]Testing API connectivity…[/]", end=" ")
    if client.ping():
        console.print("[green]✓ Connected[/]")
    else:
        console.print("[yellow]⚠ Ping failed — proceeding anyway (testnet may be slow)[/]")

    storage = OrderStorage(config.db_path)
    service = OrderService(client, storage)

    while True:
        console.print()

        # Symbol
        symbol = questionary.text(
            "Trading symbol (e.g., BTCUSDT):",
            validate=lambda s: len(s.strip()) >= 3 or "Symbol must be at least 3 characters",
        ).ask()
        if symbol is None:
            break

        # Side
        side = questionary.select(
            "Order side:", choices=["BUY", "SELL"],
        ).ask()
        if side is None:
            break

        # Order type
        order_type = questionary.select(
            "Order type:", choices=["MARKET", "LIMIT", "STOP"],
        ).ask()
        if order_type is None:
            break

        # Quantity
        qty_str = questionary.text(
            "Quantity:",
            validate=lambda q: (q.replace(".", "", 1).isdigit() and float(q) > 0)
            or "Must be a positive number",
        ).ask()
        if qty_str is None:
            break
        quantity = float(qty_str)

        # Price (for LIMIT and STOP)
        price = None
        if order_type in ("LIMIT", "STOP"):
            price_str = questionary.text(
                "Price:",
                validate=lambda p: (p.replace(".", "", 1).isdigit() and float(p) > 0)
                or "Must be a positive number",
            ).ask()
            if price_str is None:
                break
            price = float(price_str)

        # Stop price (for STOP only)
        stop_price = None
        if order_type == "STOP":
            sp_str = questionary.text(
                "Stop (trigger) price:",
                validate=lambda p: (p.replace(".", "", 1).isdigit() and float(p) > 0)
                or "Must be a positive number",
            ).ask()
            if sp_str is None:
                break
            stop_price = float(sp_str)

        # Confirmation
        confirm = questionary.confirm("Submit this order?", default=True).ask()
        if not confirm:
            console.print("[yellow]Order cancelled.[/]")
            continue

        _execute_order(service, symbol, side, order_type, quantity, price, stop_price)

        # Another order?
        again = questionary.confirm("Place another order?", default=False).ask()
        if not again:
            break

    console.print("[dim]Goodbye! 👋[/]")
