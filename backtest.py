import csv
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


# =========================================================================
# LOGGING SETUP
# =========================================================================

def setup_logger(
    name: str = "backtest",
    log_file: Optional[str] = None,
    level: int = logging.INFO,
) -> logging.Logger:
    """Create a logger that writes to both console and (optionally) a file.

    Console output is concise (level + message).
    File output includes timestamps and is tab-separated for easy parsing.
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.handlers.clear()

    console_fmt = logging.Formatter("%(levelname)-8s %(message)s")
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(console_fmt)
    logger.addHandler(console_handler)

    if log_file:
        file_fmt = logging.Formatter(
            "%(asctime)s\t%(levelname)s\t%(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )
        file_handler = logging.FileHandler(log_file, mode="w")
        file_handler.setFormatter(file_fmt)
        logger.addHandler(file_handler)

    return logger


# =========================================================================
# DATA STRUCTURES
# =========================================================================

@dataclass
class Candle:
    """One OHLCV candlestick — same fields as Binance kline."""
    timestamp: int      # open time in ms
    open: float
    high: float
    low: float
    close: float
    volume: float

    @property
    def dt(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp / 1000, tz=timezone.utc)


@dataclass
class Fill:
    """A single simulated fill."""
    timestamp: int
    symbol: str
    side: str           # "BUY" or "SELL"
    order_type: str     # "MARKET" or "LIMIT"
    quantity: float
    price: float
    fee: float
    pnl: float          # realized PnL for this fill (futures only)


@dataclass
class _Position:
    """Internal position tracker for one symbol."""
    symbol: str
    side: str = ""      # "LONG", "SHORT", or "" (flat)
    quantity: float = 0.0
    entry_price: float = 0.0


@dataclass
class BacktestResult:
    """Summary returned by BacktestEngine.run()."""
    initial_balance: float
    final_balance: float
    net_pnl: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    max_drawdown: float             # as a positive fraction (0.05 = 5%)
    max_drawdown_amount: float
    peak_balance: float
    fills: list[Fill]
    equity_curve: list[dict]        # [{"timestamp": ..., "equity": ...}, ...]

    def summary(self) -> str:
        return (
            f"{'='*50}\n"
            f"  BACKTEST RESULTS\n"
            f"{'='*50}\n"
            f"  Initial balance : {self.initial_balance:>14.2f} USDT\n"
            f"  Final balance   : {self.final_balance:>14.2f} USDT\n"
            f"  Net PnL         : {self.net_pnl:>+14.2f} USDT ({self.net_pnl / self.initial_balance:+.2%})\n"
            f"  Total trades    : {self.total_trades:>14d}\n"
            f"  Winning trades  : {self.winning_trades:>14d}\n"
            f"  Losing trades   : {self.losing_trades:>14d}\n"
            f"  Win rate        : {self.win_rate:>13.1%}\n"
            f"  Max drawdown    : {self.max_drawdown:>13.2%} ({self.max_drawdown_amount:.2f} USDT)\n"
            f"  Peak balance    : {self.peak_balance:>14.2f} USDT\n"
            f"{'='*50}"
        )


# =========================================================================
# SIMULATED EXCHANGE — mirrors BinanceAPI method signatures
# =========================================================================

class BacktestExchange:
    """Drop-in replacement for BinanceAPI that runs against historical data.

    Supports:
      - Spot balances and market/limit orders
      - Futures positions, market/limit orders, leverage, short selling
      - Simulated trading fees
      - Limit order matching against candle high/low

    Does NOT simulate:
      - Slippage beyond the fee model
      - Partial fills
      - Order book depth / liquidity constraints
      - Funding rates

    Usage:
        exchange = BacktestExchange(initial_balance=10_000)
        exchange.set_candle(candle)          # feed candles one at a time
        exchange.futures_market_buy(...)     # same API as BinanceAPI
    """

    def __init__(
        self,
        initial_balance: float = 10_000.0,
        trading_fee: float = 0.001,       # 0.1% per trade (taker)
        maker_fee: float = 0.0005,        # 0.05% for limit fills
        leverage: int = 1,
        logger: Optional[logging.Logger] = None,
    ):
        self.initial_balance = initial_balance
        self.balance = initial_balance      # free USDT
        self.trading_fee = trading_fee
        self.maker_fee = maker_fee
        self.leverage = leverage
        self.log = logger or logging.getLogger("backtest")

        # Current candle (set before each step)
        self._candle: Optional[Candle] = None

        # Positions keyed by symbol
        self._positions: dict[str, _Position] = {}

        # Pending limit orders
        self._open_orders: list[dict] = []
        self._next_order_id = 1

        # Trade history
        self.fills: list[Fill] = []

        # Equity tracking
        self.equity_curve: list[dict] = []
        self.peak_balance = initial_balance

    # ------------------------------------------------------------------
    # Candle feeding
    # ------------------------------------------------------------------

    def set_candle(self, candle: Candle):
        """Advance the simulation to the next candle.

        This also attempts to fill any pending limit orders.
        """
        self._candle = candle
        self._try_fill_limit_orders()
        self._record_equity()

    # ------------------------------------------------------------------
    # 1. ACCOUNT & BALANCE  (mirrors BinanceAPI section 1)
    # ------------------------------------------------------------------

    def get_spot_balances(self, hide_zero: bool = True) -> list[dict]:
        return [{"asset": "USDT", "free": str(self.balance), "locked": "0"}]

    def get_spot_balance(self, asset: str) -> dict:
        if asset.upper() == "USDT":
            return {"asset": "USDT", "free": str(self.balance), "locked": "0"}
        return {"asset": asset.upper(), "free": "0", "locked": "0"}

    def get_futures_balances(self, hide_zero: bool = True) -> list[dict]:
        return [{"asset": "USDT", "balance": str(self.balance),
                 "availableBalance": str(self.balance)}]

    def get_futures_account(self) -> dict:
        positions = []
        for pos in self._positions.values():
            upnl = self._unrealized_pnl(pos)
            positions.append({
                "symbol": pos.symbol,
                "positionAmt": str(pos.quantity if pos.side == "LONG" else -pos.quantity),
                "entryPrice": str(pos.entry_price),
                "unrealizedProfit": str(upnl),
            })
        return {
            "totalWalletBalance": str(self.balance),
            "totalUnrealizedProfit": str(sum(
                self._unrealized_pnl(p) for p in self._positions.values()
            )),
            "positions": positions,
        }

    def get_futures_positions(self, hide_zero: bool = True) -> list[dict]:
        account = self.get_futures_account()
        positions = account["positions"]
        if hide_zero:
            positions = [p for p in positions if float(p["positionAmt"]) != 0]
        return positions

    # ------------------------------------------------------------------
    # 2. MARKET DATA  (mirrors BinanceAPI section 2)
    # ------------------------------------------------------------------

    def get_price(self, symbol: str) -> float:
        self._require_candle()
        return self._candle.close

    def get_futures_price(self, symbol: str) -> float:
        return self.get_price(symbol)

    # get_klines / get_futures_klines are not needed — data is fed externally.
    # get_orderbook / get_recent_trades are not simulated.

    # ------------------------------------------------------------------
    # 3. SPOT ORDERS  (mirrors BinanceAPI section 3)
    # ------------------------------------------------------------------

    def spot_market_buy(self, symbol: str, quantity: float) -> dict:
        return self._execute_market("SPOT", symbol, "BUY", quantity)

    def spot_market_sell(self, symbol: str, quantity: float) -> dict:
        return self._execute_market("SPOT", symbol, "SELL", quantity)

    def spot_limit_buy(self, symbol: str, quantity: float, price: float) -> dict:
        return self._place_limit("SPOT", symbol, "BUY", quantity, price)

    def spot_limit_sell(self, symbol: str, quantity: float, price: float) -> dict:
        return self._place_limit("SPOT", symbol, "SELL", quantity, price)

    def spot_market_buy_quote(self, symbol: str, quote_amount: float) -> dict:
        self._require_candle()
        price = self._candle.close
        quantity = quote_amount / price
        return self._execute_market("SPOT", symbol, "BUY", quantity)

    # ------------------------------------------------------------------
    # 4. FUTURES ORDERS  (mirrors BinanceAPI section 4)
    # ------------------------------------------------------------------

    def futures_market_buy(self, symbol: str, quantity: float) -> dict:
        return self._execute_market("FUTURES", symbol, "BUY", quantity)

    def futures_market_sell(self, symbol: str, quantity: float) -> dict:
        return self._execute_market("FUTURES", symbol, "SELL", quantity)

    def futures_limit_buy(self, symbol: str, quantity: float, price: float,
                          reduce_only: bool = False) -> dict:
        return self._place_limit("FUTURES", symbol, "BUY", quantity, price,
                                 reduce_only=reduce_only)

    def futures_limit_sell(self, symbol: str, quantity: float, price: float,
                           reduce_only: bool = False) -> dict:
        return self._place_limit("FUTURES", symbol, "SELL", quantity, price,
                                 reduce_only=reduce_only)

    def futures_close_position(self, symbol: str) -> Optional[dict]:
        symbol = symbol.upper()
        pos = self._positions.get(symbol)
        if not pos or pos.quantity == 0:
            return None
        if pos.side == "LONG":
            return self.futures_market_sell(symbol, pos.quantity)
        else:
            return self.futures_market_buy(symbol, pos.quantity)

    # ------------------------------------------------------------------
    # 5. FUTURES CONFIGURATION  (mirrors BinanceAPI section 5)
    # ------------------------------------------------------------------

    def set_leverage(self, symbol: str, leverage: int) -> dict:
        self.leverage = leverage
        self.log.info(f"Leverage set to {leverage}x for {symbol.upper()}")
        return {"leverage": leverage, "symbol": symbol.upper()}

    def set_margin_type(self, symbol: str, margin_type: str = "ISOLATED") -> dict:
        self.log.info(f"Margin type set to {margin_type} for {symbol.upper()} (simulated)")
        return {"msg": f"Set to {margin_type}"}

    # ------------------------------------------------------------------
    # 6. ORDER MANAGEMENT  (mirrors BinanceAPI section 6)
    # ------------------------------------------------------------------

    def get_open_spot_orders(self, symbol: Optional[str] = None) -> list[dict]:
        return self._get_open_orders("SPOT", symbol)

    def get_open_futures_orders(self, symbol: Optional[str] = None) -> list[dict]:
        return self._get_open_orders("FUTURES", symbol)

    def cancel_spot_order(self, symbol: str, order_id: int) -> dict:
        return self._cancel_order(order_id)

    def cancel_futures_order(self, symbol: str, order_id: int) -> dict:
        return self._cancel_order(order_id)

    def cancel_all_spot_orders(self, symbol: str) -> dict:
        return self._cancel_all("SPOT", symbol)

    def cancel_all_futures_orders(self, symbol: str) -> dict:
        return self._cancel_all("FUTURES", symbol)

    def get_spot_order_status(self, symbol: str, order_id: int) -> dict:
        return self._find_order(order_id)

    def get_futures_order_status(self, symbol: str, order_id: int) -> dict:
        return self._find_order(order_id)

    # ------------------------------------------------------------------
    # 7. WEBSOCKET — not applicable for backtesting
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # 8. UTILITY  (mirrors BinanceAPI section 8)
    # ------------------------------------------------------------------

    def ping(self) -> bool:
        return True

    def server_time(self) -> int:
        if self._candle:
            return self._candle.timestamp
        return 0

    # ==================================================================
    # INTERNAL EXECUTION ENGINE
    # ==================================================================

    def _require_candle(self):
        if self._candle is None:
            raise RuntimeError("No candle set. Call set_candle() before trading.")

    def _get_position(self, symbol: str) -> _Position:
        symbol = symbol.upper()
        if symbol not in self._positions:
            self._positions[symbol] = _Position(symbol=symbol)
        return self._positions[symbol]

    def _unrealized_pnl(self, pos: _Position) -> float:
        if pos.quantity == 0 or self._candle is None:
            return 0.0
        price = self._candle.close
        if pos.side == "LONG":
            return (price - pos.entry_price) * pos.quantity
        elif pos.side == "SHORT":
            return (pos.entry_price - price) * pos.quantity
        return 0.0

    def _execute_market(
        self, market: str, symbol: str, side: str, quantity: float
    ) -> dict:
        self._require_candle()
        symbol = symbol.upper()
        price = self._candle.close
        fee = price * quantity * self.trading_fee
        pnl = 0.0

        if market == "FUTURES":
            pnl = self._update_futures_position(symbol, side, quantity, price)
        else:
            if side == "BUY":
                cost = price * quantity + fee
                if cost > self.balance:
                    raise ValueError(
                        f"Insufficient balance: need {cost:.2f}, have {self.balance:.2f}"
                    )
                self.balance -= cost
            else:
                proceeds = price * quantity - fee
                self.balance += proceeds

        if market == "FUTURES":
            self.balance += pnl - fee

        fill = Fill(
            timestamp=self._candle.timestamp,
            symbol=symbol, side=side, order_type="MARKET",
            quantity=quantity, price=price, fee=fee, pnl=pnl,
        )
        self.fills.append(fill)

        self.log.info(
            f"MARKET {side:4s} {symbol} | qty={quantity:.6f} price={price:.2f} "
            f"fee={fee:.4f} pnl={pnl:+.4f} | balance={self.balance:.2f}"
        )

        order_id = self._next_order_id
        self._next_order_id += 1
        return {
            "orderId": order_id, "symbol": symbol, "side": side,
            "type": "MARKET", "status": "FILLED",
            "executedQty": str(quantity), "avgPrice": str(price),
        }

    def _place_limit(
        self, market: str, symbol: str, side: str, quantity: float, price: float,
        reduce_only: bool = False,
    ) -> dict:
        symbol = symbol.upper()
        order_id = self._next_order_id
        self._next_order_id += 1

        order = {
            "orderId": order_id, "market": market, "symbol": symbol,
            "side": side, "type": "LIMIT", "status": "NEW",
            "quantity": quantity, "price": price, "reduce_only": reduce_only,
        }
        self._open_orders.append(order)

        self.log.info(
            f"LIMIT  {side:4s} {symbol} | qty={quantity:.6f} price={price:.2f} | pending"
        )
        return {
            "orderId": order_id, "symbol": symbol, "side": side,
            "type": "LIMIT", "status": "NEW",
            "origQty": str(quantity), "price": str(price),
        }

    def _try_fill_limit_orders(self):
        """Check pending limit orders against the current candle's high/low."""
        if self._candle is None:
            return

        still_open = []
        for order in self._open_orders:
            filled = False
            price = order["price"]

            # Buy limit fills if candle low <= order price
            if order["side"] == "BUY" and self._candle.low <= price:
                filled = True
            # Sell limit fills if candle high >= order price
            elif order["side"] == "SELL" and self._candle.high >= price:
                filled = True

            # reduce_only: skip fill if there's no opposite position to reduce
            if filled and order.get("reduce_only"):
                pos = self._positions.get(order["symbol"])
                if pos is None or pos.quantity == 0:
                    filled = False  # nothing to reduce — cancel the order
                    order["status"] = "EXPIRED"
                    self.log.debug(
                        f"reduce_only order {order['orderId']} expired (no position)"
                    )
                    continue  # don't keep in still_open either
                # Clamp quantity to actual position size
                order["quantity"] = min(order["quantity"], pos.quantity)

            if filled:
                self._fill_limit_order(order)
            else:
                still_open.append(order)

        self._open_orders = still_open

    def _fill_limit_order(self, order: dict):
        symbol = order["symbol"]
        side = order["side"]
        quantity = order["quantity"]
        price = order["price"]
        fee = price * quantity * self.maker_fee
        pnl = 0.0

        if order["market"] == "FUTURES":
            pnl = self._update_futures_position(symbol, side, quantity, price)
        else:
            if side == "BUY":
                self.balance -= price * quantity + fee
            else:
                self.balance += price * quantity - fee

        if order["market"] == "FUTURES":
            self.balance += pnl - fee

        fill = Fill(
            timestamp=self._candle.timestamp,
            symbol=symbol, side=side, order_type="LIMIT",
            quantity=quantity, price=price, fee=fee, pnl=pnl,
        )
        self.fills.append(fill)
        order["status"] = "FILLED"

        self.log.info(
            f"FILLED {side:4s} {symbol} | qty={quantity:.6f} price={price:.2f} "
            f"fee={fee:.4f} pnl={pnl:+.4f} | balance={self.balance:.2f}"
        )

    def _update_futures_position(
        self, symbol: str, side: str, quantity: float, price: float
    ) -> float:
        """Update futures position and return realized PnL."""
        pos = self._get_position(symbol)
        pnl = 0.0

        opening_long = (side == "BUY")
        opening_short = (side == "SELL")

        if pos.quantity == 0:
            # Open new position
            pos.side = "LONG" if opening_long else "SHORT"
            pos.quantity = quantity
            pos.entry_price = price

        elif (pos.side == "LONG" and opening_long) or (pos.side == "SHORT" and opening_short):
            # Add to existing position — average entry
            total_cost = pos.entry_price * pos.quantity + price * quantity
            pos.quantity += quantity
            pos.entry_price = total_cost / pos.quantity

        else:
            # Reducing or flipping position
            close_qty = min(quantity, pos.quantity)
            if pos.side == "LONG":
                pnl = (price - pos.entry_price) * close_qty
            else:
                pnl = (pos.entry_price - price) * close_qty

            remaining = quantity - close_qty
            pos.quantity -= close_qty

            if pos.quantity == 0 and remaining > 0:
                # Flip position
                pos.side = "LONG" if opening_long else "SHORT"
                pos.quantity = remaining
                pos.entry_price = price
            elif pos.quantity == 0:
                pos.side = ""
                pos.entry_price = 0.0

        return pnl

    def _record_equity(self):
        equity = self.balance + sum(
            self._unrealized_pnl(p) for p in self._positions.values()
        )
        if equity > self.peak_balance:
            self.peak_balance = equity
        self.equity_curve.append({
            "timestamp": self._candle.timestamp,
            "equity": equity,
        })

    def _get_open_orders(self, market: str, symbol: Optional[str]) -> list[dict]:
        orders = [o for o in self._open_orders if o["market"] == market]
        if symbol:
            orders = [o for o in orders if o["symbol"] == symbol.upper()]
        return orders

    def _cancel_order(self, order_id: int) -> dict:
        for i, o in enumerate(self._open_orders):
            if o["orderId"] == order_id:
                o["status"] = "CANCELED"
                self._open_orders.pop(i)
                self.log.info(f"Canceled order {order_id}")
                return o
        raise ValueError(f"Order {order_id} not found")

    def _cancel_all(self, market: str, symbol: str) -> dict:
        symbol = symbol.upper()
        remaining = []
        canceled = 0
        for o in self._open_orders:
            if o["market"] == market and o["symbol"] == symbol:
                o["status"] = "CANCELED"
                canceled += 1
            else:
                remaining.append(o)
        self._open_orders = remaining
        self.log.info(f"Canceled {canceled} {market} orders for {symbol}")
        return {"msg": f"Canceled {canceled} orders"}

    def _find_order(self, order_id: int) -> dict:
        for o in self._open_orders:
            if o["orderId"] == order_id:
                return o
        for f in reversed(self.fills):
            if hasattr(f, "order_id") and f.order_id == order_id:
                return {"orderId": order_id, "status": "FILLED"}
        return {"orderId": order_id, "status": "UNKNOWN"}


