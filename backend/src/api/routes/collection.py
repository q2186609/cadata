from __future__ import annotations

import json
import json as json_module
import logging
from datetime import datetime
from typing import Any, List, Optional

import duckdb
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.api.response import ok
from src.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


class CollectionTaskRequest(BaseModel):
    task_name: str
    task_type: str
    target: str
    data_types: List[str]
    start_date: Optional[str] = None
    end_date: Optional[str] = None


_duckdb_conn: duckdb.DuckDBPyConnection | None = None


def _get_duckdb_connection() -> duckdb.DuckDBPyConnection:
    global _duckdb_conn
    if _duckdb_conn is None:
        _duckdb_conn = duckdb.connect(str(settings.duckdb_path))
    return _duckdb_conn


@router.post("/tasks")
def create_task(task: CollectionTaskRequest) -> dict[str, Any]:
    if not task.task_name:
        raise HTTPException(status_code=400, detail="task_name is required")
    if not task.task_type:
        raise HTTPException(status_code=400, detail="task_type is required")
    if task.task_type not in ["sector", "codes", "index"]:
        raise HTTPException(status_code=400, detail="task_type must be one of: sector, codes, index")

    task_id = f"task_{datetime.now().strftime('%Y%m%d%H%M%S')}"

    try:
        conn = _get_duckdb_connection()
        conn.execute("""
            INSERT INTO collection_tasks
            (task_id, task_name, task_type, target, data_types, start_date, end_date, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active', CURRENT_TIMESTAMP)
        """, [
            task_id,
            task.task_name,
            task.task_type,
            task.target,
            json.dumps(task.data_types),
            task.start_date,
            task.end_date,
        ])
        conn.commit()
    except Exception as e:
        logger.error("Failed to create collection task: %s", e)
        raise HTTPException(status_code=500, detail=f"创建采集任务失败: {str(e)}")

    return ok({"task_id": task_id})


@router.get("/tasks")
def list_tasks() -> dict[str, Any]:
    try:
        conn = _get_duckdb_connection()
        result = conn.execute("""
            SELECT task_id, task_name, task_type, target, data_types,
                   start_date, end_date, status, created_at
            FROM collection_tasks
            ORDER BY created_at DESC
        """).fetchall()

        columns = ["task_id", "task_name", "task_type", "target", "data_types",
                   "start_date", "end_date", "status", "created_at"]
        data = []
        for row in result:
            record = dict(zip(columns, row))
            # Parse data_types from JSON string back to list
            if isinstance(record.get("data_types"), str):
                try:
                    record["data_types"] = json_module.loads(record["data_types"])
                except (json_module.JSONDecodeError, TypeError):
                    record["data_types"] = []
            if record.get("created_at"):
                record["created_at"] = record["created_at"].isoformat() if hasattr(record["created_at"], 'isoformat') else str(record["created_at"])
            if record.get("start_date"):
                record["start_date"] = str(record["start_date"])
            if record.get("end_date"):
                record["end_date"] = str(record["end_date"])
            data.append(record)
        return ok(data)
    except Exception as e:
        logger.error("Failed to list collection tasks: %s", e)
        return ok([])


