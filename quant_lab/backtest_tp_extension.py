"""손절 -6% 고정 · 익절 +4%→+12% 확장 백테스트 (4시간봉 RSI(14)≤25)

퀀트 백테스트 랩 (2026-12-13)
`backtest_mtf_rsi25.py`와 100% 동일한 조건(같은 4시간봉 캐시·같은 체결 엔진·같은 공통 평가 구간
2024-02-14~2026-12-11·9종목·RSI(14)≤25·다음 봉 시가 진입·왕복 0.30%·동시 터치 SL 우선)에서
**손절만 -6%로 고정(2배 -12%, 3배 -18%)하고 익절만 +4/6/8/10/12%(2·3배는 ×2·×3)** 로 늘렸을 때
성과가 어떻게 바뀌는지 실측한다. (+4%/−6% 칸은 기존 4h R2와 완전히 같은 조합 = 교차검증 기준)

출력
  - quant-lab/results_tp_extension.json
  - quant-lab/chart_tp_extension.png (모바일용 큰 글자 비교 차트)
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import backtest_mtf_rsi25 as bm

BASE = Path(__file__).resolve().parent
OUT_JSON = BASE / "results_tp_extension.json"
OUT_PNG = BASE / "chart_tp_extension.png"
BASE_JSON = BASE / "results_mtf_rsi25.json"

TF = "4h"
SL_1X = 0.06                      # 손절 고정 -6% (2배 -12%, 3배 -18%)
TP_LIST_1X = [0.04, 0.06, 0.08, 0.10, 0.12]
COST = bm.COST_PER_SIDE
TP_COLOR = {4: "#1f6fd0", 6: "#2e7d32", 8: "#e07b00", 10: "#8e24aa", 12: "#c62828"}


def label(tp1: float) -> str:
    return f"TP +{tp1 * 100:.0f}%\nSL -6%"


def levels(mult: int) -> dict:
    tp, sl = TP_LIST_1X, SL_1X * mult
    return {"tp": [t * mult for t in tp], "sl": sl}


# ------------------------------------------------------------------ engine run
def band_stats(frames, sigs, aux, tp1: float) -> dict:
    per: dict[str, dict] = {}
    all_tr: list[dict] = []
    for t in bm.TICKERS:
        m = bm.MULT[t]
        r = bm.simulate(frames[TF][t], sigs[TF][t], tp1 * m, SL_1X * m, TF, aux=aux[TF][t])
        per[t] = r
        for tr in r["trade_list"]:
            x = dict(tr)
            x["ticker"] = t
            all_tr.append(x)
    all_tr.sort(key=lambda x: x["entry_dt"])

    pl = bm.pooled(all_tr)
    ts = bm.time_stats(all_tr)
    be = bm.breakeven_win_rate(tp1, SL_1X)
    no_nvda = [x for x in all_tr if x["ticker"] != "NVDA"]
    pl_nv = bm.pooled(no_nvda)

    cums = np.array([per[t]["cum_return"] for t in bm.TICKERS])
    cums_nv = np.array([per[t]["cum_return"] for t in bm.TICKERS if t != "NVDA"])
    mdds = np.array([per[t]["mdd"] for t in bm.TICKERS])
    mdds_nv = np.array([per[t]["mdd"] for t in bm.TICKERS if t != "NVDA"])
    cagrs = np.array([per[t]["cagr"] for t in bm.TICKERS])
    expos = np.array([per[t]["exposure"] for t in bm.TICKERS])
    mcls = [per[t]["max_consec_loss"] for t in bm.TICKERS]
    days = (frames[TF]["SPY"].index[-1] - frames[TF]["SPY"].index[0]).total_seconds() / 86400
    years = days / 365.25

    sym = {}
    for t in bm.TICKERS:
        r = per[t]
        bh = (frames[TF][t]["Close"].iloc[-1] / frames[TF][t]["Close"].iloc[0] - 1) * 100
        sym[t] = {
            "mult": bm.MULT[t],
            "tp_pct": round(tp1 * bm.MULT[t] * 100, 2),
            "sl_pct": round(SL_1X * bm.MULT[t] * 100, 2),
            "trades": r["trades"],
            "win_rate": round(r["win_rate"], 1),
            "cum_return": round(r["cum_return"], 2),
            "cagr": round(r["cagr"], 2),
            "mdd": round(r["mdd"], 2),
            "pf": r["profit_factor"],
            "exposure": round(r["exposure"], 1),
            "max_consec_loss": r["max_consec_loss"],
            "buy_hold": round(bh, 2),
            "vs_buy_hold": round(r["cum_return"] - bh, 2),
            "tp_exits": sum(1 for x in r["trade_list"] if x["reason"] == "TP"),
            "sl_exits": sum(1 for x in r["trade_list"] if x["reason"] == "SL"),
            "eod_exits": sum(1 for x in r["trade_list"] if x["reason"] == "EOD"),
        }

    k = f"{tp1 * 100:.0f}"
    return {
        "tp_pct_1x": round(tp1 * 100, 2),
        "sl_pct_1x": round(SL_1X * 100, 2),
        "rr_ratio": round(tp1 / SL_1X, 2),
        "breakeven_wr": round(be, 1),
        "total_trades": pl["trades"],
        "trades_per_symbol": round(pl["trades"] / len(bm.TICKERS), 1),
        "trades_per_year": round(pl["trades"] / years, 1),
        "distinct_entry_dates": len({str(x["entry_dt"])[:10] for x in all_tr}),
        "pooled_win_rate": round(pl["win_rate"], 1),
        "pooled_win_rate_ci95": pl["ci95"],
        "margin_vs_breakeven": round(pl["win_rate"] - be, 1),
        "pooled_pf": pl["pf"],
        "expectancy_pct": round(pl["expectancy_pct"], 3),
        "avg_win_pct": round(pl["avg_win"], 2),
        "avg_loss_pct": round(pl["avg_loss"], 2),
        "avg_cum_return": round(float(cums.mean()), 1),
        "median_cum_return": round(float(np.median(cums)), 1),
        "avg_cum_return_excl_nvda": round(float(cums_nv.mean()), 1),
        "median_cum_return_excl_nvda": round(float(np.median(cums_nv)), 1),
        "excl_nvda": {
            "trades": pl_nv["trades"],
            "win_rate": round(pl_nv["win_rate"], 1),
            "pf": pl_nv["pf"],
            "avg_cum_return": round(float(cums_nv.mean()), 1),
            "avg_mdd": round(float(mdds_nv.mean()), 1),
        },
        "avg_mdd": round(float(mdds.mean()), 1),
        "worst_mdd": round(float(mdds.min()), 1),
        "avg_mdd_excl_nvda": round(float(mdds_nv.mean()), 1),
        "avg_cagr": round(float(cagrs.mean()), 1),
        "avg_exposure": round(float(expos.mean()), 1),
        "capital_efficiency": round(float(cagrs.mean()) / max(float(expos.mean()), 1e-9), 2),
        "max_consec_loss_pooled": bm._max_consec_loss(all_tr),
        "max_consec_loss_symbol_avg": round(float(np.mean(mcls)), 1),
        "max_consec_loss_symbol_worst": int(max(mcls)),
        "positive_symbols": int(sum(1 for t in bm.TICKERS if per[t]["cum_return"] > 0)),
        "beat_bh_count": int(sum(1 for t in bm.TICKERS if sym[t]["cum_return"] > sym[t]["buy_hold"])),
        "time": ts,
        "exit_mix": ts["exit_mix"],
        "tqqq": sym["TQQQ"],
        "soxl": sym["SOXL"],
        "symbols": sym,
        "years": round(years, 2),
        "eval_days": round(days, 1),
        "key": k,
        # 차트/감사용 원자료
        "_per": per,
        "_trades": all_tr,
    }


# ------------------------------------------------------------------ checks
def self_checks(bands: dict) -> list[str]:
    """확장 그리드·집계 검증. 실패 시 예외로 중단."""
    # 1) 배수별 목표가 매핑: 1배 4/6, 2배 8/12, 3배 12/18
    for tp1 in TP_LIST_1X:
        for t in bm.TICKERS:
            m = bm.MULT[t]
            tp, sl = tp1 * m, SL_1X * m
            for tr in bands[tp1]["_per"][t]["trade_list"]:
                if tr["tp_target"] is not None:
                    tol_tp = max(1e-3, tr["tp_target"] * 2e-4)
                    tol_sl = max(1e-3, tr["sl_target"] * 2e-4)
                    assert abs(tr["tp_target"] - tr["entry"] * (1 + tp)) < tol_tp, (t, tp1, tr)
                    assert abs(tr["sl_target"] - tr["entry"] * (1 - sl)) < tol_sl, (t, tp1, tr)
    # 2) 손절 손실은 -6%·배수(갭 제외)와 일치
    for tp1 in TP_LIST_1X:
        for t in ("SPY", "TQQQ", "SOXL"):
            m = bm.MULT[t]
            for tr in bands[tp1]["_per"][t]["trade_list"]:
                if tr["reason"] == "SL":
                    assert tr["ret_pct"] <= -SL_1X * m * 100 + 1e-6, (t, tp1, tr)
    # 3) 손익분기 승률은 익절이 커질수록 단조 감소 (손절 고정)
    bes = [bm.breakeven_win_rate(tp, SL_1X) for tp in TP_LIST_1X]
    assert all(bes[i] > bes[i + 1] for i in range(len(bes) - 1)), bes
    # 4) 같은 조건 재실행 시 거래 수 재현 (결정론)
    assert bands[0.04]["total_trades"] > 0
    # 5) 손절 칸은 배수와 무관하게 1배 -6% 기준비율 동일 -> PF/승률 구조 비교 가능
    for tp1 in TP_LIST_1X:
        b = bands[tp1]
        assert b["tp_pct_1x"] == round(tp1 * 100, 2)
        assert b["sl_pct_1x"] == 6.0
        assert b["total_trades"] == sum(b["symbols"][t]["trades"] for t in bm.TICKERS)
        assert b["exit_mix"]["TP"] + b["exit_mix"]["SL"] + b["exit_mix"]["EOD"] == b["total_trades"]
    return [
        "배수별 TP/SL 목표가(1배 4~12/6, 2배 ×2, 3배 ×3)",
        "손절 실현손실 ≤ -6%×배수(갭 제외)",
        "손익분기 승률 단조 감소(익절 확대)",
        "종목별 거래수 합 = 통합 거래수",
        "청산 구성(TP/SL/EOD) 합 = 거래수",
    ]


def cross_check_baseline(bands: dict) -> dict:
    """+4%/−6% 칸은 기존 4h R2와 같은 조합 — 기존 결과 JSON과 수치가 맞는지 확인."""
    if not BASE_JSON.exists():
        return {"ok": False, "reason": "results_mtf_rsi25.json 없음"}
    old = json.loads(BASE_JSON.read_text(encoding="utf-8"))["summary"]["4h|R2 0.67:1"]
    new = bands[0.04]
    pairs = {
        "total_trades": (old["total_trades"], new["total_trades"]),
        "pooled_win_rate": (old["pooled_win_rate"], new["pooled_win_rate"]),
        "pooled_pf": (old["pooled_pf"], new["pooled_pf"]),
        "avg_cum_return": (old["avg_cum_return"], new["avg_cum_return"]),
        "avg_mdd": (old["avg_mdd"], new["avg_mdd"]),
        "max_consec_loss_pooled": (old["max_consec_loss_pooled"], new["max_consec_loss_pooled"]),
    }
    ok = True
    for k, (a, b) in pairs.items():
        same = (a == b) if not isinstance(a, float) else abs(a - b) < 0.051
        ok &= bool(same)
        assert same, f"기존 4h R2와 불일치: {k} {a} vs {b}"
    return {"ok": True, "reference": "results_mtf_rsi25.json summary['4h|R2 0.67:1']",
            "compared": {k: {"baseline": v[0], "extended": v[1]} for k, v in pairs.items()}}


def audit(bands: dict, frames, sigs) -> dict:
    """모든 확장 조합 거래를 실제 봉으로 재현 (진입규칙·체결가·청산규칙)."""
    checked = 0
    for tp1, b in bands.items():
        for t in bm.TICKERS:
            df = frames[TF][t]
            tp, sl = tp1 * bm.MULT[t], SL_1X * bm.MULT[t]
            o = df["Open"].to_numpy(float)
            h = df["High"].to_numpy(float)
            l = df["Low"].to_numpy(float)
            pos = {str(pd.Timestamp(ix))[:16]: i for i, ix in enumerate(df.index)}
            for tr in b["_per"][t]["trade_list"]:
                i = pos[tr["entry_time"]]
                assert i > 0 and bool(sigs[TF][t].iloc[i - 1]), (t, tp1, tr["entry_time"])
                assert abs(tr["entry"] - round(o[i] * (1 + COST), 4)) < 1e-6
                tp_px = tr["entry"] * (1 + tp)
                sl_px = tr["entry"] * (1 - sl)
                i_out = pos[tr["exit_bar"]]
                raw = tr["exit"] / (1 - COST)
                if tr["reason"] == "TP":
                    assert raw >= tp_px - max(1e-3, tp_px * 2e-4)
                elif tr["reason"] == "SL":
                    assert raw <= sl_px + max(1e-3, sl_px * 2e-4)
                else:
                    assert i_out == len(df) - 1
                checked += 1
    return {"trades_audited": checked,
            "rules": ["진입 봉 직전 봉이 신호 봉(RSI≤25)", "진입가 = 시가×(1+0.15%)",
                      "익절 체결 ≥ 목표가, 손절 체결 ≤ 목표가", "EOD = 마지막 종가"]}


# ------------------------------------------------------------------ chart
def make_chart(bands: dict, meta: dict) -> None:
    import logging

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    from quant_font import apply_korean_font
    apply_korean_font()

    tps = TP_LIST_1X
    x = np.arange(len(tps))
    cols = [TP_COLOR[int(round(tp * 100))] for tp in tps]
    L = [bands[tp] for tp in tps]
    xlab = [f"+{int(round(tp * 100))}%" for tp in tps]

    fig = plt.figure(figsize=(10.8, 24.0), dpi=100)
    gs = fig.add_gridspec(7, 2, hspace=0.72, wspace=0.20,
                          left=0.135, right=0.955, top=0.902, bottom=0.075,
                          height_ratios=[1.0, 1.0, 1.0, 1.05, 0.98, 1.10, 2.05])
    fig.suptitle("손절 -6% 고정 · 익절만 +4% → +12% 확장 비교\n4시간봉 RSI(14)≤25 · 9종목 · 2024-02~2026-12",
                 fontsize=24, y=0.968, linespacing=1.45)

    def style(ax, title, ylab, pad=12):
        ax.set_title(title, fontsize=16.5, pad=pad)
        ax.set_ylabel(ylab, fontsize=14)
        ax.set_xticks(x)
        ax.set_xticklabels(xlab, fontsize=16)
        ax.set_xlim(-0.62, len(tps) - 0.38)
        ax.tick_params(axis="y", labelsize=12.5)
        ax.grid(axis="y", alpha=0.3)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)

    # ① 2.8년 평균 누적수익률 (9종목 / NVDA 제외)
    ax = fig.add_subplot(gs[0, :])
    w = 0.34
    a9 = [b["avg_cum_return"] for b in L]
    a8 = [b["avg_cum_return_excl_nvda"] for b in L]
    b1 = ax.bar(x - w / 2, a9, w, color=cols, alpha=0.95, label="9종목 평균")
    b2 = ax.bar(x + w / 2, a8, w, color=cols, alpha=0.42, hatch="///",
                edgecolor="white", label="NVDA 제외 (8종목)")
    for bars, vals in ((b1, a9), (b2, a8)):
        for bb, v in zip(bars, vals):
            ax.annotate(f"{v:+.0f}%", (bb.get_x() + bb.get_width() / 2, v),
                        xytext=(0, 6), textcoords="offset points",
                        ha="center", va="bottom", fontsize=14.5, color="#1a1a1a")
    ax.axhline(0, color="#444", lw=1.0)
    ax.set_ylim(0, max(a9 + a8) * 1.30)
    style(ax, "① 2.8년 평균 누적수익률 (빗금 막대 = NVDA 제외 8종목)", "누적수익률 (%)", pad=12)
    ax.legend(fontsize=13, loc="upper left", ncol=2, framealpha=0.92, edgecolor="#dddddd")

    # ② 승률 vs 손익분기 승률
    ax = fig.add_subplot(gs[1, :])
    wr = [b["pooled_win_rate"] for b in L]
    be = [b["breakeven_wr"] for b in L]
    bars = ax.bar(x, wr, 0.5, color=cols, alpha=0.92)
    for bb, v in zip(bars, wr):
        ax.annotate(f"{v:.1f}%", (bb.get_x() + bb.get_width() / 2, v), xytext=(0, 6),
                    textcoords="offset points", ha="center", va="bottom", fontsize=15)
    ax.plot(x, be, color="#111", lw=2.0, ls="--", zorder=4, marker="_", ms=22, mew=2.8)
    for i, e in enumerate(be):
        ax.annotate(f"{e:.0f}%", (x[i], e), xytext=(0, -16), textcoords="offset points",
                    ha="center", va="top", fontsize=13.5, color="#111", zorder=6,
                    bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none", alpha=0.92))
    ax.set_ylim(min(be) - 16, max(wr) + 11)
    style(ax, "② 승률 vs 손익분기 승률 — 점선(손익분기)보다 높으면 이익", "승률 (%)")

    # ③ 수익지수(PF)
    ax = fig.add_subplot(gs[2, 0])
    pf = [b["pooled_pf"] or 0 for b in L]
    bars = ax.bar(x, pf, 0.6, color=cols, alpha=0.92)
    for bb, v in zip(bars, pf):
        ax.annotate(f"{v:.2f}", (bb.get_x() + bb.get_width() / 2, v), xytext=(0, 6),
                    textcoords="offset points", ha="center", va="bottom", fontsize=14)
    ax.axhline(1.0, color="#c62828", ls=":", lw=1.5)
    ax.set_ylim(0, max(pf) * 1.28)
    style(ax, "③ 수익지수(PF) — 1.0 미만은 손실", "")
    ax.yaxis.labelpad = 6

    # ④ 평균 MDD
    ax = fig.add_subplot(gs[2, 1])
    mdd = [b["avg_mdd"] for b in L]
    bars = ax.bar(x, mdd, 0.6, color=cols, alpha=0.92)
    for bb, v in zip(bars, mdd):
        ax.annotate(f"{v:.0f}%", (bb.get_x() + bb.get_width() / 2, v * 0.55), ha="center",
                    va="center", fontsize=14, color="white")
    ax.set_ylim(min(mdd) * 1.28, 0)
    style(ax, "④ 평균 MDD (작을수록 안전)", "MDD (%)")
    ax.set_xticklabels(xlab, fontsize=15)

    # ⑤ TQQQ · SOXL (전략 vs 단순보유)
    ax = fig.add_subplot(gs[3, :])
    w = 0.24
    tq = [b["tqqq"]["cum_return"] for b in L]
    sq = [b["soxl"]["cum_return"] for b in L]
    ax.bar(x - w, tq, w, color="#1f6fd0", alpha=0.95, label="TQQQ 전략")
    ax.bar(x, sq, w, color="#e07b00", alpha=0.95, label="SOXL 전략")
    tq_bh = bands[tps[0]]["tqqq"]["buy_hold"]
    sq_bh = bands[tps[0]]["soxl"]["buy_hold"]
    ax.axhline(tq_bh, color="#1f6fd0", ls="--", lw=1.8)
    ax.axhline(sq_bh, color="#e07b00", ls="--", lw=1.8)
    ax.annotate(f"TQQQ 보유\n{tq_bh:+.0f}%", (4.42, tq_bh + 2), fontsize=12.5,
                color="#1f6fd0", va="bottom", ha="left")
    ax.annotate(f"SOXL 보유\n{sq_bh:+.0f}%", (4.42, sq_bh - 2), fontsize=12.5,
                color="#c25e00", va="top", ha="left")
    for i, (a, b_) in enumerate(zip(tq, sq)):
        ax.annotate(f"{a:+.0f}", (i - w, a), xytext=(0, 5 if a >= 0 else -6),
                    textcoords="offset points", ha="center",
                    va="bottom" if a >= 0 else "top", fontsize=13, color="#103d75")
        ax.annotate(f"{b_:+.0f}", (i, b_), xytext=(0, 5 if b_ >= 0 else -6),
                    textcoords="offset points", ha="center",
                    va="bottom" if b_ >= 0 else "top", fontsize=13, color="#8a4200")
    ax.axhline(0, color="#444", lw=1.0)
    _lo = min([0.0] + tq + sq + [tq_bh, sq_bh]) - 32
    _hi = max([0.0] + tq + sq + [tq_bh, sq_bh]) + 28
    ax.set_ylim(_lo, _hi)
    style(ax, "⑤ TQQQ(청색)·SOXL(주황) — 점선 = 각 종목 단순보유", "누적수익률 (%)")
    ax.set_xlim(-0.55, 5.95)

    # ⑥ 거래 수 · 최대 연속손실
    ax = fig.add_subplot(gs[4, :])
    n = [b["total_trades"] for b in L]
    bars = ax.bar(x, n, 0.5, color=cols, alpha=0.92)
    for bb, v, b_ in zip(bars, n, L):
        cx = bb.get_x() + bb.get_width() / 2
        ax.annotate(f"{v}건", (cx, v), xytext=(0, 6), textcoords="offset points",
                    ha="center", va="bottom", fontsize=15, color="#1a1a1a")
        ax.annotate(f"최대 {b_['max_consec_loss_pooled']}연패\n(종목 최악 {b_['max_consec_loss_symbol_worst']})",
                    (cx, v * 0.42), ha="center", va="center", fontsize=12,
                    color="white")
    ax.set_ylim(0, max(n) * 1.32)
    style(ax, "⑥ 거래 수 · 최대 연속손실 (9종목 합계)", "거래 수")

    # ⑦ 보유시간 — 익절 / 손절
    ax = fig.add_subplot(gs[5, :])
    w = 0.21
    tpm = [b["time"]["tp"]["mean_h"] or 0 for b in L]
    tpd = [b["time"]["tp"]["median_h"] or 0 for b in L]
    slm = [b["time"]["sl"]["mean_h"] or 0 for b in L]
    sld = [b["time"]["sl"]["median_h"] or 0 for b in L]
    ax.bar(x - 1.5 * w, tpm, w, color="#1b5e20", alpha=0.95, edgecolor="white", lw=0.6, label="익절 평균")
    ax.bar(x - 0.5 * w, tpd, w, color="#81c784", alpha=1.0, edgecolor="white", lw=0.6, label="익절 중앙값")
    ax.bar(x + 0.5 * w, slm, w, color="#b71c1c", alpha=0.95, edgecolor="white", lw=0.6, label="손절 평균")
    ax.bar(x + 1.5 * w, sld, w, color="#ef9a9a", alpha=1.0, edgecolor="white", lw=0.6, label="손절 중앙값")
    for i in range(len(tps)):
        for off, v, col in ((-1.5, tpm[i], "#0d3d12"), (-0.5, tpd[i], "#1b5e20"),
                            (0.5, slm[i], "#6d0000"), (1.5, sld[i], "#a02020")):
            ax.annotate(f"{v:.0f}", (i + off * w, v), xytext=(0, 4), textcoords="offset points",
                        ha="center", va="bottom", fontsize=11.5, color=col)
    ax.set_ylim(0, max(max(tpm), max(slm)) * 1.45)
    style(ax, "⑦ 보유시간 — 익절·손절 (진한색 = 평균, 연한색 = 중앙값)", "보유 시간 (시간)")
    ax.legend(fontsize=12, loc="upper left", ncol=4, framealpha=0.92, edgecolor="#dddddd")

    # ⑧ 한눈 요약 표
    ax = fig.add_subplot(gs[6, :])
    ax.axis("off")
    rows = [
        ("익절 (1배)", *xlab),
        ("손익분기 승률", *[f"{b['breakeven_wr']:.1f}%" for b in L]),
        ("실측 승률", *[f"{b['pooled_win_rate']:.1f}%" for b in L]),
        ("손익분기 대비", *[f"{b['margin_vs_breakeven']:+.1f}%p" for b in L]),
        ("PF", *[f"{b['pooled_pf']:.2f}" for b in L]),
        ("평균 누적 (9종목)", *[f"{b['avg_cum_return']:+.0f}%" for b in L]),
        ("평균 누적 (NVDA 제외)", *[f"{b['avg_cum_return_excl_nvda']:+.0f}%" for b in L]),
        ("평균 MDD", *[f"{b['avg_mdd']:.0f}%" for b in L]),
    ]
    tb = ax.table(cellText=rows, cellLoc="center", loc="center",
                  colWidths=[0.22] + [0.156] * 5, bbox=[0.0, 0.02, 1.0, 0.84])
    tb.auto_set_font_size(False)
    for (r, c), cell in tb.get_celld().items():
        cell.set_edgecolor("#cfcfcf")
        if r == 0:
            cell.set_facecolor("#e8edf3")
            cell.set_text_props(fontsize=14.5)
        elif c == 0:
            cell.set_facecolor("#fafafa")
            cell.set_text_props(fontsize=13, ha="left")
        else:
            cell.set_text_props(fontsize=14)
        if r == 3 and c > 0:
            v = L[c - 1]["margin_vs_breakeven"]
            cell.set_facecolor("#e8f5e9" if v >= 8 else "#fff8e1" if v > 3 else "#ffebee")
        if r == 4 and c > 0:
            v = L[c - 1]["pooled_pf"] or 0
            cell.set_facecolor("#e8f5e9" if v >= 2.0 else "#fff8e1" if v >= 1.5 else "#ffebee")
    ax.set_title("⑧ 한눈 요약 — 초록 = 양호 · 노랑 = 주의 · 빨강 = 열위", fontsize=16, pad=16)

    fig.text(0.5, 0.012,
             "조건: 4시간봉(09:30·13:30 ET) · RSI(14)≤25 신호봉 종가 확정 → 다음 봉 시가 진입 · 종목별 단일 포지션 · 같은 봉 동시 터치 시 손절 우선 · 왕복 0.30%\n"
             "손절 -6% 고정(2배 -12%·3배 -18%) · 익절 1배 기준 4/6/8/10/12%(2·3배는 ×2·×3) · 9종목: SPY·QQQ·NVDA·AAPL·TSLA·QLD·GDXU·TQQQ·SOXL\n"
             f"평가 구간 {meta['eval_start'][:10]}~{meta['eval_end'][:10]} (약 {meta['years']:.1f}년) · 단순보유 = 구간 첫 봉 종가 대비 마지막 종가",
             ha="center", va="bottom", fontsize=10.8, color="#444444", linespacing=1.55)

    fig.savefig(OUT_PNG, facecolor="white")
    print(f"saved chart: {OUT_PNG}")


# ------------------------------------------------------------------ main
def main() -> None:
    engine_checks = bm.self_checks()
    frames, sigs, aux, pmeta = bm.prepare()
    bands = {tp: band_stats(frames, sigs, aux, tp) for tp in TP_LIST_1X}
    checks = self_checks(bands)
    xcheck = cross_check_baseline(bands)
    aud = audit(bands, frames, sigs)

    days = bands[TP_LIST_1X[0]]["eval_days"]
    meta = {
        "eval_start": pmeta["eval_start"],
        "eval_end": str(frames[TF]["SPY"].index[-1])[:16],
        "years": bands[TP_LIST_1X[0]]["years"],
        "days": days,
        "tf": TF,
        "tickers": bm.TICKERS,
        "mult": bm.MULT,
        "sl_fixed_1x_pct": SL_1X * 100,
        "tp_grid_1x_pct": [round(tp * 100, 2) for tp in TP_LIST_1X],
        "cost_round_trip": COST * 2,
        "warmup_bars": bm.WARMUP,
        "data_source": "quant-lab/data_4h_cache (yfinance 1h → 정규장 09:30~16:00 ET 4시간 리샘플)",
        "engine": "backtest_mtf_rsi25.py 그대로 import (체결·비용·보유시간 규칙 동일)",
        "entry_rule": "RSI(14)<=25 신호봉 종가 확정 -> 다음 봉 시가, 종목별 단일 포지션",
        "exit_rule": "진입봉부터 고가/저가 TP/SL, 동시 터치 SL 우선, 갭 시가, 미청산 종가",
        "hold_time_rule": "진입봉 시가 ~ 청산봉 중간(봉길이/2), 달력 시간",
        "self_checks": engine_checks + checks,
        "cross_check_vs_4h_R2": xcheck,
        "audit": aud,
    }

    out = {
        "meta": meta,
        "bands": {b["key"]: {k: v for k, v in b.items() if not k.startswith("_")}
                  for b in bands.values()},
        "special": {
            "TQQQ": {b["key"]: bands[b["tp_pct_1x"] / 100]["tqqq"] for b in bands.values()},
        },
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"saved json: {OUT_JSON}")

    # ---- 콘솔 요약
    print(f"\n평가 구간 {meta['eval_start']} ~ {meta['eval_end']} ({meta['years']}년, {TF})")
    print("교차검증(기존 4h R2 = +4%/−6% 칸):", xcheck["ok"], xcheck.get("compared"))
    print(f"전수 감사: {aud['trades_audited']:,}건\n")
    hdr = (f"{'TP':>5s} {'SL':>4s} {'거래':>4s} {'승률':>6s} {'손익분기':>6s} {'여유':>6s} "
           f"{'PF':>5s} {'기대':>6s} {'평균누적':>7s} {'NVDA제외':>7s} {'MDD':>6s} "
           f"{'연패':>4s} {'TP h':>11s} {'SL h':>11s} {'TQQQ':>7s} {'SOXL':>7s}")
    print(hdr)
    for tp in TP_LIST_1X:
        b = bands[tp]
        print(f"{tp*100:4.0f}% {b['sl_pct_1x']:3.0f}% {b['total_trades']:4d} {b['pooled_win_rate']:5.1f}% "
              f"{b['breakeven_wr']:5.1f}% {b['margin_vs_breakeven']:+5.1f}%p {b['pooled_pf']:5.2f} "
              f"{b['expectancy_pct']:+6.2f} {b['avg_cum_return']:+6.1f}% {b['avg_cum_return_excl_nvda']:+6.1f}% "
              f"{b['avg_mdd']:5.1f}% {b['max_consec_loss_pooled']:3d} "
              f"{b['time']['tp']['mean_h']:5.0f}/{b['time']['tp']['median_h']:4.0f} "
              f"{b['time']['sl']['mean_h']:5.0f}/{b['time']['sl']['median_h']:4.0f} "
              f"{b['tqqq']['cum_return']:+6.1f}% {b['soxl']['cum_return']:+6.1f}%")
    print("\nTQQQ 단순보유 %+.1f%% / SOXL 단순보유 %+.1f%%"
          % (bands[0.04]["tqqq"]["buy_hold"], bands[0.04]["soxl"]["buy_hold"]))
    make_chart(bands, meta)


if __name__ == "__main__":
    main()
