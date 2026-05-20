from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Body, Query

from src.api.response import ok
from src.data.metadata import get_news_config, update_news_config
from src.data.sources.tavily_adapter import TavilyAdapter
from src.data.sources.searxng_adapter import SearxNGAdapter

logger = logging.getLogger(__name__)
router = APIRouter()


def _do_search(keyword: str, mode: str) -> list[dict[str, Any]]:
    """根据配置选择搜索源执行搜索"""
    config = get_news_config()
    source = config.get("source", "searxng")

    if source == "tavily":
        api_key = config.get("tavily_api_key", "")
        if not api_key:
            logger.warning("Tavily source selected but no API key configured")
            return []
        adapter = TavilyAdapter(api_key)
    else:
        searxng_url = config.get("searxng_url", "http://searxng:8080")
        adapter = SearxNGAdapter(searxng_url)

    return adapter.search(keyword, mode)


@router.get("/search")
def search_news(
    keyword: str = Query(..., description="搜索关键词"),
    mode: str = Query("topic", description="搜索模式: stock 或 topic"),
) -> dict[str, Any]:
    """搜索资讯，支持个股模式和话题模式"""
    if not keyword or not keyword.strip():
        return ok({"results": [], "keyword": keyword, "mode": mode})

    keyword = keyword.strip()
    mode = mode if mode in ("stock", "topic") else "topic"
    logger.info("News search: keyword='%s', mode='%s'", keyword, mode)

    results = _do_search(keyword, mode)
    return ok({"results": results, "keyword": keyword, "mode": mode})


@router.get("/config")
def get_config() -> dict[str, Any]:
    """获取当前搜索源配置"""
    config = get_news_config()
    # 不返回 API Key 明文
    return ok({
        "source": config.get("source", "searxng"),
        "tavily_configured": bool(config.get("tavily_api_key", "")),
        "searxng_url": config.get("searxng_url", "http://searxng:8080"),
    })


@router.put("/config")
def save_config(
    source: str = Body(..., description="搜索源: tavily 或 searxng"),
    tavily_api_key: str = Body("", description="Tavily API Key"),
    searxng_url: str = Body("http://searxng:8080", description="SearxNG URL"),
) -> dict[str, Any]:
    """更新搜索源配置"""
    if source not in ("tavily", "searxng"):
        return ok({"error": "source must be 'tavily' or 'searxng'"})

@router.get("/fetch")
def fetch_page(
    url: str = Query(..., description="要抓取的网页 URL"),
) -> dict[str, Any]:
    """通过 Jina Reader 抓取网页内容，返回 markdown 原文"""
    import httpx

    jina_url = f"https://r.jina.ai/{url}"
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(
                jina_url,
                headers={
                    "Accept": "text/plain",
                    "X-Return-Format": "text",
                },
            )
            response.raise_for_status()
            content = response.text.strip()
        return ok({"content": content, "url": url})
    except Exception as e:
        logger.error("Failed to fetch page via Jina: %s", e)
        return ok({"content": "", "url": url, "error": str(e)})