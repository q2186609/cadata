from __future__ import annotations

# Tencent realtime quote adapter
import logging
import time
from typing import Any, Optional

import pandas as pd
import requests

from src.core.health_check import health_checker
from src.core.rate_limiter import TENCENT_LIMITER
from src.core.retry import NETWORK_EXCEPTIONS, exponential_backoff_retry
from src.data.sources.base import DataSourceAdapter

logger = logging.getLogger(__name__)

TENCENT_QUOTE_URL = "https://qt.gtimg.cn/q={}"


class TencentAdapter(DataSourceAdapter):
    """Tencent realtime quote adapter.

    Uses Tencent's qt.gtimg.cn API with GBK encoding.
    Rate limited to 1 call per 30 seconds.
    """

    name: str = "tencent"
    rate_limit: float = 1.0 / 30.0

    def _normalize_codes(self, codes: list[str]) -> list[str]:
        """Normalize stock codes to Tencent format."""
        normalized: list[str] = []
        for code in codes:
            code = code.strip().lower()
            if code.startswith(("sh_", "sz_", "sh", "sz")):
                if code.startswith("sh_"):
                    normalized.append(code)
                elif code.startswith("sz_"):
                    normalized.append(code)
                elif len(code) == 6:
                    if code.startswith("6"):
                        normalized.append(f"sh{code}")
                    else:
                        normalized.append(f"sz{code}")
                else:
                    normalized.append(code)
            elif len(code) == 6:
                if code.startswith("6"):
                    normalized.append(f"sh{code}")
                else:
                    normalized.append(f"sz{code}")
            elif "." in code:
                parts = code.split(".")
                if len(parts) == 2:
                    prefix = "sh" if parts[0] in ("sh", "sh.") else "sz"
                    normalized.append(f"{prefix}{parts[1].zfill(6)}")
                else:
                    normalized.append(code)
            else:
                normalized.append(code)
        return normalized

    def get_daily(self, code: str, start: str, end: str) -> pd.DataFrame:
        raise NotImplementedError("Tencent adapter does not support daily data")

    def get_minute(
        self, code: str, start: str, end: str, freq: str = "5"
    ) -> pd.DataFrame:
        raise NotImplementedError("Tencent adapter does not support minute data")

    def get_minute_aggregate(self, code: str, freq: int = 5) -> pd.DataFrame:
        """Aggregate realtime quotes into OHLCV candles of given frequency.

        Tencent realtime API provides point-in-time snapshots, not historical candles.
        Use BaoStock or AKShare for minute data instead.
        """
        raise NotImplementedError(
            "Tencent realtime API does not support historical candle aggregation; "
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
        TENCENT_LIMITER.wait()
        normalized_codes = self._normalize_codes(codes)

        try:
            url_codes = "_".join(normalized_codes)
            url = TENCENT_QUOTE_URL.format(url_codes)

            response = requests.get(url, timeout=10)
            response.encoding = "gbk"

            if response.status_code != 200:
                raise RuntimeError(
                    f"Tencent API returned status {response.status_code}"
                )

            content = response.text.strip()
            lines = content.split("\n")

            records: list[dict[str, Any]] = []
            for line in lines:
                if not line.strip():
                    continue
                try:
                    if not line.startswith("v_"):
                        continue

                    parts = line.split("=")
                    if len(parts) < 2:
                        continue

                    code_full = parts[0].strip()
                    if "_" in code_full:
                        code = code_full[2:]
                    else:
                        code = code_full

                    data_str = parts[1].strip().strip('";')
                    if not data_str or data_str == '""':
                        logger.warning("Empty data for %s", code)
                        continue

                    fields = data_str.split("~")
                    if len(fields) < 50:
                        logger.warning(
                            "Incomplete data for %s: %d fields", code, len(fields)
                        )
                        continue

                    name = fields[1]
                    close_price = self._safe_float(fields[3])
                    open_price = self._safe_float(fields[4])
                    high_price = self._safe_float(fields[5])
                    low_price = self._safe_float(fields[6])
                    volume = self._safe_float(fields[7])

                    records.append(
                        {
                            "code": code,
                            "name": name,
                            "close": close_price,
                            "open": open_price,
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
            logger.info("Fetched Tencent quotes for %d stocks", len(result))
            return result

        except Exception as e:
            health_checker.record_failure(self.name)
            logger.error("Failed to fetch Tencent quotes: %s", str(e))
            raise

    def _safe_float(self, value: str) -> Optional[float]:
        try:
            return float(value) if value else None
        except (ValueError, TypeError):
            return None
