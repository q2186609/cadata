from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Query

from src.api.response import ok
from src.data.redis_cache import RedisCache
from src.data.sources.akshare_adapter import AKShareAdapter
from src.data.sources.baostock_adapter import BaoStockAdapter

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/list")
def get_sector_list() -> dict[str, Any]:
    """获取板块列表 — 优先 Redis 缓存，未命中时拉取 AKShare，AKShare 失败则回退到 BaoStock"""
    try:
        cache = RedisCache()

        # 1. 尝试从缓存读取
        cached = cache.get_sector_list()
        if cached:
            logger.info("Sector list served from cache: %d sectors", len(cached))
            return ok(cached)

        # 2. 缓存未命中，优先使用 AKShare
        try:
            logger.info("Sector list cache miss, fetching from AKShare...")
            adapter = AKShareAdapter()
            df = adapter.get_sector_list()
            if not df.empty:
                data = []
                for _, row in df.iterrows():
                    sector_name = row.get("板块名称", "")
                    if sector_name:
                        data.append({
                            "sector_id": sector_name,
                            "sector_name": sector_name,
                        })
                cache.set_sector_list(data)
                logger.info("Sector list fetched from AKShare and cached: %d sectors", len(data))
                return ok(data)
        except Exception as e:
            logger.warning("AKShare sector list failed, falling back to BaoStock: %s", e)

        # 3. AKShare 失败，回退到 BaoStock
        try:
            logger.info("Fetching sector list from BaoStock...")
            adapter = BaoStockAdapter()
            df = adapter.get_sector_list()
            if not df.empty:
                data = []
                for _, row in df.iterrows():
                    sector_name = row.get("sector_name", "")
                    if sector_name:
                        data.append({
                            "sector_id": row.get("sector_id", sector_name),
                            "sector_name": sector_name,
                        })
                cache.set_sector_list(data)
                logger.info("Sector list fetched from BaoStock and cached: %d sectors", len(data))
                return ok(data)
        except Exception as e:
            logger.error("BaoStock sector list also failed: %s", e)

        return ok([])
    except Exception as e:
        logger.error("Failed to get sector list: %s", e)
        return ok([])


@router.get("/constituents")
def get_sector_constituents(
    sector: str = Query(..., description="板块名称"),
) -> dict[str, Any]:
    """获取板块成分股 — 优先 Redis 缓存，未命中时拉取 AKShare，AKShare 失败则回退到 BaoStock"""
    try:
        cache = RedisCache()

        # 1. 尝试从缓存读取
        cached = cache.get_constituents(sector)
        if cached:
            logger.info("Constituents for '%s' served from cache: %d stocks", sector, len(cached))
            return ok(cached)

        # 2. 缓存未命中，优先使用 AKShare
        try:
            logger.info("Constituents cache miss for '%s', fetching from AKShare...", sector)
            adapter = AKShareAdapter()
            df = adapter.get_sector_constituents(sector)
            if not df.empty:
                data = []
                for _, row in df.iterrows():
                    stock_code = row.get("代码", "")
                    stock_name = row.get("名称", "")
                    if stock_code:
                        data.append({
                            "stock_code": stock_code,
                            "stock_name": stock_name,
                        })
                cache.set_constituents(sector, data)
                logger.info("Constituents for '%s' fetched from AKShare and cached: %d stocks", sector, len(data))
                return ok(data)
        except Exception as e:
            logger.warning("AKShare constituents for '%s' failed, falling back to BaoStock: %s", sector, e)

        # 3. AKShare 失败，回退到 BaoStock
        try:
            logger.info("Fetching constituents for '%s' from BaoStock...", sector)
            adapter = BaoStockAdapter()
            df = adapter.get_sector_constituents(sector)
            if not df.empty:
                data = []
                for _, row in df.iterrows():
                    stock_code = row.get("stock_code", "")
                    stock_name = row.get("stock_name", "")
                    if stock_code:
                        data.append({
                            "stock_code": stock_code,
                            "stock_name": stock_name,
                        })
                cache.set_constituents(sector, data)
                logger.info("Constituents for '%s' fetched from BaoStock and cached: %d stocks", sector, len(data))
                return ok(data)
        except Exception as e:
            logger.error("BaoStock constituents for '%s' also failed: %s", sector, e)

        return ok([])
    except Exception as e:
        logger.error("Failed to get sector constituents for %s: %s", sector, e)
        return ok([])
