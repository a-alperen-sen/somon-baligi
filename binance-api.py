import os
import time
from decimal import Decimal, ROUND_DOWN
from typing import Optional

from binance.client import Client
from binance.enums import (
    SIDE_BUY,
    SIDE_SELL,
    ORDER_TYPE_MARKET,
    ORDER_TYPE_LIMIT,
    TIME_IN_FORCE_GTC,
    FUTURE_ORDER_TYPE_MARKET,
    FUTURE_ORDER_TYPE_LIMIT,
)
from binance.exceptions import BinanceAPIException, BinanceRequestException

# ---------------------------------------------------------------------------
# Optionally used for WebSocket streams (see Section 7)
# ---------------------------------------------------------------------------
from binance import ThreadedWebsocketManager


class BinanceAPI:
    """Binance API wrapper for spot and USDT-M futures trading."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
        testnet: bool = False,
    ):
        self.api_key = api_key or os.getenv("BINANCE_API_KEY")
        self.api_secret = api_secret or os.getenv("BINANCE_API_SECRET")

        if not self.api_key or not self.api_secret:
            raise ValueError(
                "API key and secret are required. "
                "Pass them directly or set BINANCE_API_KEY / BINANCE_API_SECRET env vars."
            )

        self.testnet = testnet
        self.client = Client(self.api_key, self.api_secret, testnet=testnet)

        # Cache for exchange info so we don't fetch it on every order
        self._spot_exchange_info: Optional[dict] = None
        self._futures_exchange_info: Optional[dict] = None

    # ======================================================================
    # 1. ACCOUNT & BALANCE
    # ======================================================================

    def get_spot_balances(self, hide_zero: bool = True) -> list[dict]:
        """Return spot account balances."""
        account = self.client.get_account()
        balances = account["balances"]
        if hide_zero:
            balances = [
                b for b in balances
                if float(b["free"]) > 0 or float(b["locked"]) > 0
            ]
        return balances

    def get_spot_balance(self, asset: str) -> dict:
        """Return free and locked balance for a single spot asset."""
        balance = self.client.get_asset_balance(asset=asset.upper())
        return balance

    def get_futures_balances(self, hide_zero: bool = True) -> list[dict]:
        """Return USDT-M futures account balances."""
        balances = self.client.futures_account_balance()
        if hide_zero:
            balances = [b for b in balances if float(b["balance"]) > 0]
        return balances

    def get_futures_account(self) -> dict:
        """Return full futures account info (positions, margin, PnL, etc.)."""
        return self.client.futures_account()

    def get_futures_positions(self, hide_zero: bool = True) -> list[dict]:
        """Return open futures positions."""
        account = self.client.futures_account()
        positions = account["positions"]
        if hide_zero:
            positions = [p for p in positions if float(p["positionAmt"]) != 0]
        return positions

    # ======================================================================
    # 2. MARKET DATA
    # ======================================================================

    def get_price(self, symbol: str) -> float:
        """Current price for a symbol (works for both spot and futures)."""
        ticker = self.client.get_symbol_ticker(symbol=symbol.upper())
        return float(ticker["price"])

    def get_futures_price(self, symbol: str) -> float:
        """Current mark price for a futures symbol."""
        ticker = self.client.futures_mark_price(symbol=symbol.upper())
        return float(ticker["markPrice"])

    def get_klines(
        self,
        symbol: str,
        interval: str = Client.KLINE_INTERVAL_1HOUR,
        limit: int = 500,
        start_str: Optional[str] = None,
        end_str: Optional[str] = None,
    ) -> list[list]:
        """Fetch historical klines/candlesticks.

        Args:
            symbol:    e.g. "BTCUSDT"
            interval:  e.g. Client.KLINE_INTERVAL_1HOUR, "15m", "1d"
            limit:     max 1000
            start_str: e.g. "1 Jan, 2025" or millisecond timestamp
            end_str:   same format as start_str

        Returns:
            List of OHLCV candles. Each candle is a list:
            [open_time, open, high, low, close, volume, close_time,
             quote_asset_volume, num_trades, taker_buy_base_vol,
             taker_buy_quote_vol, ignore]
        """
        kwargs = dict(symbol=symbol.upper(), interval=interval, limit=limit)
        if start_str:
            kwargs["start_str"] = start_str
        if end_str:
            kwargs["end_str"] = end_str
        return self.client.get_klines(**kwargs)

    def get_futures_klines(
        self,
        symbol: str,
        interval: str = Client.KLINE_INTERVAL_1HOUR,
        limit: int = 500,
        start_str: Optional[str] = None,
        end_str: Optional[str] = None,
    ) -> list[list]:
        """Fetch futures klines. Same return format as get_klines."""
        kwargs = dict(symbol=symbol.upper(), interval=interval, limit=limit)
        if start_str:
            kwargs["start_str"] = start_str
        if end_str:
            kwargs["end_str"] = end_str
        return self.client.futures_klines(**kwargs)

    def get_orderbook(self, symbol: str, limit: int = 100) -> dict:
        """Return order book (bids + asks) for a symbol."""
        return self.client.get_order_book(symbol=symbol.upper(), limit=limit)

    def get_recent_trades(self, symbol: str, limit: int = 500) -> list[dict]:
        """Return recent trades for a symbol."""
        return self.client.get_recent_trades(symbol=symbol.upper(), limit=limit)

    # ======================================================================
    # 3. SPOT ORDERS
    # ======================================================================

    def spot_market_buy(self, symbol: str, quantity: float) -> dict:
        """Place a spot market buy order."""
        return self.client.create_order(
            symbol=symbol.upper(),
            side=SIDE_BUY,
            type=ORDER_TYPE_MARKET,
            quantity=self._format_quantity(symbol, quantity, futures=False),
        )

    def spot_market_sell(self, symbol: str, quantity: float) -> dict:
        """Place a spot market sell order."""
        return self.client.create_order(
            symbol=symbol.upper(),
            side=SIDE_SELL,
            type=ORDER_TYPE_MARKET,
            quantity=self._format_quantity(symbol, quantity, futures=False),
        )

    def spot_limit_buy(self, symbol: str, quantity: float, price: float) -> dict:
        """Place a spot limit buy order (GTC)."""
        return self.client.create_order(
            symbol=symbol.upper(),
            side=SIDE_BUY,
            type=ORDER_TYPE_LIMIT,
            timeInForce=TIME_IN_FORCE_GTC,
            quantity=self._format_quantity(symbol, quantity, futures=False),
            price=self._format_price(symbol, price, futures=False),
        )

    def spot_limit_sell(self, symbol: str, quantity: float, price: float) -> dict:
        """Place a spot limit sell order (GTC)."""
        return self.client.create_order(
            symbol=symbol.upper(),
            side=SIDE_SELL,
            type=ORDER_TYPE_LIMIT,
            timeInForce=TIME_IN_FORCE_GTC,
            quantity=self._format_quantity(symbol, quantity, futures=False),
            price=self._format_price(symbol, price, futures=False),
        )

    def spot_market_buy_quote(self, symbol: str, quote_amount: float) -> dict:
        """Buy by specifying how much quote currency to spend (e.g. 100 USDT)."""
        return self.client.create_order(
            symbol=symbol.upper(),
            side=SIDE_BUY,
            type=ORDER_TYPE_MARKET,
            quoteOrderQty=quote_amount,
        )

    # ======================================================================
    # 4. FUTURES ORDERS (USDT-M)
    # ======================================================================

    def futures_market_buy(self, symbol: str, quantity: float) -> dict:
        """Open/add to a long position (market)."""
        return self.client.futures_create_order(
            symbol=symbol.upper(),
            side=SIDE_BUY,
            type=FUTURE_ORDER_TYPE_MARKET,
            quantity=self._format_quantity(symbol, quantity, futures=True),
        )

    def futures_market_sell(self, symbol: str, quantity: float) -> dict:
        """Open/add to a short position (market)."""
        return self.client.futures_create_order(
            symbol=symbol.upper(),
            side=SIDE_SELL,
            type=FUTURE_ORDER_TYPE_MARKET,
            quantity=self._format_quantity(symbol, quantity, futures=True),
        )

    def futures_limit_buy(self, symbol: str, quantity: float, price: float,
                          reduce_only: bool = False) -> dict:
        """Limit buy on futures (GTC)."""
        kwargs = dict(
            symbol=symbol.upper(),
            side=SIDE_BUY,
            type=FUTURE_ORDER_TYPE_LIMIT,
            timeInForce=TIME_IN_FORCE_GTC,
            quantity=self._format_quantity(symbol, quantity, futures=True),
            price=self._format_price(symbol, price, futures=True),
        )
        if reduce_only:
            kwargs["reduceOnly"] = "true"
        return self.client.futures_create_order(**kwargs)

    def futures_limit_sell(self, symbol: str, quantity: float, price: float,
                           reduce_only: bool = False) -> dict:
        """Limit sell on futures (GTC)."""
        kwargs = dict(
            symbol=symbol.upper(),
            side=SIDE_SELL,
            type=FUTURE_ORDER_TYPE_LIMIT,
            timeInForce=TIME_IN_FORCE_GTC,
            quantity=self._format_quantity(symbol, quantity, futures=True),
            price=self._format_price(symbol, price, futures=True),
        )
        if reduce_only:
            kwargs["reduceOnly"] = "true"
        return self.client.futures_create_order(**kwargs)

    def futures_close_position(self, symbol: str) -> Optional[dict]:
        """Close an entire futures position (long or short) at market price.

        Returns the order response, or None if there's no open position.
        """
        symbol = symbol.upper()
        positions = self.client.futures_position_information(symbol=symbol)
        for pos in positions:
            amt = float(pos["positionAmt"])
            if amt == 0:
                continue
            side = SIDE_SELL if amt > 0 else SIDE_BUY
            return self.client.futures_create_order(
                symbol=symbol,
                side=side,
                type=FUTURE_ORDER_TYPE_MARKET,
                quantity=abs(amt),
            )
        return None

    # ======================================================================
    # 5. FUTURES CONFIGURATION
    # ======================================================================

    def set_leverage(self, symbol: str, leverage: int) -> dict:
        """Set leverage for a futures symbol (1-125)."""
        return self.client.futures_change_leverage(
            symbol=symbol.upper(), leverage=leverage
        )

    def set_margin_type(self, symbol: str, margin_type: str = "ISOLATED") -> dict:
        """Set margin type: 'ISOLATED' or 'CROSSED'.

        Raises BinanceAPIException if already set to the requested type
        (error code -4046). This is safe to ignore.
        """
        try:
            return self.client.futures_change_margin_type(
                symbol=symbol.upper(), marginType=margin_type.upper()
            )
        except BinanceAPIException as e:
            if e.code == -4046:  # "No need to change margin type."
                return {"msg": f"Already set to {margin_type}"}
            raise

    # ======================================================================
    # 6. ORDER MANAGEMENT
    # ======================================================================

    def get_open_spot_orders(self, symbol: Optional[str] = None) -> list[dict]:
        """List open spot orders. Optionally filter by symbol."""
        kwargs = {}
        if symbol:
            kwargs["symbol"] = symbol.upper()
        return self.client.get_open_orders(**kwargs)

    def get_open_futures_orders(self, symbol: Optional[str] = None) -> list[dict]:
        """List open futures orders."""
        kwargs = {}
        if symbol:
            kwargs["symbol"] = symbol.upper()
        return self.client.futures_get_open_orders(**kwargs)

    def cancel_spot_order(self, symbol: str, order_id: int) -> dict:
        """Cancel a specific spot order."""
        return self.client.cancel_order(symbol=symbol.upper(), orderId=order_id)

    def cancel_futures_order(self, symbol: str, order_id: int) -> dict:
        """Cancel a specific futures order."""
        return self.client.futures_cancel_order(symbol=symbol.upper(), orderId=order_id)

    def cancel_all_spot_orders(self, symbol: str) -> dict:
        """Cancel all open spot orders for a symbol."""
        return self.client.cancel_open_orders(symbol=symbol.upper())

    def cancel_all_futures_orders(self, symbol: str) -> dict:
        """Cancel all open futures orders for a symbol."""
        return self.client.futures_cancel_all_open_orders(symbol=symbol.upper())

    def get_spot_order_status(self, symbol: str, order_id: int) -> dict:
        """Check status of a spot order."""
        return self.client.get_order(symbol=symbol.upper(), orderId=order_id)

    def get_futures_order_status(self, symbol: str, order_id: int) -> dict:
        """Check status of a futures order."""
        return self.client.futures_get_order(symbol=symbol.upper(), orderId=order_id)

    # ======================================================================
    # 7. WEBSOCKET STREAMS (remove this section if you don't need real-time data)
    # ======================================================================

    def start_kline_stream(
        self,
        symbol: str,
        interval: str,
        callback,
        futures: bool = False,
    ) -> ThreadedWebsocketManager:
        """Start a real-time kline/candlestick WebSocket stream.

        Args:
            symbol:   e.g. "BTCUSDT"
            interval: e.g. "1m", "5m", "1h"
            callback: function(msg) called on every update.
                      msg is a dict with keys like 'k' (kline data).
            futures:  if True, subscribe to the futures stream.

        Returns:
            The ThreadedWebsocketManager instance. Call .stop() to shut down.

        Example callback:
            def handle_kline(msg):
                if msg.get("e") == "error":
                    print(f"Stream error: {msg}")
                    return
                kline = msg["k"]
                print(f"{kline['s']} {kline['i']} close={kline['c']}")
        """
        twm = ThreadedWebsocketManager(
            api_key=self.api_key, api_secret=self.api_secret, testnet=self.testnet
        )
        twm.start()
        if futures:
            twm.start_kline_futures_socket(
                callback=callback, symbol=symbol.upper(), interval=interval
            )
        else:
            twm.start_kline_socket(
                callback=callback, symbol=symbol.upper(), interval=interval
            )
        return twm

    def start_user_data_stream(
        self, callback, futures: bool = False
    ) -> ThreadedWebsocketManager:
        """Start a user data WebSocket stream (order updates, balance changes).

        Args:
            callback: function(msg) called on every account event.
            futures:  if True, subscribe to the futures user data stream.

        Returns:
            The ThreadedWebsocketManager instance. Call .stop() to shut down.
        """
        twm = ThreadedWebsocketManager(
            api_key=self.api_key, api_secret=self.api_secret, testnet=self.testnet
        )
        twm.start()
        if futures:
            twm.start_futures_user_socket(callback=callback)
        else:
            twm.start_user_socket(callback=callback)
        return twm

    # ======================================================================
    # 8. UTILITY / HELPERS
    # ======================================================================

    def get_spot_exchange_info(self) -> dict:
        """Fetch and cache spot exchange info (filters, precision, etc.)."""
        if self._spot_exchange_info is None:
            self._spot_exchange_info = self.client.get_exchange_info()
        return self._spot_exchange_info

    def get_futures_exchange_info(self) -> dict:
        """Fetch and cache futures exchange info."""
        if self._futures_exchange_info is None:
            self._futures_exchange_info = self.client.futures_exchange_info()
        return self._futures_exchange_info

    def _get_symbol_filters(self, symbol: str, futures: bool = False) -> dict:
        """Get filters for a symbol as a dict keyed by filterType."""
        info = (
            self.get_futures_exchange_info() if futures else self.get_spot_exchange_info()
        )
        for s in info["symbols"]:
            if s["symbol"] == symbol.upper():
                return {f["filterType"]: f for f in s["filters"]}
        raise ValueError(f"Symbol {symbol} not found in exchange info")

    def _format_quantity(self, symbol: str, quantity: float, futures: bool) -> str:
        """Round quantity down to the allowed step size."""
        filters = self._get_symbol_filters(symbol.upper(), futures)
        lot_filter = filters.get("LOT_SIZE") or filters.get("MARKET_LOT_SIZE", {})
        step_size = lot_filter.get("stepSize", "0.001")
        precision = self._step_to_precision(step_size)
        return str(Decimal(str(quantity)).quantize(Decimal(step_size), rounding=ROUND_DOWN))

    def _format_price(self, symbol: str, price: float, futures: bool) -> str:
        """Round price to the allowed tick size."""
        filters = self._get_symbol_filters(symbol.upper(), futures)
        tick_size = filters["PRICE_FILTER"]["tickSize"]
        return str(Decimal(str(price)).quantize(Decimal(tick_size), rounding=ROUND_DOWN))

    @staticmethod
    def _step_to_precision(step_size: str) -> int:
        """Convert a step size string like '0.001' to precision int 3."""
        d = Decimal(step_size)
        return max(0, -d.as_tuple().exponent)

    def server_time(self) -> int:
        """Return Binance server time in milliseconds."""
        return self.client.get_server_time()["serverTime"]

    def ping(self) -> bool:
        """Check connectivity to Binance."""
        try:
            self.client.ping()
            return True
        except (BinanceAPIException, BinanceRequestException):
            return False