# =========================================================================
# BACKTEST RUNNER
# =========================================================================

class BacktestEngine:
    """Runs a strategy against historical candle data.

    Usage:
        def my_strategy(exchange: BacktestExchange, candle: Candle):
            price = candle.close
            # ... your logic, call exchange.futures_market_buy() etc.

        engine = BacktestEngine(
            candles=load_candles("data.csv"),
            strategy=my_strategy,
            initial_balance=10_000,
        )
        result = engine.run()
        print(result.summary())
    """

    def __init__(
        self,
        candles: list[Candle],
        strategy,
        initial_balance: float = 10_000.0,
        trading_fee: float = 0.001,
        maker_fee: float = 0.0005,
        leverage: int = 1,
        log_file: Optional[str] = None,
    ):
        self.candles = candles
        self.strategy = strategy
        self.initial_balance = initial_balance
        self.trading_fee = trading_fee
        self.maker_fee = maker_fee
        self.leverage = leverage
        self.logger = setup_logger(log_file=log_file)

    def run(self) -> BacktestResult:
        exchange = BacktestExchange(
            initial_balance=self.initial_balance,
            trading_fee=self.trading_fee,
            maker_fee=self.maker_fee,
            leverage=self.leverage,
            logger=self.logger,
        )

        self.logger.info(
            f"Starting backtest: {len(self.candles)} candles, "
            f"balance={self.initial_balance}, leverage={self.leverage}x"
        )

        for candle in self.candles:
            exchange.set_candle(candle)
            self.strategy(exchange, candle)

        # Close any remaining positions at the last price
        for pos in list(exchange._positions.values()):
            if pos.quantity > 0:
                self.logger.info(f"Auto-closing open {pos.side} position on {pos.symbol}")
                exchange.futures_close_position(pos.symbol)

        return self._build_result(exchange)

    def _build_result(self, exchange: BacktestExchange) -> BacktestResult:
        fills = exchange.fills
        winning = 0
        losing = 0

        # Count wins/losses from realized PnL on closing trades
        for f in fills:
            if f.pnl > 0:
                winning += 1
            elif f.pnl < 0:
                losing += 1

        total = winning + losing
        final_balance = exchange.balance
        net_pnl = final_balance - self.initial_balance

        # Max drawdown from equity curve
        peak = self.initial_balance
        max_dd = 0.0
        max_dd_amount = 0.0
        for point in exchange.equity_curve:
            equity = point["equity"]
            if equity > peak:
                peak = equity
            dd_amount = peak - equity
            dd_frac = dd_amount / peak if peak > 0 else 0
            if dd_frac > max_dd:
                max_dd = dd_frac
                max_dd_amount = dd_amount

        result = BacktestResult(
            initial_balance=self.initial_balance,
            final_balance=final_balance,
            net_pnl=net_pnl,
            total_trades=total,
            winning_trades=winning,
            losing_trades=losing,
            win_rate=winning / total if total > 0 else 0.0,
            max_drawdown=max_dd,
            max_drawdown_amount=max_dd_amount,
            peak_balance=exchange.peak_balance,
            fills=fills,
            equity_curve=exchange.equity_curve,
        )

        self.logger.info(f"\n{result.summary()}")
        return result


