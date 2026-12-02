# somon-baligi

Somon Balığı ("salmon"): a mean-reversion strategy for BTC/USDT perpetual futures, with live execution
on Binance and a backtester to tune it. By A. Alperen Sen and Emre Yılmaz (2024).

The strategy fits a polynomial regression to recent candles and trades the bands around it as
dynamic support and resistance, with leverage and a stop-loss.

- `somon_strategy.py`: the strategy, written against one exchange interface, so the same code
  runs live and in backtests.
- `binance-api.py`: that interface on the Binance API (spot and futures, testnet supported).
- `backtest.py`: the same interface on a simulated exchange with fees, and a backtest engine.
- `grid_search.py`: ranks parameter combinations (regression degree, lookback, band offset,
  stop-loss) by backtest; `grid_search_results.csv` is one run of it.

## Running

```sh
pip install numpy python-binance
python somon_strategy.py candles.csv [initial_balance] [leverage]   # backtest
python grid_search.py candles.csv [initial_balance] [leverage]
```

`candles.csv` is 1-minute candles with the header `timestamp,open,high,low,close,volume`
(timestamp in milliseconds), for example from Binance's kline endpoint. Live trading reads its
keys from `BINANCE_API_KEY` and `BINANCE_API_SECRET`.

Not investment advice: this was an experiment, and leverage loses money fast.
