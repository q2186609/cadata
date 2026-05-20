from __future__ import annotations

# metrics.py - 绩效指标计算
"""
回测绩效指标计算

指标定义：
- 总收益率: (最终净值 - 1) * 100%
- 年化收益率
- 年化波动率
- 夏普比率（无风险利率默认 3%）
- 最大回撤
- 胜率
"""
import logging
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def calculate_total_return(final_value: float, initial_value: float = 1.0) -> float:
    """计算总收益率"""
    if initial_value <= 0:
        return 0.0
    return (final_value - initial_value) / initial_value


def calculate_annual_return(
    final_value: float,
    initial_value: float = 1.0,
    days: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> float:
    """
    计算年化收益率

    Args:
        final_value: 最终净值
        initial_value: 初始净值
        days: 交易天数（如果start_date和end_date都提供，则忽略此参数）
        start_date: 开始日期 YYYY-MM-DD
        end_date: 结束日期 YYYY-MM-DD
    """
    if initial_value <= 0:
        return 0.0

    total_return = (final_value - initial_value) / initial_value

    # 计算年数
    if start_date and end_date:
        start = pd.to_datetime(start_date)
        end = pd.to_datetime(end_date)
        years = (end - start).days / 365.25
    elif days:
        years = days / 252  # A股每年约252个交易日
    else:
        return total_return  # 无法计算年化收益率时返回总收益率

    if years <= 0:
        return total_return

    # 年化收益率 = (1 + 总收益率)^(1/年数) - 1
    annual_return = (1 + total_return) ** (1 / years) - 1
    return annual_return


def calculate_annual_volatility(returns: pd.Series, risk_free_rate: float = 0.03) -> float:
    """
    计算年化波动率

    Args:
        returns: 日收益率序列
        risk_free_rate: 年化无风险利率（默认3%）

    Returns:
        年化波动率
    """
    if len(returns) == 0:
        return 0.0

    # 日无风险利率
    daily_rf = risk_free_rate / 252

    # 超额收益
    excess_returns = returns - daily_rf

    # 日波动率
    daily_volatility = excess_returns.std()

    # 年化波动率
    annual_volatility = daily_volatility * np.sqrt(252)

    return annual_volatility


def calculate_sharpe_ratio(
    final_value: float,
    initial_value: float = 1.0,
    returns: Optional[pd.Series] = None,
    days: Optional[int] = None,
    risk_free_rate: float = 0.03,
) -> float:
    """
    计算夏普比率

    夏普比率 = (年化收益率 - 无风险利率) / 年化波动率

    Args:
        final_value: 最终净值
        initial_value: 初始净值
        returns: 日收益率序列（如果提供，使用此计算波动率）
        days: 交易天数
        risk_free_rate: 年化无风险利率（默认3%）
    """
    # 计算年化收益率
    annual_return = calculate_annual_return(
        final_value=final_value,
        initial_value=initial_value,
        days=days,
    )

    # 计算年化波动率
    if returns is not None and len(returns) > 1:
        annual_volatility = calculate_annual_volatility(returns, risk_free_rate)
    elif days:
        # 无法计算波动率时，使用简化方法（假设波动率为收益率的1/2）
        annual_volatility = abs(annual_return) * 0.5
    else:
        return 0.0

    if annual_volatility == 0:
        return 0.0

    sharpe_ratio = (annual_return - risk_free_rate) / annual_volatility
    return sharpe_ratio


def calculate_max_drawdown(portfolio_values: pd.Series) -> float:
    """
    计算最大回撤

    Args:
        portfolio_values: 每日净值序列

    Returns:
        最大回撤（负数，如 -0.15 表示最大回撤15%）
    """
    if len(portfolio_values) == 0:
        return 0.0

    # 计算累计最高点
    cummax = portfolio_values.cummax()

    # 计算回撤
    drawdown = (portfolio_values - cummax) / cummax

    # 返回最大回撤（最负的值）
    max_drawdown = drawdown.min()

    return max_drawdown


def calculate_win_rate(trades: list[dict]) -> float:
    """
    计算胜率

    Args:
        trades: 交易记录列表，每条记录包含 action, price 等

    Returns:
        胜率（0-1之间）
    """
    if len(trades) == 0:
        return 0.0

    # FIFO买入价队列：{code: [price, price, ...]}
    buy_prices: dict[str, list[float]] = {}
    winning_trades = 0
    total_closed_trades = 0

    for trade in trades:
        action = trade.get("action", "")
        price = trade.get("price", 0)
        code = trade.get("code", "")

        if action == "BUY":
            buy_prices.setdefault(code, []).append(price)
        elif action == "SELL":
            prices = buy_prices.get(code, [])
            if prices and len(prices) > 0:
                buy_price = prices.pop(0)  # FIFO
                if buy_price > 0:
                    profit = (price - buy_price) / buy_price
                    if profit > 0:
                        winning_trades += 1
                    total_closed_trades += 1

    if total_closed_trades == 0:
        return 0.0

    return winning_trades / total_closed_trades


def calculate_metrics(
    portfolio_values: list[float],
    initial_cash: float,
    start_date: str,
    end_date: str,
    trades: Optional[list[dict]] = None,
    risk_free_rate: float = 0.03,
) -> dict:
    """
    计算完整的绩效指标

    Args:
        portfolio_values: 每日净值/组合价值列表
        initial_cash: 初始资金
        start_date: 开始日期
        end_date: 结束日期
        trades: 交易记录列表（可选）
        risk_free_rate: 无风险利率（默认3%）

    Returns:
        绩效指标字典
    """
    if len(portfolio_values) == 0:
        return {
            "total_return": 0.0,
            "annual_return": 0.0,
            "annual_volatility": 0.0,
            "sharpe_ratio": 0.0,
            "max_drawdown": 0.0,
            "win_rate": 0.0,
            "final_value": initial_cash,
        }

    # 转换为 pandas Series
    portfolio_series = pd.Series(portfolio_values)

    # 计算每日收益率
    returns = portfolio_series.pct_change().dropna()

    # 最终净值
    final_value = portfolio_values[-1] if portfolio_values else initial_cash
    initial_value = initial_cash

    # 总收益率
    total_return = calculate_total_return(final_value, initial_value)

    # 年化收益率
    annual_return = calculate_annual_return(
        final_value=final_value,
        initial_value=initial_value,
        start_date=start_date,
        end_date=end_date,
    )

    # 年化波动率
    annual_volatility = calculate_annual_volatility(returns, risk_free_rate)

    # 夏普比率
    sharpe_ratio = calculate_sharpe_ratio(
        final_value=final_value,
        initial_value=initial_value,
        returns=returns,
        risk_free_rate=risk_free_rate,
    )

    # 最大回撤
    max_drawdown = calculate_max_drawdown(portfolio_series)

    # 胜率
    win_rate = calculate_win_rate(trades) if trades else 0.0

    metrics = {
        "total_return": round(total_return, 4),
        "annual_return": round(annual_return, 4),
        "annual_volatility": round(annual_volatility, 4),
        "sharpe_ratio": round(sharpe_ratio, 4),
        "max_drawdown": round(max_drawdown, 4),
        "win_rate": round(win_rate, 4),
        "final_value": round(final_value, 2),
    }

    logger.info(f"Calculated metrics: {metrics}")
    return metrics