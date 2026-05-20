from __future__ import annotations

import json as json_module
import logging
import uuid
from datetime import datetime
from typing import Callable, Optional

import duckdb
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.api.response import ok
from src.backtest.engine import BacktestEngine
from src.backtest.risk_control import RiskControlConfig
from src.backtest.strategies import dual_ma_strategy, rsi_strategy, macd_strategy, buy_and_hold_strategy
from src.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


class BacktestRequest(BaseModel):
    """回测请求"""
    strategy_name: str = Field(..., description="策略名称")
    codes: list[str] = Field(..., description="股票代码列表")
    initial_cash: float = Field(100000.0, description="初始资金")
    start_date: str = Field(..., description="开始日期 YYYY-MM-DD")
    end_date: str = Field(..., description="结束日期 YYYY-MM-DD")
    params: dict = Field(default_factory=dict, description="策略参数")


class BacktestResponse(BaseModel):
    """回测响应"""
    portfolio: list[dict]  # 每日净值
    trades: list[dict]  # 成交记录
    metrics: dict  # 绩效指标


# 策略注册表（可以扩展）
STRATEGY_REGISTRY: dict = {}


def register_strategy(name: str, func: Callable) -> None:
    """注册策略函数"""
    STRATEGY_REGISTRY[name] = func
    logger.info(f"Registered strategy: {name}")


def get_strategy(name: str) -> Callable:
    """获取策略函数"""
    if name not in STRATEGY_REGISTRY:
        raise HTTPException(status_code=404, detail=f"策略 '{name}' 未找到")
    return STRATEGY_REGISTRY[name]


# 注册策略
register_strategy("双均线策略", dual_ma_strategy)
register_strategy("RSI策略", rsi_strategy)
register_strategy("MACD策略", macd_strategy)
register_strategy("买入持有策略", buy_and_hold_strategy)


@router.post("/run")
async def run_backtest(request: BacktestRequest) -> dict:
    """
    执行回测

    请求体:
    ```json
    {
        "strategy_name": "双均线策略",
        "codes": ["000001", "600519"],
        "initial_cash": 100000.0,
        "start_date": "2023-01-01",
        "end_date": "2024-12-31",
        "params": {
            "fast_ma": 5,
            "slow_ma": 20
        }
    }
    ```

    响应:
    ```json
    {
        "portfolio": [
            {"date": "2023-01-03", "value": 101500.0, "return": 0.015}
        ],
        "trades": [
            {"date": "2023-01-05", "code": "000001", "action": "BUY", "price": 10.5, "shares": 9500, "commission": 2.49, "stamp_duty": 0.0}
        ],
        "metrics": {
            "total_return": 0.253,
            "annual_return": 0.118,
            "annual_volatility": 0.185,
            "sharpe_ratio": 0.476,
            "max_drawdown": -0.082,
            "win_rate": 0.58,
            "final_value": 125300.0
        }
    }
    ```
    """
    try:
        logger.info(
            f"收到回测请求: strategy={request.strategy_name}, codes={request.codes}, "
            f"period={request.start_date}~{request.end_date}, cash={request.initial_cash}"
        )

        # 获取策略函数
        strategy_fn = get_strategy(request.strategy_name)

        # 添加 codes 到 params
        params = request.params.copy()
        params["codes"] = request.codes

        # 创建回测引擎
        engine = BacktestEngine(
            initial_cash=request.initial_cash,
            commission_rate=0.00025,
        )

        # 设置策略
        engine.set_strategy(strategy_fn, params)

        # 执行回测
        result = engine.run(
            codes=request.codes,
            start_date=request.start_date,
            end_date=request.end_date,
            params=params,
        )

        logger.info(
            f"回测完成: 最终价值={result.metrics['final_value']:.2f}, "
            f"总收益={result.metrics['total_return']:.2%}"
        )

        # Persist backtest result to DuckDB
        try:
            backtest_id = f"bt_{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
            conn = duckdb.connect(str(settings.duckdb_path))
            try:
                conn.execute("""
                    INSERT INTO backtest_results
                    (backtest_id, strategy_id, stock_code, start_date, end_date,
                     initial_capital, final_capital, total_return, annual_return,
                     max_drawdown, sharpe_ratio, win_rate, trade_count, parameters)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, [
                    backtest_id,
                    request.strategy_name,
                    ",".join(request.codes),
                    request.start_date,
                    request.end_date,
                    request.initial_cash,
                    result.metrics.get("final_value", 0),
                    result.metrics.get("total_return", 0),
                    result.metrics.get("annual_return", 0),
                    result.metrics.get("max_drawdown", 0),
                    result.metrics.get("sharpe_ratio", 0),
                    result.metrics.get("win_rate", 0),
                    len(result.trades),
                    json_module.dumps(request.params),
                ])
                conn.commit()
            finally:
                conn.close()
            logger.info(f"Backtest result saved: {backtest_id}")
        except Exception as e:
            logger.warning(f"Failed to persist backtest result: {e}")

        return ok({
            "portfolio": result.portfolio,
            "trades": result.trades,
            "metrics": result.metrics,
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"回测执行失败: {e}")
        raise HTTPException(status_code=500, detail=f"回测执行失败: {str(e)}")


@router.get("/strategies")
async def list_strategies() -> dict:
    """获取可用策略列表"""
    return ok({"strategies": list(STRATEGY_REGISTRY.keys())})


@router.get("/history")
async def list_backtest_history() -> dict:
    """获取回测历史"""
    try:
        conn = duckdb.connect(str(settings.duckdb_path))
        try:
            result = conn.execute("""
                SELECT backtest_id, strategy_id, stock_code, start_date, end_date,
                       initial_capital, final_capital, total_return, annual_return,
                       max_drawdown, sharpe_ratio, win_rate, trade_count, created_at
                FROM backtest_results
                ORDER BY created_at DESC
                LIMIT 50
            """).fetchall()
            columns = ["backtest_id", "strategy_id", "stock_code", "start_date", "end_date",
                       "initial_capital", "final_capital", "total_return", "annual_return",
                       "max_drawdown", "sharpe_ratio", "win_rate", "trade_count", "created_at"]
            data = []
            for row in result:
                record = dict(zip(columns, row))
                if record.get("created_at") and hasattr(record["created_at"], "isoformat"):
                    record["created_at"] = record["created_at"].isoformat()
                data.append(record)
            return ok(data)
        finally:
            conn.close()
    except Exception as e:
        logger.error(f"Failed to list backtest history: {e}")
        return ok([])