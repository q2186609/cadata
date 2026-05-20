from __future__ import annotations

# Redis real-time data cache, TTL 7 days
import json
import logging
from typing import Any

import pandas as pd
import redis

from src.config import settings

logger = logging.getLogger(__name__)

TTL_SECONDS = 7 * 24 * 60 * 60  # 7 days


class RedisCache:
    """Redis 实时数据缓存，TTL 7天"""

    def __init__(self) -> None:
        """Initialize Redis connection"""
        self._client: redis.Redis | None = None

    @property
    def client(self) -> redis.Redis:
        """Lazy initialization of Redis client"""
        if self._client is None:
            self._client = redis.Redis(
                host=settings.redis_host,
                port=settings.redis_port,
                decode_responses=True,
            )
        return self._client

    def _key(self, prefix: str, code: str) -> str:
        """Generate Redis key with prefix and code"""
        return f"{prefix}:{code}"

    def set_quote(self, code: str, data: dict[str, Any]) -> None:
        """写入实时行情快照，key = quote:{code}"""
        try:
            key = self._key("quote", code)
            self.client.setex(key, TTL_SECONDS, json.dumps(data))
            logger.info("Cached quote for %s", code)
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable, skipping cache write for quote %s: %s", code, e)

    def get_quote(self, code: str) -> dict[str, Any]:
        """读取实时行情快照"""
        try:
            key = self._key("quote", code)
            value = self.client.get(key)
            if value is None:
                logger.info("Quote cache miss for %s", code)
                return {}
            return json.loads(value)
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable, returning empty for quote %s: %s", code, e)
            return {}

    def set_kline(self, code: str, df: pd.DataFrame) -> None:
        """写入K线数据，key = kline:{code}"""
        try:
            key = self._key("kline", code)
            json_data = df.to_json(orient="records")
            self.client.setex(key, TTL_SECONDS, json_data)
            logger.info("Cached kline for %s: %d rows", code, len(df))
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable, skipping cache write for kline %s: %s", code, e)

    def get_kline(self, code: str) -> pd.DataFrame:
        """读取K线数据"""
        try:
            key = self._key("kline", code)
            value = self.client.get(key)
            if value is None:
                logger.info("Kline cache miss for %s", code)
                return pd.DataFrame()
            return pd.read_json(value, orient="records")
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable, returning empty for kline %s: %s", code, e)
            return pd.DataFrame()

    def set_money_flow(self, code: str, data: dict[str, Any]) -> None:
        """写入资金流数据，key = moneyflow:{code}"""
        try:
            key = self._key("moneyflow", code)
            self.client.setex(key, TTL_SECONDS, json.dumps(data))
            logger.info("Cached money flow for %s", code)
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable, skipping cache write for money flow %s: %s", code, e)

    def get_money_flow(self, code: str) -> dict[str, Any]:
        """读取资金流数据"""
        try:
            key = self._key("moneyflow", code)
            value = self.client.get(key)
            if value is None:
                logger.info("Money flow cache miss for %s", code)
                return {}
            return json.loads(value)
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable, returning empty for money flow %s: %s", code, e)
            return {}

    # ── Sector cache (TTL = 7 days) ──

    def _sector_ttl(self) -> int:
        """TTL for sector data: 7 days (板块数据相对静态，长缓存)"""
        return 7 * 24 * 60 * 60  # 7 days

    def get_sector_list(self) -> list[dict[str, Any]]:
        """读取板块列表缓存，key = sector:list"""
        try:
            value = self.client.get("sector:list")
            if value is None:
                return []
            return json.loads(value)
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable for sector list: %s", e)
            return []

    def set_sector_list(self, data: list[dict[str, Any]]) -> None:
        """写入板块列表缓存"""
        try:
            self.client.setex("sector:list", self._sector_ttl(), json.dumps(data))
            logger.info("Cached %d sectors", len(data))
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable, skipping sector list cache: %s", e)

    def get_constituents(self, sector: str) -> list[dict[str, Any]]:
        """读取板块成分股缓存，key = sector:constituents:{sector}"""
        try:
            key = f"sector:constituents:{sector}"
            value = self.client.get(key)
            if value is None:
                return []
            return json.loads(value)
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable for constituents %s: %s", sector, e)
            return []

    def set_constituents(self, sector: str, data: list[dict[str, Any]]) -> None:
        """写入板块成分股缓存"""
        try:
            key = f"sector:constituents:{sector}"
            self.client.setex(key, self._sector_ttl(), json.dumps(data))
            logger.info("Cached %d constituents for sector %s", len(data), sector)
        except (redis.RedisError, ConnectionError, OSError) as e:
            logger.warning("Redis unavailable, skipping constituents cache for %s: %s", sector, e)
