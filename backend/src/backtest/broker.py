from __future__ import annotations

# broker.py - AShare Broker模拟器
"""
A股券商模拟器，实现T+1交易制度、涨跌停限制、交易费用计算
"""
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"  # 市价单
    LIMIT = "LIMIT"  # 限价单（暂不支持）


@dataclass
class Trade:
    """成交记录"""
    date: str
    code: str
    action: str  # "BUY" or "SELL"
    price: float
    shares: int
    commission: float  # 佣金
    stamp_duty: float  # 印花税
    turnover: float  # 成交金额


@dataclass
class Position:
    """持仓"""
    code: str
    shares: int = 0  # 股票数量（A股为100的整数倍）
    avg_cost: float = 0.0  # 平均成本
    buy_date: Optional[str] = None  # 买入日期（用于T+1判断）


@dataclass
class Account:
    """账户信息"""
    cash: float  # 可用资金
    frozen_cash: float = 0.0  # 冻结资金
    positions: dict[str, Position] = field(default_factory=dict)  # 持仓 {code: Position}
    total_assets: float = 0.0  # 总资产

    def market_value(self, prices: dict[str, float]) -> float:
        """计算持仓市值"""
        value = 0.0
        for code, pos in self.positions.items():
            if pos.shares > 0 and code in prices:
                value += pos.shares * prices[code]
        return value


