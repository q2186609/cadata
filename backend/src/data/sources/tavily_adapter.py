from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class TavilyAdapter:
    """Tavily Search API 适配器"""

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.tavily.com/search"

    def search(self, keyword: str, mode: str = "topic") -> list[dict[str, Any]]:
        """
        执行搜索并返回标准化结果列表
        mode: 'stock' 或 'topic'
        """
        import httpx

        # 个股模式加上 A股/股票后缀，提高财经相关性
        query = keyword if mode == "topic" else f"{keyword} A股 股票 新闻"

        try:
            with httpx.Client(timeout=30.0) as client:
                response = client.post(
                    self.base_url,
                    json={
                        "api_key": self.api_key,
                        "query": query,
                        "search_depth": "basic",
                        "max_results": 10,
                        "include_answer": False,
                        "include_raw_content": False,
                    },
                    headers={"Content-Type": "application/json"},
                )
                response.raise_for_status()
                data = response.json()

            results = data.get("results", [])
            news = []
            for item in results:
                news.append({
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "snippet": item.get("content", ""),
                    "source": item.get("source", ""),
                    "published": item.get("published_date", ""),
                })
            logger.info("Tavily search '%s' returned %d results", keyword, len(news))
            return news
        except Exception as e:
            logger.error("Tavily search failed: %s", e)
            return []