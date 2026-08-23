import sqlite3
import time
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from pathlib import Path
from tqdm import tqdm


class DataManager:
    def __init__(self, config: dict, project_root: Path):
        self.config = config
        self.root = project_root
        self.cache_dir = project_root / config.get("cache_dir", "data/cache")
        self.db_path = project_root / config.get("db_path", "data/cache/market_data.db")
        self.batch_size = config.get("batch_size", 25)
        self.delay = config.get("download_delay", 3)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS daily (
                symbol TEXT, date TEXT,
                open REAL, high REAL, low REAL, close REAL,
                adj_close REAL, volume INTEGER,
                dividends REAL, split_ratio REAL,
                PRIMARY KEY (symbol, date)
            )
        """)
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_sym ON daily(symbol)")
        self.conn.commit()

    def get_sp500(self) -> tuple[list[str], dict[str, str]]:
        import requests
        try:
            url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            resp = requests.get(url, headers=headers, timeout=15)
            from io import StringIO
            tables = pd.read_html(StringIO(resp.text))
            df = tables[0]
            symbols = [s.replace(".", "-") for s in df["Symbol"].tolist()]
            sectors = df["GICS Sector"].tolist() if "GICS Sector" in df.columns else ["Unknown"] * len(symbols)
            print(f"  Got {len(symbols)} S&P 500 symbols")
            return symbols, dict(zip(symbols, sectors))
        except Exception as e:
            print(f"  Wikipedia failed: {e}, using fallback")
            fallback = ["AAPL","MSFT","GOOGL","AMZN","NVDA","META","TSLA","JPM","V","JNJ",
                        "WMT","PG","UNH","HD","MA","BAC","XOM","CVX","AVGO","PEP","KO","COST",
                        "ABBV","MRK","PFE","TMO","ADBE","CRM","NFLX","AMD","INTC","ORCL","ABT",
                        "NKE","MCD","CSCO","QCOM","TXN","IBM","GS","MS","BLK","AXP","COP","F",
                        "BA","CAT","GE","RTX","LMT","DE","UPS","LOW","SBUX","TGT","SPGI","PLD",
                        "AMT","EQIX","TROW","FIS","FISV","ADP","MCO","ZTS","ELV","CI","ISRG",
                        "SYK","GILD","AMGN","BMY","DHR","T","VZ","TMUS","CHTR","PAYX","NOW",
                        "INTU","LRCX","KLAC","AMAT","MU","PANW","SNPS","CDNS","ANET","FTNT",
                        "COIN","PLTR","SMCI","TSM","ASML","ARM","MDB","HUBS","SHOP","UBER",
                        "ABNB","DASH","RIVN","LCID","DDOG","CRWD","ZS","NET"]
            sectors = {s: "Unknown" for s in fallback}
            return fallback, sectors

    def download_batch(self, symbols: list[str], start: str, end: str,
                        max_retries: int = 3) -> dict[str, pd.DataFrame]:
        all_data = {}
        total = (len(symbols) + self.batch_size - 1) // self.batch_size
        for i in range(0, len(symbols), self.batch_size):
            batch = symbols[i:i+self.batch_size]
            batch_num = i // self.batch_size + 1
            print(f"  Batch {batch_num}/{total}: {len(batch)} stocks...", flush=True)
            data = None
            for attempt in range(max_retries):
                try:
                    data = yf.download(batch, start=start, end=end, interval="1d",
                                       auto_adjust=False, group_by="ticker",
                                       progress=False, threads=True)
                    break
                except Exception as e:
                    if "Rate" in str(e) or "Too Many" in str(e):
                        wait = self.delay * (attempt + 2)
                        print(f"    Rate limited, retry {attempt+1}/{max_retries} after {wait}s...", flush=True)
                        time.sleep(wait)
                    else:
                        print(f"    Error: {e}", flush=True)
                        break
            if data is None or (hasattr(data, 'empty') and data.empty):
                print(f"    Empty", flush=True)
                time.sleep(self.delay)
                continue
            try:
                for sym in batch:
                    try:
                        if len(batch) > 1:
                            if sym in data.columns.get_level_values(0):
                                df = data[sym].dropna()
                            else:
                                continue
                        else:
                            df = data.dropna()
                        if df.empty or len(df) < 30:
                            continue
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
                        all_data[sym] = df
                    except Exception:
                        pass
                got = sum(1 for s in batch if s in all_data)
                print(f"    Got {got} stocks", flush=True)
                if batch_num < total:
                    time.sleep(self.delay)
            except Exception as e:
                print(f"    Error: {e}", flush=True)
                time.sleep(self.delay * 2)
        return all_data

    def download_spy(self, start: str, end: str) -> pd.DataFrame:
        try:
            data = yf.download("SPY", start=start, end=end, interval="1d",
                               auto_adjust=False, progress=False)
            if data.empty:
                return pd.DataFrame()
            data = data.reset_index()
            col_map = {"Date": "date", "Open": "open", "High": "high",
                       "Low": "low", "Close": "close",
                       "Adj Close": "adj_close", "Volume": "volume"}
            data = data.rename(columns={c: col_map.get(c, c) for c in data.columns})
            data["date"] = pd.to_datetime(data["date"])
            if data["date"].dt.tz is not None:
                data["date"] = data["date"].dt.tz_localize(None)
            return data.set_index("date")
        except Exception as e:
            print(f"  SPY download failed: {e}")
            return pd.DataFrame()

    def close(self):
        self.conn.close()
