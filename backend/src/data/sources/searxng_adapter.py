from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class SearxNGAdapter:
    """SearxNG 元搜索引擎适配器"""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def search(self, keyword: str, mode: str = "topic") -> list[dict[str, Any]]:
        """
        通过 SearxNG 搜索 API 获取结果并返回标准化列表
        mode: 'stock' 或 'topic'
        """
        import urllib.parse

        if mode == "stock":
            # 标准化股票代码：Bing 只认纯数字代码，必须去掉 SZ/SH 前缀
            raw = keyword.strip().upper()
            clean_code = raw.replace(".", "")
            for prefix in ["SZ", "SH"]:
                if clean_code.startswith(prefix):
                    clean_code = clean_code[len(prefix):]
                    break
            # 纯数字代码直接搜索，去掉引号（引号会让 Bing 误解为精确匹配）
            if clean_code.isdigit():
                query = f"{clean_code} 股票"
            else:
                # 非数字名称：去掉引号，直接搜索
                query = f"{keyword} 股票"
        else:
            query = keyword

        encoded_query = urllib.parse.quote(query)

        try:
            params = {
                "q": encoded_query,
                "format": "json",
                "engines": "bing",
                "language": "zh-CN",
                "safesearch": "1",
            }
            with httpx.Client(timeout=30.0) as client:
                response = client.get(f"{self.base_url}/search", params=params)
                response.raise_for_status()
                data = response.json()

            results = data.get("results", [])
            news = []
            for item in results:
                if item.get("template", "") == "images.html":
                    continue
                # 提取内容摘要（ Bing 返回格式: "5 天之前 · 正文内容"）
                content = item.get("content", "")
                published = ""
                if " · " in content:
                    parts = content.split(" · ", 1)
                    if any(char.isdigit() for char in parts[0]):
                        published = parts[0].strip()
                        content = parts[1].strip()
                elif content:
                    # 取前100字作为摘要
                    content = content[:200]
                news.append({
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "snippet": content,
                    "source": item.get("engine", ""),
                    "published": published,
                })
            logger.info("SearxNG search '%s' returned %d results", keyword, len(news))
            return news
        except Exception as e:
            logger.error("SearxNG search failed: %s", e)
            return []