from __future__ import annotations

# Exponential backoff retry decorator
import asyncio
import functools
import inspect
import logging
import random
import time
from typing import Any, Callable, ParamSpec, TypeVar

import httpx

logger = logging.getLogger(__name__)

P = ParamSpec("P")
R = TypeVar("R")


class RetryExhausted(Exception):
    """Raised when all retry attempts have been exhausted."""

    pass


# Handle different httpx versions - RemoteDisconnected was renamed to RemoteProtocolError in newer versions
try:
    _RemoteDisconnected = httpx.RemoteDisconnected  # type: ignore[attr-defined]
except AttributeError:
    try:
        _RemoteDisconnected = httpx.RemoteProtocolError
    except AttributeError:
        _RemoteDisconnected = ConnectionError

NETWORK_EXCEPTIONS: tuple[type[Exception], ...] = (
    _RemoteDisconnected,
    httpx.ConnectError,
    httpx.ReadTimeout,
    ConnectionError,
)


def exponential_backoff_retry(
    max_retries: int = 5,
    base_delay: float = 1.0,
    max_delay: float = 64.0,
    exceptions: tuple[type[Exception], ...] = (Exception,),
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Exponential backoff retry decorator.

    Decorator that retries a function with exponential backoff when
    specified exceptions occur.

    Args:
        max_retries: Maximum number of retry attempts (default: 5).
        base_delay: Initial delay in seconds (default: 1.0).
        max_delay: Maximum delay in seconds (default: 64.0).
        exceptions: Tuple of exception types to catch and retry (default: NETWORK_EXCEPTIONS).

    Returns:
        Decorated function with retry logic.

    Example:
        @exponential_backoff_retry(max_retries=3, base_delay=2.0)
        def fetch_data(url: str) -> dict:
            return requests.get(url).json()
    """

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            last_exception: Exception | None = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt == max_retries:
                        logger.error(
                            "Retry exhausted after %d attempts for %s: %s",
                            max_retries + 1,
                            func.__name__,
                            str(e),
                        )
                        raise RetryExhausted(
                            f"Failed after {max_retries + 1} attempts: {e}"
                        ) from e

                    # Calculate delay with exponential backoff
                    delay = min(base_delay * (2**attempt), max_delay)
                    # Add jitter (0-25% of delay)
                    jitter = delay * random.random() * 0.25
                    total_delay = delay + jitter

                    logger.warning(
                        "Attempt %d/%d failed for %s: %s. "
                        "Retrying in %.2f seconds...",
                        attempt + 1,
                        max_retries + 1,
                        func.__name__,
                        str(e),
                        total_delay,
                    )
                    time.sleep(total_delay)

            # Should not reach here, but just in case
            if last_exception:
                raise last_exception
            raise RetryExhausted("Retry exhausted with no exception")

        @functools.wraps(func)
        async def async_wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            last_exception: Exception | None = None

            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)  # type: ignore[misc, no-any-return]
                except exceptions as e:
                    last_exception = e
                    if attempt == max_retries:
                        logger.error(
                            "Retry exhausted after %d attempts for %s: %s",
                            max_retries + 1,
                            func.__name__,
                            str(e),
                        )
                        raise RetryExhausted(
                            f"Failed after {max_retries + 1} attempts: {e}"
                        ) from e

                    # Calculate delay with exponential backoff
                    delay = min(base_delay * (2**attempt), max_delay)
                    # Add jitter (0-25% of delay)
                    jitter = delay * random.random() * 0.25
                    total_delay = delay + jitter

                    logger.warning(
                        "Attempt %d/%d failed for %s: %s. "
                        "Retrying in %.2f seconds...",
                        attempt + 1,
                        max_retries + 1,
                        func.__name__,
                        str(e),
                        total_delay,
                    )
                    await asyncio.sleep(total_delay)

            # Should not reach here, but just in case
            if last_exception:
                raise last_exception
            raise RetryExhausted("Retry exhausted with no exception")

        # Return appropriate wrapper based on whether function is async
        if inspect.iscoroutinefunction(func):
            return async_wrapper  # type: ignore[return-value]
        return wrapper

    return decorator
