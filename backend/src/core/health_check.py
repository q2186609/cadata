from __future__ import annotations

# Data source health checker
import logging
import time
from dataclasses import dataclass
from threading import Lock
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class SourceHealth:
    """Health status for a data source."""

    source: str
    is_healthy: bool
    last_success: Optional[float] = None
    last_failure: Optional[float] = None
    consecutive_failures: int = 0


class HealthChecker:
    """Data source health checker with failure tracking.

    Tracks success/failure of data source operations and provides
    recommendations for the best available source.
    """

    # Threshold for considering a source unhealthy (consecutive failures)
    UNHEALTHY_THRESHOLD = 3

    def __init__(self) -> None:
        """Initialize health checker with empty source states."""
        self._sources: dict[str, SourceHealth] = {}
        self._lock = Lock()

    def record_success(self, source: str) -> None:
        """Record a successful operation for a data source.

        Args:
            source: Name of the data source (e.g., 'akshare', 'baostock').
        """
        with self._lock:
            health = self._sources.get(source)
            now = time.monotonic()
            if health is None:
                health = SourceHealth(source=source, is_healthy=True, last_success=now)
                self._sources[source] = health
            else:
                health.is_healthy = True
                health.consecutive_failures = 0
                health.last_success = now
            logger.debug("Health check success for %s", source)

    def record_failure(self, source: str) -> None:
        """Record a failed operation for a data source.

        Args:
            source: Name of the data source (e.g., 'akshare', 'baostock').
        """
        with self._lock:
            health = self._sources.get(source)
            if health is None:
                health = SourceHealth(source=source, is_healthy=True)
                self._sources[source] = health

            health.consecutive_failures += 1
            health.last_failure = time.monotonic()

            if health.consecutive_failures >= self.UNHEALTHY_THRESHOLD:
                health.is_healthy = False
                logger.warning(
                    "Source %s marked unhealthy after %d consecutive failures",
                    source,
                    health.consecutive_failures,
                )
            else:
                logger.debug(
                    "Source %s failure %d/%d",
                    source,
                    health.consecutive_failures,
                    self.UNHEALTHY_THRESHOLD,
                )

    def is_available(self, source: str) -> bool:
        """Check if a data source is currently available.

        Args:
            source: Name of the data source.

        Returns:
            True if source is healthy, False otherwise.
        """
        with self._lock:
            health = self._sources.get(source)
            if health is None:
                # Unknown sources are assumed healthy
                return True
            return health.is_healthy

    def get_best_source(self, sources: list[str]) -> Optional[str]:
        """Get the best available source from a list.

        Prefers sources with no recent failures. Returns the first
        healthy source in the list order.

        Args:
            sources: List of data source names to choose from.

        Returns:
            Name of the best available source, or None if all are unhealthy.
        """
        with self._lock:
            for source in sources:
                health = self._sources.get(source)
                if health is None or health.is_healthy:
                    return source
            # If all have issues, return first one (fallback)
            if sources:
                return sources[0]
            return None

    def get_health(self, source: str) -> Optional[SourceHealth]:
        """Get health status for a specific source.

        Args:
            source: Name of the data source.

        Returns:
            SourceHealth object or None if source not tracked.
        """
        with self._lock:
            return self._sources.get(source)

    def get_all_health(self) -> dict[str, SourceHealth]:
        """Get health status for all tracked sources.

        Returns:
            Dictionary mapping source names to their health status.
        """
        with self._lock:
            return dict(self._sources)

    def reset(self, source: Optional[str] = None) -> None:
        """Reset health status for a source or all sources.

        Args:
            source: Name of source to reset, or None to reset all.
        """
        with self._lock:
            if source is None:
                self._sources.clear()
                logger.info("Reset health status for all sources")
            elif source in self._sources:
                del self._sources[source]
                logger.info("Reset health status for %s", source)


# Global health checker instance
health_checker = HealthChecker()
