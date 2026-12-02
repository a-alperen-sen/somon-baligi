# -*- coding: utf-8 -*-
"""
Somon Balığı (Salmon) Strategy — clean reimplementation.

Mean-reversion strategy using polynomial regression bands on OHLC data.
Works with both BinanceAPI (live trading) and BacktestExchange (backtesting).

Authors: A. Alperen SEN, Emre YILMAZ, Claude Opus 4.6
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from backtest import BacktestExchange, BacktestEngine, Candle, load_candles_from_csv


# =========================================================================
# STRATEGY PARAMETERS
# =========================================================================

@dataclass
class SomonParams:
    """All tunable parameters for the Somon Balığı strategy."""
    symbol: str = "BTCUSDT"
    leverage: int = 4
    poly_degree: int = 6               # polynomial regression degree
    lookback: int = 480                 # number of candles for regression
    offset_coefficient: float = 7.0     # multiplier for high/low band offset
    stop_loss_pct: float = 0.10         # 10% stop loss beyond entry band
    entry_size_pct: float = 0.50        # use 50% of available balance per trade


# =========================================================================
# REGRESSION CALCULATOR
# =========================================================================

class RegressionBands:
    """Calculates polynomial regression bands from OHLCV history."""

    def __init__(self, params: SomonParams):
        self.degree = params.poly_degree
        self.lookback = params.lookback
        self.offset_coeff = params.offset_coefficient

    def calculate(
        self, highs: list[float], closes: list[float], lows: list[float]
    ) -> Optional[tuple[float, float, float]]:
        """Compute band values at the current bar (and predicted close one bar ahead).

        Args:
            highs:  at least `lookback` recent high prices
            closes: at least `lookback` recent close prices
            lows:   at least `lookback` recent low prices

        Returns:
            (upper_band, predicted_close, lower_band) or None if not enough data.
        """
        n = self.lookback
        if len(closes) < n:
            return None

        h = highs[-n:]
        c = closes[-n:]
        l = lows[-n:]
        x = np.arange(n)

        # Offset: average distance from close to high/low, scaled
        high_offset = self.offset_coeff * (sum(h) - sum(c)) / n
        low_offset = self.offset_coeff * (sum(c) - sum(l)) / n

        offset_highs = [hi + high_offset for hi in h]
        offset_lows = [lo - low_offset for lo in l]

        poly_high = np.poly1d(np.polyfit(x, offset_highs, self.degree))
        poly_close = np.poly1d(np.polyfit(x, c, self.degree))
        poly_low = np.poly1d(np.polyfit(x, offset_lows, self.degree))

        upper_band = float(poly_high(n - 1))
        predicted_close = float(poly_close(n))  # one bar ahead
        lower_band = float(poly_low(n - 1))

        return upper_band, predicted_close, lower_band


# =========================================================================
# STRATEGY STATE
# =========================================================================

@dataclass
class StrategyState:
    """Tracks the strategy's live state across candle updates."""
    position: str = "FLAT"          # "FLAT", "LONG", "SHORT"
    entry_order_id: Optional[int] = None
    sl_order_id: Optional[int] = None
    tp_order_id: Optional[int] = None
    entry_price: float = 0.0
    order_quantity: float = 0.0

    # Rolling OHLC history
    highs: list[float] = field(default_factory=list)
    closes: list[float] = field(default_factory=list)
    lows: list[float] = field(default_factory=list)


# =========================================================================
# STRATEGY LOGIC
# =========================================================================

