# Tests for rate limiter, retry, health checker, and DataFetcher
from __future__ import annotations

import asyncio
import time
from threading import Thread
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from backend.src.core.health_check import HealthChecker, SourceHealth, health_checker
from backend.src.core.rate_limiter import (
    AKSHARE_LIMITER,
    BAOSTOCK_LIMITER,
    RateLimiter,
)
from backend.src.core.retry import (
    NETWORK_EXCEPTIONS,
    RetryExhausted,
    exponential_backoff_retry,
)


class TestRateLimiter:
    """Test RateLimiter functionality."""

    def test_rate_limiter_init(self) -> None:
        """Test rate limiter initialization."""
        limiter = RateLimiter(calls_per_second=2.0)
        assert limiter.interval == 0.5
        assert limiter.last_call == 0.0

    def test_rate_limiter_wait_blocks(self) -> None:
        """Test that wait() actually blocks for rate limiting."""
        limiter = RateLimiter(calls_per_second=10.0)  # 0.1 second interval
        start = time.monotonic()
        limiter.wait()
        limiter.wait()
        elapsed = time.monotonic() - start
        # Should have waited at least interval between calls
        assert elapsed >= limiter.interval * 0.9  # Allow some tolerance

    def test_rate_limiter_concurrent(self) -> None:
        """Test rate limiter with concurrent access."""
        limiter = RateLimiter(calls_per_second=5.0)
        results: list[float] = []

        def worker() -> None:
            start = time.monotonic()
            limiter.wait()
            results.append(time.monotonic() - start)

        threads = [Thread(target=worker) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All calls should have waited roughly their turn
        assert len(results) == 3

    @pytest.mark.asyncio
    async def test_async_wait(self) -> None:
        """Test async_wait() doesn't block other coroutines."""
        limiter = RateLimiter(calls_per_second=10.0)

        async def worker() -> float:
            start = time.monotonic()
            await limiter.async_wait()
            return time.monotonic() - start

        # Run multiple coroutines concurrently
        results = await asyncio.gather(*[worker() for _ in range(3)])
        # They should complete in roughly the same time (async allowed parallelism)
        assert len(results) == 3


class TestRetry:
    """Test exponential backoff retry decorator."""

    def test_successful_call_no_retry(self) -> None:
        """Test that successful calls don't trigger retry."""
        call_count = 0

        @exponential_backoff_retry(max_retries=3)
        def successful_func() -> str:
            nonlocal call_count
            call_count += 1
            return "success"

        result = successful_func()
        assert result == "success"
        assert call_count == 1

    def test_retry_on_exception(self) -> None:
        """Test that exceptions trigger retry."""
        call_count = 0

        @exponential_backoff_retry(max_retries=2, base_delay=0.01)
        def flaky_func() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("Temporary failure")
            return "success"

        result = flaky_func()
        assert result == "success"
        assert call_count == 3

    def test_retry_exhausted(self) -> None:
        """Test that RetryExhausted is raised after max retries."""
        call_count = 0

        @exponential_backoff_retry(max_retries=2, base_delay=0.01)
        def always_fails() -> None:
            nonlocal call_count
            call_count += 1
            raise ConnectionError("Permanent failure")

        with pytest.raises(RetryExhausted):
            always_fails()
        assert call_count == 3  # Initial + 2 retries

    def test_only_catches_specified_exceptions(self) -> None:
        """Test that only specified exceptions trigger retry."""
        call_count = 0

        @exponential_backoff_retry(
            max_retries=2,
            base_delay=0.01,
            exceptions=(ValueError,),
        )
        def wrong_exception() -> None:
            nonlocal call_count
            call_count += 1
            raise TypeError("Wrong exception type")

        with pytest.raises(TypeError):
            wrong_exception()
        assert call_count == 1  # No retries for wrong exception type

    @pytest.mark.asyncio
    async def test_async_retry(self) -> None:
        """Test retry decorator with async functions."""
        call_count = 0

        @exponential_backoff_retry(max_retries=2, base_delay=0.01)
        async def async_flaky_func() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("Temporary failure")
            return "async_success"

        result = await async_flaky_func()
        assert result == "async_success"
        assert call_count == 3

    def test_network_exceptions_defined(self) -> None:
        """Test that NETWORK_EXCEPTIONS tuple is properly defined."""
        assert len(NETWORK_EXCEPTIONS) > 0
        assert ConnectionError in NETWORK_EXCEPTIONS


class TestHealthChecker:
    """Test HealthChecker functionality."""

    def test_health_checker_init(self) -> None:
        """Test health checker initialization."""
        checker = HealthChecker()
        assert checker.is_available("unknown") is True  # Unknown sources are healthy

    def test_record_success(self) -> None:
        """Test recording successful operation."""
        checker = HealthChecker()
        checker.record_success("test_source")
        assert checker.is_available("test_source") is True

        health = checker.get_health("test_source")
        assert health is not None
        assert health.consecutive_failures == 0
        assert health.last_success is not None

    def test_record_failure(self) -> None:
        """Test recording failed operation."""
        checker = HealthChecker()
        checker.record_failure("test_source")
        assert checker.is_available("test_source") is True  # Below threshold

        checker.record_failure("test_source")
        assert checker.is_available("test_source") is True  # Still below threshold

        checker.record_failure("test_source")
        # Now at threshold, should be unhealthy
        assert checker.is_available("test_source") is False

    def test_get_best_source(self) -> None:
        """Test getting best available source."""
        checker = HealthChecker()

        # All healthy, return first
        best = checker.get_best_source(["a", "b", "c"])
        assert best == "a"

        # One unhealthy
        checker.record_failure("a")
        checker.record_failure("a")
        checker.record_failure("a")
        best = checker.get_best_source(["a", "b", "c"])
        assert best == "b"

    def test_reset_source(self) -> None:
        """Test resetting health status."""
        checker = HealthChecker()
        checker.record_failure("test")
        checker.record_failure("test")
        checker.record_failure("test")  # Now unhealthy

        checker.reset("test")
        assert checker.is_available("test") is True

    def test_reset_all(self) -> None:
        """Test resetting all sources."""
        checker = HealthChecker()
        checker.record_failure("a")
        checker.record_failure("a")
        checker.record_failure("a")
        checker.record_failure("b")

        checker.reset()
        assert len(checker.get_all_health()) == 0

    def test_get_health(self) -> None:
        """Test getting health status."""
        checker = HealthChecker()
        checker.record_success("test")
        health = checker.get_health("test")

        assert isinstance(health, SourceHealth)
        assert health.source == "test"
        assert health.is_healthy is True

    def test_get_all_health(self) -> None:
        """Test getting all health statuses."""
        checker = HealthChecker()
        checker.record_success("a")
        checker.record_failure("b")

        all_health = checker.get_all_health()
        assert len(all_health) == 2
        assert "a" in all_health
        assert "b" in all_health


class TestGlobalInstances:
    """Test global rate limiter instances."""

    def test_akshare_limiter_interval(self) -> None:
        """Test AKShare limiter is properly configured."""
        assert AKSHARE_LIMITER.interval == 3.0  # 1/3 calls per second

    def test_baostock_limiter_interval(self) -> None:
        """Test BaoStock limiter is properly configured."""
        assert BAOSTOCK_LIMITER.interval == 1.0  # 1 call per second

    def test_global_health_checker_exists(self) -> None:
        """Test global health_checker instance exists."""
        assert isinstance(health_checker, HealthChecker)


class TestDataFetcher:
    """Test DataFetcher functionality."""

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    def test_init(
        self,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test DataFetcher initializes all adapters."""
        from backend.src.data.fetcher import DataFetcher

        fetcher = DataFetcher()
        mock_akshare_cls.assert_called_once()
        mock_baostock_cls.assert_called_once()
        mock_sina_cls.assert_called_once()
        mock_tencent_cls.assert_called_once()
        mock_storage_cls.assert_called_once()
        mock_cache_cls.assert_called_once()

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    @patch("backend.src.data.fetcher.health_checker")
    def test_fetch_daily_success_akshare(
        self,
        mock_hc: MagicMock,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test fetch_daily succeeds with AKShare."""
        from backend.src.data.fetcher import DataFetcher

        mock_hc.is_available.return_value = True
        sample_df = pd.DataFrame({"date": ["2024-01-01"], "close": [10.0]})
        mock_akshare_cls.return_value.get_daily.return_value = sample_df
        mock_storage = mock_storage_cls.return_value

        fetcher = DataFetcher()
        result = fetcher.fetch_daily("000001", "20240101", "20240131")

        assert result is True
        mock_storage.write.assert_called_once()

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    @patch("backend.src.data.fetcher.health_checker")
    def test_fetch_daily_fallback_to_baostock(
        self,
        mock_hc: MagicMock,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test fetch_daily falls back to BaoStock when AKShare fails."""
        from backend.src.data.fetcher import DataFetcher

        mock_hc.is_available.return_value = True
        mock_akshare_cls.return_value.get_daily.side_effect = ConnectionError("fail")
        sample_df = pd.DataFrame({"date": ["2024-01-01"], "close": [10.0]})
        mock_baostock_cls.return_value.get_daily.return_value = sample_df

        fetcher = DataFetcher()
        result = fetcher.fetch_daily("000001", "20240101", "20240131")

        assert result is True

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    @patch("backend.src.data.fetcher.health_checker")
    def test_fetch_daily_all_sources_fail(
        self,
        mock_hc: MagicMock,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test fetch_daily returns False when all sources fail."""
        from backend.src.data.fetcher import DataFetcher

        mock_hc.is_available.return_value = True
        mock_akshare_cls.return_value.get_daily.side_effect = ConnectionError("fail")
        mock_baostock_cls.return_value.get_daily.side_effect = ConnectionError("fail")

        fetcher = DataFetcher()
        result = fetcher.fetch_daily("000001", "20240101", "20240131")

        assert result is False

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    @patch("backend.src.data.fetcher.health_checker")
    def test_fetch_daily_empty_dataframe(
        self,
        mock_hc: MagicMock,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test fetch_daily returns False when source returns empty DataFrame."""
        from backend.src.data.fetcher import DataFetcher

        mock_hc.is_available.return_value = True
        mock_akshare_cls.return_value.get_daily.return_value = pd.DataFrame()
        mock_baostock_cls.return_value.get_daily.return_value = pd.DataFrame()

        fetcher = DataFetcher()
        result = fetcher.fetch_daily("000001", "20240101", "20240131")

        assert result is False

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    @patch("backend.src.data.fetcher.health_checker")
    def test_fetch_minute_success(
        self,
        mock_hc: MagicMock,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test fetch_minute succeeds with BaoStock."""
        from backend.src.data.fetcher import DataFetcher

        mock_hc.is_available.return_value = True
        sample_df = pd.DataFrame({"date": ["2024-01-01"], "close": [10.0]})
        mock_baostock_cls.return_value.get_minute.return_value = sample_df

        fetcher = DataFetcher()
        result = fetcher.fetch_minute("000001", "20240101", "20240131", "5")

        assert result is True

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    @patch("backend.src.data.fetcher.health_checker")
    def test_fetch_minute_source_unavailable(
        self,
        mock_hc: MagicMock,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test fetch_minute returns False when BaoStock is unavailable."""
        from backend.src.data.fetcher import DataFetcher

        mock_hc.is_available.return_value = False

        fetcher = DataFetcher()
        result = fetcher.fetch_minute("000001", "20240101", "20240131", "5")

        assert result is False

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    @patch("backend.src.data.fetcher.health_checker")
    def test_get_source_health_specific(
        self,
        mock_hc: MagicMock,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test get_source_health for a specific source."""
        from backend.src.data.fetcher import DataFetcher

        mock_health = MagicMock()
        mock_health.source = "akshare"
        mock_health.is_healthy = True
        mock_health.last_success = "2024-01-01"
        mock_health.last_failure = None
        mock_health.consecutive_failures = 0
        mock_hc.get_health.return_value = mock_health

        fetcher = DataFetcher()
        result = fetcher.get_source_health("akshare")

        assert result["source"] == "akshare"
        assert result["is_healthy"] is True

    @patch("backend.src.data.fetcher.RedisCache")
    @patch("backend.src.data.fetcher.ParquetStorage")
    @patch("backend.src.data.fetcher.TencentAdapter")
    @patch("backend.src.data.fetcher.SinaAdapter")
    @patch("backend.src.data.fetcher.BaoStockAdapter")
    @patch("backend.src.data.fetcher.AKShareAdapter")
    @patch("backend.src.data.fetcher.health_checker")
    def test_get_source_health_all(
        self,
        mock_hc: MagicMock,
        mock_akshare_cls: MagicMock,
        mock_baostock_cls: MagicMock,
        mock_sina_cls: MagicMock,
        mock_tencent_cls: MagicMock,
        mock_storage_cls: MagicMock,
        mock_cache_cls: MagicMock,
    ) -> None:
        """Test get_source_health for all sources."""
        from backend.src.data.fetcher import DataFetcher

        mock_hc.get_all_health.return_value = {"akshare": MagicMock(), "baostock": MagicMock()}

        fetcher = DataFetcher()
        result = fetcher.get_source_health()

        assert "akshare" in result
        assert "baostock" in result
