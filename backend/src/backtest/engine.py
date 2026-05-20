from __future__ import annotations

# engine.py - 回测引擎主逻辑
"""
回测引擎

功能：
- 接收策略参数和股票列表
- 从 ParquetStorage 读取历史数据
- 模拟撮合交易
- 返回成交记录和每日净值
"""
import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional

import pandas as pd

from src.backtest.broker import AShareBroker, Trade
from src.backtest.metrics import calculate_metrics
from src.backtest.risk_control import RiskControl, RiskControlConfig
from src.data.storage import ParquetStorage

logger = logging.getLogger(__name__)


@dataclass
class BacktestResult:
    """回测结果"""
    portfolio: list[dict]  # 每日净值 [{"date": "2023-01-03", "value": 101500.0, "return": 0.015}]
    trades: list[dict]  # 成交记录 [{"date": "2023-01-05", "code": "000001", "action": "BUY", ...}]
    metrics: dict  # 绩效指标 {"total_return": 0.253, "annual_return": 0.118, ...}


class BacktestEngine:
    """
    回测引擎

    使用方法：
    1. 创建引擎实例
    2. 注册策略信号函数
    3. 调用 run() 执行回测
    """

    def __init__(
        self,
        initial_cash: float = 100000.0,
        commission_rate: float = 0.00025,
        risk_config: Optional[RiskControlConfig] = None,
    ):
        """
        初始化回测引擎

        Args:
            initial_cash: 初始资金
            commission_rate: 佣金率（默认万2.5）
            risk_config: 风险管理配置
        """
        self.initial_cash = initial_cash
        self.commission_rate = commission_rate
        self.risk_config = risk_config or RiskControlConfig()

        self.broker = AShareBroker(
            initial_cash=initial_cash,
            commission_rate=commission_rate,
        )
        self.risk_control = RiskControl(config=self.risk_config)
        self.storage = ParquetStorage()

        # 策略函数：接收 (date, positions, prices, params) 返回买卖信号
        self.strategy_fn: Optional[Callable] = None
        self.strategy_params: dict = {}

        logger.info(
            f"BacktestEngine initialized: initial_cash={initial_cash}, "
            f"commission_rate={commission_rate}"
        )

    def set_strategy(
        self,
        strategy_fn: Callable,
        params: Optional[dict] = None,
    ) -> None:
        """
        设置策略函数

        Args:
            strategy_fn: 策略函数，签名：
                strategy_fn(date: str, positions: dict, prices: dict, params: dict) -> dict
                返回格式：{
                    "buy": [{"code": "000001", "shares": 1000}, ...],  # 买入信号
                    "sell": [{"code": "000001", "shares": 1000}, ...],  # 卖出信号
                }
            params: 策略参数
        """
        self.strategy_fn = strategy_fn
        self.strategy_params = params or {}
        logger.info(f"Strategy set: {strategy_fn.__name__}, params: {self.strategy_params}")

    def _load_stock_data(
        self,
        codes: list[str],
        start_date: str,
        end_date: str,
    ) -> dict[str, pd.DataFrame]:
        """加载股票历史数据"""
        stock_data = {}
        for code in codes:
            df = self.storage.read(
                code=code,
                data_type="daily",
                start_date=start_date,
                end_date=end_date,
            )
            if not df.empty:
                stock_data[code] = df
                logger.info(f"Loaded {len(df)} bars for {code}")
            else:
                logger.warning(f"No data found for {code}")
        return stock_data

    def _get_prev_close(self, code: str, date: str, stock_data: dict[str, pd.DataFrame]) -> Optional[float]:
        """获取前收盘价"""
        df = stock_data.get(code)
        if df is None or df.empty:
            return None

        # 找到前一天的数据
        date_idx = df[df["date"] == date].index
        if len(date_idx) == 0:
            return None

        idx = date_idx[0]
        if idx > 0:
            prev_row = df.iloc[idx - 1]
            return prev_row.get("close") or prev_row.get("settlement")

        return None

    def _get_open_price(self, code: str, date: str, stock_data: dict[str, pd.DataFrame]) -> Optional[float]:
        """获取开盘价"""
        df = stock_data.get(code)
        if df is None or df.empty:
            return None

        row = df[df["date"] == date]
        if len(row) == 0:
            return None

        return row.iloc[0].get("open")

    def _get_close_price(self, code: str, date: str, stock_data: dict[str, pd.DataFrame]) -> Optional[float]:
        """获取收盘价"""
        df = stock_data.get(code)
        if df is None or df.empty:
            return None

        row = df[df["date"] == date]
        if len(row) == 0:
            return None

        return row.iloc[0].get("close") or row.iloc[0].get("settlement")

    def _execute_trades(
        self,
        date: str,
        buy_signals: list[dict],
        sell_signals: list[dict],
        stock_data: dict[str, pd.DataFrame],
    ) -> list[Trade]:
        """执行交易"""
        executed_trades = []

        # 获取当前持仓
        current_positions = self.broker.get_positions_summary()

        # 更新风险管理器的持仓信息
        for code, pos_info in current_positions.items():
            close_price = self._get_close_price(code, date, stock_data)
            if close_price:
                self.risk_control.update_position(
                    code=code,
                    shares=pos_info["shares"],
                    avg_cost=pos_info["avg_cost"],
                    current_price=close_price,
                )

        # 先处理卖出信号
        for signal in sell_signals:
            code = signal["code"]
            shares = signal.get("shares")  # 如果不指定数量，则全卖

            pos_info = current_positions.get(code)
            if not pos_info:
                continue

            # 检查是否触发止损止盈
            should_adjust, reason = self.risk_control.should_adjust_position(code)
            if should_adjust:
                logger.info(f"{reason}信号触发，强制卖出 {code}")

            # 获取前收盘价判断涨跌停
            prev_close = self._get_prev_close(code, date, stock_data)
            if prev_close is None:
                prev_close = self._get_close_price(code, date, stock_data)

            if prev_close is None:
                continue

            # 使用开盘价作为卖出价
            sell_price = self._get_open_price(code, date, stock_data) or prev_close

            # 确定卖出数量
            sell_shares = shares if shares else pos_info["shares"]

            success, msg, trade = self.broker.sell(
                code=code,
                price=sell_price,
                shares=sell_shares,
                date=date,
                prev_close=prev_close,
            )

            if success and trade:
                executed_trades.append(trade)
                # 记录交易盈亏给风控断路器
                pos_info = current_positions.get(code)
                if pos_info:
                    cost = sell_shares * pos_info["avg_cost"]
                    profit = trade.turnover - cost - trade.commission - trade.stamp_duty
                    self.risk_control.record_trade_result(profit)

        # 处理买入信号
        for signal in buy_signals:
            code = signal["code"]
            shares = signal.get("shares", 0)

            if shares <= 0:
                continue

            # 获取前收盘价判断涨跌停
            prev_close = self._get_prev_close(code, date, stock_data)
            if prev_close is None:
                prev_close = self._get_close_price(code, date, stock_data)

            if prev_close is None:
                continue

            # 使用开盘价作为买入价
            buy_price = self._get_open_price(code, date, stock_data) or prev_close

            # 计算总资产
            prices = {
                c: self._get_close_price(c, date, stock_data) or 0
                for c in stock_data.keys()
            }
            total_assets = self.broker.get_portfolio_value(prices, date)

            # 风险控制检查
            can_buy, reason, adjusted_shares = self.risk_control.can_buy(
                code=code,
                price=buy_price,
                shares=shares,
                total_cash=self.broker.account.cash,
                total_assets=total_assets,
            )

            if not can_buy:
                logger.info(f"买入受限 {code}: {reason}")
                continue

            final_shares = adjusted_shares if adjusted_shares else shares

            success, msg, trade = self.broker.buy(
                code=code,
                price=buy_price,
                shares=final_shares,
                date=date,
                prev_close=prev_close,
            )

            if success and trade:
                executed_trades.append(trade)

        return executed_trades

    def run(
        self,
        codes: list[str],
        start_date: str,
        end_date: str,
        params: Optional[dict] = None,
        strategy_fn: Optional[Callable] = None,
    ) -> BacktestResult:
        """
        执行回测

        Args:
            codes: 股票代码列表
            start_date: 开始日期 YYYY-MM-DD
            end_date: 结束日期 YYYY-MM-DD
            params: 策略参数
            strategy_fn: 策略函数（如果已通过 set_strategy 设置则可选）

        Returns:
            BacktestResult: 包含 portfolio, trades, metrics
        """
        # 使用注册的策略或传入的策略
        strategy = strategy_fn or self.strategy_fn
        strategy_params = params or self.strategy_params

        if strategy is None:
            raise ValueError("策略函数未设置，请先调用 set_strategy() 或传入 strategy_fn")

        # 重置 broker
        self.broker.reset(initial_cash=self.initial_cash)
        self.risk_control = RiskControl(config=self.risk_config)

        # 加载数据
        stock_data = self._load_stock_data(codes, start_date, end_date)

        if not stock_data:
            logger.warning("没有加载到任何股票数据")
            return BacktestResult(
                portfolio=[],
                trades=[],
                metrics=calculate_metrics(
                    portfolio_values=[self.initial_cash],
                    initial_cash=self.initial_cash,
                    start_date=start_date,
                    end_date=end_date,
                ),
            )

        # 获取所有交易日
        all_dates: set[str] = set()
        for df in stock_data.values():
            all_dates.update(df["date"].tolist())
        trading_dates = sorted(all_dates)

        # 过滤日期范围
        trading_dates = [d for d in trading_dates if start_date <= d <= end_date]

        if not trading_dates:
            logger.warning("日期范围内没有交易日")
            return BacktestResult(
                portfolio=[],
                trades=[],
                metrics=calculate_metrics(
                    portfolio_values=[self.initial_cash],
                    initial_cash=self.initial_cash,
                    start_date=start_date,
                    end_date=end_date,
                ),
            )

        logger.info(f"回测期间: {trading_dates[0]} ~ {trading_dates[-1]}, 共 {len(trading_dates)} 个交易日")

        # 每日数据容器
        portfolio_values: list[float] = []
        all_trades: list[dict] = []
        prev_value = self.initial_cash

        # 按日回测
        for date in trading_dates:
            self.broker.set_current_date(date)

            # 构建当日价格字典
            prices = {}
            for code in codes:
                close_price = self._get_close_price(code, date, stock_data)
                if close_price:
                    prices[code] = close_price

            # 获取当前持仓
            positions = self.broker.get_positions_summary()

            # 调用策略获取信号
            try:
                signals = strategy(
                    date=date,
                    positions=positions,
                    prices=prices,
                    params=strategy_params,
                )
            except Exception as e:
                logger.error(f"策略执行出错 {date}: {e}")
                signals = {"buy": [], "sell": []}

            buy_signals = signals.get("buy", [])
            sell_signals = signals.get("sell", [])

            # 执行交易
            day_trades = self._execute_trades(date, buy_signals, sell_signals, stock_data)

            # 记录当日成交
            for trade in day_trades:
                all_trades.append({
                    "date": trade.date,
                    "code": trade.code,
                    "action": trade.action,
                    "price": trade.price,
                    "shares": trade.shares,
                    "commission": round(trade.commission, 2),
                    "stamp_duty": round(trade.stamp_duty, 2),
                    "turnover": round(trade.turnover, 2),
                })

            # 计算当日组合价值
            current_value = self.broker.get_portfolio_value(prices, date)
            daily_return = (current_value - prev_value) / prev_value if prev_value > 0 else 0

            portfolio_values.append(current_value)
            prev_value = current_value

        # 构建每日净值序列
        portfolio = []
        for i, date in enumerate(trading_dates):
            value = portfolio_values[i]
            if i == 0:
                ret = (value - self.initial_cash) / self.initial_cash if self.initial_cash > 0 else 0
            else:
                prev = portfolio_values[i - 1]
                ret = (value - prev) / prev if prev > 0 else 0
            portfolio.append({
                "date": date,
                "value": round(value, 2),
                "return": round(ret, 4),
            })

        # 计算绩效指标
        metrics = calculate_metrics(
            portfolio_values=portfolio_values,
            initial_cash=self.initial_cash,
            start_date=start_date,
            end_date=end_date,
            trades=all_trades,
        )

        logger.info(f"回测完成: 最终价值={metrics['final_value']:.2f}, 总收益={metrics['total_return']:.2%}")

        return BacktestResult(
            portfolio=portfolio,
            trades=all_trades,
            metrics=metrics,
        )


def default_ma_strategy(
    date: str,
    positions: dict,
    prices: dict,
    params: dict,
) -> dict[str, Any]:
    """
    默认双均线策略

    参数:
        fast_ma: 快速均线周期（默认5）
        slow_ma: 慢速均线周期（默认20）

    买入信号：快速均线上穿慢速均线
    卖出信号：快速均线下穿慢速均线
    """
    fast_ma = params.get("fast_ma", 5)
    slow_ma = params.get("slow_ma", 20)

    # 简化的均线策略：每个股票根据指定参数返回信号
    # 实际使用时需要计算均线，这里仅返回空信号
    # 用户应提供自己的策略函数

    return {"buy": [], "sell": []}