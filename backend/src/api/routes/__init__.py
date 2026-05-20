from __future__ import annotations

# backend/src/api/routes/__init__.py
"""API 路由模块"""

from . import kline
from . import quote
from . import sector
from . import collection
from . import backtest
from . import news
from . import stock_list

__all__ = ["kline", "quote", "sector", "collection", "backtest", "news", "stock_list"]
