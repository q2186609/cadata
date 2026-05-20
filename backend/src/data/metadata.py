# DuckDB metadata storage
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb

from src.config import settings

logger = logging.getLogger(__name__)


def init_duckdb() -> None:
    """Initialize DuckDB with all required tables"""
    db_path = settings.duckdb_path
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    conn = duckdb.connect(str(db_path))

    try:
        # 1. stock_info table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS stock_info (
                code VARCHAR PRIMARY KEY,
                name VARCHAR,
                industry VARCHAR,
                market VARCHAR,
                list_date DATE,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 2. sector_list table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sector_list (
                sector_id VARCHAR PRIMARY KEY,
                sector_name VARCHAR,
                sector_type VARCHAR,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 3. sector_stocks table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sector_stocks (
                sector_id VARCHAR,
                stock_code VARCHAR,
                PRIMARY KEY (sector_id, stock_code)
            )
        """)

        # 4. collection_tasks table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS collection_tasks (
                task_id VARCHAR PRIMARY KEY,
                task_name VARCHAR,
                task_type VARCHAR,
                target VARCHAR,
                data_types JSON,
                start_date DATE,
                end_date DATE,
                status VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 5. trade_calendar table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trade_calendar (
                trade_date DATE PRIMARY KEY,
                is_trading_day BOOLEAN
            )
        """)

        # 6. archive_log table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS archive_log (
                archive_id VARCHAR PRIMARY KEY,
                stock_code VARCHAR,
                data_type VARCHAR,
                archive_date DATE,
                record_count INTEGER,
                archived_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 7. data_sync_log table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS data_sync_log (
                sync_id VARCHAR PRIMARY KEY,
                source VARCHAR,
                data_type VARCHAR,
                stock_code VARCHAR,
                start_date DATE,
                end_date DATE,
                status VARCHAR,
                record_count INTEGER,
                error_message VARCHAR,
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                finished_at TIMESTAMP
            )
        """)

        # 8. strategy_configs table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS strategy_configs (
                strategy_id VARCHAR PRIMARY KEY,
                strategy_name VARCHAR,
                strategy_type VARCHAR,
                parameters JSON,
                description VARCHAR,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 9. backtest_results table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS backtest_results (
                backtest_id VARCHAR PRIMARY KEY,
                strategy_id VARCHAR,
                stock_code VARCHAR,
                start_date DATE,
                end_date DATE,
                initial_capital DOUBLE,
                final_capital DOUBLE,
                total_return DOUBLE,
                annual_return DOUBLE,
                max_drawdown DOUBLE,
                sharpe_ratio DOUBLE,
                win_rate DOUBLE,
                trade_count INTEGER,
                parameters JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 10. realtime_config table (legacy)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS realtime_config (
                config_key VARCHAR PRIMARY KEY,
                config_value JSON,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 11. news_config table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS news_config (
                id INTEGER PRIMARY KEY DEFAULT 1,
                source VARCHAR NOT NULL DEFAULT 'searxng',
                tavily_api_key VARCHAR DEFAULT '',
                searxng_url VARCHAR DEFAULT 'http://searxng:8080',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Insert default config if not exists
        conn.execute("""
            INSERT OR IGNORE INTO news_config (id, source, searxng_url)
            VALUES (1, 'searxng', 'http://searxng:8080')
        """)

        conn.commit()
        logger.info("DuckDB initialized successfully at %s", db_path)

    finally:
        conn.close()


def get_news_config() -> dict:
    """获取当前资讯搜索配置"""
    db_path = settings.duckdb_path
    conn = duckdb.connect(str(db_path))
    try:
        result = conn.execute(
            "SELECT source, tavily_api_key, searxng_url FROM news_config WHERE id = 1"
        ).fetchone()
        if result:
            return {"source": result[0], "tavily_api_key": result[1], "searxng_url": result[2]}
        return {"source": "searxng", "tavily_api_key": "", "searxng_url": "http://searxng:8080"}
    finally:
        conn.close()


def update_news_config(source: str, tavily_api_key: str = "", searxng_url: str = "http://searxng:8080") -> None:
    """更新资讯搜索配置"""
    db_path = settings.duckdb_path
    conn = duckdb.connect(str(db_path))
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO news_config (id, source, tavily_api_key, searxng_url, updated_at)
            VALUES (1, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            [source, tavily_api_key, searxng_url],
        )
    finally:
        conn.close()