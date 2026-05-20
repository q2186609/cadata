from __future__ import annotations

# risk_control.py - 风险管理
"""
风险管理模块

功能：
- 仓位控制（单只股票最大仓位）
- 止损止盈
"""
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class RiskControlConfig:
    """风险管理配置"""
    max_position_per_stock: float = 0.2  # 单只股票最大仓位比例（默认20%）
    stop_loss_ratio: float = -0.07  # 止损比例（默认-7%）
    stop_profit_ratio: float = 0.15  # 止盈比例（默认15%）
    max_total_position: float = 0.95  # 最大总仓位（默认95%）
    enable_stop_loss: bool = True  # 是否启用止损
    enable_stop_profit: bool = True  # 是否启用止盈
    enable_position_control: bool = True  # 是否启用仓位控制
    enable_consecutive_loss_breaker: bool = True  # 是否启用连续亏损断路器
    max_consecutive_losses: int = 5  # 最大连续亏损次数
    max_drawdown_threshold: float = 0.15  # 最大回撤阈值（默认15%）


@dataclass
class StockPosition:
    """股票持仓信息"""
    code: str
    shares: int
    avg_cost: float
    current_price: float = 0.0

    @property
    def market_value(self) -> float:
        return self.shares * self.current_price

    @property
    def profit_ratio(self) -> float:
        if self.avg_cost <= 0 or self.shares == 0:
            return 0.0
        return (self.current_price - self.avg_cost) / self.avg_cost


