"""内置回测策略"""
from __future__ import annotations

import pandas as pd
from src.data.storage import ParquetStorage


def dual_ma_strategy(
    date: str,
    positions: dict,
    prices: dict,
    params: dict,
) -> dict:
    """
    双均线策略：金叉买入，死叉卖出

    params:
        fast_ma: 快速均线周期（默认5）
        slow_ma: 慢速均线周期（默认20）
        codes: 股票代码列表
    """
    fast_ma = params.get("fast_ma", 5)
    slow_ma = params.get("slow_ma", 20)
    codes = params.get("codes", [])

    storage = ParquetStorage()
    buy_signals = []
    sell_signals = []

    for code in codes:
        if code not in prices:
            continue

        df = storage.read(code=code, data_type="daily", start_date=None, end_date=date)
        if df.empty or len(df) < slow_ma:
            continue

        df = df.sort_values("date")
        close_col = "close" if "close" in df.columns else "settlement"
        df["ma_fast"] = df[close_col].rolling(window=fast_ma).mean()
        df["ma_slow"] = df[close_col].rolling(window=slow_ma).mean()

        last_row = df.iloc[-1]
        prev_row = df.iloc[-2] if len(df) >= 2 else None

        if pd.isna(last_row["ma_fast"]) or pd.isna(last_row["ma_slow"]):
            continue
        if prev_row is None or pd.isna(prev_row["ma_fast"]) or pd.isna(prev_row["ma_slow"]):
            continue

        current_price = prices[code]

        # 金叉买入
        if prev_row["ma_fast"] <= prev_row["ma_slow"] and last_row["ma_fast"] > last_row["ma_slow"]:
            if code not in positions or positions[code]["shares"] == 0:
                shares = int(30000 / current_price / 100) * 100
                if shares >= 100:
                    buy_signals.append({"code": code, "shares": shares})

        # 死叉卖出
        if prev_row["ma_fast"] >= prev_row["ma_slow"] and last_row["ma_fast"] < last_row["ma_slow"]:
            if code in positions and positions[code]["shares"] > 0:
                sell_signals.append({"code": code, "shares": positions[code]["shares"]})

    return {"buy": buy_signals, "sell": sell_signals}


def rsi_strategy(
    date: str,
    positions: dict,
    prices: dict,
    params: dict,
) -> dict:
    """
    RSI策略：RSI低于超卖线买入，高于超买线卖出

    params:
        period: RSI周期（默认14）
        oversold: 超卖线（默认30）
        overbought: 超买线（默认70）
        codes: 股票代码列表
    """
    period = params.get("period", 14)
    oversold = params.get("oversold", 30)
    overbought = params.get("overbought", 70)
    codes = params.get("codes", [])

    storage = ParquetStorage()
    buy_signals = []
    sell_signals = []

    for code in codes:
        if code not in prices:
            continue

        df = storage.read(code=code, data_type="daily", start_date=None, end_date=date)
        if df.empty or len(df) < period + 1:
            continue

        df = df.sort_values("date")
        close_col = "close" if "close" in df.columns else "settlement"
        delta = df[close_col].diff()

        gain = delta.where(delta > 0, 0.0)
        loss = (-delta).where(delta < 0, 0.0)

        avg_gain = gain.rolling(window=period).mean()
        avg_loss = loss.rolling(window=period).mean()

        rs = avg_gain / avg_loss.replace(0, float("inf"))
        rsi = 100.0 - (100.0 / (1.0 + rs))

        last_rsi = rsi.iloc[-1]
        if pd.isna(last_rsi):
            continue

        current_price = prices[code]

        # 超卖买入
        if last_rsi < oversold:
            if code not in positions or positions[code]["shares"] == 0:
                shares = int(30000 / current_price / 100) * 100
                if shares >= 100:
                    buy_signals.append({"code": code, "shares": shares})

        # 超买卖出
        if last_rsi > overbought:
            if code in positions and positions[code]["shares"] > 0:
                sell_signals.append({"code": code, "shares": positions[code]["shares"]})

    return {"buy": buy_signals, "sell": sell_signals}


def macd_strategy(
    date: str,
    positions: dict,
    prices: dict,
    params: dict,
) -> dict:
    """
    MACD策略：MACD线上穿信号线买入，下穿卖出

    params:
        fast: 快线周期（默认12）
        slow: 慢线周期（默认26）
        signal: 信号线周期（默认9）
        codes: 股票代码列表
    """
    fast_period = params.get("fast", 12)
    slow_period = params.get("slow", 26)
    signal_period = params.get("signal", 9)
    codes = params.get("codes", [])

    storage = ParquetStorage()
    buy_signals = []
    sell_signals = []

    for code in codes:
        if code not in prices:
            continue

        df = storage.read(code=code, data_type="daily", start_date=None, end_date=date)
        if df.empty or len(df) < slow_period + signal_period:
            continue

        df = df.sort_values("date")
        close_col = "close" if "close" in df.columns else "settlement"
        close = df[close_col]

        ema_fast = close.ewm(span=fast_period, adjust=False).mean()
        ema_slow = close.ewm(span=slow_period, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal_period, adjust=False).mean()

        last_macd = macd_line.iloc[-1]
        last_signal = signal_line.iloc[-1]
        prev_macd = macd_line.iloc[-2] if len(macd_line) >= 2 else None
        prev_signal = signal_line.iloc[-2] if len(signal_line) >= 2 else None

        if prev_macd is None or pd.isna(last_macd) or pd.isna(last_signal):
            continue
        if pd.isna(prev_macd) or pd.isna(prev_signal):
            continue

        current_price = prices[code]

        # MACD上穿信号线（金叉）
        if prev_macd <= prev_signal and last_macd > last_signal:
            if code not in positions or positions[code]["shares"] == 0:
                shares = int(30000 / current_price / 100) * 100
                if shares >= 100:
                    buy_signals.append({"code": code, "shares": shares})

        # MACD下穿信号线（死叉）
        if prev_macd >= prev_signal and last_macd < last_signal:
            if code in positions and positions[code]["shares"] > 0:
                sell_signals.append({"code": code, "shares": positions[code]["shares"]})

    return {"buy": buy_signals, "sell": sell_signals}


def buy_and_hold_strategy(
    date: str,
    positions: dict,
    prices: dict,
    params: dict,
) -> dict:
    """
    买入持有策略：第一天等权买入所有股票，持有到期

    params:
        initial_cash: 初始资金（用于等权计算）
        codes: 股票代码列表
    """
    codes = params.get("codes", [])
    initial_cash = params.get("initial_cash", 100000)

    # 如果已有持仓，不再买入
    if len(positions) > 0:
        return {"buy": [], "sell": []}

    buy_signals = []
    per_stock_cash = initial_cash / len(codes) if codes else 0

    for code in codes:
        if code in prices and prices[code] > 0:
            shares = int(per_stock_cash / prices[code] / 100) * 100
            if shares >= 100:
                buy_signals.append({"code": code, "shares": shares})

    return {"buy": buy_signals, "sell": []}
