from __future__ import annotations

# Parquet file storage, organized by stock code
import logging
from pathlib import Path
from typing import Literal

import pandas as pd

from src.config import settings

logger = logging.getLogger(__name__)

DataType = Literal["daily", "minute_5", "minute_15", "minute_30", "minute_60", "fundamentals", "money_flow"]


class ParquetStorage:
    """Parquet 文件存储，按股票代码组织"""

    def _get_stock_dir(self, code: str) -> Path:
        """Get stock directory path"""
        return settings.stocks_dir / code

    def _get_file_path(self, code: str, data_type: DataType) -> Path:
        """Get parquet file path based on data_type"""
        stock_dir = self._get_stock_dir(code)
        filename_map: dict[str, str] = {
            "daily": "daily.parquet",
            "minute_5": "minute_5.parquet",
            "minute_15": "minute_15.parquet",
            "minute_30": "minute_30.parquet",
            "minute_60": "minute_60.parquet",
            "fundamentals": "fundamentals.parquet",
            "money_flow": "money_flow.parquet",
        }
        filename = filename_map.get(data_type, f"{data_type}.parquet")
        return stock_dir / filename

    def _get_snapshot_dir(self, code: str, data_type: DataType) -> Path:
        """Get snapshot directory path for minute data types."""
        stock_dir = self._get_stock_dir(code)
        return stock_dir / data_type

    def _get_snapshot_path(self, code: str, data_type: DataType, snapshot_date: str) -> Path:
        """Get snapshot file path: data/stocks/{code}/{data_type}/{YYYY-MM-DD}.parquet"""
        snapshot_dir = self._get_snapshot_dir(code, data_type)
        return snapshot_dir / f"{snapshot_date}.parquet"

    def write_snapshot(self, code: str, data_type: DataType, snapshot_date: str) -> None:
        """Archive current intraday file as daily snapshot.

        Copies {data_type}.parquet to {data_type}/{snapshot_date}.parquet.
        """
        current_path = self._get_file_path(code, data_type)
        if not current_path.exists():
            logger.info("No intraday file to snapshot for %s %s", code, data_type)
            return

        snapshot_dir = self._get_snapshot_dir(code, data_type)
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = self._get_snapshot_path(code, data_type, snapshot_date)

        try:
            df = pd.read_parquet(current_path)
            df.to_parquet(snapshot_path, index=False)
            logger.info(
                "Archived snapshot for %s %s -> %s (%d rows)",
                code, data_type, snapshot_date, len(df),
            )
        except Exception as e:
            logger.error("Failed to write snapshot for %s %s: %s", code, data_type, e)

    def read_snapshot(self, code: str, data_type: DataType, snapshot_date: str) -> pd.DataFrame:
        """Read a daily snapshot of minute data.

        Reads from {data_type}/{snapshot_date}.parquet.
        """
        snapshot_path = self._get_snapshot_path(code, data_type, snapshot_date)
        if not snapshot_path.exists():
            logger.info("No snapshot found for %s %s %s", code, data_type, snapshot_date)
            return pd.DataFrame()
        df = pd.read_parquet(snapshot_path)
        logger.info("Read snapshot %s %s: %d rows", code, snapshot_date, len(df))
        return df

    def clear_intraday(self, code: str, data_type: DataType) -> None:
        """Clear intraday file after archival for next trading day."""
        current_path = self._get_file_path(code, data_type)
        if current_path.exists():
            current_path.unlink()
            logger.info("Cleared intraday file for %s %s", code, data_type)

    def list_snapshots(self, code: str, data_type: DataType) -> list[str]:
        """List all available snapshot dates for a data type."""
        snapshot_dir = self._get_snapshot_dir(code, data_type)
        if not snapshot_dir.exists():
            return []
        return sorted([f.stem for f in snapshot_dir.glob("*.parquet")])

    def write(self, code: str, data_type: DataType, df: pd.DataFrame) -> None:
        """写入数据，自动追加到现有数据并去重"""
        if df.empty:
            logger.info("Empty DataFrame provided for %s %s, skipping", code, data_type)
            return

        file_path = self._get_file_path(code, data_type)
        stock_dir = self._get_stock_dir(code)
        stock_dir.mkdir(parents=True, exist_ok=True)

        try:
            # Read existing data if file exists
            if file_path.exists():
                existing_df = pd.read_parquet(file_path)
                combined_df = pd.concat([existing_df, df], ignore_index=True)
                combined_df = combined_df.drop_duplicates(subset=["date"], keep="last")
                combined_df = combined_df.sort_values("date").reset_index(drop=True)
                logger.info(
                    "Merged data for %s %s: %d existing + %d new = %d total",
                    code,
                    data_type,
                    len(existing_df),
                    len(df),
                    len(combined_df),
                )
            else:
                combined_df = df.sort_values("date").reset_index(drop=True)
                logger.info("Writing new data for %s %s: %d rows", code, data_type, len(df))

            combined_df.to_parquet(file_path, index=False)
        except Exception as e:
            logger.error("Failed to write data for %s %s: %s", code, data_type, e)
            backup_path = file_path.with_suffix(".parquet.bak")
            try:
                df.to_parquet(backup_path, index=False)
                logger.info("Saved backup to %s", backup_path)
            except Exception as be:
                logger.error("Failed to save backup: %s", be)

    def read(
        self,
        code: str,
        data_type: DataType,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> pd.DataFrame:
        """读取数据，支持日期范围过滤"""
        file_path = self._get_file_path(code, data_type)

        if not file_path.exists():
            logger.info("No data file found for %s %s", code, data_type)
            return pd.DataFrame()

        df = pd.read_parquet(file_path)

        # Apply date range filtering
        if "date" not in df.columns:
            logger.warning("No 'date' column found in %s %s", code, data_type)
            return df

        if start_date:
            df = df[df["date"] >= start_date]
        if end_date:
            df = df[df["date"] <= end_date]

        logger.info(
            "Read %s %s: %d rows (start_date=%s, end_date=%s)",
            code,
            data_type,
            len(df),
            start_date,
            end_date,
        )
        return df

    def exists(self, code: str, data_type: DataType) -> bool:
        """Check if parquet file exists"""
        file_path = self._get_file_path(code, data_type)
        return file_path.exists()

    def list_stocks(self) -> list[str]:
        """List all stock codes"""
        if not settings.stocks_dir.exists():
            return []
        return [d.name for d in settings.stocks_dir.iterdir() if d.is_dir()]

    def list_data_types(self, code: str) -> list[str]:
        """List all data types for a stock"""
        stock_dir = self._get_stock_dir(code)
        if not stock_dir.exists():
            return []

        data_types: list[str] = []
        filename_to_type = {
            "daily.parquet": "daily",
            "minute_5.parquet": "minute_5",
            "minute_15.parquet": "minute_15",
            "minute_30.parquet": "minute_30",
            "minute_60.parquet": "minute_60",
            "fundamentals.parquet": "fundamentals",
            "money_flow.parquet": "money_flow",
        }

        for f in stock_dir.iterdir():
            if f.suffix == ".parquet":
                data_type = filename_to_type.get(f.name, f.stem)
                data_types.append(data_type)

        return data_types