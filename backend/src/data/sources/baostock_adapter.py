from __future__ import annotations

# BaoStock data source adapter
import logging
from typing import Any, Literal, Optional

import baostock as bs
import pandas as pd

from src.core.health_check import health_checker
from src.core.rate_limiter import BAOSTOCK_LIMITER
from src.core.retry import NETWORK_EXCEPTIONS, exponential_backoff_retry
from src.data.sources.base import DataSourceAdapter

logger = logging.getLogger(__name__)

# BaoStock frequency codes
FREQ_MAP: dict[str, str] = {
    "5": "5",
    "15": "15",
    "30": "30",
    "60": "60",
}


class BaoStockAdapter(DataSourceAdapter):
    """BaoStock data source adapter.

    Uses BaoStock library to fetch Chinese stock market data.
    Requires login before use.
    Rate limited to 1 call per second.
    """

    name: str = "baostock"
    rate_limit: float = 1.0  # 1 second between calls

    def __init__(self) -> None:
        """Initialize BaoStock adapter and login."""
        super().__init__()
        self._login()

    def _login(self) -> None:
        """Login to BaoStock service."""
        try:
            lg = bs.login()
            if lg.error_code != "0":
                logger.error("BaoStock login failed: %s", lg.error_msg)
                raise RuntimeError(f"BaoStock login failed: {lg.error_msg}")
            logger.info("BaoStock login successful")
        except Exception as e:
            logger.error("BaoStock login error: %s", str(e))
            raise

    def _logout(self) -> None:
        """Logout from BaoStock service."""
        try:
            bs.logout()
            logger.info("BaoStock logout successful")
        except Exception as e:
            logger.warning("BaoStock logout error: %s", str(e))

    def __del__(self) -> None:
        """Cleanup: logout from BaoStock on garbage collection."""
        self._logout()

    def __enter__(self) -> "BaoStockAdapter":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any | None,
    ) -> None:
        self._logout()

    def _normalize_code(self, code: str) -> str:
        """Normalize stock code to BaoStock format.

        Args:
            code: Stock code (e.g., '000001' or 'sh.000001').

        Returns:
            BaoStock format code (e.g., 'sh.000001' or 'sz.000001').
        """
        code = code.strip().lower()
        if code.startswith("sh.") or code.startswith("sz."):
            return code
        # Auto-detect based on code range
        if code.startswith("6"):
            return f"sh.{code}"
        else:
            return f"sz.{code}"

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_daily(self, code: str, start: str, end: str) -> pd.DataFrame:
        """Get daily K-line data using BaoStock.

        Args:
            code: Stock code (e.g., '000001' or 'sh.000001').
            start: Start date in YYYYMMDD format.
            end: End date in YYYYMMDD format.

        Returns:
            DataFrame with columns: date, open, high, low, close, volume.
        """
        BAOSTOCK_LIMITER.wait()
        normalized_code = self._normalize_code(code)
        # Convert YYYYMMDD to YYYY-MM-DD for baostock API
        start_date = f"{start[:4]}-{start[4:6]}-{start[6:]}"
        end_date = f"{end[:4]}-{end[4:6]}-{end[6:]}"
        try:
            fields = "date,open,high,low,close,volume,amount"
            rs = bs.query_history_k_data_plus(
                normalized_code,
                fields,
                start_date=start_date,
                end_date=end_date,
                frequency="d",
                adjustflag="2",  # qfq
            )

            if rs.error_code != "0":
                raise RuntimeError(f"BaoStock query failed: {rs.error_msg}")

            # Convert to DataFrame
            data_list: list[dict[str, Any]] = []
            while rs.next():
                data_list.append(rs.get_row_data())

            df = pd.DataFrame(data_list, columns=rs.fields)
            # Convert numeric columns
            for col in ["open", "high", "low", "close", "volume", "amount"]:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")

            health_checker.record_success(self.name)
            logger.info(
                "Fetched daily data for %s (%s): %d rows",
                code,
                normalized_code,
                len(df),
            )
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error(
                "Failed to fetch daily data for %s (%s): %s",
                code,
                normalized_code,
                str(e),
            )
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
        """Get minute K-line data using BaoStock.

        Args:
            code: Stock code (e.g., '000001' or 'sh.000001').
            start: Start date in YYYYMMDD format.
            end: End date in YYYYMMDD format.
            freq: Frequency - '5', '15', '30', or '60' minutes.

        Returns:
            DataFrame with columns: date, open, high, low, close, volume.
        """
        BAOSTOCK_LIMITER.wait()
        normalized_code = self._normalize_code(code)
        baostock_freq = FREQ_MAP.get(freq, "5")
        # Convert YYYYMMDD to YYYY-MM-DD for BaoStock
        start_date = f"{start[:4]}-{start[4:6]}-{start[6:]}"
        end_date = f"{end[:4]}-{end[4:6]}-{end[6:]}"

        try:
            # Include 'time' field for minute data — BaoStock returns separate
            # date (YYYY-MM-DD) and time (YYYYMMDDHHMMSSMMM) fields.
            # Without 'time', all intraday bars share the same date and get
            # collapsed to 1 row by storage dedup.
            fields = "date,time,open,high,low,close,volume"
            rs = bs.query_history_k_data_plus(
                normalized_code,
                fields,
                start_date=start_date,
                end_date=end_date,
                frequency=baostock_freq,
                adjustflag="2",  # qfq
            )

            if rs.error_code != "0":
                raise RuntimeError(f"BaoStock query failed: {rs.error_msg}")

            # Convert to DataFrame
            data_list: list[dict[str, Any]] = []
            while rs.next():
                data_list.append(rs.get_row_data())

            df = pd.DataFrame(data_list, columns=rs.fields)

            # Combine date + time into a single datetime string.
            # BaoStock time format: "20260513093500000" → "09:35:00"
            # Result: "2026-05-13 09:35:00" (matches AKShare output format)
            if "time" in df.columns and "date" in df.columns:
                df["date"] = (
                    df["date"]
                    + " "
                    + df["time"].str[8:10]
                    + ":"
                    + df["time"].str[10:12]
                    + ":"
                    + df["time"].str[12:14]
                )
                df = df.drop(columns=["time"])

            # Convert numeric columns
            for col in ["open", "high", "low", "close", "volume"]:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")

            health_checker.record_success(self.name)
            logger.info(
                "Fetched %s-minute data for %s (%s): %d rows",
                freq,
                code,
                normalized_code,
                len(df),
            )
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error(
                "Failed to fetch %s-minute data for %s (%s): %s",
                freq,
                code,
                normalized_code,
                str(e),
            )
            raise

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_realtime_quote(self, codes: list[str]) -> pd.DataFrame:
        """Get real-time quotes for multiple stocks.

        Note: BaoStock doesn't support batch realtime quotes well.
        This method queries each code separately.

        Args:
            codes: List of stock codes.

        Returns:
            DataFrame with real-time quote data.
        """
        all_data: list[pd.DataFrame] = []
        for code in codes:
            BAOSTOCK_LIMITER.wait()
            normalized_code = self._normalize_code(code)
            try:
                rs = bs.query_daily_data(normalized_code, start_date="", end_date="")
                if rs.error_code == "0":
                    data_list: list[dict[str, Any]] = []
                    while rs.next():
                        data_list.append(rs.get_row_data())
                    if data_list:
                        df = pd.DataFrame(data_list, columns=rs.fields)
                        df["code"] = code
                        all_data.append(df)
            except Exception as e:
                logger.warning(
                    "Failed to fetch realtime quote for %s: %s", code, str(e)
                )
                health_checker.record_failure(self.name)

        if all_data:
            result_df = pd.concat(all_data, ignore_index=True)
            health_checker.record_success(self.name)
            logger.info("Fetched realtime quotes for %d stocks", len(codes))
            return result_df
        else:
            return pd.DataFrame()

    def get_fundamentals(self, code: str) -> pd.DataFrame:
        """Get fundamental financial data.

        BaoStock has limited fundamental data support.

        Args:
            code: Stock code.

        Returns:
            DataFrame with fundamental data.
        """
        raise NotImplementedError("BaoStock does not support detailed fundamentals")

    def get_money_flow(self, code: str) -> pd.DataFrame:
        """Get money flow data.

        BaoStock has limited money flow support.

        Args:
            code: Stock code.

        Returns:
            DataFrame with money flow data.
        """
        raise NotImplementedError("BaoStock does not support detailed money flow")

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_sector_list(self) -> pd.DataFrame:
        """Get list of sectors/industries from BaoStock.

        Returns:
            DataFrame with columns: sector_id, sector_name, sector_type.
        """
        BAOSTOCK_LIMITER.wait()
        try:
            rs = bs.query_stock_industry()
            if rs.error_code != "0":
                raise RuntimeError(f"BaoStock industry query failed: {rs.error_msg}")

            # Collect all rows and extract unique industries
            data: list[dict[str, str]] = []
            seen_industries: set[str] = set()
            while rs.next():
                row = rs.get_row_data()
                industry = row[3]  # industry column
                if industry and industry not in seen_industries:
                    seen_industries.add(industry)
                    # sector_id uses industry code like "J66", sector_name is the full name
                    sector_code = industry.split(" ")[0] if industry else ""
                    data.append({
                        "sector_id": sector_code,
                        "sector_name": industry,
                        "sector_type": "证监会行业分类",
                    })

            df = pd.DataFrame(data)
            health_checker.record_success(self.name)
            logger.info("Fetched sector list from BaoStock: %d sectors", len(df))
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch sector list from BaoStock: %s", str(e))
            raise

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=1.0,
        max_delay=16.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_sector_constituents(self, sector: str) -> pd.DataFrame:
        """Get constituents of a sector from BaoStock.

        Args:
            sector: Sector/industry name or code.

        Returns:
            DataFrame with stock codes in the sector.
        """
        BAOSTOCK_LIMITER.wait()
        try:
            rs = bs.query_stock_industry()
            if rs.error_code != "0":
                raise RuntimeError(f"BaoStock industry query failed: {rs.error_msg}")

            data: list[dict[str, str]] = []
            sector_lower = sector.lower()
            while rs.next():
                row = rs.get_row_data()
                industry = row[3]  # industry column
                # Match by industry name or code prefix
                if industry and (sector_lower in industry.lower() or industry.startswith(sector)):
                    stock_code = row[1].split(".")[1] if "." in row[1] else row[1]
                    data.append({
                        "stock_code": stock_code,
                        "stock_name": row[2],
                    })

            df = pd.DataFrame(data)
            health_checker.record_success(self.name)
            logger.info("Fetched constituents for sector '%s' from BaoStock: %d stocks", sector, len(df))
            return df
        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch constituents for sector '%s' from BaoStock: %s", sector, str(e))
            raise