class SomonStrategy:
    """Somon Balığı strategy — runs one step per candle.

    Can be driven by:
      - BacktestEngine (pass `step` as the strategy callback)
      - A live loop feeding candles from BinanceAPI or WebSocket
    """

    def __init__(self, params: Optional[SomonParams] = None, logger: Optional[logging.Logger] = None):
        self.params = params or SomonParams()
        self.bands = RegressionBands(self.params)
        self.state = StrategyState()
        self.log = logger or logging.getLogger("somon")

    def warmup(self, candles: list[Candle]):
        """Feed historical candles to build up the lookback buffer.

        Call this before the first `step()` when running live.
        Not needed for backtesting — the engine feeds candles sequentially.
        """
        for c in candles:
            self.state.highs.append(c.high)
            self.state.closes.append(c.close)
            self.state.lows.append(c.low)
        self.log.info(
            f"Warmup complete: {len(self.state.closes)} candles buffered "
            f"(need {self.params.lookback})"
        )

    def step(self, exchange, candle: Candle):
        """Process one candle — called by BacktestEngine or a live loop.

        Args:
            exchange: BinanceAPI or BacktestExchange instance
            candle:   the current candle
        """
        # Update rolling history
        self.state.highs.append(candle.high)
        self.state.closes.append(candle.close)
        self.state.lows.append(candle.low)

        # Trim to save memory (keep some extra beyond lookback)
        max_keep = self.params.lookback + 50
        if len(self.state.closes) > max_keep:
            self.state.highs = self.state.highs[-max_keep:]
            self.state.closes = self.state.closes[-max_keep:]
            self.state.lows = self.state.lows[-max_keep:]

        # ------------------------------------------------------------------
        # Sync position FIRST — detect if TP/SL closed us out
        # (limit orders fill in set_candle() before step() runs)
        # ------------------------------------------------------------------
        self._sync_position(exchange)

        # Calculate regression bands
        result = self.bands.calculate(
            self.state.highs, self.state.closes, self.state.lows
        )
        if result is None:
            return  # not enough data yet

        upper_band, predicted_close, lower_band = result
        price = candle.close

        self.log.debug(
            f"price={price:.2f} upper={upper_band:.2f} "
            f"pred_close={predicted_close:.2f} lower={lower_band:.2f}"
        )

        # ------------------------------------------------------------------
        # Update take-profit for open positions
        # ------------------------------------------------------------------
        if self.state.position != "FLAT":
            self._update_take_profit(exchange, predicted_close)

        # ------------------------------------------------------------------
        # Check for new entry signals (only when flat)
        # ------------------------------------------------------------------
        if self.state.position == "FLAT":
            self._check_signals(exchange, price, upper_band, predicted_close, lower_band)

    # ------------------------------------------------------------------
    # Signal detection
    # ------------------------------------------------------------------

    def _check_signals(
        self, exchange, price: float,
        upper_band: float, predicted_close: float, lower_band: float,
    ):
        symbol = self.params.symbol

        if price > upper_band:
            self._enter_short(exchange, upper_band, predicted_close)

        elif price < lower_band:
            self._enter_long(exchange, lower_band, predicted_close)

    # ------------------------------------------------------------------
    # Entry logic
    # ------------------------------------------------------------------

    def _calculate_quantity(self, exchange, entry_price: float) -> float:
        """Calculate position size based on available balance."""
        balances = exchange.get_futures_balances()
        available = 0.0
        for b in balances:
            if b.get("asset") == "USDT":
                available = float(b.get("availableBalance", b.get("balance", 0)))
                break

        notional = available * self.params.leverage * self.params.entry_size_pct
        quantity = notional / entry_price
        return quantity

    def _enter_short(self, exchange, upper_band: float, predicted_close: float):
        symbol = self.params.symbol
        quantity = self._calculate_quantity(exchange, upper_band)
        if quantity <= 0:
            self.log.warning("Insufficient balance for short entry")
            return

        stop_price = upper_band * (1 + self.params.stop_loss_pct)

        self.log.info(
            f"SHORT SIGNAL | entry={upper_band:.2f} tp={predicted_close:.2f} "
            f"sl={stop_price:.2f} qty={quantity:.6f}"
        )

        # Cancel any existing orders
        try:
            exchange.cancel_all_futures_orders(symbol)
        except Exception:
            pass

        # Enter short at market (price already beyond band)
        try:
            order = exchange.futures_market_sell(symbol, quantity)
            self.state.position = "SHORT"
            self.state.entry_price = upper_band
            self.state.order_quantity = quantity

            # Place take-profit as limit buy (reduce_only prevents flipping)
            try:
                tp_order = exchange.futures_limit_buy(
                    symbol, quantity, predicted_close, reduce_only=True
                )
                self.state.tp_order_id = tp_order.get("orderId")
            except Exception as e:
                self.log.warning(f"Could not place TP order: {e}")

            self.log.info(f"SHORT entered | qty={quantity:.6f}")
        except Exception as e:
            self.log.error(f"Short entry failed: {e}")

    def _enter_long(self, exchange, lower_band: float, predicted_close: float):
        symbol = self.params.symbol
        quantity = self._calculate_quantity(exchange, lower_band)
        if quantity <= 0:
            self.log.warning("Insufficient balance for long entry")
            return

        stop_price = lower_band * (1 - self.params.stop_loss_pct)

        self.log.info(
            f"LONG SIGNAL  | entry={lower_band:.2f} tp={predicted_close:.2f} "
            f"sl={stop_price:.2f} qty={quantity:.6f}"
        )

        # Cancel any existing orders
        try:
            exchange.cancel_all_futures_orders(symbol)
        except Exception:
            pass

        # Enter long at market
        try:
            order = exchange.futures_market_buy(symbol, quantity)
            self.state.position = "LONG"
            self.state.entry_price = lower_band
            self.state.order_quantity = quantity

            # Place take-profit as limit sell (reduce_only prevents flipping)
            try:
                tp_order = exchange.futures_limit_sell(
                    symbol, quantity, predicted_close, reduce_only=True
                )
                self.state.tp_order_id = tp_order.get("orderId")
            except Exception as e:
                self.log.warning(f"Could not place TP order: {e}")

            self.log.info(f"LONG entered | qty={quantity:.6f}")
        except Exception as e:
            self.log.error(f"Long entry failed: {e}")

    # ------------------------------------------------------------------
    # Take-profit updates
    # ------------------------------------------------------------------

    def _update_take_profit(self, exchange, predicted_close: float):
        """Cancel old TP and place a new one at the updated regression value."""
        symbol = self.params.symbol

        # Cancel existing TP
        if self.state.tp_order_id is not None:
            try:
                exchange.cancel_futures_order(symbol, self.state.tp_order_id)
            except Exception:
                pass

        # Place new TP (reduce_only so it can only close, never flip)
        qty = self.state.order_quantity
        try:
            if self.state.position == "SHORT":
                tp_order = exchange.futures_limit_buy(
                    symbol, qty, predicted_close, reduce_only=True
                )
            else:
                tp_order = exchange.futures_limit_sell(
                    symbol, qty, predicted_close, reduce_only=True
                )
            self.state.tp_order_id = tp_order.get("orderId")
            self.log.debug(f"TP updated to {predicted_close:.2f}")
        except Exception as e:
            self.log.warning(f"TP update failed: {e}")

    # ------------------------------------------------------------------
    # Position sync (detect when SL/TP fills)
    # ------------------------------------------------------------------

    def _sync_position(self, exchange):
        """Check if our position was closed (by TP fill or SL)."""
        if self.state.position == "FLAT":
            return

        symbol = self.params.symbol
        positions = exchange.get_futures_positions(hide_zero=True)
        has_position = any(
            p.get("symbol", "") == symbol and float(p.get("positionAmt", 0)) != 0
            for p in positions
        )

        if not has_position:
            self.log.info(f"{self.state.position} position closed (TP/SL hit)")
            # Cancel any leftover orders (stale TP/SL)
            try:
                exchange.cancel_all_futures_orders(symbol)
            except Exception:
                pass
            self.state.position = "FLAT"
            self.state.entry_order_id = None
            self.state.sl_order_id = None
            self.state.tp_order_id = None
            self.state.order_quantity = 0.0
            self.state.entry_price = 0.0

    # ------------------------------------------------------------------
    # Stop-loss check (backtest only — in live, SL is on the exchange)
    # ------------------------------------------------------------------

    def _check_stop_loss(self, exchange, candle: Candle):
        """For backtesting: manually check if candle hit the stop loss level."""
        if self.state.position == "FLAT":
            return

        symbol = self.params.symbol

        if self.state.position == "LONG":
            sl_price = self.state.entry_price * (1 - self.params.stop_loss_pct)
            if candle.low <= sl_price:
                self.log.info(f"STOP LOSS hit (LONG) at {sl_price:.2f}")
                exchange.futures_close_position(symbol)
                self.state.position = "FLAT"
                self.state.order_quantity = 0.0

        elif self.state.position == "SHORT":
            sl_price = self.state.entry_price * (1 + self.params.stop_loss_pct)
            if candle.high >= sl_price:
                self.log.info(f"STOP LOSS hit (SHORT) at {sl_price:.2f}")
                exchange.futures_close_position(symbol)
                self.state.position = "FLAT"
                self.state.order_quantity = 0.0


