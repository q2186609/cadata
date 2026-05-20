# Data collection scheduler - encapsulates multi-source fallback, rate limiting, retry
from __future__ import annotations

import logging
from typing import Any, Literal, Optional

import pandas as pd

from src.core.health_check import health_checker
from src.data.redis_cache import RedisCache
from src.data.sources.akshare_adapter import AKShareAdapter
from src.data.sources.baostock_adapter import BaoStockAdapter
from src.data.sources.sina_adapter import SinaAdapter
from src.data.sources.tencent_adapter import TencentAdapter
from src.data.storage import DataType, ParquetStorage

logger = logging.getLogger(__name__)

# Batch size for realtime quotes
REALTIME_BATCH_SIZE = 50


class DataFetcher:
    """Data collection scheduler with multi-source fallback, rate limiting, and retry.

    This class orchestrates data collection from multiple sources with:
    - Multi-source fallback (try primary, fallback to secondary)
    - Rate limiting per source
    - Retry with exponential backoff
    - Health checking for source availability
    - Data storage via ParquetStorage and RedisCache
    """

    def __init__(self) -> None:
        """Initialize data fetcher with all adapters and storage."""
        self._akshare = AKShareAdapter()
        self._baostock = BaoStockAdapter()
        self._sina = SinaAdapter()
        self._tencent = TencentAdapter()
        self._storage = ParquetStorage()
        self._cache = RedisCache()
        logger.info("DataFetcher initialized")

    def fetch_daily(
        self,
        code: str,
        start: str,
        end: str,
        source: Literal["akshare", "baostock"] = "akshare",
    ) -> bool:
        """Fetch daily K-line data with multi-source fallback.

        Tries AKShare first, falls back to BaoStock if AKShare fails.

        Args:
            code: Stock code (e.g., '000001').
            start: Start date in YYYYMMDD format.
            end: End date in YYYYMMDD format.
            source: Preferred source ('akshare' or 'baostock').

        Returns:
            True if data was successfully fetched and stored, False otherwise.
        """
        # Convert date format from YYYYMMDD to YYYY-MM-DD for storage
        start_iso = f"{start[:4]}-{start[4:6]}-{start[6:]}"
        end_iso = f"{end[:4]}-{end[4:6]}-{end[6:]}"

        sources_to_try = (
            ["akshare", "baostock"] if source == "akshare" else ["baostock"]
        )

        for src in sources_to_try:
            try:
                if src == "akshare":
                    if not health_checker.is_available("akshare"):
                        logger.info("AKShare marked unavailable, trying BaoStock")
                        continue
                    df = self._akshare.get_daily(code, start, end)
                else:
                    if not health_checker.is_available("baostock"):
                        logger.info("BaoStock marked unavailable, skipping")
                        continue
                    df = self._baostock.get_daily(code, start, end)

                if df.empty:
                    logger.warning("Empty DataFrame returned from %s for %s", src, code)
                    continue

                # Store data
                self._storage.write(code, "daily", df)
                logger.info(
                    "Successfully fetched daily data for %s from %s: %d rows",
                    code,
                    src,
                    len(df),
                )
                return True

            except Exception as e:
                logger.error(
                    "Failed to fetch daily data from %s for %s: %s",
                    src,
                    code,
                    str(e),
                )
                continue

        logger.error("All sources failed for daily data of %s", code)
        return False

    def fetch_minute(
        self,
        code: str,
        start: str,
        end: str,
        freq: Literal["5", "15", "30", "60"] = "5",
    ) -> bool:
        """Fetch minute K-line data with multi-source fallback.

        Tries: BaoStock -> AKShare
        First successful source wins.
        """
        sources = ["baostock", "akshare"]
        data_type_map: dict[str, DataType] = {
            "5": "minute_5",
            "15": "minute_15",
            "30": "minute_30",
            "60": "minute_60",
        }
        data_type = data_type_map.get(freq, "minute_5")

        for src in sources:
            try:
                if not health_checker.is_available(src):
                    logger.info("%s marked unavailable, trying next source", src)
                    continue

                if src == "baostock":
                    df = self._baostock.get_minute(code, start, end, freq)
                elif src == "akshare":
                    df = self._akshare.get_minute(code, start, end, freq)
                else:
                    continue

                if df.empty:
                    logger.warning("Empty DataFrame from %s for %s", src, code)
                    continue

                self._storage.write(code, data_type, df)
                logger.info("Fetched minute data for %s from %s: %d rows", code, src, len(df))
                return True

            except Exception as e:
                logger.error("Failed to fetch minute from %s for %s: %s", src, code, str(e))
                continue

        logger.error("All sources failed for minute data of %s", code)
        return False

    def fetch_realtime_quotes(self, codes: list[str]) -> pd.DataFrame:
        """Fetch realtime quotes with batch processing and fallback.

        Processes codes in batches of 50. Tries Sina first, falls back to Tencent.

        Args:
            codes: List of stock codes.

        Returns:
            DataFrame with realtime quote data for all requested codes.
        """
        all_quotes: list[pd.DataFrame] = []

        # Process in batches
        for i in range(0, len(codes), REALTIME_BATCH_SIZE):
            batch = codes[i : i + REALTIME_BATCH_SIZE]
            logger.info(
                "Fetching realtime quotes batch %d: %d codes", i // 50 + 1, len(batch)
            )

            df = self._fetch_realtime_batch(batch)
            if not df.empty:
                all_quotes.append(df)
            else:
                # Try fallback source
                logger.info("Trying Tencent as fallback for batch")
                df = self._fetch_realtime_batch_tencent(batch)
                if not df.empty:
                    all_quotes.append(df)

        if all_quotes:
            result = pd.concat(all_quotes, ignore_index=True)
            logger.info("Fetched realtime quotes for %d stocks total", len(result))
            return result
        else:
            logger.warning("No realtime quotes fetched for any code")
            return pd.DataFrame()

    def _fetch_realtime_batch(self, codes: list[str]) -> pd.DataFrame:
        """Fetch realtime batch using Sina.

        Args:
            codes: List of stock codes.

        Returns:
            DataFrame with realtime quotes or empty DataFrame on failure.
        """
        try:
            if not health_checker.is_available("sina"):
                logger.info("Sina marked unavailable")
                return pd.DataFrame()

            df = self._sina.get_quotes(codes)

            # Cache each quote in Redis
            for _, row in df.iterrows():
                self._cache.set_quote(
                    str(row.get("code", "")),
                    row.to_dict(),
                )

            return df
        except Exception as e:
            logger.error("Failed to fetch realtime quotes from Sina: %s", str(e))
            return pd.DataFrame()

    def _fetch_realtime_batch_tencent(self, codes: list[str]) -> pd.DataFrame:
        """Fetch realtime batch using Tencent as fallback.

        Args:
            codes: List of stock codes.

        Returns:
            DataFrame with realtime quotes or empty DataFrame on failure.
        """
        try:
            if not health_checker.is_available("tencent"):
                logger.info("Tencent marked unavailable")
                return pd.DataFrame()

            df = self._tencent.get_quotes(codes)

            # Cache each quote in Redis
            for _, row in df.iterrows():
                self._cache.set_quote(
                    str(row.get("code", "")),
                    row.to_dict(),
                )

            return df
        except Exception as e:
            logger.error("Failed to fetch realtime quotes from Tencent: %s", str(e))
            return pd.DataFrame()

    def fetch_money_flow(self, code: str) -> bool:
        """Fetch money flow data using AKShare.

        Args:
            code: Stock code.

        Returns:
            True if data was successfully fetched and stored, False otherwise.
        """
        if not health_checker.is_available("akshare"):
            logger.warning("AKShare marked unavailable, cannot fetch money flow")
            return False

        try:
            df = self._akshare.get_money_flow(code)

            if df.empty:
                logger.warning(
                    "Empty DataFrame returned from AKShare for money flow %s", code
                )
                return False

            # Store data
            self._storage.write(code, "money_flow", df)

            # Also cache in Redis (convert dates to strings)
            cache_df = df.copy()
            if 'date' in cache_df.columns:
                cache_df['date'] = cache_df['date'].astype(str)
            self._cache.set_money_flow(code, cache_df.to_dict(orient="records"))

            logger.info(
                "Successfully fetched money flow for %s: %d rows",
                code,
                len(df),
            )
            return True

        except Exception as e:
            logger.error("Failed to fetch money flow for %s: %s", code, str(e))
            return False

    def fetch_fundamentals(self, code: str) -> bool:
        """Fetch fundamental financial data using AKShare.

        Args:
            code: Stock code.

        Returns:
            True if data was successfully fetched and stored, False otherwise.
        """
        if not health_checker.is_available("akshare"):
            logger.warning("AKShare marked unavailable, cannot fetch fundamentals")
            return False

        try:
            df = self._akshare.get_fundamentals(code)

            if df.empty:
                logger.warning(
                    "Empty DataFrame returned from AKShare for fundamentals %s", code
                )
                return False

            # Store data
            self._storage.write(code, "fundamentals", df)

            logger.info(
                "Successfully fetched fundamentals for %s: %d rows",
                code,
                len(df),
            )
            return True

        except Exception as e:
            logger.error("Failed to fetch fundamentals for %s: %s", code, str(e))
            return False

    def get_source_health(self, source: Optional[str] = None) -> dict[str, Any]:
        """Get health status of data sources.

        Args:
            source: Specific source name, or None for all sources.

        Returns:
            Dictionary with health information.
        """
        if source:
            health = health_checker.get_health(source)
            if health:
                return {
                    "source": health.source,
                    "is_healthy": health.is_healthy,
                    "last_success": health.last_success,
                    "last_failure": health.last_failure,
                    "consecutive_failures": health.consecutive_failures,
                }
            return {"source": source, "is_healthy": True, "status": "unknown"}
        else:
            return {
                name: health for name, health in health_checker.get_all_health().items()
            }
