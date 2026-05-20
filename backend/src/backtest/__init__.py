from __future__ import annotations

# Backtest package

from .broker import AShareBroker, Account, Position, Trade, OrderSide, OrderType
from .metrics import (
    calculate_metrics,
    calculate_total_return,
    calculate_annual_return,
    calculate_annual_volatility,
    calculate_sharpe_ratio,
    calculate_max_drawdown,
    calculate_win_rate,
)
from .risk_control import RiskControl, RiskControlConfig, StockPosition
from .engine import BacktestEngine, BacktestResult
from .strategies import dual_ma_strategy, rsi_strategy, macd_strategy, buy_and_hold_strategy

__all__ = [
    "AShareBroker",
    "Account",
    "Position",
    "Trade",
    "OrderSide",
    "OrderType",
    "calculate_metrics",
    "calculate_total_return",
    "calculate_annual_return",
    "calculate_annual_volatility",
    "calculate_sharpe_ratio",
    "calculate_max_drawdown",
    "calculate_win_rate",
    "RiskControl",
    "RiskControlConfig",
    "StockPosition",
    "BacktestEngine",
    "BacktestResult",
    "dual_ma_strategy",
    "rsi_strategy",
    "macd_strategy",
    "buy_and_hold_strategy",
]