# =========================================================================
# DATA LOADING HELPERS
# =========================================================================

def load_candles_from_csv(filepath: str) -> list[Candle]:
    """Load candles from a CSV file.

    Expected columns: timestamp, open, high, low, close, volume
    Timestamp can be ms epoch or ISO-8601. A header row is auto-detected.
    """
    candles = []
    with open(filepath, "r") as f:
        reader = csv.reader(f)
        header = next(reader)

        # Try to detect column indices from header names
        col_map = {name.strip().lower(): i for i, name in enumerate(header)}
        ts_col = col_map.get("timestamp", col_map.get("open_time", col_map.get("time", 0)))
        o_col = col_map.get("open", 1)
        h_col = col_map.get("high", 2)
        l_col = col_map.get("low", 3)
        c_col = col_map.get("close", 4)
        v_col = col_map.get("volume", 5)

        for row in reader:
            if not row or row[0].startswith("#"):
                continue
            ts = _parse_timestamp(row[ts_col].strip())
            candles.append(Candle(
                timestamp=ts,
                open=float(row[o_col]),
                high=float(row[h_col]),
                low=float(row[l_col]),
                close=float(row[c_col]),
                volume=float(row[v_col]),
            ))
    return candles


def load_candles_from_binance_klines(klines: list[list]) -> list[Candle]:
    """Convert raw Binance kline data (from BinanceAPI.get_klines) to Candle list."""
    return [
        Candle(
            timestamp=int(k[0]),
            open=float(k[1]),
            high=float(k[2]),
            low=float(k[3]),
            close=float(k[4]),
            volume=float(k[5]),
        )
        for k in klines
    ]


def _parse_timestamp(value: str) -> int:
    """Parse a timestamp string to milliseconds epoch."""
    # Already a numeric epoch
    try:
        ts = int(value)
        # If it looks like seconds (< year 2100 in seconds), convert to ms
        if ts < 4_102_444_800:
            ts *= 1000
        return ts
    except ValueError:
        pass

    # Try ISO-8601
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
            return int(dt.timestamp() * 1000)
        except ValueError:
            continue

    raise ValueError(f"Cannot parse timestamp: {value}")
