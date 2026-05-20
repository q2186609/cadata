from __future__ import annotations

from typing import Any


def ok(data: Any = None) -> dict[str, Any]:
    """Unified success response: {code: 0, data: T, message: ""}"""
    return {"code": 0, "data": data, "message": ""}
