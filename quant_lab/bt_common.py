"""공통 백테스트 엔진 (실제 시세 기반).

- 지표: EMA, RSI(Wilder), ATR(Wilder)
- 체결 가정:
    * 진입: 신호 확정 봉의 '다음 봉 시가'에 체결
    * 청산: 종가 기준 조건은 해당 봉 종가, 스탑/익절은 장중 도달가(시가가 이미 넘었으면 시가)
    * 비용: 편도(수수료+슬리피지)를 매수·매도 양쪽에 적용
- 평가: 거래횟수, 승률, 누적수익률, Buy&Hold 수익률, Profit Factor, MDD
"""
from __future__ import annotations

import json
import math
import urllib.request
from dataclasses import dataclass, field

import numpy as np
import pandas as pd


# ---------------------------------------------------------------- indicators
def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0.0)
    dn = (-d).clip(lower=0.0)
    au = up.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    ad = dn.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = au / ad.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.fillna(50.0)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h, l, c = df["High"], df["Low"], df["Close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


# ---------------------------------------------------------------- data
def fetch_binance(symbol: str, interval: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    """Binance 공개 시세(api.binance.com 과 동일 데이터의 공식 공개 미러)."""
    base = "https://data-api.binance.vision/api/v3/klines"
    rows: list[list] = []
    cur = start_ms
    while cur < end_ms:
        url = f"{base}?symbol={symbol}&interval={interval}&startTime={cur}&endTime={end_ms}&limit=1000"
        with urllib.request.urlopen(url, timeout=30) as r:
            chunk = json.load(r)
        if not chunk:
            break
        rows.extend(chunk)
        nxt = chunk[-1][0] + 1
        if nxt <= cur:
            break
        cur = nxt
        if len(chunk) < 1000:
            break
    df = pd.DataFrame(rows, columns=[
        "open_time", "Open", "High", "Low", "Close", "Volume",
        "close_time", "qav", "trades", "tb_base", "tb_quote", "ignore"])
    df = df[["open_time", "Open", "High", "Low", "Close", "Volume"]].copy()
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        df[col] = df[col].astype(float)
    df["Date"] = pd.to_datetime(df["open_time"], unit="ms", utc=True).dt.tz_convert("UTC").dt.tz_localize(None)
    df = df.set_index("Date").drop(columns=["open_time"])
    df = df[~df.index.duplicated(keep="first")].sort_index()
    return df


# ---------------------------------------------------------------- engine
@dataclass
class Config:
    cost_per_side: float          # 수수료 + 슬리피지 (편도)
    name: str = ""
    trend_col: str | None = "EMA"
    rsi_exit: float | None = 70.0
    atr_stop_mult: float | None = 2.0
    atr_tp_mult: float | None = 4.0
    exit_low_col: str | None = None


@dataclass
class Result:
    name: str
    trades: int
    win_rate: float
    cum_return: float
    bh_return: float
    profit_factor: float | None
    mdd: float
    bh_mdd: float
    avg_win: float
    avg_loss: float
    time_in_market: float
    start: str
    end: str
    bars: int
    equity: pd.Series = field(repr=False, default=None)
    bh_equity: pd.Series = field(repr=False, default=None)
    trade_list: list = field(repr=False, default_factory=list)


def backtest(df: pd.DataFrame, entries: pd.Series, cfg: Config) -> Result:
    o = df["Open"].to_numpy(float)
    h = df["High"].to_numpy(float)
    l = df["Low"].to_numpy(float)
    c = df["Close"].to_numpy(float)
    a = df["ATR"].to_numpy(float) if "ATR" in df else np.full(len(df), np.nan)
    trend = df[cfg.trend_col].to_numpy(float) if cfg.trend_col else np.full(len(df), np.nan)
    rsi_a = df["RSI"].to_numpy(float) if "RSI" in df else np.full(len(df), np.nan)
    exit_low = df[cfg.exit_low_col].to_numpy(float) if cfg.exit_low_col else np.full(len(df), np.nan)
    ent = entries.fillna(False).to_numpy(bool)

    n = len(df)
    cash = 1.0
    units = 0.0
    entry_px = 0.0
    entry_i = -1
    stop = tp = math.nan
    pending = False
    pending_atr = math.nan
    trades: list[dict] = []
    eq = np.empty(n)
    cs = cfg.cost_per_side

    for i in range(n):
        if pending and units == 0.0:
            fill = o[i] * (1 + cs)
            units = cash / fill
            cash = 0.0
            entry_px = fill
            entry_i = i
            pending = False
            if cfg.atr_stop_mult is not None and not math.isnan(pending_atr):
                stop = fill - cfg.atr_stop_mult * pending_atr
            else:
                stop = math.nan
            if cfg.atr_tp_mult is not None and not math.isnan(pending_atr):
                tp = fill + cfg.atr_tp_mult * pending_atr
            else:
                tp = math.nan

        if units > 0.0:
            out_px = math.nan
            reason = ""
            if not math.isnan(stop) and l[i] <= stop:
                out_px = min(o[i], stop)
                reason = "STOP"
            elif not math.isnan(tp) and h[i] >= tp:
                out_px = max(o[i], tp)
                reason = "TP"
            else:
                if cfg.rsi_exit is not None and rsi_a[i] >= cfg.rsi_exit:
                    out_px = c[i]
                    reason = "RSI"
                elif cfg.trend_col and not math.isnan(trend[i]) and c[i] < trend[i]:
                    out_px = c[i]
                    reason = "TREND"
                elif cfg.exit_low_col and not math.isnan(exit_low[i]) and c[i] < exit_low[i]:
                    out_px = c[i]
                    reason = "CHANNEL"
            if not math.isnan(out_px):
                fill = out_px * (1 - cs)
                cash = units * fill
                trades.append({
                    "entry_time": str(df.index[entry_i])[:16],
                    "exit_time": str(df.index[i])[:16],
                    "entry": round(entry_px, 4),
                    "exit": round(fill, 4),
                    "ret_pct": round((fill / entry_px - 1) * 100, 3),
                    "bars": i - entry_i,
                    "reason": reason,
                })
                units = 0.0
                entry_i = -1

        if units == 0.0 and not pending and ent[i] and i + 1 < n:
            pending = True
            pending_atr = a[i]

        eq[i] = cash + units * c[i]

    equity = pd.Series(eq, index=df.index)
    bh_equity = pd.Series(c / c[0], index=df.index)

    rets = np.array([t["ret_pct"] / 100 for t in trades])
    wins = rets[rets > 0]
    losses = rets[rets <= 0]
    gp = wins.sum() if len(wins) else 0.0
    gl = losses.sum() if len(losses) else 0.0
    pf = float(gp / abs(gl)) if gl != 0 else None
    held = sum(t["bars"] for t in trades)

    return Result(
        name=cfg.name,
        trades=len(trades),
        win_rate=float(len(wins) / len(trades) * 100) if trades else 0.0,
        cum_return=float(equity.iloc[-1] - 1) * 100,
        bh_return=float(bh_equity.iloc[-1] - 1) * 100,
        profit_factor=round(pf, 2) if pf is not None else None,
        mdd=float(_mdd(equity) * 100),
        bh_mdd=float(_mdd(bh_equity) * 100),
        avg_win=float(wins.mean() * 100) if len(wins) else 0.0,
        avg_loss=float(losses.mean() * 100) if len(losses) else 0.0,
        time_in_market=float(held / n * 100),
        start=str(df.index[0])[:10],
        end=str(df.index[-1])[:10],
        bars=n,
        equity=equity,
        bh_equity=bh_equity,
        trade_list=trades,
    )


def _mdd(eq: pd.Series) -> float:
    peak = eq.cummax()
    dd = eq / peak - 1
    return float(dd.min())


def portfolio_curves(results: list[Result]) -> tuple[pd.Series, pd.Series]:
    idx = results[0].equity.index
    for r in results[1:]:
        idx = idx.union(r.equity.index)
    strat = pd.concat([r.equity.reindex(idx).ffill() for r in results], axis=1).mean(axis=1)
    bh = pd.concat([r.bh_equity.reindex(idx).ffill() for r in results], axis=1).mean(axis=1)
    return strat.dropna(), bh.dropna()


def summarize(results: list[Result]) -> dict:
    return {
        "results": [
            {k: v for k, v in r.__dict__.items()
             if k not in ("equity", "bh_equity", "trade_list")}
            for r in results
        ],
        "trades": {r.name: r.trade_list for r in results},
    }
