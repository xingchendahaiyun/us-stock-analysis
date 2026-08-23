import numpy as np
import pandas as pd
from typing import Optional
from strategies import BaseStrategy, Position, TradeRecord, ScreenResult


class BacktestEngine:
    def __init__(self, initial_capital: float = 100000, commission: float = 0.001):
        self.initial_capital = initial_capital
        self.commission = commission

    def run(self, strategy: BaseStrategy, stock_data: dict,
            symbols: list[str], start_date: str, end_date: str,
            spy_data: Optional[pd.DataFrame] = None) -> dict:
        date_range = pd.date_range(start_date, end_date, freq="B")
        positions: dict[str, Position] = {}
        trades: list[TradeRecord] = []
        cash = self.initial_capital
        daily_nav = []
        daily_dates = []

        active_symbols = [s for s in symbols if s in stock_data]
        print(f"  [{strategy.name}] Backtesting with {len(active_symbols)} stocks...")

        from tqdm import tqdm as _tqdm
        progress = _tqdm(date_range, desc=f"  {strategy.name}")

        for current_date in progress:
            for sym in list(positions.keys()):
                pos = positions[sym]
                df = stock_data[sym]
                df_cut = df[df.index <= current_date]
                if df_cut.empty:
                    continue
                current_price = df_cut["adj_close"].iloc[-1]
                days_held = (current_date - pos.entry_date).days
                if current_price > pos.high_since_entry:
                    pos.high_since_entry = current_price

                reason = strategy.check_exit(pos, current_date, df_cut, days_held)
                if reason:
                    trade_value = pos.shares * current_price
                    cash += trade_value * (1 - self.commission)
                    pnl_pct = (current_price - pos.entry_price) / pos.entry_price * 100
                    trades.append(TradeRecord(
                        symbol=sym, buy_date=pos.entry_date, sell_date=current_date,
                        buy_price=pos.entry_price, sell_price=current_price,
                        pnl_pct=pnl_pct,
                        pnl_abs=trade_value - pos.shares * pos.entry_price,
                        sell_reason=reason
                    ))
                    del positions[sym]

            current_holdings = {}
            for sym, pos in positions.items():
                df = stock_data[sym]
                df_cut = df[df.index <= current_date]
                if not df_cut.empty:
                    current_holdings[sym] = pos.shares * df_cut["adj_close"].iloc[-1]

            total_asset = cash + sum(current_holdings.values())
            target_per_stock = total_asset / strategy.max_positions

            candidates = strategy.screen(current_date, stock_data, spy_data)
            to_buy = [r for r in candidates if r.symbol not in positions][:strategy.max_buy_per_day]

            if to_buy:
                buy_needed = {}
                for r in to_buy:
                    needed = target_per_stock - current_holdings.get(r.symbol, 0)
                    if needed > 0:
                        buy_needed[r.symbol] = needed

                if buy_needed:
                    total_needed = sum(buy_needed.values())
                    if total_needed > cash:
                        ratio = cash / total_needed
                        buy_amounts = {s: v * ratio for s, v in buy_needed.items()}
                    else:
                        buy_amounts = buy_needed

                    for sym, amount in buy_amounts.items():
                        df = stock_data[sym]
                        df_cut = df[df.index <= current_date]
                        if df_cut.empty:
                            continue
                        price = df_cut["adj_close"].iloc[-1]
                        shares = int(amount / price)
                        if shares <= 0:
                            continue
                        cost = shares * price
                        if cost > cash:
                            continue
                        cash -= cost * (1 + self.commission)
                        positions[sym] = Position(
                            symbol=sym, entry_date=current_date,
                            entry_price=price, shares=shares,
                            high_since_entry=price
                        )

            nav = cash
            for sym, pos in positions.items():
                df = stock_data[sym]
                df_cut = df[df.index <= current_date]
                if not df_cut.empty:
                    nav += pos.shares * df_cut["adj_close"].iloc[-1]
            daily_nav.append(nav)
            daily_dates.append(current_date)

        for sym, pos in positions.items():
            df = stock_data[sym]
            df_cut = df[df.index <= end_date]
            if not df_cut.empty:
                price = df_cut["adj_close"].iloc[-1]
                trade_value = pos.shares * price
                cash += trade_value * (1 - self.commission)
                pnl_pct = (price - pos.entry_price) / pos.entry_price * 100
                trades.append(TradeRecord(
                    symbol=sym, buy_date=pos.entry_date, sell_date=pd.Timestamp(end_date),
                    buy_price=pos.entry_price, sell_price=price,
                    pnl_pct=pnl_pct,
                    pnl_abs=trade_value - pos.shares * pos.entry_price,
                    sell_reason="force_close"
                ))

        final_value = daily_nav[-1] if daily_nav else cash
        return {
            "strategy": strategy.name,
            "trades": trades,
            "final_value": final_value,
            "daily_nav": daily_nav,
            "daily_dates": daily_dates,
            "initial_capital": self.initial_capital,
        }


def calc_metrics(result: dict) -> dict:
    nav = result["daily_nav"]
    dates = result["daily_dates"]
    initial = result["initial_capital"]
    final = result["final_value"]
    trades = result["trades"]

    total_return = (final - initial) / initial * 100
    n_years = len(nav) / 252 if nav else 1
    cagr = ((final / initial) ** (1 / n_years) - 1) * 100 if n_years > 0 and final > 0 else 0

    nav_series = pd.Series(nav, index=dates)
    daily_returns = nav_series.pct_change().dropna()
    ann_vol = daily_returns.std() * np.sqrt(252) * 100 if len(daily_returns) > 1 else 0
    sharpe = ((cagr / 100 - 0.04) / (ann_vol / 100)) if ann_vol > 0 else 0

    running_max = nav_series.cummax()
    drawdown = (nav_series - running_max) / running_max
    max_dd = drawdown.min() * 100 if len(drawdown) > 0 else 0

    if trades:
        wins = [t for t in trades if t.pnl_pct > 0]
        losses = [t for t in trades if t.pnl_pct < 0]
        win_rate = len(wins) / len(trades) * 100
        avg_win = np.mean([t.pnl_pct for t in wins]) if wins else 0
        avg_loss = np.mean([t.pnl_pct for t in losses]) if losses else 0
        pf = abs(sum(t.pnl_abs for t in wins) / sum(t.pnl_abs for t in losses)) if losses and sum(t.pnl_abs for t in losses) != 0 else 0
        sell_reasons = {}
        for t in trades:
            sell_reasons[t.sell_reason] = sell_reasons.get(t.sell_reason, 0) + 1
    else:
        win_rate = avg_win = avg_loss = pf = 0
        sell_reasons = {}

    return {
        "total_return": round(total_return, 2),
        "cagr": round(cagr, 2),
        "sharpe": round(sharpe, 2),
        "max_drawdown": round(max_dd, 2),
        "ann_volatility": round(ann_vol, 2),
        "win_rate": round(win_rate, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "profit_factor": round(pf, 2),
        "total_trades": len(trades),
        "sell_reasons": sell_reasons,
        "final_value": round(final, 2),
        "initial_capital": initial,
        "nav_series": nav_series,
        "drawdown_series": drawdown,
    }
