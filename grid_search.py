# -*- coding: utf-8 -*-
"""
Grid search over Somon Balığı strategy parameters.

Usage:
    python grid_search.py btc_1m_data.csv [initial_balance] [leverage]

Outputs a ranked table of parameter combinations and saves full results to CSV.
"""

import csv
import itertools
import sys
import time
import logging
from multiprocessing import Pool, cpu_count
from dataclasses import asdict

from backtest import BacktestEngine, Candle, load_candles_from_csv, setup_logger
from somon_strategy import SomonParams, make_backtest_step


# =========================================================================
# PARAMETER GRID — edit these to explore different ranges
# =========================================================================

PARAM_GRID = {
    "poly_degree":       [4, 6, 8],
    "lookback":          [240, 360, 480, 720],
    "offset_coefficient": [3.0, 5.0, 7.0, 10.0, 14.0],
    "stop_loss_pct":     [0.02, 0.05, 0.08, 0.12],
}

# Fixed params (not searched)
SYMBOL = "BTCUSDT"
ENTRY_SIZE_PCT = 0.5


# =========================================================================
# WORKER FUNCTION (runs one backtest)
# =========================================================================

def run_single(args: tuple) -> dict:
    """Run a single backtest with given parameters. Called by multiprocessing."""
    candle_data, params_dict, initial_balance, leverage = args

    # Reconstruct Candle objects (can't pickle them across processes easily)
    candles = [Candle(*row) for row in candle_data]

    params = SomonParams(
        symbol=SYMBOL,
        leverage=leverage,
        entry_size_pct=ENTRY_SIZE_PCT,
        **params_dict,
    )

    # Silence all logging for grid search workers
    logger = logging.getLogger(f"grid_{id(params)}")
    logger.setLevel(logging.CRITICAL)
    logger.handlers.clear()
    logger.addHandler(logging.NullHandler())

    engine = BacktestEngine(
        candles=candles,
        strategy=make_backtest_step(params, logger=logger),
        initial_balance=initial_balance,
        leverage=leverage,
    )
    # Override engine's own logger too
    engine.logger = logger
    result = engine.run()

    return {
        **params_dict,
        "leverage": leverage,
        "net_pnl": round(result.net_pnl, 2),
        "return_pct": round(result.net_pnl / initial_balance * 100, 2),
        "total_trades": result.total_trades,
        "win_rate": round(result.win_rate * 100, 1),
        "max_drawdown_pct": round(result.max_drawdown * 100, 2),
        "final_balance": round(result.final_balance, 2),
        "profit_factor": _profit_factor(result.fills),
    }


def _profit_factor(fills) -> float:
    """Gross profit / gross loss. > 1 means profitable."""
    gross_profit = sum(f.pnl for f in fills if f.pnl > 0)
    gross_loss = abs(sum(f.pnl for f in fills if f.pnl < 0))
    if gross_loss == 0:
        return float("inf") if gross_profit > 0 else 0.0
    return round(gross_profit / gross_loss, 3)


# =========================================================================
# GRID GENERATION
# =========================================================================

def generate_combinations() -> list[dict]:
    """Generate all parameter combinations from PARAM_GRID."""
    keys = list(PARAM_GRID.keys())
    values = list(PARAM_GRID.values())
    combos = []
    for combo in itertools.product(*values):
        combos.append(dict(zip(keys, combo)))
    return combos


# =========================================================================
# MAIN
# =========================================================================

def main():
    if len(sys.argv) < 2:
        print("Usage: python grid_search.py <candles.csv> [initial_balance] [leverage]")
        sys.exit(1)

    csv_path = sys.argv[1]
    initial_balance = float(sys.argv[2]) if len(sys.argv) > 2 else 10_000.0
    leverage = int(sys.argv[3]) if len(sys.argv) > 3 else 4

    candles = load_candles_from_csv(csv_path)
    print(f"Loaded {len(candles)} candles from {csv_path}")

    # Convert to tuples for pickling across processes
    candle_data = [(c.timestamp, c.open, c.high, c.low, c.close, c.volume) for c in candles]

    combos = generate_combinations()
    total = len(combos)
    print(f"Grid search: {total} parameter combinations")
    print(f"Using {cpu_count()} CPU cores\n")

    # Build argument list
    tasks = [(candle_data, combo, initial_balance, leverage) for combo in combos]

    # Run in parallel
    t0 = time.time()
    results = []
    workers = max(1, cpu_count() - 1)

    with Pool(processes=workers) as pool:
        for i, result in enumerate(pool.imap_unordered(run_single, tasks), 1):
            results.append(result)
            if i % 10 == 0 or i == total:
                elapsed = time.time() - t0
                eta = (elapsed / i) * (total - i)
                print(f"  [{i}/{total}] completed  ({elapsed:.0f}s elapsed, ~{eta:.0f}s remaining)")

    elapsed = time.time() - t0
    print(f"\nGrid search completed in {elapsed:.1f}s")

    # Sort by return %
    results.sort(key=lambda r: r["return_pct"], reverse=True)

    # Print top 20
    print(f"\n{'='*110}")
    print(f"  TOP 20 PARAMETER COMBINATIONS (by return %)")
    print(f"{'='*110}")
    print(
        f"{'Rank':>4}  {'Degree':>6}  {'Lookback':>8}  {'Offset':>6}  {'SL%':>5}  "
        f"{'Return%':>8}  {'Trades':>6}  {'WinRate':>7}  {'MaxDD%':>7}  {'PF':>6}  {'Final':>10}"
    )
    print("-" * 110)

    for i, r in enumerate(results[:20], 1):
        print(
            f"{i:>4}  {r['poly_degree']:>6}  {r['lookback']:>8}  "
            f"{r['offset_coefficient']:>6.1f}  {r['stop_loss_pct']*100:>5.1f}  "
            f"{r['return_pct']:>+8.2f}  {r['total_trades']:>6}  "
            f"{r['win_rate']:>6.1f}%  {r['max_drawdown_pct']:>6.2f}%  "
            f"{r['profit_factor']:>6.3f}  {r['final_balance']:>10.2f}"
        )

    # Also show bottom 5
    print(f"\n{'='*110}")
    print(f"  BOTTOM 5 (worst performers)")
    print(f"{'='*110}")
    for i, r in enumerate(results[-5:], len(results) - 4):
        print(
            f"{i:>4}  {r['poly_degree']:>6}  {r['lookback']:>8}  "
            f"{r['offset_coefficient']:>6.1f}  {r['stop_loss_pct']*100:>5.1f}  "
            f"{r['return_pct']:>+8.2f}  {r['total_trades']:>6}  "
            f"{r['win_rate']:>6.1f}%  {r['max_drawdown_pct']:>6.2f}%  "
            f"{r['profit_factor']:>6.3f}  {r['final_balance']:>10.2f}"
        )

    # Save all results to CSV
    output_file = "grid_search_results.csv"
    fieldnames = [
        "poly_degree", "lookback", "offset_coefficient", "stop_loss_pct",
        "leverage", "return_pct", "net_pnl", "total_trades", "win_rate",
        "max_drawdown_pct", "profit_factor", "final_balance",
    ]
    with open(output_file, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    print(f"\nFull results saved to {output_file}")

    # Quick analysis
    profitable = [r for r in results if r["return_pct"] > 0]
    print(f"\nProfitable combinations: {len(profitable)}/{total} ({len(profitable)/total*100:.0f}%)")
    if profitable:
        avg_return = sum(r["return_pct"] for r in profitable) / len(profitable)
        print(f"Average return (profitable only): +{avg_return:.2f}%")


if __name__ == "__main__":
    main()
