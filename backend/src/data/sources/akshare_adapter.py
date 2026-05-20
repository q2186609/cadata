from __future__ import annotations

# AKShare data source adapter
import logging
from typing import Literal

import akshare as ak
import pandas as pd

from src.core.health_check import health_checker
from src.core.rate_limiter import AKSHARE_LIMITER
from src.core.retry import NETWORK_EXCEPTIONS, exponential_backoff_retry
from src.data.sources.base import DataSourceAdapter

logger = logging.getLogger(__name__)


class AKShareAdapter(DataSourceAdapter):
    """AKShare data source adapter.

    Uses AKShare library to fetch Chinese stock market data.
    Rate limited to 1 call per 3 seconds.
    """

    name: str = "akshare"
    rate_limit: float = 1.0 / 3.0  # 3 seconds between calls

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_daily(self, code: str, start: str, end: str) -> pd.DataFrame:
        """Get daily K-line data using AKShare.

        Args:
            code: Stock code without exchange suffix (e.g., '000001').
            start: Start date in YYYYMMDD format.
            end: End date in YYYYMMDD format.

        Returns:
            DataFrame with columns: date, open, high, low, close, volume.
        """
        AKSHARE_LIMITER.wait()
        try:
            # AKShare uses period instead of start/end for historical data
            df = ak.stock_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=start,
                end_date=end,
                adjust="qfq",
            )
            # Rename columns to standard names
            df = df.rename(
                columns={
                    "日期": "date",
                    "开盘": "open",
                    "收盘": "close",
                    "最高": "high",
                    "最低": "low",
                    "成交量": "volume",
                    "成交额": "amount",
                    "振幅": "amplitude",
                    "涨跌幅": "pct_change",
                    "涨跌额": "change",
                    "换手率": "turnover",
                }
            )
            # Select and reorder relevant columns
            if "date" in df.columns:
                df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
            health_checker.record_success(self.name)
            logger.info("Fetched daily data for %s: %d rows", code, len(df))
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch daily data for %s: %s", code, str(e))
            raise

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_minute(
        self,
        code: str,
        start: str,
        end: str,
        freq: Literal["5", "15", "30", "60"] = "5",
    ) -> pd.DataFrame:
        """Get minute K-line data using AKShare stock_zh_a_min_em.

        Args:
            code: Stock code.
            start: Start date in YYYYMMDD format.
            end: End date in YYYYMMDD format.
            freq: Frequency - '5', '15', '30', or '60' minutes.

        Returns:
            DataFrame with columns: date, open, high, low, close, volume.
        """
        AKSHARE_LIMITER.wait()
        try:
            period = freq if freq in ("5", "15", "30", "60") else "5"
            # Convert YYYYMMDD to YYYY-MM-DD for AKShare
            start_date = f"{start[:4]}-{start[4:6]}-{start[6:]}"
            end_date = f"{end[:4]}-{end[4:6]}-{end[6:]}"
            df = ak.stock_zh_a_hist_min_em(
                symbol=code,
                start_date=start_date,
                end_date=end_date,
                period=period,
                adjust="qfq",
            )
            # Rename columns to standard names
            df = df.rename(columns={
                "时间": "date",
                "开盘": "open",
                "收盘": "close",
                "最高": "high",
                "最低": "low",
                "成交量": "volume",
            })
            if "date" in df.columns:
                df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d %H:%M:%S")
            # Select standard columns
            cols = ["date", "open", "close", "high", "low", "volume"]
            df = df[[c for c in cols if c in df.columns]]
            health_checker.record_success(self.name)
            logger.info("Fetched minute data for %s via AKShare: %d rows", code, len(df))
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch minute data for %s via AKShare: %s", code, str(e))
            raise

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_realtime_quote(self, codes: list[str]) -> pd.DataFrame:
        """Get real-time quotes for multiple stocks.

        Args:
            codes: List of stock codes.

        Returns:
            DataFrame with real-time quote data.
        """
        AKSHARE_LIMITER.wait()
        try:
            df = ak.stock_zh_a_spot_em()
            # Filter by requested codes
            if codes:
                # AKShare uses code with exchange prefix (e.g., 000001.SZ)
                df = df[df["代码"].isin(codes)]
            health_checker.record_success(self.name)
            logger.info("Fetched realtime quotes for %d stocks", len(df))
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch realtime quotes: %s", str(e))
            raise

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_fundamentals(self, code: str) -> pd.DataFrame:
        """Get fundamental financial indicators.

        Args:
            code: Stock code.

        Returns:
            DataFrame with financial indicators.
        """
        AKSHARE_LIMITER.wait()
        try:
            df = ak.stock_financial_analysis_indicator(
                symbol=code,
                start_year="2020",
                end_year="2030",
            )
            health_checker.record_success(self.name)
            logger.info("Fetched fundamentals for %s: %d rows", code, len(df))
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch fundamentals for %s: %s", code, str(e))
            raise

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_money_flow(self, code: str) -> pd.DataFrame:
        """Get money flow data.

        Args:
            code: Stock code.

        Returns:
            DataFrame with money flow data.
        """
        AKSHARE_LIMITER.wait()
        try:
            df = ak.stock_individual_fund_flow(stock=code)
            # Map Chinese column names to standard English names
            col_map = {
                '日期': 'date',
                '主力净流入-净额': 'inflow',
                '小单净流入-净额': 'small_inflow',
                '中单净流入-净额': 'retail',
            }
            df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})
            goal_columns = ['inflow', 'small_inflow', 'retail']
            for col_name in goal_columns:
                if col_name not in df.columns:
                    df[col_name] = 0.0
                else:
                    df[col_name] = df[col_name].fillna(0.0)
            health_checker.record_success(self.name)
            logger.info("Fetched money flow for %s: %d rows", code, len(df))
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch money flow for %s: %s", code, str(e))
            raise

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_sector_list(self) -> pd.DataFrame:
        """Get list of sectors/industries.

        Returns:
            DataFrame with sector information.
        """
        AKSHARE_LIMITER.wait()
        try:
            df = ak.stock_board_industry_name_em()
            health_checker.record_success(self.name)
            logger.info("Fetched sector list: %d sectors", len(df))
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch sector list: %s", str(e))
            raise

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_sector_constituents(self, sector: str) -> pd.DataFrame:
        """Get constituents of a sector.

        Args:
            sector: Sector/industry name.

        Returns:
            DataFrame with stock codes in the sector.
        """
        AKSHARE_LIMITER.wait()
        try:
            df = ak.stock_board_industry_cons_em(symbol=sector)
            health_checker.record_success(self.name)
            logger.info(
                "Fetched constituents for sector %s: %d stocks", sector, len(df)
            )
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error(
                "Failed to fetch constituents for sector %s: %s", sector, str(e)
            )
            raise
