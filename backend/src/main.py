from __future__ import annotations

# backend/src/main.py
"""
A股数据分析平台 - FastAPI 主入口
API 层骨架版本（Week 1）
后续 Week 2-3 将对接存储层实现
"""
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# 添加 backend 目录到 Python 路径
backend_path = Path(__file__).parent.parent
sys.path.insert(0, str(backend_path))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes import kline, quote, sector, collection, backtest, news, stock_list
from src.api.websocket import router as websocket_router
from src.config import ensure_dirs, settings
from src.data.metadata import init_duckdb
from src.data.scheduler import create_scheduler
import logging

logger = logging.getLogger(__name__)

# 确保数据目录在启动时创建
ensure_dirs()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DuckDB tables, start quote scheduler, warm sector cache"""
    init_duckdb()

    # 启动时同步预热板块缓存（所有人共用一份，7天过期）
    # 同步执行确保服务启动前缓存已就绪
    warm_sector_cache_sync()

    # Start background quote scheduler
    watch_codes = [c.strip() for c in settings.watch_codes.split(",") if c.strip()]
    scheduler = create_scheduler(
        codes=watch_codes,
        quote_interval=settings.realtime_poll_interval,
        sector_interval=settings.sector_poll_interval,
    )
    scheduler.start()

    yield

    # Shutdown: stop scheduler
    await scheduler.stop()


def warm_sector_cache_sync() -> None:
    """同步预热板块缓存：启动时检查 Redis 是否有板块数据，没有则获取并缓存"""
    from src.data.redis_cache import RedisCache
    from src.data.sources.akshare_adapter import AKShareAdapter
    from src.data.sources.baostock_adapter import BaoStockAdapter

    cache = RedisCache()
    cached = cache.get_sector_list()
    if cached:
        logger.info("Sector cache already warm: %d sectors", len(cached))
        return

    logger.info("Sector cache cold, warming...")
    data = []

    # 1. 尝试 AKShare
    try:
        adapter = AKShareAdapter()
        df = adapter.get_sector_list()
        if not df.empty:
            for _, row in df.iterrows():
                sector_name = row.get("板块名称", "")
                if sector_name:
                    data.append({"sector_id": sector_name, "sector_name": sector_name})
            if data:
                cache.set_sector_list(data)
                logger.info("Sector cache warmed from AKShare: %d sectors", len(data))
                return
    except Exception as e:
        logger.warning("AKShare sector warmup failed: %s", e)

    # 2. 回退到 BaoStock
    try:
        adapter = BaoStockAdapter()
        df = adapter.get_sector_list()
        if not df.empty:
            data = []
            for _, row in df.iterrows():
                sector_name = row.get("sector_name", "")
                if sector_name:
                    data.append({
                        "sector_id": row.get("sector_id", sector_name),
                        "sector_name": sector_name,
                    })
            if data:
                cache.set_sector_list(data)
                logger.info("Sector cache warmed from BaoStock: %d sectors", len(data))
                return
    except Exception as e:
        logger.error("BaoStock sector warmup also failed: %s", e)

    if not data:
        logger.warning("Sector warmup completed but no data retrieved")


app = FastAPI(
    title="AStock Data Platform",
    description="A股数据分析平台 API",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载 REST API 路由
app.include_router(kline.router, prefix="/api/kline", tags=["K线"])
app.include_router(quote.router, prefix="/api/quote", tags=["行情"])
app.include_router(sector.router, prefix="/api/sector", tags=["板块"])
app.include_router(collection.router, prefix="/api/collection", tags=["采集"])
app.include_router(backtest.router, prefix="/api/backtest", tags=["回测"])
app.include_router(news.router, prefix="/api/news", tags=["资讯"])
app.include_router(stock_list.router, prefix="/api/quote", tags=["行情"])

# 挂载 WebSocket 路由
app.include_router(websocket_router, tags=["WebSocket"])


@app.get("/health")
def health() -> dict[str, str]:
    """
    健康检查端点
    用于 Docker 容器健康检查和负载均衡探活
    """
    return {"status": "ok"}


@app.get("/")
def root() -> dict[str, str]:
    """根路径，返回服务信息"""
    return {
        "service": "AStock Data Platform",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
