from __future__ import annotations

# backend/src/api/websocket.py
"""
WebSocket 实时行情推送
使用 RedisCache.get_quote() 获取实时数据，每5秒推送一次
"""
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import asyncio
import json
from datetime import datetime

from src.data.redis_cache import RedisCache

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/ws/quotes")
async def websocket_quotes(websocket: WebSocket):
    """
    WebSocket 实时行情推送

    路径: ws://host/ws/quotes?codes=000001,600519
    参数:
        - codes: 逗号分隔的股票代码（可选，默认推送所有）

    推送格式（每5秒一次）:
    {
        "code": "000001",
        "name": "平安银行",
        "close": 10.8,
        "open": 10.5,
        "high": 11.0,
        "low": 10.3,
        "volume": 15000000,
        "timestamp": "2024-06-15 10:30:05"
    }

    契约文档: docs/superpowers/plans/2026-05-12-astock-platform-team.md
    """
    codes_param = websocket.query_params.get("codes", "")
    await websocket.accept()

    # 解析请求的股票代码
    if codes_param:
        requested_codes = [c.strip() for c in codes_param.split(",") if c.strip()]
    else:
        requested_codes = []

    try:
        while True:
            # 生成当前时间戳
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # TODO(laolitou): 优化：批量获取而非循环单次获取
            # TODO(laolitou): 考虑使用Redis pub/sub实现实时推送而非轮询

            # 获取每只请求的股票行情
            for code in requested_codes:
                quote_data = _get_quote_for_code(code, timestamp)
                if quote_data:
                    await websocket.send_json(quote_data)

            # 如果没有指定股票代码，跳过推送（避免无意义推送）
            if not requested_codes:
                # 推送一个心跳消息
                await websocket.send_json({
                    "type": "heartbeat",
                    "timestamp": timestamp,
                })

            # 每5秒推送一次
            await asyncio.sleep(5)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        pass


def _get_quote_for_code(code: str, timestamp: str) -> dict | None:
    """从Redis获取行情（仅缓存，不回退到外部API）"""
    cache = RedisCache()
    quote = cache.get_quote(code)

    if quote:
        return {**quote, "timestamp": timestamp}

    return None