class AShareBroker:
    """
    A股券商模拟器

    规则：
    - T+1 交易：当天买的股票不能当天卖
    - 涨跌停限制：涨停不能买入，跌停不能卖出
    - 手续费：佣金默认万2.5（最低5元），印花税千1（仅卖出），过户费十万分之1.5
    """

    def __init__(
        self,
        initial_cash: float = 100000.0,
        commission_rate: float = 0.00025,  # 万2.5
        min_commission: float = 5.0,  # 最低佣金
        stamp_duty_rate: float = 0.001,  # 千1印花税（仅卖出）
        transfer_fee_rate: float = 0.000015,  # 十万分之1.5过户费
        limit_up_rate: float = 0.10,  # 涨停10%
        limit_down_rate: float = 0.10,  # 跌停10%
    ):
        self.initial_cash = initial_cash
        self.commission_rate = commission_rate
        self.min_commission = min_commission
        self.stamp_duty_rate = stamp_duty_rate
        self.transfer_fee_rate = transfer_fee_rate
        self.limit_up_rate = limit_up_rate
        self.limit_down_rate = limit_down_rate

        self.account = Account(cash=initial_cash)
        self.trades: list[Trade] = []
        self.current_date: Optional[str] = None

        logger.info(
            f"AShareBroker initialized: initial_cash={initial_cash}, "
            f"commission_rate={commission_rate}, stamp_duty_rate={stamp_duty_rate}"
        )

    def reset(self, initial_cash: Optional[float] = None) -> None:
        """重置账户"""
        if initial_cash is not None:
            self.initial_cash = initial_cash
        self.account = Account(cash=self.initial_cash)
        self.trades = []
        self.current_date = None
        logger.info(f"AShareBroker reset: initial_cash={self.initial_cash}")

    def set_current_date(self, date: str) -> None:
        """设置当前日期"""
        self.current_date = date

    def can_buy(self, code: str, price: float, prev_close: float) -> tuple[bool, str]:
        """
        检查是否可以买入
        涨停不能买入
        """
        if price >= prev_close * (1 + self.limit_up_rate):
            return False, f"涨停不能买入 {code}"
        return True, ""

    def can_sell(self, code: str, price: float, prev_close: float) -> tuple[bool, str]:
        """
        检查是否可以卖出
        跌停不能卖出
        """
        if price <= prev_close * (1 - self.limit_down_rate):
            return False, f"跌停不能卖出 {code}"
        return True, ""

    def can_sell_t_plus_1(self, code: str) -> tuple[bool, str]:
        """检查是否满足T+1条件"""
        pos = self.account.positions.get(code)
        if pos is None or pos.shares == 0:
            return False, f"无持仓 {code}"
        if pos.buy_date is None:
            return False, f"无买入记录 {code}"
        if pos.buy_date == self.current_date:
            return False, f"T+1限制：{code}买入日期{pos.buy_date}，当前日期{self.current_date}"
        return True, ""

    def buy(
        self,
        code: str,
        price: float,
        shares: int,
        date: str,
        prev_close: Optional[float] = None,
    ) -> tuple[bool, str, Optional[Trade]]:
        """
        买入股票

        Args:
            code: 股票代码
            price: 买入价格
            shares: 买入数量（应为100的整数倍）
            date: 交易日期
            prev_close: 前收盘价（用于判断涨跌停）

        Returns:
            (success, message, trade)
        """
        # 检查价格有效性
        if price <= 0:
            return False, f"价格无效: {price}", None

        # 检查涨跌停
        if prev_close is not None:
            can_buy, msg = self.can_buy(code, price, prev_close)
            if not can_buy:
                return False, msg, None

        # 检查T+1（卖出时检查，买入时无需检查）
        # 检查持仓数量（100的整数倍）
        if shares % 100 != 0:
            return False, f"买入数量必须为100的整数倍: {shares}", None

        # 计算所需资金
        turnover = price * shares
        commission = max(turnover * self.commission_rate, self.min_commission)
        transfer_fee = turnover * self.transfer_fee_rate
        total_cost = turnover + commission + transfer_fee

        # 检查资金是否足够
        if total_cost > self.account.cash:
            return False, f"资金不足：需要{total_cost:.2f}，可用{self.account.cash:.2f}", None

        # 冻结资金
        self.account.cash -= total_cost

        # 更新持仓
        pos = self.account.positions.get(code)
        if pos is None:
            pos = Position(code=code, shares=0, avg_cost=0.0, buy_date=None)
            self.account.positions[code] = pos

        # 计算新的平均成本
        old_value = pos.shares * pos.avg_cost
        new_value = shares * price
        total_shares = pos.shares + shares
        if total_shares > 0:
            pos.avg_cost = (old_value + new_value) / total_shares
        # 仅在首次建立仓位时记录买入日期（T+1规则）
        if pos.shares == 0:
            pos.buy_date = date
        pos.shares = total_shares

        # 记录成交
        trade = Trade(
            date=date,
            code=code,
            action="BUY",
            price=price,
            shares=shares,
            commission=commission,
            stamp_duty=0.0,  # 买入不收印花税
            turnover=turnover,
        )
        self.trades.append(trade)

        logger.info(
            f"BUY {code}@{price} x {shares}, 成交额={turnover:.2f}, "
            f"佣金={commission:.2f}, 过户费={transfer_fee:.4f}, 剩余现金={self.account.cash:.2f}"
        )

        return True, "买入成功", trade

    def sell(
        self,
        code: str,
        price: float,
        shares: int,
        date: str,
        prev_close: Optional[float] = None,
    ) -> tuple[bool, str, Optional[Trade]]:
        """
        卖出股票

        Args:
            code: 股票代码
            price: 卖出价格
            shares: 卖出数量
            date: 交易日期
            prev_close: 前收盘价

        Returns:
            (success, message, trade)
        """
        # 检查价格有效性
        if price <= 0:
            return False, f"价格无效: {price}", None

        # 检查涨跌停
        if prev_close is not None:
            can_sell, msg = self.can_sell(code, price, prev_close)
            if not can_sell:
                return False, msg, None

        # 检查T+1
        can_sell_t1, msg = self.can_sell_t_plus_1(code)
        if not can_sell_t1:
            return False, msg, None

        # 检查持仓
        pos = self.account.positions.get(code)
        if pos is None or pos.shares < shares:
            available = pos.shares if pos else 0
            return False, f"持仓不足：可卖{available}股，尝试卖出{shares}股", None

        # 计算卖出金额
        turnover = price * shares
        commission = max(turnover * self.commission_rate, self.min_commission)
        stamp_duty = turnover * self.stamp_duty_rate  # 印花税仅卖出收取
        transfer_fee = turnover * self.transfer_fee_rate
        total_proceeds = turnover - commission - stamp_duty - transfer_fee

        # 更新持仓
        pos.shares -= shares
        if pos.shares == 0:
            pos.avg_cost = 0.0
            pos.buy_date = None

        # 资金增加
        self.account.cash += total_proceeds

        # 记录成交
        trade = Trade(
            date=date,
            code=code,
            action="SELL",
            price=price,
            shares=shares,
            commission=commission,
            stamp_duty=stamp_duty,
            turnover=turnover,
        )
        self.trades.append(trade)

        logger.info(
            f"SELL {code}@{price} x {shares}, 成交额={turnover:.2f}, "
            f"佣金={commission:.2f}, 印花税={stamp_duty:.2f}, 过户费={transfer_fee:.4f}, "
            f"剩余现金={self.account.cash:.2f}"
        )

        return True, "卖出成功", trade

    def get_portfolio_value(self, prices: dict[str, float], date: str) -> float:
        """计算投资组合总价值"""
        market_value = self.account.market_value(prices)
        return self.account.cash + market_value

    def get_positions_summary(self) -> dict:
        """获取持仓汇总"""
        return {
            code: {
                "shares": pos.shares,
                "avg_cost": pos.avg_cost,
                "buy_date": pos.buy_date,
            }
            for code, pos in self.account.positions.items()
            if pos.shares > 0
        }