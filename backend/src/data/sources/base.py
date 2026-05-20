from __future__ import annotations

# Data source adapter base class
import logging
from abc import ABC, abstractmethod

import pandas as pd

logger = logging.getLogger(__name__)


class DataSourceAdapter(ABC):
    """Data source adapter abstract base class.

    All data source adapters (AKShare, BaoStock, etc.) should inherit
    from this class and implement the required methods.
    """

    name: str = "base"
    rate_limit: float = 1.0  # calls per second

    @abstractmethod
    def get_daily(self, code: str, start: str, end: str) -> pd.DataFrame:
        """Get daily K-line data.

        Args:
            code: Stock code (e.g., '000001' for Ping An).
            start: Start date in YYYYMMDD format.
            end: End date in YYYYMMDD format.

        Returns:
            DataFrame with columns: date, open, high, low, close, volume.
        """
        pass

    @abstractmethod
    def get_minute(
        self, code: str, start: str, end: str, freq: str = "5"
    ) -> pd.DataFrame:
        """Get minute K-line data.

        Args:
            code: Stock code (e.g., '000001').
            start: Start date in YYYYMMDD format.
            end: End date in YYYYMMDD format.
            freq: Frequency - '5', '15', '30', or '60' minutes.

        Returns:
            DataFrame with columns: date, open, high, low, close, volume.
        """
        pass

    @abstractmethod
    def get_realtime_quote(self, codes: list[str]) -> pd.DataFrame:
        """Get real-time quotes for multiple stocks.

        Args:
            codes: List of stock codes.

        Returns:
            DataFrame with columns: code, name, open, close, high, low, volume, etc.
        """
        pass

    def get_fundamentals(self, code: str) -> pd.DataFrame:
        """Get fundamental financial data.

        Args:
            code: Stock code.

        Returns:
            DataFrame with fundamental data.
        """
        raise NotImplementedError(f"{self.name} does not support fundamentals")

    def get_money_flow(self, code: str) -> pd.DataFrame:
        """Get money flow data.

        Args:
            code: Stock code.

        Returns:
            DataFrame with money flow data.
        """
        raise NotImplementedError(f"{self.name} does not support money flow")

    def get_sector_list(self) -> pd.DataFrame:
        """Get list of sectors/industries.

        Returns:
            DataFrame with sector information.
        """
        raise NotImplementedError(f"{self.name} does not support sector list")

    def get_sector_constituents(self, sector: str) -> pd.DataFrame:
        """Get constituents of a sector.

        Args:
            sector: Sector/industry name.

        Returns:
            DataFrame with stock codes in the sector.
        """
        raise NotImplementedError(f"{self.name} does not support sector constituents")