# =========================================================================
# BACKTEST-AWARE WRAPPER
# =========================================================================

def make_backtest_step(params: Optional[SomonParams] = None, logger: Optional[logging.Logger] = None):
    """Create a strategy callback compatible with BacktestEngine.

    Usage:
        engine = BacktestEngine(
            candles=candles,
            strategy=make_backtest_step(SomonParams(leverage=4)),
            initial_balance=10_000,
            leverage=4,
        )
        result = engine.run()

    Returns:
        A function(exchange, candle) that BacktestEngine calls each step.
    """
    strategy = SomonStrategy(params=params, logger=logger)

    def step_fn(exchange: BacktestExchange, candle: Candle):
        strategy.step(exchange, candle)
        # Backtest needs manual SL checking since there's no exchange-side SL
        strategy._check_stop_loss(exchange, candle)

    return step_fn


# =========================================================================
# EXAMPLE: run a backtest from the command line
# =========================================================================

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python somon_strategy.py <candles.csv> [initial_balance] [leverage]")
        print()
        print("CSV format: timestamp, open, high, low, close, volume")
        print("Needs at least 480 rows (lookback period).")
        sys.exit(1)

    csv_path = sys.argv[1]
    balance = float(sys.argv[2]) if len(sys.argv) > 2 else 10_000.0
    lev = int(sys.argv[3]) if len(sys.argv) > 3 else 4

    params = SomonParams(leverage=lev)

    candles = load_candles_from_csv(csv_path)
    print(f"Loaded {len(candles)} candles from {csv_path}")

    engine = BacktestEngine(
        candles=candles,
        strategy=make_backtest_step(params),
        initial_balance=balance,
        leverage=lev,
        log_file="somon_backtest.log",
    )
    result = engine.run()
    print(result.summary())