@router.post("/tasks/{task_id}/execute")
def execute_task(task_id: str) -> dict[str, Any]:
    """Execute a collection task"""
    try:
        conn = _get_duckdb_connection()
        result = conn.execute(
            "SELECT * FROM collection_tasks WHERE task_id = ?", [task_id]
        ).fetchone()

        if not result:
            raise HTTPException(status_code=404, detail="任务不存在")

        columns = ["task_id", "task_name", "task_type", "target", "data_types",
                   "start_date", "end_date", "status", "created_at"]
        task = dict(zip(columns, result))

        # Parse data_types
        data_types = task.get("data_types", "[]")
        if isinstance(data_types, str):
            data_types = json_module.loads(data_types)

        # Update status to running
        conn.execute(
            "UPDATE collection_tasks SET status = 'running' WHERE task_id = ?",
            [task_id]
        )
        conn.commit()

        # Launch actual data collection (simple sync approach)
        from src.data.fetcher import DataFetcher
        fetcher = DataFetcher()

        collected = 0
        errors = []
        target_codes = [c.strip() for c in task["target"].split(",") if c.strip()]

        # Normalize dates: DuckDB DATE fields are datetime.date objects
        today = datetime.now().strftime("%Y%m%d")
        one_year_ago = (datetime.now().replace(year=datetime.now().year - 1)).strftime("%Y%m%d")
        start_date = str(task["start_date"]).replace("-", "") if task["start_date"] else one_year_ago
        end_date = str(task["end_date"]).replace("-", "") if task["end_date"] else today

        for code in target_codes:
            for dtype in data_types:
                try:
                    if dtype == "daily":
                        success = fetcher.fetch_daily(code, start_date, end_date, source="baostock")
                    elif dtype == "money_flow":
                        success = fetcher.fetch_money_flow(code)
                    elif dtype == "fundamentals":
                        success = fetcher.fetch_fundamentals(code)
                    else:
                        continue
                    if success:
                        collected += 1
                    else:
                        errors.append(f"{code}/{dtype}: no data")
                except Exception as exc:
                    errors.append(f"{code}/{dtype}: {str(exc)}")

        # Update status
        final_status = "completed" if len(errors) == 0 else "completed_with_errors"
        conn.execute(
            "UPDATE collection_tasks SET status = ? WHERE task_id = ?",
            [final_status, task_id]
        )
        conn.commit()

        return ok({
            "task_id": task_id,
            "status": final_status,
            "collected": collected,
            "errors": errors,
        })
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to execute task %s: %s", task_id, e)
        raise HTTPException(status_code=500, detail=f"执行任务失败: {str(e)}")


@router.post("/seed-stock-info")
def seed_stock_info(codes: str = "") -> dict[str, Any]:
    """Seed stock_info table with basic stock data"""
    code_list = [c.strip() for c in codes.split(",") if c.strip()] if codes else []

    if not code_list:
        # Default set
        code_list = ["000001", "600519", "600000", "601328", "601398", "000002"]

    default_names = {
        "000001": "平安银行", "600519": "贵州茅台", "600000": "浦发银行",
        "601328": "交通银行", "601398": "工商银行", "000002": "万科A",
    }

    try:
        conn = _get_duckdb_connection()
        inserted = 0
        for code in code_list:
            name = default_names.get(code, code)
            market = "SH" if code.startswith("6") else "SZ"
            try:
                conn.execute("""
                    INSERT OR IGNORE INTO stock_info (code, name, market)
                    VALUES (?, ?, ?)
                """, [code, name, market])
                inserted += 1
            except Exception:
                pass
        conn.commit()
        return ok({"inserted": inserted, "codes": code_list})
    except Exception as e:
        logger.error("Failed to seed stock info: %s", e)
        raise HTTPException(status_code=500, detail=f"Seeding failed: {str(e)}")


@router.post("/minute")
def fetch_minute(
    codes: str = "",
    freq: str = "5",
) -> dict[str, Any]:
    """On-demand fetch minute K-line data for specified stocks."""
    code_list = [c.strip() for c in codes.split(",") if c.strip()]
    if not code_list:
        return ok({"message": "no codes provided", "collected": 0})

    from src.data.fetcher import DataFetcher
    fetcher = DataFetcher()
    today = datetime.now().strftime("%Y%m%d")

    results = []
    for code in code_list:
        try:
            ok_result = fetcher.fetch_minute(code, today, today, freq=freq)
            results.append({"code": code, "success": ok_result})
        except Exception as e:
            results.append({"code": code, "success": False, "error": str(e)})

    success_count = sum(1 for r in results if r.get("success"))
    return ok({"collected": success_count, "total": len(code_list), "results": results})


@router.get("/minute/status")
def minute_status() -> dict[str, Any]:
    """Get minute data collection status."""
    from src.data.fetcher import DataFetcher
    fetcher = DataFetcher()

    # Get health of minute-capable sources
    health = fetcher.get_source_health()

    # Get latest sync log for minute data
    try:
        conn = _get_duckdb_connection()
        result = conn.execute("""
            SELECT sync_id, source, stock_code, status, record_count, finished_at
            FROM data_sync_log
            WHERE data_type = 'minute_5'
            ORDER BY finished_at DESC
            LIMIT 10
        """).fetchall()
        recent = []
        for row in result:
            recent.append({
                "sync_id": row[0],
                "source": row[1],
                "stocks": row[2],
                "status": row[3],
                "count": row[4],
                "finished_at": row[5].isoformat() if row[5] and hasattr(row[5], "isoformat") else str(row[5]),
            })
    except Exception:
        recent = []

    return ok({
        "sources": health,
        "recent_syncs": recent,
    })
