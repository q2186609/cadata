# Tests for DuckDB metadata
from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pytest

from backend.src.data.metadata import init_duckdb


@pytest.fixture
def temp_db(tmp_path: Path) -> Path:
    """Create a temporary DuckDB database"""
    db_path = tmp_path / "test_metadata.duckdb"
    yield db_path
    # Cleanup
    if db_path.exists():
        db_path.unlink()


def test_init_duckdb_creates_tables(temp_db: Path) -> None:
    """Test that init_duckdb creates all required tables"""
    from backend.src.config import settings

    # Override duckdb_path temporarily
    original_duckdb_path = settings.duckdb_path
    settings.duckdb_path = temp_db

    try:
        init_duckdb()

        conn = duckdb.connect(str(temp_db))

        # Verify all required tables exist
        tables = conn.execute("SHOW TABLES").fetchall()
        table_names = [t[0] for t in tables]

        expected_tables = [
            "stock_info",
            "sector_list",
            "sector_stocks",
            "collection_tasks",
            "trade_calendar",
            "archive_log",
            "data_sync_log",
            "strategy_configs",
            "backtest_results",
        ]

        # Verify all expected tables exist
        for expected in expected_tables:
            assert expected in table_names, f"Table {expected} not found"

        assert len(table_names) >= len(expected_tables), (
            f"Expected at least {len(expected_tables)} tables, found {len(table_names)}: {table_names}"
        )

        # Verify stock_info structure
        stock_info_cols = conn.execute("DESCRIBE stock_info").fetchall()
        stock_info_column_names = [col[0] for col in stock_info_cols]
        assert "code" in stock_info_column_names
        assert "name" in stock_info_column_names
        assert "industry" in stock_info_column_names
        assert "market" in stock_info_column_names
        assert "list_date" in stock_info_column_names
        assert "updated_at" in stock_info_column_names

        # Verify primary key on stock_info
        pk_info = conn.execute(
            "SELECT COUNT(*) FROM information_schema.table_constraints "
            "WHERE table_name = 'stock_info' AND constraint_type = 'PRIMARY KEY'"
        ).fetchone()
        assert pk_info[0] == 1

        # Verify sector_stocks composite primary key
        pk_info = conn.execute(
            "SELECT COUNT(*) FROM information_schema.table_constraints "
            "WHERE table_name = 'sector_stocks' AND constraint_type = 'PRIMARY KEY'"
        ).fetchone()
        assert pk_info[0] == 1

        conn.close()

    finally:
        settings.duckdb_path = original_duckdb_path