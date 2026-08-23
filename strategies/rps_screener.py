import numpy as np
import pandas as pd
from typing import Optional
from strategies import BaseStrategy, Position, ScreenResult


class RpsScreenerStrategy(BaseStrategy):
    """RPS multi-period ranking + MACD exit + trailing stop."""

    def __init__(self, config: dict):
        self.cfg = config
        self._periods = config.get("rps_periods", [20, 60, 120])
        self._threshold = config.get("rps_threshold", 85)
        self._max_pos = config.get("max_positions", 5)
        self._max_buy = config.get("max_buy_per_day", 3)
        self._stop_loss = config.get("stop_loss_pct", -10)
        self._take_profit = config.get("take_profit_pct", 30)
        self._trailing = config.get("trailing_stop_pct", 10)
        self._max_hold = config.get("max_hold_days", 25)
        self._min_hold = config.get("min_hold_days", 3)
        self._use_macd = config.get("use_macd_exit", True)
        self._macd_fast = config.get("macd_fast", 12)
        self._macd_slow = config.get("macd_slow", 26)
        self._macd_signal = config.get("macd_signal", 9)

    @property
    def name(self) -> str:
        return self.cfg.get("name", "Quant-Trade RPS 选股")

    @property
    def max_positions(self) -> int:
        return self._max_pos

    @property
    def max_buy_per_day(self) -> int:
        return self._max_buy

    def _calc_returns(self, df: pd.DataFrame) -> dict:
        close = df["adj_close"]
        ret = {}
        for p in self._periods:
            if len(close) >= p:
                ret[f"ret_{p}d"] = (close.iloc[-1] / close.iloc[-p] - 1) * 100
            else:
                ret[f"ret_{p}d"] = np.nan
        return ret

    def _calc_rps(self, returns_dict: dict) -> dict:
        rps_all = {}
        for p in self._periods:
            key = f"ret_{p}d"
            values = [r[key] for r in returns_dict.values() if not np.isnan(r[key])]
            if not values:
                continue
            sorted_vals = sorted(values)
            for sym, ret in returns_dict.items():
                if np.isnan(ret[key]):
                    rps_all.setdefault(sym, {})[f"{p}d_rps"] = 0
                else:
                    rank = sum(1 for v in sorted_vals if v < ret[key]) + 1
                    percentile = rank / len(sorted_vals) * 100
                    rps_all.setdefault(sym, {})[f"{p}d_rps"] = round(percentile, 2)
        return rps_all

    def _calc_macd(self, close: pd.Series) -> pd.DataFrame:
        ema_fast = close.ewm(span=self._macd_fast, adjust=False).mean()
        ema_slow = close.ewm(span=self._macd_slow, adjust=False).mean()
        macd = ema_fast - ema_slow
        signal = macd.ewm(span=self._macd_signal, adjust=False).mean()
        return pd.DataFrame({"MACD": macd, "signal": signal})

    def screen(self, current_date: pd.Timestamp, stock_data: dict,
               spy_data: Optional[pd.DataFrame] = None) -> list[ScreenResult]:
        returns_dict = {}
        for sym, df in stock_data.items():
            df_cut = df[df.index <= current_date]
            if len(df_cut) < max(self._periods):
                continue
            returns_dict[sym] = self._calc_returns(df_cut)

        if not returns_dict:
            return []

        rps_all = self._calc_rps(returns_dict)
        candidates = []
        for sym in stock_data:
            if sym not in rps_all:
                continue
            rps_scores = rps_all[sym]
            if not all(rps_scores.get(f"{p}d_rps", 0) >= self._threshold for p in self._periods):
                continue
            df = stock_data[sym]
            df_cut = df[df.index <= current_date]
            if len(df_cut) < self._periods[0]:
                continue
            rps_avg = np.mean(list(rps_scores.values()))
            vol = df_cut["volume"]
            avg_vol = vol.rolling(20).mean()
            vol_score = min(vol.iloc[-1] / avg_vol.iloc[-1], 2) / 2 * 100 if not avg_vol.isna().iloc[-1] else 50
            score = rps_avg * 0.7 + vol_score * 0.3
            price = df_cut["adj_close"].iloc[-1]
            candidates.append(ScreenResult(
                symbol=sym, score=score, price=price,
                extra={"rps": rps_scores}
            ))

        candidates.sort(key=lambda x: x.score, reverse=True)
        return candidates

    def check_exit(self, position: Position, current_date: pd.Timestamp,
                   df: pd.DataFrame, days_held: int) -> Optional[str]:
        if df.empty:
            return None
        price = df["adj_close"].iloc[-1]
        pnl_pct = (price - position.entry_price) / position.entry_price * 100
        drawdown = (position.high_since_entry - price) / position.high_since_entry * 100

        if pnl_pct <= self._stop_loss:
            return "stop_loss"
        if drawdown >= self._trailing:
            return "trailing_stop"
        if pnl_pct >= self._take_profit:
            return "take_profit"
        if self._use_macd and days_held >= self._min_hold and len(df) >= self._macd_slow + 1:
            macd = self._calc_macd(df["adj_close"])
            if len(macd) > 1:
                if macd["MACD"].iloc[-1] < macd["signal"].iloc[-1] and \
                   macd["MACD"].iloc[-2] >= macd["signal"].iloc[-2]:
                    return "macd_death_cross"
        if days_held >= self._max_hold:
            return "time_stop"
        return None
