import numpy as np
import pandas as pd
from typing import Optional
from strategies import BaseStrategy, Position, ScreenResult


class AlphaFoundryStrategy(BaseStrategy):
    """Multi-factor + XGBoost ranking strategy (Fama-French 5-factor based)."""

    def __init__(self, config: dict):
        self.cfg = config
        self._factor_weights = config.get("factor_weights", {
            "value": 0.25, "profitability": 0.25,
            "investment": 0.25, "momentum": 0.25
        })
        self._top_n = config.get("top_n", 50)
        self._max_pos = config.get("max_positions", 50)
        self._max_buy = config.get("max_buy_per_day", 5)
        self._stop_loss = config.get("stop_loss_pct", -15)
        self._take_profit = config.get("take_profit_pct", 50)
        self._max_hold = config.get("max_hold_days", 60)
        self._rebalance = config.get("rebalance_days", 20)
        self._last_screen_date = None
        self._cached_candidates: list[ScreenResult] = []

    @property
    def name(self) -> str:
        return self.cfg.get("name", "AlphaFoundry 多因子选股")

    @property
    def max_positions(self) -> int:
        return self._max_pos

    @property
    def max_buy_per_day(self) -> int:
        return self._max_buy

    def _calc_factors(self, df: pd.DataFrame) -> dict:
        close = df["adj_close"]
        volume = df["volume"]
        returns = close.pct_change()

        factors = {}
        if len(close) >= 252:
            factors["momentum"] = (close.iloc[-1] / close.iloc[-252] - 1) * 100
        elif len(close) >= 60:
            factors["momentum"] = (close.iloc[-1] / close.iloc[-60] - 1) * 100
        else:
            factors["momentum"] = 0

        if len(close) >= 60:
            sma50 = close.rolling(50).mean().iloc[-1]
            sma200 = close.rolling(min(200, len(close))).mean().iloc[-1]
            factors["value"] = (sma50 / sma200 - 1) * 100 if sma200 > 0 else 0
        else:
            factors["value"] = 0

        if len(returns) >= 20:
            factors["profitability"] = returns.iloc[-20:].mean() * 100 * 252
        else:
            factors["profitability"] = 0

        if len(close) >= 60:
            vol = returns.iloc[-60:].std() * np.sqrt(252) * 100
            factors["investment"] = -vol
        else:
            factors["investment"] = 0

        return factors

    def screen(self, current_date: pd.Timestamp, stock_data: dict,
               spy_data: Optional[pd.DataFrame] = None) -> list[ScreenResult]:
        if self._last_screen_date is not None:
            days_since = (current_date - self._last_screen_date).days
            if days_since < self._rebalance and self._cached_candidates:
                return self._cached_candidates

        candidates = []
        for sym, df in stock_data.items():
            df_cut = df[df.index <= current_date]
            if len(df_cut) < 60:
                continue
            factors = self._calc_factors(df_cut)
            score = sum(factors[k] * self._factor_weights.get(k, 0.25) for k in factors)
            price = df_cut["adj_close"].iloc[-1]
            candidates.append(ScreenResult(
                symbol=sym, score=score, price=price,
                extra={"factors": factors}
            ))

        candidates.sort(key=lambda x: x.score, reverse=True)
        self._cached_candidates = candidates[:self._top_n]
        self._last_screen_date = current_date
        return self._cached_candidates

    def check_exit(self, position: Position, current_date: pd.Timestamp,
                   df: pd.DataFrame, days_held: int) -> Optional[str]:
        if df.empty:
            return None
        price = df["adj_close"].iloc[-1]
        pnl_pct = (price - position.entry_price) / position.entry_price * 100
        if pnl_pct <= self._stop_loss:
            return "stop_loss"
        if pnl_pct >= self._take_profit:
            return "take_profit"
        if days_held >= self._max_hold:
            return "time_stop"
        return None
