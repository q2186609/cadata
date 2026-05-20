from __future__ import annotations

import asyncio
import logging
import time
from threading import Lock
from typing import Any, Callable

from src.config import settings

logger = logging.getLogger(__name__)


class RateLimiter:
    """令牌桶限流器，支持多数据源独立限流"""

    def __init__(self, calls_per_second: float = 1.0) -> None:
        """Initialize rate limiter.

        Args:
            calls_per_second: Number of calls allowed per second.
        """
        self.interval = 1.0 / calls_per_second
        self.last_call = 0.0
        self.lock = Lock()
        self._async_lock: asyncio.Lock | None = None

    def _get_async_lock(self) -> asyncio.Lock:
        """Get or create the async lock (lazy initialization).

        This avoids creating the lock at __init__ time since asyncio.Lock
        cannot be created outside an async context.
        """
        if self._async_lock is None:
            self._async_lock = asyncio.Lock()
        return self._async_lock

    def wait(self) -> None:
        """Synchronous wait until request can be sent.

        Blocks the current thread until the rate limit allows a new call.
        Uses token bucket algorithm with mutex lock for thread safety.
        """
        with self.lock:
            now = time.monotonic()
            elapsed = now - self.last_call
            if elapsed < self.interval:
                sleep_time = self.interval - elapsed
                logger.debug("Rate limiter: sleeping %.3f seconds", sleep_time)
                time.sleep(sleep_time)
            self.last_call = time.monotonic()

    async def async_wait(self) -> None:
        """Asynchronous wait until request can be sent.

        Non-blocking coroutine that waits if rate limit is exceeded.
        Uses asyncio.Lock to ensure thread-safety for concurrent async access.
        """
        async with self._get_async_lock():
            now = time.monotonic()
            elapsed = now - self.last_call
            if elapsed < self.interval:
                sleep_time = self.interval - elapsed
                logger.debug("Rate limiter (async): sleeping %.3f seconds", sleep_time)
                await asyncio.sleep(sleep_time)
            self.last_call = time.monotonic()


# Global rate limiter instances for different data sources (configured from settings)
AKSHARE_LIMITER = RateLimiter(calls_per_second=1.0 / settings.akshare_rate_limit)
BAOSTOCK_LIMITER = RateLimiter(calls_per_second=1.0 / settings.baostock_rate_limit)
SINA_LIMITER = RateLimiter(calls_per_second=1.0 / settings.sina_rate_limit)
TENCENT_LIMITER = RateLimiter(calls_per_second=1.0 / settings.tencent_rate_limit)
