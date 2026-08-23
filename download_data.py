#!/usr/bin/env python3
"""下载数据 - 单只逐个下载，长间隔避免限速"""
import yfinance as yf
import pandas as pd
import time
import pickle
import sys
from pathlib import Path

STOCKS = [
    "AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","JPM","AMD","INTC",
    "COIN","SMCI","HOOD","FSLR","APP","NFLX","CRM","ADBE","ORCL","CSCO",
    "QCOM","TXN","IBM","GS","MS","BLK","AXP","COP","F","BA",
    "CAT","GE","RTX","LMT","DE","UPS","LOW","SBUX","TGT","AVGO",
    "PEP","KO","COST","NKE","MCD","WMT","PG","JNJ","UNH","HD",
]
START = "2023-04-01"
END = "2026-08-23"
OUT = Path(__file__).parent / "data" / "stock_data.pkl"

def download_one(sym, start, end):
    try:
        t = yf.Ticker(sym)
        df = t.history(start=start, end=end, interval="1d", auto_adjust=False)
        if df is None or df.empty:
            return None
        df = df.reset_index()
        col_map = {"Date": "date", "Open": "open", "High": "high",
                   "Low": "low", "Close": "close",
                   "Adj Close": "adj_close", "Volume": "volume",
                   "Dividends": "dividends", "Stock Splits": "split_ratio"}
        df = df.rename(columns={c: col_map.get(c, c) for c in df.columns})
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"])
            if df["date"].dt.tz is not None:
                df["date"] = df["date"].dt.tz_localize(None)
            df = df.set_index("date")
        for col in ["dividends", "split_ratio"]:
            if col not in df.columns:
                df[col] = 0.0 if col == "dividends" else 1.0
        df["dividends"] = df["dividends"].fillna(0.0)
        df["split_ratio"] = df["split_ratio"].fillna(1.0)
        return df
    except Exception as e:
        print(f"    Error: {e}")
        return None

def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    all_data = {}
    spy_data = None

    if OUT.exists():
        with open(OUT, "rb") as f:
            cached = pickle.load(f)
        all_data = cached.get("stocks", {})
        spy_data = cached.get("spy")
        print(f"Loaded cache: {len(all_data)} stocks + SPY={'Y' if spy_data is not None else 'N'}")

    print(f"\nDownloading {len(STOCKS)} stocks one-by-one (15s delay)...")
    for i, sym in enumerate(STOCKS):
        if sym in all_data and len(all_data[sym]) >= 200:
            print(f"  [{i+1}/{len(STOCKS)}] {sym} cached ({len(all_data[sym])} bars)")
            continue
        print(f"  [{i+1}/{len(STOCKS)}] {sym}...", end=" ", flush=True)
        df = download_one(sym, START, END)
        if df is not None and len(df) >= 30:
            all_data[sym] = df
            print(f"OK ({len(df)} bars)")
        else:
            print("FAIL")
        if i < len(STOCKS) - 1:
            time.sleep(8)

    print("\nDownloading SPY...", end=" ", flush=True)
    if spy_data is None or len(spy_data) < 200:
        spy_data = download_one("SPY", START, END)
        if spy_data is not None:
            print(f"OK ({len(spy_data)} bars)")
        else:
            print("FAIL")
    else:
        print(f"cached ({len(spy_data)} bars)")

    with open(OUT, "wb") as f:
        pickle.dump({"stocks": all_data, "spy": spy_data}, f)
    print(f"\nSaved {len(all_data)} stocks + SPY to {OUT}")
    return all_data, spy_data

if __name__ == "__main__":
    main()
