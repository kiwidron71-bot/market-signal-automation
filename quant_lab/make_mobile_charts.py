"""모바일용 큰 차트 2장 생성 (글 /3 전용)

- chart_mobile_1_compare.png : 타임프레임(1h/4h/1d) × 익절/손절 4조합 승률(65% 기준선) + PF
- chart_mobile_2_tickers.png : 1위 전략(4h · RSI≤25 · +4%/-6%) 종목별 전략 수익률 vs 단순보유

모바일 폭(≈370 CSS px)에서 글자가 크게 읽히도록 4인치 폭 · 큰 글씨로 그린다.
개인정보 없음. 데이터: quant-lab/results_mtf_rsi25.json (요약·table 그대로 사용)
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from quant_font import apply_korean_font

BASE = Path(__file__).resolve().parent
apply_korean_font()

d = json.load(open(BASE / "results_mtf_rsi25.json"))
S = d["summary"]

TF_ORDER = ["1h", "4h", "1d"]
TF_LABEL = {"1h": "1시간봉", "4h": "4시간봉", "1d": "일봉"}
TF_COLOR = {"1h": "#7f8fa6", "4h": "#e07b00", "1d": "#2e7d32"}
RR_ORDER = ["R1 1:1", "R2 0.67:1", "R3 0.5:1", "R4 1.5:1"]
RR_LABEL = ["+5 / -5", "+4 / -6", "+3.5 / -7", "+6 / -4"]  # 1배 기준 익절/손절 %

# ---------------------------------------------------------------- chart 1
win = {tf: [S[f"{tf}|{rr}"]["pooled_win_rate"] for rr in RR_ORDER] for tf in TF_ORDER}
pf = {tf: [S[f"{tf}|{rr}"]["pooled_pf"] for rr in RR_ORDER] for tf in TF_ORDER}
be = {rr: S[f"4h|{rr}"]["breakeven_wr"] for rr in RR_ORDER}

fig, (ax1, ax2) = plt.subplots(
    2, 1, figsize=(4.3, 6.4), dpi=200,
    gridspec_kw={"height_ratios": [1.15, 1], "hspace": 0.42},
)
fig.subplots_adjust(left=0.14, right=0.985, top=0.90, bottom=0.085)

x = range(len(RR_ORDER))
w = 0.26
for i, tf in enumerate(TF_ORDER):
    xs = [v + (i - 1) * w for v in x]
    bars = ax1.bar(xs, win[tf], width=w * 0.92, color=TF_COLOR[tf],
                   label=TF_LABEL[tf], zorder=3)
    for b, v in zip(bars, win[tf]):
        ax1.text(b.get_x() + b.get_width() / 2, v + 1.2, f"{v:.0f}",
                 ha="center", va="bottom", fontsize=10.5,
                 fontweight="bold", color="#222222", zorder=4,
                 bbox=dict(fc="white", ec="none", alpha=1.0, pad=1.2))

ax1.axhline(65, color="#c62828", lw=1.8, ls=(0, (4, 2)), zorder=2)
ax1.text(-0.44, 65.6, "목표 65%", color="#c62828", fontsize=10,
         fontweight="bold", ha="left", va="bottom",
         bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.8))
ax1.set_ylim(35, 88)
ax1.set_xlim(-0.5, 3.5)
ax1.set_xticks(list(x))
ax1.set_xticklabels(RR_LABEL, fontsize=12, fontweight="bold")
ax1.set_xlabel("익절 / 손절 (%, 1배 기준)", fontsize=11.5, labelpad=2)
ax1.set_ylabel("승률 (%)", fontsize=11.5)
ax1.tick_params(axis="y", labelsize=10.5)
ax1.set_title("① 조합별 승률 — 65% 넘으면 안정권", fontsize=13.5,
              fontweight="bold", pad=8, loc="left")
ax1.grid(axis="y", color="#dddddd", lw=0.8, zorder=0)
for s in ("top", "right"):
    ax1.spines[s].set_visible(False)
ax1.legend(fontsize=10.5, loc="upper left", ncol=3, frameon=False,
           handlelength=1.2, columnspacing=0.9, borderaxespad=0.1)

for i, tf in enumerate(TF_ORDER):
    xs = [v + (i - 1) * w for v in x]
    bars = ax2.bar(xs, pf[tf], width=w * 0.92, color=TF_COLOR[tf], zorder=3)
    for b, v in zip(bars, pf[tf]):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.05, f"{v:.2f}",
                 ha="center", va="bottom", fontsize=10.5,
                 fontweight="bold", color="#222222", zorder=4,
                 bbox=dict(fc="white", ec="none", alpha=1.0, pad=1.2))

ax2.axhline(1.0, color="#c62828", lw=1.8, ls=(0, (4, 2)), zorder=2)

ax2.set_ylim(0, 2.9)
ax2.set_xlim(-0.5, 3.5)
ax2.set_xticks(list(x))
ax2.set_xticklabels(RR_LABEL, fontsize=12, fontweight="bold")
ax2.set_xlabel("익절 / 손절 (%, 1배 기준)", fontsize=11.5, labelpad=2)
ax2.set_ylabel("수익지수 PF", fontsize=11.5)
ax2.tick_params(axis="y", labelsize=10.5)
ax2.set_title("② 수익지수 PF — 1.0 넘으면 이익", fontsize=13.5,
              fontweight="bold", pad=8, loc="left")
ax2.grid(axis="y", color="#dddddd", lw=0.8, zorder=0)
for s in ("top", "right"):
    ax2.spines[s].set_visible(False)

fig.text(0.14, 0.955, "4시간봉 RSI 25 이하 · 9종목 2.8년 (2024.2~2026.12)",
         fontsize=11, color="#444444", ha="left")
fig.savefig(BASE / "chart_mobile_1_compare.png", facecolor="white")
plt.close(fig)

# ---------------------------------------------------------------- chart 2
rows = [r for r in d["table"] if r["tf"] == "4h" and r["rr"] == "R2 0.67:1"]
rows.sort(key=lambda r: r["cum_return"])
labels = [f"{r['ticker']}\n{r['mult']}배" for r in rows]
strat = [r["cum_return"] for r in rows]
bh = [r["bh_return_pct"] for r in rows]

fig, ax = plt.subplots(figsize=(4.3, 6.2), dpi=200)
fig.subplots_adjust(left=0.155, right=0.975, top=0.80, bottom=0.115)
y = range(len(rows))
h = 0.36
XMIN, XMAX = -58, 132
b1 = ax.barh([v + h / 2 for v in y], strat, height=h, color="#e07b00",
             label="전략 (RSI 25 매수)", zorder=3)
b2 = ax.barh([v - h / 2 for v in y], bh, height=h, color="#b8c2cc",
             label="단순 보유", zorder=3)

for b, v in zip(b1, strat):
    yy = b.get_y() + b.get_height() / 2
    ax.text(v + (3 if v >= 0 else -3), yy, f"{v:+.1f}%", va="center",
            ha="left" if v >= 0 else "right", fontsize=10.5,
            fontweight="bold", color="#8a4b00", zorder=5,
            bbox=dict(fc="white", ec="none", alpha=0.9, pad=0.8))
for b, v in zip(b2, bh):
    yy = b.get_y() + b.get_height() / 2
    if v > XMAX:  # GDXU 단순보유는 그래프 범위를 넘어 오른쪽 끝에 수치만 표시
        ax.text(XMAX - 1.5, yy, f"+{v:.0f}% →", va="center", ha="right",
                fontsize=10.5, fontweight="bold", color="#555555", zorder=6,
                bbox=dict(fc="white", ec="none", alpha=0.95, pad=1.2))
    else:
        ax.text(v + (3 if v >= 0 else -3), yy, f"{v:+.1f}%", va="center",
                ha="left" if v >= 0 else "right", fontsize=10.5,
                color="#4a5560", zorder=5,
                bbox=dict(fc="white", ec="none", alpha=0.9, pad=0.8))

ax.axvline(0, color="#333333", lw=1.2, zorder=2)
ax.set_yticks(list(y))
ax.set_yticklabels(labels, fontsize=10.5)
tickcol = {"TQQQ": "#2e7d32", "SOXL": "#2e7d32", "NVDA": "#c62828"}
for lab, r in zip(ax.get_yticklabels(), rows):
    if r["ticker"] in tickcol:
        lab.set_color(tickcol[r["ticker"]])
        lab.set_fontweight("bold")
ax.set_xlim(XMIN, XMAX)
ax.set_xticks([-40, 0, 40, 80, 120])
ax.set_xticklabels(["-40%", "0", "+40%", "+80%", "+120%"], fontsize=10.5)
ax.set_xlabel("2.8년 누적 수익률 (%, 수수료 반영)", fontsize=11.5)
ax.grid(axis="x", color="#dddddd", lw=0.8, zorder=0)
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)

fig.text(0.155, 0.958, "전략 vs 단순 보유 — 종목별 2.8년 수익률",
         fontsize=13.5, fontweight="bold", ha="left")
fig.text(0.155, 0.918, "1위 전략: 4시간봉 RSI≤25 · +4% 익절 / -6% 손절",
         fontsize=10.5, color="#444444", ha="left")
fig.text(0.155, 0.885, "초록 = 방어 성공(TQQQ·SOXL) · 빨강 = 제외(NVDA)",
         fontsize=9.5, color="#666666", ha="left")
ax.legend(fontsize=10.5, loc="lower left", bbox_to_anchor=(-0.005, 1.005),
          ncol=2, frameon=False, handlelength=1.3, columnspacing=1.2)
fig.savefig(BASE / "chart_mobile_2_tickers.png", facecolor="white")
plt.close(fig)

# 모바일 폭 미리보기(370px) 생성 — 육안 확인용
from PIL import Image
for name in ("chart_mobile_1_compare.png", "chart_mobile_2_tickers.png"):
    im = Image.open(BASE / name)
    w, hh = im.size
    for tag, width in (("phone", 370), ("half", 185)):
        pw = width
        ph = int(hh * pw / w)
        im.resize((pw, ph), Image.LANCZOS).save(BASE / f"_preview_{tag}_{name}")
    print(name, im.size)
