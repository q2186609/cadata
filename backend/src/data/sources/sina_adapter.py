from __future__ import annotations

# Sina realtime quote adapter
import logging
import time
from typing import Any, Literal, Optional

import pandas as pd
import requests

from src.core.health_check import health_checker
from src.core.rate_limiter import SINA_LIMITER
from src.core.retry import NETWORK_EXCEPTIONS, exponential_backoff_retry
from src.data.sources.base import DataSourceAdapter

logger = logging.getLogger(__name__)

# Sina realtime API URL
SINA_QUOTE_URL = "https://hq.sinajs.cn/list={}"

SINA_HEADERS = {
    "Referer": "https://finance.sina.com.cn",
    "User-Agent": "Mozilla/5.0",
}


class SinaAdapter(DataSourceAdapter):
    """Sina realtime quote adapter.

    Uses Sina's hq.sinajs.cn API with GBK encoding.
    Rate limited to 1 call per 30 seconds.
    """

    name: str = "sina"
    rate_limit: float = 1.0 / 30.0

    def _normalize_codes(self, codes: list[str]) -> list[str]:
        """Normalize stock codes to Sina format."""
        normalized: list[str] = []
        for code in codes:
            code = code.strip().lower()
            if code.startswith(("sh.", "sz.", "sh", "sz")):
                if "." in code:
                    parts = code.split(".")
                    if len(parts[1]) < 6:
                        code = f"{parts[0]}.{parts[1].zfill(6)}"
                    normalized.append(code)
                else:
                    if len(code) == 6:
                        normalized.append(code)
                    elif len(code) == 8:
                        normalized.append(code)
                    elif len(code) == 10:
                        normalized.append(f"{code[:2].lower()}.{code[2:]}")
            else:
                if len(code) == 6:
                    if code.startswith("6"):
                        normalized.append(f"sh.{code}")
                    else:
                        normalized.append(f"sz.{code}")
                else:
                    normalized.append(code)
        return normalized

    def get_daily(self, code: str, start: str, end: str) -> pd.DataFrame:
        raise NotImplementedError("Sina adapter does not support daily data")

    def get_minute(
        self, code: str, start: str, end: str, freq: str = "5"
    ) -> pd.DataFrame:
        raise NotImplementedError("Sina adapter does not support minute data")

    def get_minute_aggregate(self, code: str, freq: int = 5) -> pd.DataFrame:
        """Aggregate realtime quotes into OHLCV candles of given frequency.

        Sina realtime API provides point-in-time snapshots, not historical candles.
        Use BaoStock or AKShare for minute data instead.
        """
        raise NotImplementedError(
            "Sina realtime API does not support historical candle aggregation; "
            "use BaoStock or AKShare for minute data"
        )

    def get_realtime_quote(self, codes: list[str]) -> pd.DataFrame:
        return self.get_quotes(codes)

    @exponential_backoff_retry(
        max_retries=5,
        base_delay=0.5,
        max_delay=8.0,
        exceptions=NETWORK_EXCEPTIONS,
    )
    def get_quotes(self, codes: list[str]) -> pd.DataFrame:
        """Get realtime quotes for multiple stocks."""
        SINA_LIMITER.wait()
        normalized_codes = self._normalize_codes(codes)

        try:
            url_codes = ",".join(normalized_codes)
            url = SINA_QUOTE_URL.format(url_codes)

            response = requests.get(url, headers=SINA_HEADERS, timeout=10)
            response.encoding = "gbk"

            if response.status_code != 200:
                raise RuntimeError(f"Sina API returned status {response.status_code}")

            content = response.text.strip()
            lines = content.split("\n")

            records: list[dict[str, Any]] = []
            for line in lines:
                if not line.strip():
                    continue
                try:
                    parts = line.split("=")
                    if len(parts) < 2:
                        continue

                    code_full = parts[0].strip().replace("var hq_str_", "")
                    if "_" in code_full:
                        exchange, code = code_full.split("_", 1)
                        code = code.strip('"').strip()
                    else:
                        code = code_full.strip('"').strip()

                    data_str = parts[1].strip().strip('";')
                    if not data_str or data_str == '""':
                        logger.warning("Empty data for %s", code)
                        continue

                    fields = data_str.split(",")
                    if len(fields) < 10:
                        logger.warning("Incomplete data for %s: %s", code, fields)
                        continue

                    name = fields[0]
                    open_price = self._safe_float(fields[1])
                    close_price = self._safe_float(fields[3])
                    high_price = self._safe_float(fields[4])
                    low_price = self._safe_float(fields[5])
                    volume = self._safe_float(fields[8])

                    records.append(
                        {
                            "code": code,
                            "name": name,
                            "open": open_price,
                            "close": close_price,
                            "high": high_price,
                            "low": low_price,
                            "volume": volume,
                            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                        }
                    )
                except Exception as e:
                    logger.warning("Failed to parse line: %s - %s", line, str(e))
                    continue

            health_checker.record_success(self.name)
            result = pd.DataFrame(records)
            logger.info("Fetched Sina quotes for %d stocks", len(result))
            return result

        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch Sina quotes: %s", str(e))
            raise

    def _safe_float(self, value: str) -> Optional[float]:
        try:
            return float(value) if value else None
        except (ValueError, TypeError):
            return None
