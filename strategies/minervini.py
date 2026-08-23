import numpy as np
import pandas as pd
from typing import Optional
from strategies import BaseStrategy, Position, ScreenResult


class MinerviniStrategy(BaseStrategy):
    """Minervini trend template: 4-stage cycle + 8 criteria + RS rating."""

    def __init__(self, config: dict):
        self.cfg = config
        self._sma_periods = config.get("sma_periods", [50, 150, 200])
        self._rps_threshold = config.get("rps_threshold", 70)
        self._min_above_low = config.get("min_above_low_pct", 30)
        self._max_from_high = config.get("max_from_high_pct", 25)
        self._max_pos = config.get("max_positions", 10)
        self._max_buy = config.get("max_buy_per_day", 3)
        self._stop_loss = config.get("stop_loss_pct", 7)
        self._max_hold = config.get("max_hold_days", 40)

    @property
    def name(self) -> str:
        return self.cfg.get("name", "Minervini 趋势模板选股")

    @property
    def max_positions(self) -> int:
        return self._max_pos

    @property
    def max_buy_per_day(self) -> int:
        return self._max_buy

    def _sma(self, series: pd.Series, window: int) -> pd.Series:
        return series.rolling(window=window, min_periods=min(window, len(series))).mean()

    def _classify_stage(self, close: pd.Series) -> tuple[str, int]:
        if len(close) < 250:
            return "Unknown", 0
        sma50 = self._sma(close, 50)
        sma150 = self._sma(close, 150)
        sma200 = self._sma(close, 200)
        price = close.iloc[-1]
        above_200 = price > sma200.iloc[-1]
        sma150_above_200 = sma150.iloc[-1] > sma200.iloc[-1]
        sma200_trend = ((sma200.iloc[-1] - sma200.iloc[-22]) / sma200.iloc[-22]
                        if len(sma200) > 22 and not pd.isna(sma200.iloc[-22]) else 0)
        sma50_above_150 = sma50.iloc[-1] > sma150.iloc[-1]
        price_above_50 = price > sma50.iloc[-1]

        if price < sma200.iloc[-1] and sma150.iloc[-1] < sma200.iloc[-1] and sma200_trend < -0.02:
            stage = "Stage 4"
        elif price < sma200.iloc[-1] and sma200_trend > -0.02:
            stage = "Stage 1"
        elif above_200 and sma150_above_200 and sma200_trend > 0.01 and price_above_50:
            stage = "Stage 2"
        elif price > sma200.iloc[-1] and sma200_trend < 0:
            stage = "Stage 3"
        else:
            stage = "Transitional"

        score = 0
        if price > sma150.iloc[-1]: score += 12.5
        if price > sma200.iloc[-1]: score += 12.5
        if sma150.iloc[-1] > sma200.iloc[-1]: score += 12.5
        if sma200_trend > 0.01: score += 12.5
        if sma50_above_150: score += 12.5
        if price_above_50: score += 12.5
        high_52w = close.iloc[-252:].max() if len(close) >= 252 else close.max()
        low_52w = close.iloc[-252:].min() if len(close) >= 252 else close.min()
        if (price - low_52w) / low_52w > 0.30: score += 12.5
        if (price - high_52w) / high_52w > -0.25: score += 12.5
        return stage, score

    def _check_template(self, close: pd.Series) -> tuple[bool, dict, int]:
        if len(close) < 260:
            return False, {}, 0
        sma50 = self._sma(close, 50)
        sma150 = self._sma(close, 150)
        sma200 = self._sma(close, 200)
        price = close.iloc[-1]
        high_52w = close.iloc[-252:].max()
        low_52w = close.iloc[-252:].min()
        sma200_up = (sma200.iloc[-1] > sma200.iloc[-22]
                     if len(sma200) >= 22 and not pd.isna(sma200.iloc[-22]) else False)
        criteria = {
            "c1": bool(price > sma150.iloc[-1] and price > sma200.iloc[-1]),
            "c2": bool(sma150.iloc[-1] > sma200.iloc[-1]),
            "c3": bool(sma200_up),
            "c4": bool(sma50.iloc[-1] > sma150.iloc[-1] and sma50.iloc[-1] > sma200.iloc[-1]),
            "c5": bool(price > sma50.iloc[-1]),
            "c6": bool((price - low_52w) / low_52w > 0.30),
            "c7": bool((price - high_52w) / high_52w > -0.25),
        }
        count = sum(1 for v in criteria.values() if v)
        return all(criteria.values()), criteria, count

    def _calc_rs(self, stock_close: pd.Series, spy_close: pd.Series) -> float:
        rets = {}
        for p, w in [(63, 0.4), (126, 0.3), (252, 0.3)]:
            if len(stock_close) >= p and len(spy_close) >= p:
                sr = (stock_close.iloc[-1] / stock_close.iloc[-p] - 1)
                er = (spy_close.iloc[-1] / spy_close.iloc[-p] - 1)
                rets[p] = sr - er
        if not rets:
            return 50.0
        weighted = sum(rets[p] * w for p, w in [(63, 0.4), (126, 0.3), (252, 0.3)] if p in rets)
        rs = 50 + weighted * 150
        return max(1, min(99, round(rs, 1)))

    def screen(self, current_date: pd.Timestamp, stock_data: dict,
               spy_data: Optional[pd.DataFrame] = None) -> list[ScreenResult]:
        candidates = []
        spy_close = spy_data["adj_close"] if spy_data is not None and not spy_data.empty else None

        for sym, df in stock_data.items():
            df_cut = df[df.index <= current_date]
            close = df_cut["adj_close"]
            if len(close) < 260:
                continue
            stage, stage_score = self._classify_stage(close)
            if "Stage 2" not in stage:
                continue
            passes, criteria, count = self._check_template(close)
            if spy_close is not None:
                rs = self._calc_rs(close, spy_close)
            else:
                ret_252 = (close.iloc[-1] / close.iloc[-252] - 1) * 100 if len(close) >= 252 else 0
                rs = max(1, min(99, 50 + ret_252 * 0.8))
            if rs < self._rps_threshold:
                continue
            composite = stage_score * 0.30 + rs * 0.25 + (count / 8 * 100) * 0.20 + 50 * 0.15 + 80 * 0.10
            candidates.append(ScreenResult(
                symbol=sym, score=composite, price=close.iloc[-1],
                extra={"stage": stage, "rs_rating": rs, "template": passes,
                       "criteria_count": count, "criteria": criteria}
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
        if pnl_pct <= -self._stop_loss:
            return "stop_loss"
        if drawdown >= self._stop_loss + 3:
            return "trailing_stop"
        if days_held >= self._max_hold:
            return "time_stop"
        sma50 = self._sma(df["adj_close"], 50)
        if len(sma50) > 0 and not sma50.isna().iloc[-1] and price < sma50.iloc[-1] and days_held >= 5:
            return "below_sma50"
        return None
