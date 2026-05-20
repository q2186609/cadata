from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Query

from src.api.response import ok
from src.data.redis_cache import RedisCache

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/realtime")
def get_realtime(
    codes: str = Query(..., description="逗号分隔的股票代码，如: 000001,600519"),
) -> dict[str, Any]:
    """获取实时行情 — 仅从 Redis 缓存读取，不做外部拉取"""
    try:
        requested_codes = [c.strip() for c in codes.split(",") if c.strip()]
        if not requested_codes:
            return ok([])

        cache = RedisCache()
        data = []
        for code in requested_codes:
            quote = cache.get_quote(code)
            if quote:
                data.append(quote)

        logger.info("Served %d/%d quotes from cache", len(data), len(requested_codes))
        return ok(data)
    except Exception as e:
        logger.error("Failed to get realtime quotes: %s", e)
        return ok([])
