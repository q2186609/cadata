from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Optional

import duckdb

from src.config import settings
from src.data.fetcher import DataFetcher

logger = logging.getLogger(__name__)

DEFAULT_WATCH_CODES = ["000001", "600519", "600000", "601328", "601398", "000002"]
DEFAULT_POLL_INTERVAL = 30  # seconds
DEFAULT_SECTOR_INTERVAL = 3600  # 1 hour


def _is_trading_hours() -> bool:
    """Check if current time is within trading hours (09:25-15:05)."""
    from datetime import time
    now = datetime.now()
    if now.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    t = now.time()
    return time(9, 25) <= t <= time(15, 5)


def _is_close_time() -> bool:
    """Check if current time is near market close (15:00-15:10)."""
    from datetime import time
    now = datetime.now()
    if now.weekday() >= 5:
        return False
    t = now.time()
    return time(15, 0) <= t <= time(15, 10)


class QuoteScheduler:
    """Background scheduler that periodically fetches realtime quotes.

    Runs as an asyncio background task. Each cycle:
    1. Fetches quotes from external sources via DataFetcher
    2. DataFetcher automatically writes to Redis cache + Parquet
    3. Logs success/failure to DuckDB data_sync_log table
    """

    def __init__(
        self,
        codes: Optional[list[str]] = None,
        quote_interval: int = DEFAULT_POLL_INTERVAL,
        sector_interval: int = DEFAULT_SECTOR_INTERVAL,
    ) -> None:
        self._codes = codes or DEFAULT_WATCH_CODES
        self._quote_interval = quote_interval
        self._sector_interval = sector_interval
        self._task: Optional[asyncio.Task[None]] = None
        self._stop_event = asyncio.Event()
        self._fetcher = DataFetcher()

    def start(self) -> None:
        """Start the scheduler as a background asyncio task."""
        if self._task is not None:
            logger.warning("QuoteScheduler already running")
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run())
        logger.info(
            "QuoteScheduler started: %d codes, quote_interval=%ds, sector_interval=%ds",
            len(self._codes),
            self._quote_interval,
            self._sector_interval,
        )

    async def stop(self) -> None:
        """Gracefully stop the scheduler."""
        if self._task is None:
            return
        self._stop_event.set()
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None
        logger.info("QuoteScheduler stopped")

    async def _run(self) -> None:
        """Main loop: alternate between quote and sector fetch cycles."""
        quote_count = 0
        while not self._stop_event.is_set():
            try:
                # Always fetch realtime quotes
                await self._fetch_realtime_cycle()
                quote_count += 1

                # Fetch minute data during trading hours
                await self._fetch_minute_cycle()

                # Archive at market close
                await self._archive_minute_data()

                # Periodically refresh sector data
                cycle_interval = max(self._sector_interval // self._quote_interval, 1)
                if quote_count % cycle_interval == 0:
                    await self._fetch_sector_cycle()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("QuoteScheduler cycle error: %s", e)

            # Wait for next cycle (with stop_event check for clean shutdown)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(), timeout=self._quote_interval
                )
                break  # stop_event was set
            except asyncio.TimeoutError:
                pass  # Normal: interval elapsed, continue

    async def _fetch_realtime_cycle(self) -> None:
        """One realtime quote fetch cycle."""
        cycle_id = uuid.uuid4().hex[:8]
        timestamp = datetime.now()
        logger.info("[Scheduler:%s] Fetching realtime quotes for %d codes...", cycle_id, len(self._codes))

        try:
            df = self._fetcher.fetch_realtime_quotes(self._codes)
            elapsed = (datetime.now() - timestamp).total_seconds()

            if df.empty:
                logger.warning("[Scheduler:%s] No quotes fetched (%.1fs)", cycle_id, elapsed)
                self._log_sync(
                    sync_id=f"rt_{timestamp.strftime('%Y%m%d%H%M%S')}_{cycle_id}",
                    source="sina/tencent",
                    data_type="realtime",
                    stock_code=",".join(self._codes),
                    status="empty",
                    record_count=0,
                    started_at=timestamp,
                    finished_at=datetime.now(),
                )
            else:
                logger.info(
                    "[Scheduler:%s] Fetched %d quotes in %.1fs, cached to Redis",
                    cycle_id, len(df), elapsed,
                )
                self._log_sync(
                    sync_id=f"rt_{timestamp.strftime('%Y%m%d%H%M%S')}_{cycle_id}",
                    source="sina/tencent",
                    data_type="realtime",
                    stock_code=",".join(self._codes),
                    status="success",
                    record_count=len(df),
                    started_at=timestamp,
                    finished_at=datetime.now(),
                )

        except Exception as e:
            logger.error("[Scheduler:%s] Fetch failed: %s", cycle_id, e)
            self._log_sync(
                sync_id=f"rt_{timestamp.strftime('%Y%m%d%H%M%S')}_{cycle_id}",
                source="sina/tencent",
                data_type="realtime",
                stock_code=",".join(self._codes),
                status="failed",
                record_count=0,
                error_message=str(e)[:500],
                started_at=timestamp,
                finished_at=datetime.now(),
            )

    async def _fetch_sector_cycle(self) -> None:
        """One sector list fetch cycle — populates Redis cache."""
        from src.data.sources.akshare_adapter import AKShareAdapter
        from src.data.redis_cache import RedisCache

        timestamp = datetime.now()
        cycle_id = uuid.uuid4().hex[:8]
        logger.info("[Scheduler:%s] Refreshing sector list...", cycle_id)

        try:
            adapter = AKShareAdapter()
            df = adapter.get_sector_list()
            elapsed = (datetime.now() - timestamp).total_seconds()

            if df.empty:
                logger.warning("[Scheduler:%s] No sectors fetched", cycle_id)
            else:
                # Build sector list and write to Redis cache
                cache = RedisCache()
                sector_data = []
                for _, row in df.iterrows():
                    sector_name = row.get("板块名称", "")
                    if sector_name:
                        sector_data.append({"sector_id": sector_name, "sector_name": sector_name})
                cache.set_sector_list(sector_data)
                logger.info("[Scheduler:%s] Fetched %d sectors in %.1fs, cached to Redis", cycle_id, len(sector_data), elapsed)
        except Exception as e:
            logger.error("[Scheduler:%s] Sector fetch failed: %s", cycle_id, e)

    async def _fetch_minute_cycle(self) -> None:
        """One minute K-line fetch cycle for watch list."""
        if not _is_trading_hours():
            return

        cycle_id = uuid.uuid4().hex[:8]
        timestamp = datetime.now()
        today = timestamp.strftime("%Y%m%d")
        logger.info("[Scheduler:%s] Fetching minute data for %d codes...", cycle_id, len(self._codes))

        success_count = 0
        for code in self._codes:
            try:
                ok = self._fetcher.fetch_minute(code, today, today, freq="5")
                if ok:
                    success_count += 1
            except Exception as e:
                logger.warning("[Scheduler:%s] Minute fetch failed for %s: %s", cycle_id, code, e)

        logger.info("[Scheduler:%s] Minute fetch complete: %d/%d succeeded", cycle_id, success_count, len(self._codes))
        self._log_sync(
            sync_id=f"min_{timestamp.strftime('%Y%m%d%H%M%S')}_{cycle_id}",
            source="baostock/akshare",
            data_type="minute_5",
            stock_code=",".join(self._codes),
            status="success" if success_count > 0 else "failed",
            record_count=success_count,
            started_at=timestamp,
            finished_at=datetime.now(),
        )

    async def _archive_minute_data(self) -> None:
        """Archive intraday minute data at market close."""
        if not _is_close_time():
            return

        cycle_id = uuid.uuid4().hex[:8]
        timestamp = datetime.now()
        today = timestamp.strftime("%Y-%m-%d")
        logger.info("[Scheduler:%s] Archiving minute data for %s...", cycle_id, today)

        from src.data.storage import ParquetStorage
        storage = ParquetStorage()

        archived = 0
        for code in self._codes:
            try:
                storage.write_snapshot(code, "minute_5", today)
                storage.clear_intraday(code, "minute_5")
                archived += 1
            except Exception as e:
                logger.warning("[Scheduler:%s] Archive failed for %s: %s", cycle_id, code, e)

        logger.info("[Scheduler:%s] Archived minute data for %d codes", cycle_id, archived)

    def _log_sync(
        self,
        sync_id: str,
        source: str,
        data_type: str,
        stock_code: str,
        status: str,
        record_count: int,
        error_message: Optional[str] = None,
        started_at: Optional[datetime] = None,
        finished_at: Optional[datetime] = None,
    ) -> None:
        """Write a sync log entry to DuckDB data_sync_log table."""
        try:
            conn = duckdb.connect(str(settings.duckdb_path))
            conn.execute(
                """
                INSERT INTO data_sync_log
                (sync_id, source, data_type, stock_code, status, record_count,
                 error_message, started_at, finished_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    sync_id,
                    source,
                    data_type,
                    stock_code,
                    status,
                    record_count,
                    error_message,
                    started_at,
                    finished_at,
                ],
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.warning("Failed to write sync log: %s", e)


# Module-level singleton for lifespan management
_scheduler: Optional[QuoteScheduler] = None


def get_scheduler() -> Optional[QuoteScheduler]:
    return _scheduler


def create_scheduler(
    codes: Optional[list[str]] = None,
    quote_interval: int = DEFAULT_POLL_INTERVAL,
    sector_interval: int = DEFAULT_SECTOR_INTERVAL,
) -> QuoteScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = QuoteScheduler(
            codes=codes,
            quote_interval=quote_interval,
            sector_interval=sector_interval,
        )
    return _scheduler
