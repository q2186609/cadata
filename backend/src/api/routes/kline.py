from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Query

from src.api.response import ok
from src.data.storage import ParquetStorage

logger = logging.getLogger(__name__)

router = APIRouter()

# Data types that are derived from daily data via resampling
_RESAMPLE_RULES = {
    "weekly": ("W", {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}),
    "monthly": ("ME", {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}),
}


def _resample_daily(df: pd.DataFrame, rule: str, agg: dict) -> pd.DataFrame:
    """Resample daily data to weekly/monthly OHLCV bars."""
    if df.empty or "date" not in df.columns:
        return df
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")
    # Only keep OHLCV columns that exist
    available_cols = {k: v for k, v in agg.items() if k in df.columns}
    if not available_cols:
        return pd.DataFrame()
    result = df.resample(rule).agg(available_cols)
    result = result.dropna().reset_index()
    result["date"] = result["date"].dt.strftime("%Y-%m-%d")
    return result


def _try_fetch_minute_with_fallback(code: str, data_type: str) -> pd.DataFrame:
    """Try to load minute data; if missing, auto-fetch from the most recent trading day.

    Search order:
    1. Intraday parquet file (minute_5.parquet)
    2. Today's snapshot
    3. Auto-fetch today's data (trading hours)
    4. Look back up to 7 days for snapshots or fetch historical data
    """
    storage = ParquetStorage()
    today = datetime.now()
    today_str = today.strftime("%Y-%m-%d")

    # 1. Check intraday file first
    df = storage.read(code, data_type)
    if not df.empty:
        logger.info("Loaded intraday %s data for %s: %d rows", data_type, code, len(df))
        return df

    # 2. Check today's snapshot
    df = storage.read_snapshot(code, data_type, today_str)
    if not df.empty:
        logger.info("Loaded today's snapshot for %s: %d rows", code, len(df))
        return df

    # 3. Try auto-fetch today (works during/after trading hours)
    try:
        from src.data.fetcher import DataFetcher

        fetcher = DataFetcher()
        freq = data_type.replace("minute_", "")
        today_compact = today.strftime("%Y%m%d")
        success = fetcher.fetch_minute(code, today_compact, today_compact, freq=freq)
        if success:
            df = storage.read(code, data_type)
            if not df.empty:
                logger.info("Auto-fetched today's %s data for %s", data_type, code)
                return df
    except Exception as e:
        logger.warning("Auto-fetch today failed for %s: %s", code, e)

    # 4. Look back up to 7 days for existing snapshots or fetch
    for i in range(1, 8):
        past_day = today - timedelta(days=i)
        past_str = past_day.strftime("%Y-%m-%d")
        past_compact = past_day.strftime("%Y%m%d")

        # Check snapshot first
        df = storage.read_snapshot(code, data_type, past_str)
        if not df.empty:
            logger.info("Loaded snapshot %s for %s: %d rows", past_str, code, len(df))
            return df

        # Try fetching
        try:
            from src.data.fetcher import DataFetcher

            fetcher = DataFetcher()
            freq = data_type.replace("minute_", "")
            success = fetcher.fetch_minute(code, past_compact, past_compact, freq=freq)
            if success:
                df = storage.read(code, data_type)
                if not df.empty:
                    logger.info("Auto-fetched %s %s data for %s", past_str, data_type, code)
                    # Archive as snapshot so we don't re-fetch
                    storage.write_snapshot(code, data_type, past_str)
                    return df
        except Exception as e:
            logger.debug("Fetch failed for %s on %s: %s", code, past_str, e)
            continue

    logger.warning("No %s data available for %s after 7-day lookback", data_type, code)
    return pd.DataFrame()


@router.get("/{code}")
def get_kline(
    code: str,
    data_type: str = Query("daily", description="数据类型: daily, weekly, monthly, minute_5, minute_15, minute_30, minute_60, fundamentals, money_flow"),
    start_date: Optional[str] = Query(None, description="开始日期，格式 YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="结束日期，格式 YYYY-MM-DD"),
    date: Optional[str] = Query(None, description="查询指定日期的分钟线快照，如 2026-05-13"),
) -> dict:
    try:
        storage = ParquetStorage()

        if data_type.startswith("minute_"):
            if date:
                today_str = datetime.now().strftime("%Y-%m-%d")
                if date == today_str:
                    df = _try_fetch_minute_with_fallback(code, data_type)
                else:
                    df = storage.read_snapshot(code, data_type, date)
                    if df.empty:
                        # Try fetching for the requested historical date
                        try:
                            from src.data.fetcher import DataFetcher
                            fetcher = DataFetcher()
                            freq = data_type.replace("minute_", "")
                            compact = date.replace("-", "")
                            success = fetcher.fetch_minute(code, compact, compact, freq=freq)
                            if success:
                                df = storage.read(code, data_type)
                                if not df.empty:
                                    storage.write_snapshot(code, data_type, date)
                        except Exception as e:
                            logger.warning("Failed to fetch %s for %s on %s: %s", data_type, code, date, e)
                    if start_date or end_date:
                        df = df[(df["date"] >= (start_date or "")) & (df["date"] <= (end_date or "zzz"))]
            else:
                # No date param — auto-resolve with fallback
                df = _try_fetch_minute_with_fallback(code, data_type)
        elif data_type in _RESAMPLE_RULES:
            df = storage.read(code, "daily", start_date, end_date)
            if not df.empty:
                rule, agg = _RESAMPLE_RULES[data_type]
                df = _resample_daily(df, rule, agg)
        else:
            df = storage.read(code, data_type, start_date, end_date)

        data = df.to_dict(orient="records") if not df.empty else []
        return ok({
            "stock_code": code,
            "data_type": data_type,
            "data": data,
        })
    except Exception as e:
        logger.error("Failed to get kline for %s: %s", code, e)
        return ok({
            "stock_code": code,
            "data_type": data_type,
            "data": [],
        })
