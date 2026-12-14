"""RSI(14) <= 25 정석 전략 — 타임프레임 3종(1h/4h/1d) × 손익비 4종(R1~R4) 딥다이브 백테스트

퀀트 백테스트 랩 (2026-12-13): 같은 2년 구간에서 1시간봉·4시간봉·일봉을 각각 돌려,
승률 65% 기준 + PF·누적수익·MDD·표본 수로 12조합 종합 순위를 내고, 익절/손절 소요 시간과
실전 지표(최대 연속 손실, 자본 효율, NVDA 제외 민감도)를 보고한다.

데이터
  - 1h : quant-lab/data_4h_cache/{t}_1h.csv (yfinance 730d, auto_adjust, 09:30~15:30 ET 봉)
  - 4h : 1h를 정규장(09:30~16:00 ET)만 남기고 09:30 기준 4시간 단위 리샘플(하루 2봉)
  - 1d : yfinance 일봉(auto_adjust) 동일 구간 캐시(data_1d_cache), 1h 리샘플 일봉과 교차검증
  - 평가 구간: 세 타임프레임 공통 — 모든 TF가 RSI(14) 20봉 워밍업을 마친 뒤 ~ 2026-12-11

체결 규칙
  - 신호 봉(RSI(14) <= 25) 종가 확정 -> 다음 봉 시가 진입 (미래정보 없음)
  - 진입 즉시 TP/SL 지정, 진입 봉부터 고가/저가로 도달 판정, 같은 봉 동시 터치 시 SL 우선(보수적)
  - 시가가 이미 넘었으면 시가 체결(갭), 기간 종료 미청산은 마지막 종가(EOD)
  - 종목별 단일 포지션, 보유 중 신규 신호 무시 / 비용 왕복 0.30% (편도 0.15%)

보유 시간 (실제 달력 기준)
  - 진입 = 진입 봉 시가 시각, 청산 = 청산 봉 중간 시각(봉 길이의 1/2)으로 가정
  - 달력 시간 = 두 시각의 실제 차이(주말·야간 포함), 거래일 = 두 봉 사이에 포함된 세션 날짜 수
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
CACHE_1H = BASE / "data_4h_cache"
CACHE_1D = BASE / "data_1d_cache"
OUT_JSON = BASE / "results_mtf_rsi25.json"
OUT_PNG = BASE / "mtf_rsi25_results.png"
OUT_MD = BASE / "MTF_RSI25_RESULTS.md"

COST_PER_SIDE = 0.0015          # 왕복 0.30%
WARMUP = 20                     # RSI(14) 워밍업 봉 수 (타임프레임별)
DATA_START = "2024-01-17"       # yfinance 1h 최대 구간 시작 (1d 캐시도 동일 시작)
TZ = "America/New_York"

TICKERS = ["SPY", "QQQ", "NVDA", "AAPL", "TSLA", "QLD", "GDXU", "TQQQ", "SOXL"]
MULT = {"SPY": 1, "QQQ": 1, "NVDA": 1, "AAPL": 1, "TSLA": 1,
        "QLD": 2, "GDXU": 3, "TQQQ": 3, "SOXL": 3}
GROUP_NAME = {1: "1배", 2: "2배", 3: "3배"}

RR = {
    "R1 1:1":     {1: (0.050, 0.050), 2: (0.100, 0.100), 3: (0.150, 0.150)},
    "R2 0.67:1":  {1: (0.040, 0.060), 2: (0.080, 0.120), 3: (0.120, 0.180)},
    "R3 0.5:1":   {1: (0.035, 0.070), 2: (0.070, 0.140), 3: (0.105, 0.210)},
    "R4 1.5:1":   {1: (0.060, 0.040), 2: (0.120, 0.080), 3: (0.180, 0.120)},
}
RR_LABEL = {"R1 1:1": "R1\n1:1\n5/5",
            "R2 0.67:1": "R2\n0.67:1\n4/6",
            "R3 0.5:1": "R3\n0.50:1\n3.5/7",
            "R4 1.5:1": "R4\n1.5:1\n6/4"}
TFS = ["1h", "4h", "1d"]
TF_COLOR = {"1h": "#1f6fd0", "4h": "#e07b00", "1d": "#2e7d32"}
TF_BAR_MIN = {"1h": 60, "4h": 240, "1d": 390}   # 1d: 정규장 길이(09:30~16:00)


# ------------------------------------------------------------------ data
def load_1h(ticker: str) -> pd.DataFrame:
    p = CACHE_1H / f"{ticker}_1h.csv"
    if not p.exists():
        raise FileNotFoundError(p)
    df = pd.read_csv(p, index_col=0)
    df.index = pd.to_datetime(df.index, utc=True, format="mixed")
    df.columns = [c.strip().title() for c in df.columns]
    df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    df.index = df.index.tz_convert(TZ)
    return df[~df.index.duplicated(keep="first")].sort_index()


def to_4h(df1h: pd.DataFrame) -> pd.DataFrame:
    """정규장(09:30~16:00 ET) 봉만 남기고 장 시작(09:30) 기준 4시간 단위로 묶는다."""
    et = df1h.index
    minutes = et.hour * 60 + et.minute
    df = df1h[(minutes >= 570) & (minutes < 960)]
    et = df.index
    sess = np.array([d.date() for d in et])
    bucket = ((et.hour * 60 + et.minute) - 570) // 240
    g = df.groupby([sess, bucket], sort=True)
    out = g.agg(Open=("Open", "first"), High=("High", "max"),
                Low=("Low", "min"), Close=("Close", "last"),
                Volume=("Volume", "sum"))
    labels = df.index.to_series().groupby([sess, bucket], sort=True).first()
    out.index = pd.DatetimeIndex(list(labels))
    return out[~out.index.duplicated(keep="first")].sort_index()


def to_1d_from_1h(df1h: pd.DataFrame) -> pd.DataFrame:
    """1h -> 일봉(세션 단위). 라벨은 각 세션 09:30 ET."""
    et = df1h.index
    minutes = et.hour * 60 + et.minute
    df = df1h[(minutes >= 570) & (minutes < 960)]
    et = df.index
    sess = np.array([d.date() for d in et])
    out = df.groupby(sess, sort=True).agg(
        Open=("Open", "first"), High=("High", "max"), Low=("Low", "min"),
        Close=("Close", "last"), Volume=("Volume", "sum"))
    out.index = pd.DatetimeIndex([pd.Timestamp(d).tz_localize(TZ) + pd.Timedelta(hours=9, minutes=30)
                                  for d in out.index])
    return out.sort_index()


def load_1d(ticker: str) -> pd.DataFrame:
    """yfinance 일봉. 캐시가 없으면 내려받는다."""
    CACHE_1D.mkdir(exist_ok=True)
    p = CACHE_1D / f"{ticker}_1d.csv"
    if p.exists():
        df = pd.read_csv(p, index_col=0)
        idx = pd.to_datetime(df.index, format="mixed")
        # 일봉 인덱스는 날짜(00:00)이므로 UTC 변환하지 않고 ET 날짜로 그대로 해석 (하루 밀림 방지)
        df.index = idx.tz_convert(TZ) if idx.tz is not None else idx.tz_localize(TZ)
    else:
        import yfinance as yf
        # 1h 캐시와 같은 기준(분할 조정 O, 배당 조정 X)으로 받아 타임프레임 간 가격 기준을 통일
        raw = yf.download(ticker, start=DATA_START, end="2026-12-13", interval="1d",
                          auto_adjust=False, progress=False)
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        raw.to_csv(p)
        df = raw
        df.index = pd.to_datetime(df.index)
    df.columns = [c.strip().title() for c in df.columns]
    df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    df.index = df.index.normalize()
    # 일봉 라벨을 세션 시작(09:30 ET)으로 통일 -> 보유시간 계산이 모든 TF에서 같은 의미
    df.index = pd.DatetimeIndex([ts.normalize() + pd.Timedelta(hours=9, minutes=30)
                                 for ts in df.index])
    return df[~df.index.duplicated(keep="first")].sort_index()


def bar_minutes(df: pd.DataFrame, tf: str) -> np.ndarray:
    """각 봉의 길이(분). 같은 세션 다음 봉이 있으면 그 차이, 세션 마지막 봉은 정규장 종료까지."""
    ts = df.index
    n = len(df)
    out = np.full(n, float(TF_BAR_MIN[tf]))
    for i in range(n):
        if i + 1 < n and ts[i + 1].date() == ts[i].date():
            out[i] = (ts[i + 1] - ts[i]).total_seconds() / 60.0
        else:
            close_ts = ts[i].normalize() + pd.Timedelta(hours=16)
            out[i] = max((close_ts - ts[i]).total_seconds() / 60.0, 1.0)
    return out


# ------------------------------------------------------------------ indicators
def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0.0)
    dn = (-d).clip(lower=0.0)
    au = up.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    ad = dn.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = au / ad.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).where(ad.notna())


# ------------------------------------------------------------------ engine
def sim_aux(df: pd.DataFrame, tf: str) -> tuple[np.ndarray, np.ndarray]:
    """봉 길이(분)·세션 날짜 캐시 — 시뮬레이션 반복 호출 대비."""
    return bar_minutes(df, tf), np.array([d.date() for d in df.index])


def simulate(df: pd.DataFrame, entries: pd.Series, tp_pct: float, sl_pct: float,
             tf: str, cost_per_side: float = COST_PER_SIDE, aux=None) -> dict:
    """단일 종목·단일 손익비 시뮬레이션. 전액 단일 포지션."""
    o = df["Open"].to_numpy(float)
    h = df["High"].to_numpy(float)
    l = df["Low"].to_numpy(float)
    c = df["Close"].to_numpy(float)
    ent = entries.reindex(df.index).fillna(False).to_numpy(bool)
    bmin, dates = aux if aux is not None else sim_aux(df, tf)
    ts = df.index.to_numpy()
    n = len(df)

    cash, units, entry_px, entry_i = 1.0, 0.0, 0.0, -1
    tp = sl = math.nan
    pending = False
    trades: list[dict] = []
    eq = np.empty(n)
    eq[0] = 1.0
    bars_in_mkt = 0

    for i in range(n):
        if pending and units == 0.0 and i > 0:
            fill = o[i] * (1 + cost_per_side)
            units = cash / fill
            cash = 0.0
            entry_px, entry_i = fill, i
            tp = fill * (1 + tp_pct)
            sl = fill * (1 - sl_pct)
            pending = False

        if units > 0.0:
            bars_in_mkt += 1
            out_px, reason = math.nan, ""
            if l[i] <= sl:                    # 동시 터치 시 손절 우선(보수적)
                out_px, reason = min(o[i], sl), "SL"
            elif h[i] >= tp:
                out_px, reason = max(o[i], tp), "TP"
            if not math.isnan(out_px):
                fill = out_px * (1 - cost_per_side)
                cash = units * fill
                trades.append(_trade_row(ts, bmin, dates, entry_i, i, entry_px, fill,
                                         tp, sl, reason))
                units, entry_i = 0.0, -1

        if units == 0.0 and not pending and ent[i] and i + 1 < n:
            pending = True

        eq[i] = cash + units * c[i]

    if units > 0.0:                            # 기간 종료 미청산 -> 마지막 종가
        fill = c[-1] * (1 - cost_per_side)
        cash = units * fill
        trades.append(_trade_row(ts, bmin, dates, entry_i, n - 1, entry_px, fill,
                                 tp, sl, "EOD"))
        eq[-1] = cash

    equity = pd.Series(eq, index=df.index)
    rets = np.array([t["ret_pct"] / 100.0 for t in trades])
    wins = rets[rets > 0]
    losses = rets[rets <= 0]
    gp = float(wins.sum()) if len(wins) else 0.0
    gl = float(losses.sum()) if len(losses) else 0.0
    days = (df.index[-1] - df.index[0]).total_seconds() / 86400.0
    final = float(equity.iloc[-1])
    exposure = bars_in_mkt / n

    return {
        "trades": len(trades),
        "wins": int(len(wins)),
        "win_rate": float(len(wins) / len(trades) * 100) if trades else 0.0,
        "cum_return": (final - 1) * 100,
        "cagr": ((final ** (365.25 / days)) - 1) * 100 if days > 0 and final > 0 else 0.0,
        "profit_factor": round(gp / abs(gl), 2) if gl != 0 else None,
        "mdd": float((equity / equity.cummax() - 1).min()) * 100,
        "exposure": exposure * 100,
        "avg_ret": float(rets.mean() * 100) if len(rets) else 0.0,
        "max_consec_loss": _max_consec_loss(trades),
        "start": str(df.index[0])[:10], "end": str(df.index[-1])[:10],
        "bars": n, "days": days,
        "equity": equity,
        "trade_list": trades,
    }


def _trade_row(ts, bmin, dates, entry_i, exit_i, entry_px, exit_px, tp, sl, reason) -> dict:
    t_in = ts[entry_i]
    t_out = ts[exit_i] + pd.Timedelta(minutes=float(bmin[exit_i]) / 2.0)
    hold_h = (t_out - t_in) / pd.Timedelta(hours=1)
    span_days = int(pd.unique(dates[entry_i:exit_i + 1]).size)
    r = (exit_px / entry_px - 1) * 100
    return {
        "entry_time": str(pd.Timestamp(t_in))[:16],
        "exit_time": str(pd.Timestamp(t_out))[:16],
        "exit_bar": str(pd.Timestamp(ts[exit_i]))[:16],
        "entry": round(entry_px, 4), "exit": round(exit_px, 4),
        "ret_pct": r, "bars": int(exit_i - entry_i), "reason": reason,
        "hold_hours": float(hold_h),
        "hold_days": float(hold_h / 24.0),
        "hold_sessions": span_days,
        "tp_target": round(tp, 4) if not math.isnan(tp) else None,
        "sl_target": round(sl, 4) if not math.isnan(sl) else None,
        "entry_dt": pd.Timestamp(t_in),
    }


def _max_consec_loss(trades: list[dict]) -> int:
    best = cur = 0
    for t in trades:
        if t["ret_pct"] <= 0:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


# ------------------------------------------------------------------ stats helpers
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d * 100, (c + h) / d * 100)


def breakeven_win_rate(tp: float, sl: float, cost: float = COST_PER_SIDE) -> float:
    """TP/SL은 '비용 포함 진입가' 기준이므로 이익 = (1+tp)(1-cost)-1, 손실 = (1-sl)(1-cost)-1."""
    win = (1 + tp) * (1 - cost) - 1
    loss = (1 - sl) * (1 - cost) - 1
    return float(-loss / (win - loss) * 100)


def pooled(trades: list[dict]) -> dict:
    rets = np.array([t["ret_pct"] / 100.0 for t in trades])
    if len(rets) == 0:
        return {"trades": 0, "wins": 0, "win_rate": 0.0, "pf": None,
                "ci95": [0.0, 0.0], "expectancy_pct": 0.0,
                "avg_hold_h": 0.0}
    wins = rets[rets > 0]
    losses = rets[rets <= 0]
    gp = float(wins.sum()) if len(wins) else 0.0
    gl = float(losses.sum()) if len(losses) else 0.0
    lo, hi = wilson(int(len(wins)), int(len(rets)))
    return {
        "trades": int(len(rets)), "wins": int(len(wins)),
        "win_rate": float(len(wins) / len(rets) * 100),
        "ci95": [round(lo, 1), round(hi, 1)],
        "pf": round(gp / abs(gl), 2) if gl != 0 else None,
        "expectancy_pct": float(rets.mean() * 100),
        "avg_win": float(wins.mean() * 100) if len(wins) else 0.0,
        "avg_loss": float(losses.mean() * 100) if len(losses) else 0.0,
        "avg_hold_h": float(np.mean([t["hold_hours"] for t in trades])),
    }


def time_stats(trades: list[dict]) -> dict:
    """보유시간 통계 — 전체 / 익절 / 손절."""
    def q(sub: list[dict]) -> dict:
        if not sub:
            return {"n": 0, "mean_h": None, "median_h": None,
                    "mean_days": None, "median_days": None, "mean_sessions": None}
        hh = np.array([t["hold_hours"] for t in sub], float)
        ss = np.array([t["hold_sessions"] for t in sub], float)
        return {
            "n": int(len(hh)),
            "mean_h": round(float(hh.mean()), 2),
            "median_h": round(float(np.median(hh)), 2),
            "mean_days": round(float(hh.mean() / 24.0), 2),
            "median_days": round(float(np.median(hh) / 24.0), 2),
            "mean_sessions": round(float(ss.mean()), 2),
            "median_sessions": round(float(np.median(ss)), 2),
            "p90_h": round(float(np.percentile(hh, 90)), 2),
        }
    tp = [t for t in trades if t["reason"] == "TP"]
    sl = [t for t in trades if t["reason"] == "SL"]
    other = [t for t in trades if t["reason"] not in ("TP", "SL")]
    return {"all": q(trades), "tp": q(tp), "sl": q(sl), "other": q(other),
            "exit_mix": {"TP": len(tp), "SL": len(sl), "EOD": len(other)}}


# ------------------------------------------------------------------ main
def build_data() -> tuple[dict, dict]:
    data: dict[str, dict[str, pd.DataFrame]] = {tf: {} for tf in TFS}
    checks = {}
    for t in TICKERS:
        h1 = load_1h(t)
        d1 = load_1d(t)
        h1s = h1[(h1.index.hour * 60 + h1.index.minute >= 570) &
                 (h1.index.hour * 60 + h1.index.minute < 960)]
        d1_resampled = to_1d_from_1h(h1)
        common = d1_resampled.index.intersection(d1.index)
        assert len(common) > 200, f"{t}: 일봉 교차검증 표본 부족 {len(common)}"
        rel = (d1.loc[common, "Close"] / d1_resampled.loc[common, "Close"] - 1).abs()
        checks[t] = {"common_days": int(len(common)),
                     "median_abs_close_diff_pct": round(float(rel.median() * 100), 4),
                     "p95_abs_close_diff_pct": round(float(rel.quantile(0.95) * 100), 4)}
        assert rel.median() < 0.002, f"{t}: 일봉과 1h 리샘플 종가 불일치 {rel.median():.4f}"
        data["1h"][t] = h1s
        data["4h"][t] = to_4h(h1)
        data["1d"][t] = d1
    return data, checks


def eval_start_for(data: dict, tf: str) -> pd.Timestamp:
    """모든 종목이 WARMUP봉을 마친 뒤의 공통 시작 시각."""
    starts = []
    for t in TICKERS:
        df = data[tf][t]
        assert len(df) > WARMUP + 50, f"{tf} {t}: 봉 부족 {len(df)}"
        starts.append(df.index[WARMUP])
    return max(starts)


def prepare():
    data, checks = build_data()
    starts = {tf: eval_start_for(data, tf) for tf in TFS}
    eval_start = max(starts.values())
    # 공통 평가 구간으로 절단 (지표는 워밍업 포함 전 구간에서 계산 후 절단)
    frames: dict[str, dict[str, pd.DataFrame]] = {tf: {} for tf in TFS}
    sigs: dict[str, dict[str, pd.Series]] = {tf: {} for tf in TFS}
    aux: dict[str, dict[str, tuple]] = {tf: {} for tf in TFS}
    for tf in TFS:
        for t in TICKERS:
            df = data[tf][t]
            r14 = rsi(df["Close"], 14)
            sig = (r14 <= 25).fillna(False)
            mask = df.index >= eval_start
            frames[tf][t] = df[mask]
            sigs[tf][t] = sig[mask]
            aux[tf][t] = sim_aux(frames[tf][t], tf)
            # 신호는 워밍업 이후에만 유효
            assert sigs[tf][t].index[0] > df.index[WARMUP - 1]
    return frames, sigs, aux, {"eval_start": str(eval_start)[:16], "checks": checks,
                               "tf_natural_start": {k: str(v)[:16] for k, v in starts.items()}}


def run(frames, sigs, aux, meta):
    rows, detail, combo = [], {}, {}
    days_total = None
    for tf in TFS:
        for r_key, mults in RR.items():
            all_tr: list[dict] = []
            sym_stats = {}
            for t in TICKERS:
                df = frames[tf][t]
                tp, sl = mults[MULT[t]]
                r = simulate(df, sigs[tf][t], tp, sl, tf, aux=aux[tf][t])
                sym_stats[t] = r
                all_tr.extend(r["trade_list"])
                rows.append({
                    "tf": tf, "rr": r_key, "ticker": t, "mult": MULT[t],
                    "group": GROUP_NAME[MULT[t]],
                    "tp_pct": round(tp * 100, 2), "sl_pct": round(sl * 100, 2),
                    "trades": r["trades"], "win_rate": round(r["win_rate"], 1),
                    "cum_return": round(r["cum_return"], 2),
                    "cagr": round(r["cagr"], 2),
                    "pf": r["profit_factor"], "mdd": round(r["mdd"], 2),
                    "exposure": round(r["exposure"], 1),
                    "avg_ret": round(r["avg_ret"], 3),
                    "max_consec_loss": r["max_consec_loss"],
                    "tp_exits": sum(1 for x in r["trade_list"] if x["reason"] == "TP"),
                    "sl_exits": sum(1 for x in r["trade_list"] if x["reason"] == "SL"),
                    "eod_exits": sum(1 for x in r["trade_list"] if x["reason"] == "EOD"),
                    "signals": int(sigs[tf][t].sum()),
                    "buy_hold": round((df["Close"].iloc[-1] / df["Close"].iloc[0] - 1) * 100, 1),
                    "eval_bars": len(df),
                    "eval_days": round((df.index[-1] - df.index[0]).total_seconds() / 86400, 1),
                })
            d = frames[tf][TICKERS[0]]
            days_total = (d.index[-1] - d.index[0]).total_seconds() / 86400
            years = days_total / 365.25
            cagrs = [sym_stats[t]["cagr"] for t in TICKERS]
            expos = [sym_stats[t]["exposure"] for t in TICKERS]
            mdds = [sym_stats[t]["mdd"] for t in TICKERS]
            cums = [sym_stats[t]["cum_return"] for t in TICKERS]
            per_sym_mcl = [sym_stats[t]["max_consec_loss"] for t in TICKERS]
            # 종목 태그를 붙여 통합 거래열 작성
            all_tr_t = []
            for t in TICKERS:
                for x in sym_stats[t]["trade_list"]:
                    x2 = dict(x); x2["ticker"] = t
                    all_tr_t.append(x2)
            all_tr_t.sort(key=lambda x: x["entry_dt"])
            pl_t = pooled(all_tr_t)
            ts = time_stats(all_tr_t)
            no_nvda = pooled([x for x in all_tr_t if x["ticker"] != "NVDA"])
            cums_no_nvda = [sym_stats[t]["cum_return"] for t in TICKERS if t != "NVDA"]
            mdds_no_nvda = [sym_stats[t]["mdd"] for t in TICKERS if t != "NVDA"]
            worst = min(TICKERS, key=lambda t: sym_stats[t]["cum_return"])
            best = max(TICKERS, key=lambda t: sym_stats[t]["cum_return"])
            no_worst = pooled([x for x in all_tr_t if x["ticker"] != worst])
            cums_no_worst = [sym_stats[t]["cum_return"] for t in TICKERS if t != worst]
            mdds_no_worst = [sym_stats[t]["mdd"] for t in TICKERS if t != worst]
            tp0, sl0 = mults[1]
            key = f"{tf}|{r_key}"
            entry_dates = [x["entry_dt"] for x in all_tr_t]
            months = sorted({d.strftime("%Y-%m") for d in entry_dates})
            mid = frames[tf][TICKERS[0]].index[len(frames[tf][TICKERS[0]]) // 2]
            first = pooled([x for x in all_tr_t if x["entry_dt"] < mid])
            second = pooled([x for x in all_tr_t if x["entry_dt"] >= mid])
            combo[key] = {
                "tf": tf, "rr": r_key, "rr_label": r_key,
                "tp_pct_1x": round(tp0 * 100, 2), "sl_pct_1x": round(sl0 * 100, 2),
                "rr_ratio": round(tp0 / sl0, 2),
                "breakeven_wr": round(breakeven_win_rate(tp0, sl0), 1),
                "margin_vs_breakeven": round(pl_t["win_rate"] - breakeven_win_rate(tp0, sl0), 1),
                "total_trades": pl_t["trades"],
                "trades_per_symbol": round(pl_t["trades"] / len(TICKERS), 1),
                "trades_per_symbol_per_year": round(pl_t["trades"] / len(TICKERS) / years, 1),
                "trades_per_year": round(pl_t["trades"] / years, 1),
                "pooled_win_rate": round(pl_t["win_rate"], 1),
                "pooled_win_rate_ci95": pl_t["ci95"],
                "expectancy_pct": round(pl_t["expectancy_pct"], 3),
                "avg_win_pct": round(pl_t["avg_win"], 2),
                "avg_loss_pct": round(pl_t["avg_loss"], 2),
                "pooled_pf": pl_t["pf"],
                "avg_cum_return": round(float(np.mean(cums)), 1),
                "median_cum_return": round(float(np.median(cums)), 1),
                "beat_bh_count": int(sum(1 for t in TICKERS
                                         if sym_stats[t]["cum_return"] >
                                         (frames[tf][t]["Close"].iloc[-1] / frames[tf][t]["Close"].iloc[0] - 1) * 100)),
                "avg_mdd": round(float(np.mean(mdds)), 1),
                "worst_mdd": round(float(min(mdds)), 1),
                "avg_cagr": round(float(np.mean(cagrs)), 1),
                "avg_exposure": round(float(np.mean(expos)), 1),
                "capital_efficiency": round(float(np.mean(cagrs)) / max(float(np.mean(expos)), 1e-9), 2),
                "max_consec_loss_pooled": _max_consec_loss(all_tr_t),
                "max_consec_loss_symbol_avg": round(float(np.mean(per_sym_mcl)), 1),
                "max_consec_loss_symbol_worst": int(max(per_sym_mcl)),
                "time": ts,
                "exit_mix": ts["exit_mix"],
                "pass65": int(pl_t["win_rate"] >= 65),
                "pass65_symbols": sorted([t for t in TICKERS if sym_stats[t]["win_rate"] >= 65]),
                "pass65_symbol_count": int(sum(1 for t in TICKERS if sym_stats[t]["win_rate"] >= 65)),
                "positive_symbols": int(sum(1 for t in TICKERS if sym_stats[t]["cum_return"] > 0)),
                "best_symbol": best, "best_symbol_cum": round(sym_stats[best]["cum_return"], 1),
                "worst_symbol": worst, "worst_symbol_cum": round(sym_stats[worst]["cum_return"], 1),
                "excl_nvda": {
                    "win_rate": round(no_nvda["win_rate"], 1),
                    "pf": no_nvda["pf"],
                    "avg_cum_return": round(float(np.mean(cums_no_nvda)), 1),
                    "avg_mdd": round(float(np.mean(mdds_no_nvda)), 1),
                    "trades": no_nvda["trades"],
                },
                "excl_worst": {
                    "symbol": worst,
                    "win_rate": round(no_worst["win_rate"], 1),
                    "pf": no_worst["pf"],
                    "avg_cum_return": round(float(np.mean(cums_no_worst)), 1),
                    "avg_mdd": round(float(np.mean(mdds_no_worst)), 1),
                    "trades": no_worst["trades"],
                },
                "years": round(years, 2),
                "distinct_entry_dates": len({str(d)[:10] for d in entry_dates}),
                "distinct_entry_months": len(months),
                "entry_months": months,
                "split": {
                    "first_half": {"trades": first["trades"], "win_rate": round(first["win_rate"], 1),
                                   "pf": first["pf"]},
                    "second_half": {"trades": second["trades"], "win_rate": round(second["win_rate"], 1),
                                    "pf": second["pf"]},
                },
            }
            for t in TICKERS:
                detail[f"{key}|{t}"] = {
                    "trades": sym_stats[t]["trades"],
                    "win_rate": round(sym_stats[t]["win_rate"], 1),
                    "cum_return": round(sym_stats[t]["cum_return"], 2),
                    "cagr": round(sym_stats[t]["cagr"], 2),
                    "pf": sym_stats[t]["profit_factor"],
                    "mdd": round(sym_stats[t]["mdd"], 2),
                    "exposure": round(sym_stats[t]["exposure"], 1),
                    "max_consec_loss": sym_stats[t]["max_consec_loss"],
                    "trade_list": [{k: (str(v) if k == "entry_dt" else v) for k, v in x.items()}
                                   for x in sym_stats[t]["trade_list"]],
                }
    return rows, combo, detail


def rank(combo: dict) -> list[dict]:
    """운영 기준 종합 순위: 승률 65% 게이트 + PF·누적수익·MDD·표본 수 백분위 가중 합성."""
    keys = list(combo)
    def pr(fn, higher_better=True):
        vals = {k: fn(k) for k in keys}
        arr = np.array([vals[k] for k in keys], float)
        order = np.argsort(np.argsort(arr if higher_better else -arr))
        return {k: (order[i] / max(len(keys) - 1, 1)) * 100 for i, k in enumerate(keys)}
    p_wr = pr(lambda k: combo[k]["pooled_win_rate"])
    p_pf = pr(lambda k: combo[k]["pooled_pf"] or 0.0)
    p_cum = pr(lambda k: combo[k]["avg_cum_return"])
    p_mdd = pr(lambda k: combo[k]["avg_mdd"])          # MDD는 0에 가까울수록 좋다
    # 표본 수는 '서로 다른 진입 날짜 수'를 쓴다 (같은 날 여러 종목 진입은 독립 표본이 아님)
    p_n = pr(lambda k: math.log10(max(combo[k]["distinct_entry_dates"], 1)))
    w = {"win_rate": 0.30, "pf": 0.25, "cum": 0.20, "mdd": 0.15, "n": 0.10}
    out = []
    for k in keys:
        c = combo[k]
        raw = (w["win_rate"] * p_wr[k] + w["pf"] * p_pf[k] + w["cum"] * p_cum[k]
               + w["mdd"] * p_mdd[k] + w["n"] * p_n[k])
        gate = c["pooled_win_rate"] >= 65
        score = raw * (1.0 if gate else 0.85)
        out.append({"key": k, "tf": c["tf"], "rr": c["rr"], "raw_score": round(raw, 1),
                    "score": round(score, 1), "gate65": gate,
                    "components": {kk: round(vv[k], 1) for kk, vv in
                                   (("win_rate", p_wr), ("pf", p_pf), ("cum", p_cum),
                                    ("mdd", p_mdd), ("n", p_n))}})
    out.sort(key=lambda x: -x["score"])
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out


# ------------------------------------------------------------------ self checks
def self_checks() -> list[str]:
    """엔진·체결·보유시간·집계 단위 검증 (assert). 실패 시 예외."""
    d1 = pd.Timestamp("2025-01-06 09:30", tz=TZ)
    d2 = pd.Timestamp("2025-01-07 09:30", tz=TZ)
    hours = [0, 1, 2, 3, 4, 5, 6]
    idx = pd.DatetimeIndex([d1 + pd.Timedelta(hours=h) for h in hours] +
                           [d2, d2 + pd.Timedelta(hours=1)])
    n = len(idx)  # 9봉: 1일차 7봉(09:30~15:30), 2일차 2봉
    base = pd.DataFrame({
        "Open":  [99.0, 100.0, 100.0, 100.5, 100.3, 100.2, 100.1, 100.0, 100.5],
        "High":  [99.5, 101.0, 106.0, 101.0, 100.8, 100.6, 100.4, 101.0, 102.0],
        "Low":   [98.5, 99.0, 99.5, 100.0, 100.0, 99.9, 99.8, 99.5, 100.0],
        "Close": [99.0, 99.5, 105.5, 100.8, 100.5, 100.3, 100.2, 100.5, 101.5],
        "Volume": [1e6] * n,
    }, index=idx)
    ent = pd.Series([False, True] + [False] * (n - 2), index=idx)  # 10:30 신호 -> 11:30 시가 진입

    # 1) 진입가·익절가·비용·보유시간
    r = simulate(base, ent, 0.05, 0.05, "1h")
    assert r["trades"] == 1, r["trades"]
    tr = r["trade_list"][0]
    entry_expect = 100.0 * (1 + COST_PER_SIDE)
    assert abs(tr["entry"] - round(entry_expect, 4)) < 1e-6, tr["entry"]
    tp_expect = entry_expect * 1.05
    assert abs(tr["exit"] - round(tp_expect * (1 - COST_PER_SIDE), 4)) < 1e-6, tr["exit"]
    assert tr["reason"] == "TP" and tr["bars"] == 0, (tr["reason"], tr["bars"])
    assert abs(tr["hold_hours"] - 0.5) < 1e-9, tr["hold_hours"]   # 11:30 -> 봉중간 12:00
    assert tr["hold_sessions"] == 1
    exp_ret = ((1 + 0.05) * (1 - COST_PER_SIDE) - 1) * 100
    assert abs(tr["ret_pct"] - exp_ret) < 1e-9, (tr["ret_pct"], exp_ret)

    # 2) 한 봉 동시 터치 -> 손절 우선
    df2 = base.copy()
    df2.loc[idx[2], "High"] = 106.0
    df2.loc[idx[2], "Low"] = 94.0
    r2 = simulate(df2, ent, 0.05, 0.05, "1h")
    assert r2["trade_list"][0]["reason"] == "SL", r2["trade_list"][0]["reason"]
    sl_expect = entry_expect * 0.95 * (1 - COST_PER_SIDE)
    assert abs(r2["trade_list"][0]["exit"] - round(sl_expect, 4)) < 1e-6

    # 3) 갭: 보유 중 다음 봉이 익절/손절을 넘겨 시가로 열리면 시가 체결
    df3 = base.copy()
    df3.loc[idx[2], ["High", "Low"]] = [101.0, 99.9]          # 진입 봉: 목표 미달
    df3.loc[idx[3], ["Open", "High", "Low"]] = [108.0, 109.0, 107.5]   # 갭업 -> 시가 익절
    r3 = simulate(df3, ent, 0.05, 0.05, "1h")
    tr3 = r3["trade_list"][0]
    assert tr3["reason"] == "TP", tr3["reason"]
    assert abs(tr3["exit"] - round(108.0 * (1 - COST_PER_SIDE), 4)) < 1e-6, tr3["exit"]

    df3b = base.copy()
    df3b.loc[idx[2], ["High", "Low"]] = [101.0, 99.9]
    df3b.loc[idx[3], ["Open", "High", "Low"]] = [94.0, 95.0, 93.0]     # 갭다운 -> 시가 손절
    r3b = simulate(df3b, ent, 0.05, 0.05, "1h")
    tr3b = r3b["trade_list"][0]
    assert tr3b["reason"] == "SL", tr3b["reason"]
    assert abs(tr3b["exit"] - round(94.0 * (1 - COST_PER_SIDE), 4)) < 1e-6, tr3b["exit"]

    # 4) 자산곡선 = 전액 복리 곱
    eq_check = 1.0
    for x in r["trade_list"]:
        eq_check *= 1 + x["ret_pct"] / 100
    assert abs(r["equity"].iloc[-1] - eq_check) < 1e-12
    assert abs(r["cum_return"] - (eq_check - 1) * 100) < 1e-9

    # 5) 세션을 넘긴 보유시간: 1일차 10:30 진입 -> 2일차 09:30 봉에서 익절
    df4 = base.copy()
    df4.loc[idx[1], ["Open", "High", "Low", "Close"]] = [100.0, 100.2, 99.8, 100.0]
    df4.loc[idx[2], ["Open", "High", "Low", "Close"]] = [100.0, 100.5, 99.9, 100.2]
    df4.loc[idx[7], ["Open", "High", "Low", "Close"]] = [100.2, 104.0, 100.1, 103.5]
    ent4 = pd.Series([True] + [False] * (n - 1), index=idx)
    r4 = simulate(df4, ent4, 0.03, 0.03, "1h")
    tr4 = r4["trade_list"][0]
    assert tr4["reason"] == "TP", tr4["reason"]
    assert abs(tr4["hold_hours"] - 23.5) < 1e-6, tr4["hold_hours"]   # 10:30(1일차) -> 09:30(2일차)+30분
    assert tr4["hold_sessions"] == 2, tr4["hold_sessions"]

    # 6) 봉 길이: 세션 내부 60분, 1일차 마지막 봉(15:30) 30분, 마지막 봉 330분
    bm = bar_minutes(base, "1h")
    assert np.allclose(bm, [60, 60, 60, 60, 60, 60, 30, 60, 330]), bm
    # 4h 리샘플: 09:30~13:30(240분) / 13:30~16:00(150분)
    assert TF_BAR_MIN["4h"] == 240

    # 7) 신호가 있어도 이미 보유 중이면 새 진입 없음 (단일 포지션)
    ent_all = pd.Series([True] * n, index=idx)
    r5 = simulate(base, ent_all, 0.50, 0.50, "1h")   # TP/SL 미달 -> EOD 1건
    assert r5["trades"] == 1, r5["trades"]

    # 8) 집계: 승률·PF·CI·보유시간·연속손실
    trades = [{"ret_pct": 4.0, "reason": "TP", "hold_hours": 10.0, "hold_sessions": 2},
              {"ret_pct": -6.0, "reason": "SL", "hold_hours": 30.0, "hold_sessions": 4},
              {"ret_pct": -6.0, "reason": "SL", "hold_hours": 20.0, "hold_sessions": 3},
              {"ret_pct": 4.0, "reason": "TP", "hold_hours": 5.0, "hold_sessions": 1}]
    p = pooled(trades)
    assert p["trades"] == 4 and p["wins"] == 2
    assert abs(p["win_rate"] - 50.0) < 1e-9
    assert abs(p["pf"] - round(8.0 / 12.0, 2)) < 1e-9, p["pf"]
    lo, hi = p["ci95"]
    assert lo < 50.0 < hi
    tst = time_stats(trades)
    assert tst["tp"]["mean_h"] == 7.5 and tst["sl"]["mean_h"] == 25.0
    assert tst["tp"]["median_h"] == 7.5 and tst["sl"]["median_sessions"] == 3.5
    assert tst["exit_mix"] == {"TP": 2, "SL": 2, "EOD": 0}
    assert _max_consec_loss(trades) == 2
    assert _max_consec_loss([{"ret_pct": -1}]) == 1

    # 9) 손익분기 승률 단조성 (손익비가 좋아질수록 낮다) + 비용 포함
    assert breakeven_win_rate(0.06, 0.04) < breakeven_win_rate(0.05, 0.05) < breakeven_win_rate(0.04, 0.06) \
        < breakeven_win_rate(0.035, 0.07)
    assert breakeven_win_rate(0.05, 0.05) > 50.0   # 비용 때문에 50%보다 높다

    # 10) 순위 함수: 점수 내림차순, 1~12위 중복 없음
    dummy = {}
    for tf in TFS:
        for rr in RR:
            dummy[f"{tf}|{rr}"] = {"tf": tf, "rr": rr,
                                   "pooled_win_rate": 60.0, "pooled_pf": 1.5,
                                   "avg_cum_return": 10.0, "avg_mdd": -20.0,
                                   "total_trades": 100, "distinct_entry_dates": 20}
    rk = rank(dummy)
    assert [x["rank"] for x in rk] == list(range(1, 13))
    assert all(x["score"] >= 0 for x in rk)

    return ["진입가·익절가·비용 반영 수익률", "동일 봉 익절", "동시 터치 손절 우선", "갭 시가 체결",
            "자산곡선=복리 곱", "세션 넘김 보유시간·거래일", "봉 길이 계산",
            "단일 포지션(중복 진입 없음)", "통합 승률·PF·95%CI", "TP/SL 보유시간 통계",
            "최대 연속 손실", "손익분기 승률 단조성", "순위 1~12 중복 없음"]


# ------------------------------------------------------------------ audit
def audit_trades(frames, sigs, detail: dict) -> dict:
    """실제 데이터에 대한 전수 감사(assert): 신호→다음 봉 진입, 체결가, 청산 규칙, 보유시간."""
    checked = 0
    eps_rel = 2e-4
    for key_t, d in detail.items():
        key, t = key_t.rsplit("|", 1)
        tf, rr = key.split("|")
        df = frames[tf][t]
        tp_pct, sl_pct = RR[rr][MULT[t]]
        o = df["Open"].to_numpy(float)
        h = df["High"].to_numpy(float)
        l = df["Low"].to_numpy(float)
        pos = {str(pd.Timestamp(ix))[:16]: i for i, ix in enumerate(df.index)}
        sig = sigs[tf][t]
        for tr in d["trade_list"]:
            i = pos[tr["entry_time"]]
            assert i > 0, f"{key_t}: 진입 봉이 첫 봉"
            assert bool(sig.iloc[i - 1]), f"{key_t}: 진입 봉 직전이 신호 봉이 아님 ({tr['entry_time']})"
            # 진입가 = 해당 봉 시가 × (1+비용)
            assert abs(tr["entry"] - round(o[i] * (1 + COST_PER_SIDE), 4)) < 1e-6, \
                f"{key_t}: 진입가 불일치 {tr['entry']} vs {o[i] * (1 + COST_PER_SIDE)}"
            tp = tr["entry"] * (1 + tp_pct)
            sl = tr["entry"] * (1 - sl_pct)
            # 청산 봉의 시가/고가/저가로 청산 규칙 재현
            raw_exit = tr["exit"] / (1 - COST_PER_SIDE)
            i_out = pos[tr["exit_bar"]]
            if tr["reason"] == "TP":
                assert abs(raw_exit - max(o[i_out] if i_out != i else o[i], tp)) < max(1e-3, tp * eps_rel), \
                    f"{key_t}: TP 체결가 {raw_exit} vs {max(o[i_out], tp)}"
                assert h[i_out] >= tp * 0.999999 or o[i_out] >= tp
            elif tr["reason"] == "SL":
                assert abs(raw_exit - min(o[i_out], sl)) < max(1e-3, sl * eps_rel), \
                    f"{key_t}: SL 체결가 {raw_exit} vs {min(o[i_out], sl)}"
                assert l[i_out] <= sl * 1.000001 or o[i_out] <= sl
            else:  # EOD
                assert i_out == len(df) - 1
                assert abs(raw_exit - df["Close"].iloc[-1]) < max(1e-3, df["Close"].iloc[-1] * eps_rel)
            assert tr["hold_hours"] >= 0 and tr["hold_sessions"] >= 1
            assert tr["bars"] == i_out - i, f"{key_t}: 봉 수 불일치"
            checked += 1
    return {"trades_audited": checked,
            "rules": ["진입 봉 직전 봉이 신호 봉", "진입가 = 시가×(1+0.15%)",
                      "TP/SL 체결가 = 목표가 또는 갭 시가", "EOD = 마지막 종가",
                      "보유시간·봉 수 일치"]}


# ------------------------------------------------------------------ chart
def make_chart(combo: dict, ranking: list[dict], detail: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from quant_font import apply_korean_font
    apply_korean_font()

    keys = [f"{tf}|{rr}" for tf in TFS for rr in RR]
    fig, axes = plt.subplots(2, 3, figsize=(22.5, 13.6), dpi=120)
    fig.suptitle("RSI(14)≤25 × 타임프레임(1h/4h/1d) × 손익비 4종 — 9종목·공통 2년(2024-02~2026-12)·왕복 0.30%",
                 fontsize=21, fontweight="bold", y=0.985)

    # ---------------------------------------------------------------- ① 버블: 승률 vs PF
    ax = axes[0, 0]
    for k in keys:
        c = combo[k]
        pf = c["pooled_pf"] or 0.0
        wr = c["pooled_win_rate"]
        lo, hi = c["pooled_win_rate_ci95"]
        ax.errorbar(pf, wr, yerr=[[wr - lo], [hi - wr]], fmt="none",
                    ecolor=TF_COLOR[c["tf"]], elinewidth=1.2, capsize=3, alpha=0.55, zorder=2)
        ax.scatter(pf, wr, s=max(c["total_trades"], 12) * 7.0, color=TF_COLOR[c["tf"]],
                   alpha=0.72, edgecolor="white", linewidth=1.6, zorder=3)
        ax.annotate(f"{c['tf']} {c['rr'].split()[0]}", (pf, wr), xytext=(0, 15),
                    textcoords="offset points", ha="center", fontsize=9.2, zorder=4,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.75, pad=1.0))
    ax.axhline(65, color="#c62828", ls="--", lw=1.7)
    ax.text(0.02, 65.8, "목표 승률 65%", color="#c62828", fontsize=10.5, transform=ax.get_yaxis_transform())
    ax.axvline(1.0, color="#111", ls=":", lw=1.2)
    ax.text(1.03, 41.5, "PF 1.0 (본전)", fontsize=10, color="#111", rotation=90, va="bottom")
    ax.axhspan(65, 90, color="#2e7d32", alpha=0.05)
    ax.set_xlim(0.6, max(combo[k]["pooled_pf"] or 0 for k in keys) + 0.35)
    ax.set_ylim(41, 86)
    ax.set_xlabel("통합 Profit Factor (점 크기 = 표본 수, 세로선 = 승률 95% CI)", fontsize=11)
    ax.set_ylabel("통합 승률 (%)", fontsize=12)
    ax.set_title("① 12조합 승률 vs PF — 우상단이 정답, 점이 클수록 표본 많음", fontsize=13.5,
                 fontweight="bold", pad=14)
    ax.grid(alpha=0.25)
    handles = [plt.Line2D([], [], marker="o", ls="", color=TF_COLOR[tf], ms=9,
                          label={"1h": "1시간봉", "4h": "4시간봉", "1d": "일봉"}[tf]) for tf in TFS]
    ax.legend(handles=handles, fontsize=9.5, loc="lower right")

    # ---------------------------------------------------------------- ② 익절 소요시간 분포
    ax = axes[0, 1]
    data_box, pos, colors = [], [], []
    for j, tf in enumerate(TFS):
        for rr in RR:
            k = f"{tf}|{rr}"
            hrs = []
            for t in TICKERS:
                hrs += [tr["hold_hours"] for tr in detail[f"{k}|{t}"]["trade_list"]
                        if tr["reason"] == "TP"]
            data_box.append(hrs if hrs else [np.nan])
            pos.append(j * 5.0 + list(RR).index(rr))
            colors.append(TF_COLOR[tf])
    bp = ax.boxplot(data_box, positions=pos, widths=0.72, patch_artist=True,
                    showfliers=False, manage_ticks=False)
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c); patch.set_alpha(0.5)
    for med in bp["medians"]:
        med.set_color("#111"); med.set_linewidth(1.8)
    ax.set_yscale("log")
    ax.set_ylim(1.0, 6000)
    ax.set_xticks(pos)
    ax.set_xticklabels([f"{rr.split()[0]}" for tf in TFS for rr in RR], fontsize=9)
    for j, tf in enumerate(TFS):
        ax.text(j * 5.0 + 1.5, 0.955, {"1h": "1시간봉", "4h": "4시간봉", "1d": "일봉"}[tf],
                transform=ax.get_xaxis_transform(), ha="center", va="bottom",
                fontsize=11.5, color=TF_COLOR[tf], fontweight="bold")
    for j in range(1, 3):
        ax.axvline(j * 5.0 - 0.55, color="#bbb", lw=0.9, ls="--")
    ax.set_xlim(-0.8, 13.7)
    ax.set_ylabel("익절 도달까지 보유 시간 (시간, 로그)", fontsize=11.5)
    ax.annotate("1d 익절은 대부분 진입 당일(3.2h) — 상자가 납작한 이유",
                xy=(11.5, 3.2), xytext=(11.5, 1.25), ha="center", fontsize=8.2, color="#2e7d32",
                arrowprops=dict(arrowstyle="-", color="#2e7d32", lw=0.8))
    ax.set_title("② 익절(TP) 소요 시간 분포 — 봉·손익비별 (상자=사분위, 굵은 선=중앙값)",
                 fontsize=13.5, fontweight="bold", pad=26)
    ax.grid(axis="y", alpha=0.25, which="both")

    # ---------------------------------------------------------------- ③ 1위 전략 종목별 성과
    ax = axes[0, 2]
    top = ranking[0]["key"]
    ts_ = sorted(TICKERS, key=lambda t: detail[f"{top}|{t}"]["cum_return"], reverse=True)
    y = np.arange(len(ts_))
    cum = [detail[f"{top}|{t}"]["cum_return"] for t in ts_]
    mdd = [detail[f"{top}|{t}"]["mdd"] for t in ts_]
    wrs = [detail[f"{top}|{t}"]["win_rate"] for t in ts_]
    nts = [detail[f"{top}|{t}"]["trades"] for t in ts_]
    ax.barh(y, cum, color=["#2e7d32" if c >= 0 else "#c62828" for c in cum], alpha=0.85, height=0.6)
    ax.scatter(mdd, y, color="#111", marker="|", s=200, linewidths=2.4, label="MDD(검은 선)", zorder=4)
    lo_x = min(min(cum), min(mdd))
    hi_x = max(max(cum), 0.0)
    span = hi_x - lo_x
    lab_x = hi_x + span * 0.07
    for i, (c, w, n) in enumerate(zip(cum, wrs, nts)):
        ax.annotate(f"{c:+.1f}% · 승률 {w:.0f}% ({n}건)", xy=(lab_x, i), va="center", ha="left",
                    fontsize=9.2, color="#111")

    ax.set_yticks(y)
    ax.set_yticklabels(ts_, fontsize=10)
    ax.invert_yaxis()
    ax.axvline(0, color="#555", lw=0.9)
    ax.set_xlim(lo_x - span * 0.08, hi_x + span * 0.62)
    ax.set_xlabel("누적수익률 (%)", fontsize=11)
    ax.set_title(f"③ 1위 전략({top.replace('|', ' · ')}) 종목별 성과 & MDD — 오른쪽 = 누적수익·승률(거래수)",
                 fontsize=13.0, fontweight="bold", pad=14)
    ax.grid(axis="x", alpha=0.25)
    ax.legend(fontsize=9, loc="lower right")

    # ---------------------------------------------------------------- ④ 누적수익 vs 자본회전
    ax = axes[1, 0]
    for tf in TFS:
        xs = [combo[f"{tf}|{rr}"]["avg_exposure"] for rr in RR]
        ys = [combo[f"{tf}|{rr}"]["avg_cum_return"] for rr in RR]
        ax.scatter(xs, ys, s=[np.sqrt(combo[f"{tf}|{rr}"]["total_trades"]) * 22 for rr in RR],
                   color=TF_COLOR[tf], alpha=0.7, edgecolor="white", linewidth=1.3,
                   label={"1h": "1시간봉", "4h": "4시간봉", "1d": "일봉"}[tf], zorder=3)
        offs = {"1h": [(9, 3), (9, -12), (9, 3), (9, -12)],
                "4h": [(9, 3), (9, 3), (9, -12), (9, -12)],
                "1d": [(10, 5), (10, -11), (-9, 5), (-9, -11)]}[tf]
        for rr, xx, yy, off in zip(RR, xs, ys, offs):
            ax.annotate(rr.split()[0], (xx, yy), xytext=off, textcoords="offset points",
                        fontsize=9.5, color=TF_COLOR[tf], fontweight="bold",
                        ha="left" if off[0] > 0 else "right")
    ax.axhline(0, color="#555", lw=0.9)
    ax.set_xlabel("평균 노출 시간 비중 (%, 9종목 평균) — 자본회전", fontsize=11)
    ax.set_ylabel("평균 누적수익률 (%)", fontsize=11)
    ax.set_title("④ 누적수익 vs 자본회전 — 점 크기=√표본 수", fontsize=13.5, fontweight="bold", pad=14)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=9, title="타임프레임", loc="upper right", framealpha=0.95)
    ax.set_xlim(-2, 36)

    # ---------------------------------------------------------------- ⑤ 종합 순위
    ax = axes[1, 1]
    rk = ranking
    labels = [f"{r['rank']}. {r['tf']} · {r['rr'].replace(' ', '  ')}" for r in rk]
    scores = [r["score"] for r in rk]
    cols = [TF_COLOR[r["tf"]] if r["gate65"] else "#9e9e9e" for r in rk]
    ax.barh(range(len(rk)), scores, color=cols, alpha=0.9, height=0.66)
    for i, r in enumerate(rk):
        k = r["key"]
        ax.annotate(f"{r['score']:.0f}점  승률 {combo[k]['pooled_win_rate']:.1f}%  PF {combo[k]['pooled_pf']}  "
                    f"누적 {combo[k]['avg_cum_return']:+.1f}%  MDD {combo[k]['avg_mdd']:.0f}%",
                    xy=(scores[i], i), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=8.6)
    ax.set_yticks(range(len(rk)))
    ax.set_yticklabels(labels, fontsize=9.3)
    ax.invert_yaxis()
    ax.set_xlim(0, 178)
    ax.set_xlabel("종합 점수 (승률30·PF25·누적20·MDD15·표본10) — 회색 = 승률 65% 미달(−15%)", fontsize=10)
    ax.set_title("⑤ 종합 순위 (운영 기준: 승률 65% + PF·누적·MDD·표본)",
                 fontsize=13.5, fontweight="bold", pad=14)
    ax.grid(axis="x", alpha=0.25)

    # ---------------------------------------------------------------- ⑥ 익절 vs 손절 시간 (덤벨)
    ax = axes[1, 2]
    order = keys
    tp_med = [combo[k]["time"]["tp"]["median_h"] or np.nan for k in order]
    sl_med = [combo[k]["time"]["sl"]["median_h"] or np.nan for k in order]
    ypos = np.arange(len(order))
    for i, k in enumerate(order):
        tp, sl = tp_med[i], sl_med[i]
        ax.plot([tp, sl], [i, i], color="#9e9e9e", lw=2.2, zorder=1, solid_capstyle="round")
        ax.scatter(tp, i, color="#2e7d32", s=62, zorder=3, edgecolor="white", linewidth=1.1)
        ax.scatter(sl, i, color="#c62828", s=62, zorder=3, edgecolor="white", linewidth=1.1)
        ratio = tp / sl if (tp and sl) else np.nan
        ax.annotate(f"{ratio:.2f}", xy=(620, i), fontsize=8.6, va="center", ha="center",
                    color="#c62828" if ratio > 1 else "#2e7d32", fontweight="bold")
    ax.set_xscale("log")
    ax.set_xlim(2, 1100)
    ax.set_ylim(-0.8, len(order) - 0.2)
    ax.invert_yaxis()
    ax.set_yticks(ypos)
    ax.set_yticklabels([f"{combo[k]['tf']} {combo[k]['rr'].split()[0]}" for k in order], fontsize=9.4)
    for j in range(1, 3):
        ax.axhline(j * 4 - 0.5, color="#ddd", lw=1.0, ls="--")
    ax.set_xlabel("보유 시간 중앙값 (시간, 로그) — 오른쪽 숫자 = TP/SL 배수", fontsize=10.5)
    ax.set_title("⑥ 익절 vs 손절 도달 시간 — 오른쪽 숫자(TP/SL)가 1보다 작으면 손실을 더 오래 끈다",
                 fontsize=13.2, fontweight="bold", pad=14)
    ax.grid(axis="x", alpha=0.25, which="both")
    ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color="#2e7d32", ms=8, label="익절(TP) 중앙값"),
                       plt.Line2D([], [], marker="o", ls="", color="#c62828", ms=8, label="손절(SL) 중앙값")],
              fontsize=8.8, loc="lower right")

    fig.text(0.5, 0.010,
             "데이터: yfinance 1h(정규장 09:30~15:30 ET) 2024-01-17~2026-12-11 → 4h는 09:30 기준 리샘플, 1d는 yfinance 일봉(1h 리샘플과 종가 교차검증)  |  "
             "평가 구간: 세 타임프레임 공통 2024-02-14~2026-12-11  |  진입: 신호봉 다음 봉 시가 / 동시 터치 시 손절 우선 / 갭은 시가 / 미청산은 종가  |  비용 왕복 0.30%  |  "
             "보유시간 = 실제 달력 시간(청산 봉 중간 체결 가정)",
             ha="center", fontsize=9.0, color="#444444")
    fig.tight_layout(rect=(0, 0.028, 1, 0.955))
    fig.savefig(OUT_PNG, bbox_inches="tight", facecolor="white")
    print(f"saved chart: {OUT_PNG}")


# ------------------------------------------------------------------ report
def write_md(combo: dict, ranking: list[dict], detail: dict, meta: dict, rows: list[dict]) -> None:
    keys = [f"{tf}|{rr}" for tf in TFS for rr in RR]
    r1k = ranking[0]["key"]
    r1 = combo[r1k]
    best_wr = max(keys, key=lambda k: combo[k]["pooled_win_rate"])
    best_pf = max(keys, key=lambda k: combo[k]["pooled_pf"] or 0)
    best_cum = max(keys, key=lambda k: combo[k]["avg_cum_return"])
    best_eff = max(keys, key=lambda k: combo[k]["capital_efficiency"])
    reliable = max(keys, key=lambda k: combo[k]["pooled_win_rate_ci95"][0])
    L: list[str] = []
    a = L.append
    tfname = {"1h": "1시간봉", "4h": "4시간봉", "1d": "일봉"}

    a("# RSI(14)≤25 × 타임프레임(1h/4h/1d) × 손익비 4종 딥다이브 결과 (2026-12-13)")
    a("")
    a("퀀트 백테스트 랩 — 정석 `RSI(14) ≤ 25` 전략을 **1시간봉·4시간봉·일봉 × 손익비 4종(R1~R4) = 12조합**으로 "
      "같은 2년 구간에서 백테스트하고, 익절/손절 소요 시간과 실전 지표까지 넣어 종합 순위를 낸 결과입니다. "
      "(티스토리 글·배포 zip은 만들지 않았습니다.)")
    a("")
    a("## 1. 결론")
    a("")
    a(f"**종합 1위는 4시간봉 · R2(+4%/−6%, 0.67:1)** — 통합 승률 **{r1['pooled_win_rate']:.1f}%** "
      f"(95% CI {r1['pooled_win_rate_ci95'][0]}~{r1['pooled_win_rate_ci95'][1]}), 통합 PF **{r1['pooled_pf']}**, "
      f"평균 누적수익 **{r1['avg_cum_return']:+.1f}%**, 평균 MDD **{r1['avg_mdd']:.1f}%**, "
      f"최대 연속손실 **{r1['max_consec_loss_pooled']}연패**, 총 {r1['total_trades']}거래(진입일 {r1['distinct_entry_dates']}일).")
    a("")
    a("| 항목 | 1위 (4h·R2) 값 | 12조합 중 최고 |")
    a("|---|---|---|")
    a(f"| 통합 승률 | {r1['pooled_win_rate']:.1f}% | {combo[best_wr]['pooled_win_rate']:.1f}% ({best_wr.replace('|', ' ')}) |")
    a(f"| 통합 PF | {r1['pooled_pf']} | {combo[best_pf]['pooled_pf']} ({best_pf.replace('|', ' ')}) |")
    a(f"| 평균 누적수익 | {r1['avg_cum_return']:+.1f}% | {combo[best_cum]['avg_cum_return']:+.1f}% ({best_cum.replace('|', ' ')}) |")
    a(f"| 평균 MDD | {r1['avg_mdd']:.1f}% | {max(combo[k]['avg_mdd'] for k in keys):.1f}% "
      f"({max(keys, key=lambda k: combo[k]['avg_mdd']).replace('|', ' ')}, 가장 얕음) |")
    a(f"| 자본효율 | {r1['capital_efficiency']:.2f} | {combo[best_eff]['capital_efficiency']:.2f} ({best_eff.replace('|', ' ')}) |")
    a("")
    a("**1위인 이유** — ① 승률 72.9%가 목표 65%를 넘으면서 **손익분기 승률(61.5%)보다 11.4%p 높습니다.** "
      "R3는 승률이 더 높지만 손익분기(68.1%) 대비 여유가 9.3%p로 줄고, R1·R4는 승률 자체가 65%에 못 미칩니다. "
      "② PF 2.38로 12조합 중 최고이고, ③ MDD가 -16.0%로 1h 조합(-35~-37%)의 절반 수준이며, "
      "④ 최대 연속손실이 4연패로 1h(7~13연패)보다 훨씬 짧습니다. ⑤ 표본은 59거래·29개 진입일로 1h보다 적지만, "
      "전반 72.2%/PF 1.95 → 후반 73.9%/PF 3.28로 기간이 바뀌어도 유지됐습니다.")
    a("")
    a("> 다만 표본의 **독립성**은 1시간봉이 가장 좋습니다. 4시간봉 신호는 2년 중 11개월에만 몰려 있고(29개 진입일), "
      f"1시간봉은 35개월·{combo['1h|R3 0.5:1']['distinct_entry_dates']}개 진입일에 고르게 퍼져 있습니다. "
      f"95% CI 하한이 65%를 넘는 조합은 **{reliable.replace('|', ' ')}** 하나뿐"
      f"({combo[reliable]['pooled_win_rate_ci95'][0]}~{combo[reliable]['pooled_win_rate_ci95'][1]}%)입니다. "
      "즉 '승률 65% 이상'을 통계적으로 확신할 수 있는 건 1시간봉 R3이고, 4시간봉 R2는 성과는 가장 좋지만 표본이 적어 상한선으로 봐야 합니다.")
    a("")
    a(f"- **일봉은 사실상 판정 불가**: 2년간 RSI≤25가 4개월(2025-03·04, 2026-01, 2026-11)에서만 나와 "
      f"진입일이 10~11개뿐입니다. 전반 승률 63~80%가 후반 12~17%로 붕괴해 승률·PF를 신뢰할 수 없습니다.")
    a(f"- 승률 65% 게이트 통과: **{sum(combo[k]['pass65'] for k in keys)}/12조합** — "
      + ", ".join(f"{combo[k]['tf']} {combo[k]['rr'].split()[0]}({combo[k]['pooled_win_rate']:.1f}%)"
                  for k in keys if combo[k]["pass65"]) + ".")
    a("")
    a("## 2. 방법")
    a("")
    a("| 항목 | 내용 |")
    a("|---|---|")
    a("| 데이터 | **1h**: yfinance 730일 캐시(정규장 09:30~15:30 ET, 종목당 약 5,050봉). "
      "**4h**: 1h에서 정규장만 남기고 09:30 기준 4시간 단위 리샘플(하루 2봉). "
      "**1d**: yfinance 일봉(분할 조정·배당 미조정으로 1h와 기준 통일) |")
    eb = meta["eval_bars"]
    a(f"| 공통 평가 구간 | **{meta['eval_start']} ~ 2026-12-11** (세 타임프레임 동일, 각 TF 20봉 워밍업 이후) — 약 {r1['years']}년 / "
      f"1h {eb['1h']}봉·4h {eb['4h']}봉·1d {eb['1d']}봉 |")
    a("| 진입 | 신호 봉(RSI(14)≤25) 종가 확정 → **다음 봉 시가** 체결(미래정보 없음). 종목별 단일 포지션, 보유 중 새 신호 무시 |")
    a("| 청산 | 진입 봉부터 고가/저가로 TP/SL 도달 판정, **한 봉 동시 터치 시 SL 우선**(보수적). 시가가 이미 넘었으면 시가 체결(갭), 기간 종료 미청산은 마지막 종가 |")
    a("| 비용 | **왕복 0.30%** (편도 0.15%, 매수·매도 양쪽) |")
    a("| 레버리지 | TP/SL을 배수만큼 확대 (1배 5/5 → 2배 10/10 → 3배 15/15) |")
    a("| 보유시간 | 진입 봉 시가 ~ **청산 봉 중간**(청산 봉은 봉 중간 체결로 가정). 주말·야간 포함 실제 달력 시간 |")
    a("")
    a("| 손익비 | 1배 | 2배 | 3배 | 비율 | 손익분기 승률(비용 반영) |")
    a("|---|---|---|---|---|---|")
    for rr in RR:
        tp1, sl1 = RR[rr][1]
        a(f"| {rr} | +{tp1*100:.1f} / −{sl1*100:.1f}% | +{RR[rr][2][0]*100:.1f} / −{RR[rr][2][1]*100:.1f}% | "
          f"+{RR[rr][3][0]*100:.1f} / −{RR[rr][3][1]*100:.1f}% | {tp1/sl1:.2f}:1 | {breakeven_win_rate(tp1, sl1):.1f}% |")
    a("")
    a("> **손익분기 승률**이 진짜 기준입니다. 0.67:1·0.5:1처럼 손실 폭이 큰 구조는 승률이 기계적으로 올라가므로, "
      "65%라는 숫자만 보면 R3가 좋아 보이지만 손익분기(68.1%)를 겨우 넘는 경우가 많습니다.")
    a("")
    a("## 3. 종합 순위 (1~12위)")
    a("")
    a("| 순위 | 타임프레임 | 손익비 | 점수 | 통합 승률 [95% CI] | 통합 PF | 평균 누적 | 평균 MDD | 거래 | 65% |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for r in ranking:
        c = combo[r["key"]]
        a(f"| **{r['rank']}** | {c['tf']} | {c['rr']} | {r['score']:.0f} | "
          f"{c['pooled_win_rate']:.1f}% [{c['pooled_win_rate_ci95'][0]}~{c['pooled_win_rate_ci95'][1]}] | "
          f"{(c['pooled_pf'] or 0):.2f} | {c['avg_cum_return']:+.1f}% | {c['avg_mdd']:.1f}% | {c['total_trades']} | "
          f"{'✅' if r['gate65'] else '—'} |")
    a("")
    a("점수 = 승률 30% + PF 25% + 평균 누적수익 20% + MDD 15% + 표본 수 10%(백분위 환산, 표본은 '서로 다른 진입 날짜 수'), "
      "승률 65% 미달은 −15%.")
    a("")
    a("## 4. 조합별 상세 성과")
    a("")
    a("| TF | 손익비 | 거래 | 연 거래(9종목) | 종목당/년 | 진입일 | 발생월 | 승률 [95% CI] | 손익분기 | 여유 | PF | 거래당 기대값 | 평균 누적 | 중앙 누적 | 평균 MDD | 최악 MDD |")
    a("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k in keys:
        c = combo[k]
        a(f"| {c['tf']} | {c['rr']} | {c['total_trades']} | {c['trades_per_year']:.0f} | "
          f"{c['trades_per_symbol_per_year']:.1f} | {c['distinct_entry_dates']} | {c['distinct_entry_months']} | "
          f"{c['pooled_win_rate']:.1f}% [{c['pooled_win_rate_ci95'][0]}~{c['pooled_win_rate_ci95'][1]}] | "
          f"{c['breakeven_wr']:.1f}% | {c['margin_vs_breakeven']:+.1f}%p | {(c['pooled_pf'] or 0):.2f} | "
          f"{c['expectancy_pct']:+.2f}% | {c['avg_cum_return']:+.1f}% | {c['median_cum_return']:+.1f}% | "
          f"{c['avg_mdd']:.1f}% | {c['worst_mdd']:.1f}% |")
    a("")
    a("## 5. 소요 시간 — 실제 달력 기준 (평균 / 중앙값)")
    a("")
    a("| TF | 손익비 | 전체 | 익절(TP) | 손절(SL) | TP/SL 중앙값 비 | 익절 P90 | 청산 구성 TP/SL/EOD |")
    a("|---|---|---|---|---|---|---|---|")
    for k in keys:
        c = combo[k]; t = c["time"]
        ratio = (t["tp"]["median_h"] / t["sl"]["median_h"]) if (t["tp"]["median_h"] and t["sl"]["median_h"]) else float("nan")
        a(f"| {c['tf']} | {c['rr']} | {t['all']['mean_h']:.0f}h / {t['all']['median_h']:.0f}h "
          f"({t['all']['median_days']:.1f}일) | {t['tp']['mean_h']:.0f}h / {t['tp']['median_h']:.0f}h | "
          f"{t['sl']['mean_h']:.0f}h / {t['sl']['median_h']:.0f}h | {ratio:.2f} | {t['tp']['p90_h']:.0f}h | "
          f"{c['exit_mix']['TP']}/{c['exit_mix']['SL']}/{c['exit_mix']['EOD']} |")
    a("")
    a("| TF | 손익비 | 전체 중앙(거래일) | 익절 중앙(거래일) | 손절 중앙(거래일) |")
    a("|---|---|---|---|---|")
    for k in keys:
        t = combo[k]["time"]
        a(f"| {combo[k]['tf']} | {combo[k]['rr']} | {t['all']['median_sessions']:.0f}일 | "
          f"{t['tp']['median_sessions']:.0f}일 | {t['sl']['median_sessions']:.0f}일 |")
    a("")
    a("**읽는 법** — 'TP/SL 비'가 1보다 작으면 **손절이 익절보다 오래 걸린다**는 뜻입니다(지는 거래를 오래 끌고 이기는 거래를 빨리 끝내는 구조). "
      "1h R2·R3(0.80·0.70), 4h R3(0.59)가 여기에 해당해 위험합니다. 반대로 4h R2는 익절 97h vs 손절 70h(비 1.39)로 "
      "**이익은 천천히, 손실은 빨리** 정리되는 이상적인 형태이고, 1h R4(2.18)도 같은 방향입니다.")
    a("")
    a("## 6. 실전 지표 (연속 손실 · 자본 효율 · 종목 의존도)")
    a("")
    a("| TF | 손익비 | 최대 연속손실(통합) | 종목평균 | 최악 종목 | 노출 비중 | CAGR | **자본효율** | NVDA 제외 승률 | NVDA 제외 PF | NVDA 제외 누적 | 최악종목 제외 누적 |")
    a("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k in keys:
        c = combo[k]
        a(f"| {c['tf']} | {c['rr']} | {c['max_consec_loss_pooled']}연패 | {c['max_consec_loss_symbol_avg']} | "
          f"{c['max_consec_loss_symbol_worst']} | {c['avg_exposure']:.1f}% | {c['avg_cagr']:+.1f}% | "
          f"**{c['capital_efficiency']:.2f}** | {c['excl_nvda']['win_rate']:.1f}% | {c['excl_nvda']['pf']} | "
          f"{c['excl_nvda']['avg_cum_return']:+.1f}% | {c['excl_worst']['avg_cum_return']:+.1f}% |")
    a("")
    a("- **자본효율** = 연환산 수익률(CAGR) ÷ 노출 시간 비중. 1h는 기회가 잦아 노출이 25~32%로 크고, 1d는 0.6~0.8%로 거의 놀고 있습니다. "
      "같은 1원의 자본을 얼마나 오래 시장에 묶어두는지로 나눈 값이라, 4h·1d가 표에서 훨씬 높게 나옵니다.")
    a("- **NVDA 제외** — NVDA는 1h·4h·1d 모든 조합에서 최악 또는 차악(1d 5연패 전패)입니다. 빼도 승률·PF가 거의 그대로여서 "
      "성과가 NVDA 한 종목에 기대지 않았다는 뜻입니다(1d는 NVDA 제외 시 오히려 개선).")
    a("")
    a("## 7. 1위 전략(4h·R2) 종목별 성과")
    a("")
    a("| 종목 | 배수 | 거래 | 승률 | 누적수익 | CAGR | PF | MDD | 노출 | 최대 연속손실 |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for t in sorted(TICKERS, key=lambda t: -detail[f"{r1k}|{t}"]["cum_return"]):
        d = detail[f"{r1k}|{t}"]
        pf_txt = "∞(무패)" if d["pf"] is None else f"{d['pf']}"
        a(f"| {t} | {MULT[t]}x | {d['trades']} | {d['win_rate']:.1f}% | {d['cum_return']:+.1f}% | "
          f"{d['cagr']:+.1f}% | {pf_txt} | {d['mdd']:.1f}% | {d['exposure']:.1f}% | {d['max_consec_loss']} |")
    a("")
    a("## 8. 검증과 한계")
    a("")
    a("**단위 검증(assert) 통과 항목** — " + ", ".join(meta["self_checks"]) + ".")
    au = meta.get("audit")
    if au:
        a("")
        a(f"**전수 감사** — 실제 데이터로 돌린 거래 **{au['trades_audited']:,}건 전부**를 다시 열어 확인했습니다: "
          + ", ".join(au["rules"]) + " (모두 통과, 실패 시 스크립트가 중단됩니다).")
    a("")
    a("**데이터 교차검증** — 1h 리샘플 일봉과 yfinance 일봉의 종가 차이(중앙 절대값): "
      + ", ".join(f"{t} {v['median_abs_close_diff_pct']:.3f}%" for t, v in meta["checks"].items())
      + ". 15:30 봉 종가와 16:00 정규장 종가의 차이 수준(모두 0.2% 이내)이라 두 데이터는 같은 가격 계열입니다.")
    a("")
    a("**한계**")
    a("- 2년 단일 구간(2024-02~2026-12)입니다. 2025-04 급락·2026-11 급락이 결과를 크게 좌우합니다.")
    a("- 9종목이 서로 강하게 연동되어(QQQ·TQQQ·QLD, SOXL 등) '거래 234건'이 독립 표본 234개가 아닙니다. "
      "그래서 표에서는 진입 날짜 수를 함께 적었습니다.")
    a("- 1일봉 조합은 진입일이 10~11개뿐이고 전·후반 결과가 정반대라 승률·PF를 신뢰할 수 없습니다.")
    a("- 보유시간은 청산 봉 중간 체결을 가정해 봉 길이의 ±1/2 오차가 있습니다(1h ±30분, 4h ±2시간, 1d ±3시간).")
    a("- 분할 매수·재진입, 세금, 배당, 슬리피지 확대(급락장), 유동성은 반영하지 않았습니다.")
    a("")
    a("---")
    a("산출물: `quant-lab/backtest_mtf_rsi25.py` · `quant-lab/mtf_rsi25_results.png` · "
      "`quant-lab/results_mtf_rsi25.json` · `quant-lab/MTF_RSI25_RESULTS.md`")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"saved report: {OUT_MD}")


def main() -> None:
    checks = self_checks()
    frames, sigs, aux, meta = prepare()
    rows, combo, detail = run(frames, sigs, aux, meta)
    ranking = rank(combo)
    audit = audit_trades(frames, sigs, detail)
    # 요약 지표가 상세 거래와 일치하는지 교차 확인
    for k in combo:
        n_detail = sum(detail[f"{k}|{t}"]["trades"] for t in TICKERS)
        assert n_detail == combo[k]["total_trades"], (k, n_detail)
    print(f"전수 감사 통과: {audit['trades_audited']:,}건 거래")
    meta["self_checks"] = checks
    meta["audit"] = audit
    meta["eval_days"] = round((frames['1d']['SPY'].index[-1] - frames['1d']['SPY'].index[0]).total_seconds() / 86400, 1)
    meta["eval_bars"] = {tf: int(len(frames[tf]["SPY"])) for tf in TFS}

    # ---- 콘솔 요약
    print("== 데이터 / 평가 구간 ==")
    for tf in TFS:
        d = frames[tf]["SPY"]
        print(f"  {tf:3s} 평가봉 {len(d):5d}  {d.index[0]} ~ {d.index[-1]}")
    print(f"  공통 평가 시작 {meta['eval_start']}  ({meta['eval_days']:.0f}일)")
    print()
    print("== 12조합 (통합) ==")
    hdr = (f"{'TF':3s} {'RR':10s} {'거래':>5s} {'승률':>6s} {'CI95':>13s} {'PF':>5s} "
           f"{'기대':>6s} {'평균누적':>8s} {'MDD':>7s} {'노출':>6s} {'CAGR':>7s} {'자본효율':>7s} {'MCL':>4s}")
    print(hdr)
    for k in [f"{tf}|{rr}" for tf in TFS for rr in RR]:
        c = combo[k]
        print(f"{c['tf']:3s} {c['rr']:10s} {c['total_trades']:5d} {c['pooled_win_rate']:5.1f}% "
              f"[{c['pooled_win_rate_ci95'][0]:4.1f}~{c['pooled_win_rate_ci95'][1]:4.1f}] "
              f"{str(c['pooled_pf']):>5s} {c['expectancy_pct']:+6.2f} {c['avg_cum_return']:+7.1f}% "
              f"{c['avg_mdd']:6.1f}% {c['avg_exposure']:5.1f}% {c['avg_cagr']:+6.1f}% "
              f"{c['capital_efficiency']:6.2f} {c['max_consec_loss_pooled']:4d}")
    print()
    print("== 순위 ==")
    for r in ranking:
        c = combo[r["key"]]
        print(f"  {r['rank']:2d}위 {r['key']:12s} 점수 {r['score']:5.1f} (raw {r['raw_score']:5.1f}) "
              f"승률 {c['pooled_win_rate']:5.1f}% PF {c['pooled_pf']} 누적 {c['avg_cum_return']:+7.1f}% "
              f"MDD {c['avg_mdd']:6.1f}% n {c['total_trades']}")
    print()
    print("== 보유시간 (h) ==")
    for k in [f"{tf}|{rr}" for tf in TFS for rr in RR]:
        t = combo[k]["time"]
        print(f"  {k:12s} 전체 {t['all']['mean_h']:6.1f}/{t['all']['median_h']:5.1f}  "
              f"TP {t['tp']['mean_h']:6.1f}/{t['tp']['median_h']:5.1f}  "
              f"SL {t['sl']['mean_h']:6.1f}/{t['sl']['median_h']:5.1f}  "
              f"EOD {t['other']['n']}")

    out = {
        "meta": {**meta,
                 "cost_round_trip": COST_PER_SIDE * 2,
                 "warmup_bars": WARMUP,
                 "data_start": DATA_START,
                 "entry_rule": "RSI(14)<=25 신호봉 종가 확정 -> 다음 봉 시가, 단일 포지션",
                 "exit_rule": "진입봉부터 고가/저가 TP/SL, 동시 터치 SL 우선, 갭 시가, 미청산 종가",
                 "hold_time_rule": "진입봉 시가 ~ 청산봉 중간(봉길이/2), 달력 시간",
                 "ranking_weights": {"win_rate": 0.30, "pf": 0.25, "cum": 0.20,
                                     "mdd": 0.15, "trades": 0.10, "gate65_penalty": 0.15},
                 "rr": {k: {str(m): [round(v[0] * 100, 2), round(v[1] * 100, 2)] for m, v in d.items()}
                        for k, d in RR.items()}},
        "ranking": ranking,
        "summary": combo,
        "table": rows,
        "symbol_detail": {k: {**{x: y for x, y in v.items() if x != "trade_list"},
                              "trade_list": [{x: y for x, y in tr.items() if x != "entry_dt"}
                                             for tr in v["trade_list"]]}
                          for k, v in detail.items()},
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    make_chart(combo, ranking, detail)
    write_md(combo, ranking, detail, meta, rows)


if __name__ == "__main__":
    main()