class RiskControl:
    """
    风险管理器

    功能：
    1. 仓位控制：单只股票最大仓位、总仓位限制
    2. 止损止盈：根据持仓成本计算是否触发止损止盈
    """

    def __init__(self, config: Optional[RiskControlConfig] = None):
        self.config = config or RiskControlConfig()
        self._positions: dict[str, StockPosition] = {}
        self._consecutive_losses: int = 0
        self._circuit_breaker_active: bool = False
        # 最大回撤跟踪
        self._peak_value: float = 0.0  # 净值峰值
        self._current_drawdown: float = 0.0  # 当前回撤
        logger.info(f"RiskControl initialized with config: {self.config}")

    def update_position(
        self,
        code: str,
        shares: int,
        avg_cost: float,
        current_price: float = 0.0,
    ) -> None:
        """更新持仓信息"""
        if shares > 0:
            self._positions[code] = StockPosition(
                code=code,
                shares=shares,
                avg_cost=avg_cost,
                current_price=current_price,
            )
        elif code in self._positions:
            del self._positions[code]

    def update_price(self, code: str, price: float) -> None:
        """更新持仓的当前价格"""
        if code in self._positions:
            self._positions[code].current_price = price

    def update_portfolio_value(self, value: float) -> None:
        """
        更新投资组合净值，跟踪最大回撤

        Args:
            value: 当前组合总净值
        """
        if value > self._peak_value:
            self._peak_value = value
        if self._peak_value > 0:
            self._current_drawdown = (self._peak_value - value) / self._peak_value
        else:
            self._current_drawdown = 0.0

    def get_current_drawdown(self) -> float:
        """获取当前回撤比例"""
        return self._current_drawdown

    def can_buy(
        self,
        code: str,
        price: float,
        shares: int,
        total_cash: float,
        total_assets: float,
    ) -> tuple[bool, str, Optional[int]]:
        """
        检查是否可以买入

        Args:
            code: 股票代码
            price: 买入价格
            shares: 拟买入数量
            total_cash: 可用资金
            total_assets: 总资产

        Returns:
            (can_buy, reason, adjusted_shares)
            - adjusted_shares: 如果仓位控制导致需要调整买入数量，返回调整后的数量；否则返回None
        """
        if not self.config.enable_position_control:
            return True, "", None

        # 检查连续亏损断路器
        if self.is_circuit_breaker_active():
            return False, f"连续亏损断路器已触发 (连续亏损 {self._consecutive_losses} 次)", None

        # 检查最大回撤
        if self._current_drawdown >= self.config.max_drawdown_threshold:
            return False, f"最大回撤已超过阈值 ({self._current_drawdown:.2%} >= {self.config.max_drawdown_threshold:.2%})", None

        # 计算拟买入金额
        buy_amount = price * shares

        # 检查总仓位
        current_position_value = sum(pos.market_value for pos in self._positions.values())
        current_position_ratio = current_position_value / total_assets if total_assets > 0 else 0

        after_buy_ratio = (current_position_value + buy_amount) / total_assets if total_assets > 0 else 0

        if after_buy_ratio > self.config.max_total_position:
            # 仓位超过限制，调整买入数量
            max_position_value = total_assets * self.config.max_total_position
            allowed_amount = max_position_value - current_position_value
            if allowed_amount <= 0:
                return False, f"总仓位已达上限 ({self.config.max_total_position * 100}%)", None
            adjusted_shares = int(allowed_amount / price / 100) * 100  # 调整为100的整数倍
            if adjusted_shares < 100:
                return False, f"总仓位已达上限 ({self.config.max_total_position * 100}%)", None
            return True, f"总仓位限制，调整买入数量", adjusted_shares

        # 检查单只股票仓位
        current_stock_position = self._positions.get(code)
        current_stock_value = current_stock_position.market_value if current_stock_position else 0
        after_buy_stock_ratio = (current_stock_value + buy_amount) / total_assets if total_assets > 0 else 0

        if after_buy_stock_ratio > self.config.max_position_per_stock:
            # 单只股票仓位超过限制
            max_stock_value = total_assets * self.config.max_position_per_stock
            allowed_stock_amount = max_stock_value - current_stock_value
            if allowed_stock_amount <= 0:
                return False, f"单只股票仓位已达上限 ({self.config.max_position_per_stock * 100}%)", None
            adjusted_shares = int(allowed_stock_amount / price / 100) * 100
            if adjusted_shares < 100:
                return False, f"单只股票仓位已达上限 ({self.config.max_position_per_stock * 100}%)", None
            return True, f"单只股票仓位限制，调整买入数量", adjusted_shares

        # 检查资金是否足够
        if buy_amount > total_cash:
            # 资金不足，调整买入数量
            allowed_shares = int(total_cash / price / 100) * 100
            if allowed_shares < 100:
                return False, f"资金不足", None
            return True, f"资金限制，调整买入数量", allowed_shares

        return True, "", None

    def record_trade_result(self, profit: float) -> None:
        """记录交易结果，更新连续亏损计数"""
        if profit < 0:
            self._consecutive_losses += 1
            if self._consecutive_losses >= self.config.max_consecutive_losses:
                self._circuit_breaker_active = True
                logger.warning(
                    f"连续亏损断路器触发: 连续亏损 {self._consecutive_losses} 次，暂停交易"
                )
        else:
            self._consecutive_losses = 0
            self._circuit_breaker_active = False

    def is_circuit_breaker_active(self) -> bool:
        """检查连续亏损断路器是否激活"""
        if not self.config.enable_consecutive_loss_breaker:
            return False
        return self._circuit_breaker_active

    def reset_circuit_breaker(self) -> None:
        """重置断路器"""
        self._consecutive_losses = 0
        self._circuit_breaker_active = False

    def check_stop_loss(self, code: str) -> tuple[bool, Optional[float]]:
        """
        检查是否触发止损

        Returns:
            (should_stop_loss, trigger_price)
        """
        if not self.config.enable_stop_loss:
            return False, None

        position = self._positions.get(code)
        if not position or position.shares == 0:
            return False, None

        # 止损价格 = 成本价 * (1 + 止损比例)
        # 止损比例为负数，如 -0.07 表示亏损7%时止损
        trigger_price = position.avg_cost * (1 + self.config.stop_loss_ratio)

        if position.current_price <= trigger_price:
            logger.warning(
                f"触发止损: {code}, 当前价={position.current_price:.2f}, "
                f"成本价={position.avg_cost:.2f}, 止损价={trigger_price:.2f}, "
                f"亏损比例={position.profit_ratio:.2%}"
            )
            return True, trigger_price

        return False, None

    def check_stop_profit(self, code: str) -> tuple[bool, Optional[float]]:
        """
        检查是否触发止盈

        Returns:
            (should_stop_profit, trigger_price)
        """
        if not self.config.enable_stop_profit:
            return False, None

        position = self._positions.get(code)
        if not position or position.shares == 0:
            return False, None

        # 止盈价格 = 成本价 * (1 + 止盈比例)
        trigger_price = position.avg_cost * (1 + self.config.stop_profit_ratio)

        if position.current_price >= trigger_price:
            logger.info(
                f"触发止盈: {code}, 当前价={position.current_price:.2f}, "
                f"成本价={position.avg_cost:.2f}, 止盈价={trigger_price:.2f}, "
                f"盈利比例={position.profit_ratio:.2%}"
            )
            return True, trigger_price

        return False, None

    def should_adjust_position(self, code: str) -> tuple[bool, str]:
        """
        检查是否需要调整仓位（止损或止盈）

        Returns:
            (should_adjust, reason)
        """
        # 检查止损
        stop_loss_triggered, _ = self.check_stop_loss(code)
        if stop_loss_triggered:
            return True, "止损"

        # 检查止盈
        stop_profit_triggered, _ = self.check_stop_profit(code)
        if stop_profit_triggered:
            return True, "止盈"

        return False, ""

    def get_positions_info(self) -> dict:
        """获取所有持仓的风险信息"""
        positions_info = {}
        for code, pos in self._positions.items():
            stop_loss_triggered, stop_loss_price = self.check_stop_loss(code)
            stop_profit_triggered, stop_profit_price = self.check_stop_profit(code)

            positions_info[code] = {
                "shares": pos.shares,
                "avg_cost": pos.avg_cost,
                "current_price": pos.current_price,
                "market_value": pos.market_value,
                "profit_ratio": pos.profit_ratio,
                "stop_loss_triggered": stop_loss_triggered,
                "stop_loss_price": stop_loss_price,
                "stop_profit_triggered": stop_profit_triggered,
                "stop_profit_price": stop_profit_price,
            }
        return positions_info