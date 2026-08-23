#!/usr/bin/env python3
"""生成模拟股票数据用于回测测试"""
import numpy as np
import pandas as pd
import pickle
from pathlib import Path

np.random.seed(42)

STOCKS = [
    ("AAPL", 0.25, 0.28), ("MSFT", 0.22, 0.25), ("NVDA", 0.45, 0.40),
    ("AMZN", 0.18, 0.30), ("GOOGL", 0.15, 0.26), ("META", 0.30, 0.35),
    ("TSLA", 0.35, 0.45), ("JPM", 0.12, 0.22), ("AMD", 0.28, 0.42),
    ("INTC", 0.05, 0.35), ("COIN", 0.50, 0.55), ("SMCI", 0.55, 0.50),
    ("HOOD", 0.40, 0.50), ("FSLR", 0.25, 0.38), ("APP", 0.60, 0.48),
    ("NFLX", 0.20, 0.30), ("CRM", 0.15, 0.28), ("ADBE", 0.10, 0.27),
    ("ORCL", 0.14, 0.22), ("CSCO", 0.08, 0.20), ("QCOM", 0.18, 0.30),
    ("TXN", 0.12, 0.25), ("IBM", 0.06, 0.23), ("GS", 0.15, 0.26),
    ("MS", 0.13, 0.24), ("BLK", 0.16, 0.23), ("AXP", 0.14, 0.25),
    ("COP", 0.10, 0.28), ("F", -0.02, 0.32), ("BA", 0.08, 0.35),
    ("CAT", 0.12, 0.27), ("GE", 0.20, 0.33), ("RTX", 0.11, 0.24),
    ("LMT", 0.09, 0.20), ("DE", 0.13, 0.26), ("UPS", 0.07, 0.22),
    ("LOW", 0.15, 0.24), ("SBUX", 0.10, 0.26), ("TGT", 0.06, 0.25),
    ("AVGO", 0.30, 0.32), ("PEP", 0.08, 0.18), ("KO", 0.05, 0.16),
    ("COST", 0.18, 0.20), ("NKE", 0.07, 0.28), ("MCD", 0.10, 0.18),
    ("WMT", 0.14, 0.17), ("PG", 0.08, 0.15), ("JNJ", 0.06, 0.16),
    ("UNH", 0.12, 0.24), ("HD", 0.13, 0.22),
]

START = "2023-04-01"
END = "2026-08-23"
OUT = Path(__file__).parent / "data" / "stock_data.pkl"


def gen_gbm(start_price, mu, sigma, n_days, seed):
    rng = np.random.RandomState(seed)
    dt = 1 / 252
    returns = rng.normal(mu * dt, sigma * np.sqrt(dt), n_days)
    trend = np.linspace(0, mu * 0.3 * n_days / 252, n_days)
    returns += trend / n_days
    prices = np.zeros(n_days)
    prices[0] = start_price
    for i in range(1, n_days):
        prices[i] = prices[i-1] * np.exp(returns[i])
        if prices[i] < 1:
            prices[i] = 1
    return prices


def gen_stock_data(symbol, mu, sigma, n_days, seed):
    start_price = np.random.RandomState(seed).uniform(50, 500)
    prices = gen_gbm(start_price, mu, sigma, n_days, seed + 100)
    rng = np.random.RandomState(seed + 200)
    daily_vol = 0.02
    opens = prices * (1 + rng.normal(0, daily_vol, n_days))
    highs = np.maximum(prices, opens) * (1 + np.abs(rng.normal(0, daily_vol * 0.5, n_days)))
    lows = np.minimum(prices, opens) * (1 - np.abs(rng.normal(0, daily_vol * 0.5, n_days)))
    adj_factor = np.linspace(1.0, 0.95, n_days)
    adj_close = prices * adj_factor
    volumes = rng.randint(5_000_000, 80_000_000, n_days)
    dates = pd.bdate_range(START, END)[:n_days]
    df = pd.DataFrame({
        "open": opens, "high": highs, "low": lows, "close": prices,
        "adj_close": adj_close, "volume": volumes,
        "dividends": 0.0, "split_ratio": 1.0
    }, index=dates)
    df.index.name = "date"
    return df


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    dates = pd.bdate_range(START, END)
    n_days = len(dates)
    print(f"Generating {len(STOCKS)} stocks x {n_days} days...")

    all_data = {}
    for i, (sym, mu, sigma) in enumerate(STOCKS):
        df = gen_stock_data(sym, mu, sigma, n_days, seed=i*7+13)
        all_data[sym] = df
        ret = (df["adj_close"].iloc[-1] / df["adj_close"].iloc[0] - 1) * 100
        print(f"  [{i+1}/{len(STOCKS)}] {sym}: {ret:+.1f}%")

    spy_mu, spy_sigma = 0.15, 0.16
    spy_data = gen_stock_data("SPY", spy_mu, spy_sigma, n_days, seed=999)
    spy_ret = (spy_data["adj_close"].iloc[-1] / spy_data["adj_close"].iloc[0] - 1) * 100
    print(f"\nSPY: {spy_ret:+.1f}%")

    with open(OUT, "wb") as f:
        pickle.dump({"stocks": all_data, "spy": spy_data}, f)
    print(f"\nSaved {len(all_data)} stocks + SPY to {OUT}")
    return all_data, spy_data


if __name__ == "__main__":
    main()
