# backend/tests/test_news.py
from __future__ import annotations


def test_search_config_get(client):
    """测试获取搜索配置"""
    response = client.get("/api/news/config")
    assert response.status_code == 200
    data = response.json()
    assert data["code"] == 0
    assert "source" in data["data"]


def test_search_config_update(client):
    """测试更新搜索配置"""
    response = client.put(
        "/api/news/config",
        json={"source": "searxng", "searxng_url": "http://searxng:8080"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["code"] == 0
    assert data["data"]["source"] == "searxng"


def test_search_news_empty_keyword(client):
    """测试空关键词返回空结果"""
    response = client.get("/api/news/search?keyword=&mode=topic")
    assert response.status_code == 200
    data = response.json()
    assert data["code"] == 0
    assert data["data"]["results"] == []


def test_search_news_with_keyword(client):
    """测试正常搜索请求"""
    response = client.get("/api/news/search?keyword=贵州茅台&mode=stock")
    assert response.status_code == 200
    data = response.json()
    assert data["code"] == 0
    assert "results" in data["data"]
    assert data["data"]["keyword"] == "贵州茅台"
    assert data["data"]["mode"] == "stock"


def test_search_news_invalid_source(client):
    """测试无效的搜索源"""
    response = client.put(
        "/api/news/config",
        json={"source": "invalid"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["code"] == 0