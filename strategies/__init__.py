from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional
import pandas as pd


@dataclass
class Position:
    symbol: str
    entry_date: pd.Timestamp
    entry_price: float
    shares: int
    high_since_entry: float = 0.0


@dataclass
class TradeRecord:
    symbol: str
    buy_date: pd.Timestamp
    sell_date: pd.Timestamp
    buy_price: float
    sell_price: float
    pnl_pct: float
    pnl_abs: float
    sell_reason: str


@dataclass
class ScreenResult:
    symbol: str
    score: float
    price: float
    extra: dict = field(default_factory=dict)


class BaseStrategy(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def max_positions(self) -> int: ...

    @property
    @abstractmethod
    def max_buy_per_day(self) -> int: ...

    @abstractmethod
    def screen(self, current_date: pd.Timestamp, stock_data: dict, spy_data: Optional[pd.DataFrame] = None) -> list[ScreenResult]:
        """Return ranked buy candidates for the given date."""
        ...

    @abstractmethod
    def check_exit(self, position: Position, current_date: pd.Timestamp,
                   df: pd.DataFrame, days_held: int) -> Optional[str]:
        """Return sell reason string or None to hold."""
        ...
