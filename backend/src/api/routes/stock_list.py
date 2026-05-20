from __future__ import annotations

import logging
from typing import Any

import duckdb
import fastapi
from fastapi import Query

from src.api.response import ok
from src.config import settings
from src.data.redis_cache import RedisCache

logger = logging.getLogger(__name__)

router = fastapi.APIRouter()


def get_duckdb_conn():
    return duckdb.connect(str(settings.duckdb_path))


@router.get("/list")
def get_stock_list(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(5, ge=1, le=100, description="每页条数"),
    search: str = Query("", description="搜索关键词，模糊匹配代码或名称"),
    sector: str = Query("", description="板块名称，精确筛选"),
) -> dict[str, Any]:
    """
    分页获取股票列表，支持搜索和板块筛选。
    股票基本信息从 DuckDB stock_info 读取，实时行情从 Redis 缓存读取。
    """
    conn = get_duckdb_conn()
    try:
        # 构建 WHERE 条件
        conditions = []
        params: list[Any] = []

        if search:
            conditions.append("(code LIKE ? OR name LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])

        if sector:
            conditions.append("industry = ?")
            params.append(sector)

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        # 查询总数
        count_sql = f"SELECT COUNT(*) FROM stock_info WHERE {where_clause}"
        total = conn.execute(count_sql, params).fetchone()[0]

        # 查询分页数据
        offset = (page - 1) * page_size
        data_sql = f"""
            SELECT code, name, industry, market, list_date
            FROM stock_info
            WHERE {where_clause}
            ORDER BY code
            LIMIT ? OFFSET ?
        """
        rows = conn.execute(data_sql, [*params, page_size, offset]).fetchall()

        # 统计：取全量筛选结果的股票代码，算上涨/下跌/平盘
        all_codes_sql = f"SELECT code FROM stock_info WHERE {where_clause} ORDER BY code"
        all_rows = conn.execute(all_codes_sql, params).fetchall()
        all_codes = [r[0] for r in all_rows]

        cache = RedisCache()
        items = []
        up_count = 0
        down_count = 0
        flat_count = 0
        for row in rows:
            code, name, industry, market, list_date = row
            quote = cache.get_quote(code)
            open_px = quote.get("open", 0)
            close_px = quote.get("close", 0)
            item = {
                "code": code,
                "name": name,
                "industry": industry or "",
                "market": market or "",
                "open": open_px,
                "close": close_px,
                "high": quote.get("high", 0),
                "low": quote.get("low", 0),
                "volume": quote.get("volume", 0),
                "timestamp": quote.get("timestamp", ""),
            }
            items.append(item)

        # 从全量代码的行情计算涨跌统计
        for code in all_codes:
            quote = cache.get_quote(code)
            open_px = quote.get("open", 0)
            close_px = quote.get("close", 0)
            if close_px > open_px:
                up_count += 1
            elif close_px < open_px:
                down_count += 1
            else:
                flat_count += 1

        total_pages = (total + page_size - 1) // page_size if total > 0 else 0

        return ok({
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "up_count": up_count,
            "down_count": down_count,
            "flat_count": flat_count,
        })
    finally:
        conn.close()
