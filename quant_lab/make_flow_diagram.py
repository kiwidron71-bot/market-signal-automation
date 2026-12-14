"""자동매매 봇 흐름도 생성 (4시간봉 RSI≤25 보수적 스윙).

실행: python3 quant-lab/make_flow_diagram.py
출력: quant_lab/autotrading_flow_diagram.png
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon

from quant_font import apply_korean_font
apply_korean_font()
plt.rcParams["axes.unicode_minus"] = False

W, H = 100.0, 132.0
fig, ax = plt.subplots(figsize=(9.6, 12.7), dpi=170)
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")
fig.patch.set_facecolor("white")

INK = "#1f2328"
GREY = "#5b6470"
LINE = "#39424e"


def box(x0, y0, x1, y1, face, edge, lw=2.0, radius=1.5):
    ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0,
                                boxstyle=f"round,pad=0,rounding_size={radius}",
                                linewidth=lw, edgecolor=edge, facecolor=face, zorder=2))


def txt(x, y, s, fs=13.0, color=INK, bold=False, ha="center", va="center", rot=0):
    ax.text(x, y, s, ha=ha, va=va, fontsize=fs, color=color,
            fontweight="bold" if bold else "normal", rotation=rot, zorder=4, linespacing=1.5)


def arrow(x0, y0, x1, y1, color=LINE, lw=2.3, rad=0.0, ls="-"):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>",
                                 mutation_scale=19, linewidth=lw, color=color,
                                 connectionstyle=f"arc3,rad={rad}", linestyle=ls,
                                 shrinkA=0, shrinkB=0, zorder=1))


def badge(x, y, n, color):
    ax.add_patch(plt.Circle((x, y), 2.2, color=color, zorder=5))
    ax.text(x, y - 0.04, n, ha="center", va="center", fontsize=12.5, color="white",
            fontweight="bold", zorder=7)


# ------------------------------------------------------------------ header
txt(W / 2, 126.5, "4시간봉 RSI(14) ≤ 25 보수적 스윙 — 자동매매 봇 동작 흐름", fs=20.5, bold=True)
txt(W / 2, 122.0, "미국 정규장 4시간봉 · 종목당 1포지션 · 왕복 비용 0.30% 반영", fs=13.0, color=GREY)

# ------------------------------------------------------------------ 1
box(19, 107.0, 81, 117.5, "#e8f1fb", "#2f6fb3")
txt(50, 113.6, "①  4시간봉 종가 확정", fs=16.0, color="#1c4c7d", bold=True)
txt(50, 109.3, "미국 정규장 09:30~13:30 / 13:30~16:00 ET  (하루 2번 판정)", fs=11.8, color="#2f4a70")
badge(13.6, 112.2, "1", "#2f6fb3")

arrow(50, 107.0, 50, 100.6)

# ------------------------------------------------------------------ 2 (diamond)
ax.add_patch(Polygon([[50, 100.0], [80, 91.4], [50, 82.8], [20, 91.4]], closed=True,
                     facecolor="#fff4e0", edgecolor="#e08a00", linewidth=2.0, zorder=2))
txt(50, 93.8, "②  조건 체크", fs=15.5, color="#8a5200", bold=True)
txt(50, 89.4, "Wilder RSI(14) ≤ 25 ?", fs=12.6, color="#8a5200", bold=True)
badge(20.6, 91.4, "2", "#e08a00")

# NO branch
arrow(20, 91.4, 15.2, 91.4)
box(1.2, 85.6, 15.2, 97.2, "#f4f5f7", "#8a929c", lw=1.6)
txt(8.2, 93.4, "미충족", fs=12.0, color="#3d4652", bold=True)
txt(8.2, 89.6, "→ 대기", fs=12.0, color="#3d4652", bold=True)
txt(8.2, 83.2, "주문 없이 다음 봉까지 대기", fs=9.8, color=GREY)
txt(17.4, 93.6, "NO", fs=11.0, color="#8a929c", bold=True)

# YES branch
arrow(50, 82.8, 50, 76.6)
txt(51.8, 79.6, "YES", fs=11.0, color="#2e7d32", bold=True, ha="left")
txt(47.6, 79.6, "제외종목(NVDA 등) 필터 통과 시에만", fs=9.6, color=GREY, ha="right", va="center")

# ------------------------------------------------------------------ 3
box(19, 66.4, 81, 76.6, "#e6f4ea", "#2e7d32")
txt(50, 73.0, "③  다음 봉 시가에 지정가 매수", fs=16.0, color="#1f5530", bold=True)
txt(50, 68.7, "1종목 1포지션 · 보유 중 새 신호는 무시 · 현재가 +0.3% 이내", fs=11.8, color="#1f5530")
badge(13.6, 71.5, "3", "#2e7d32")

arrow(50, 66.4, 50, 60.2)

# ------------------------------------------------------------------ 4
box(19, 42.0, 81, 60.2, "#fdeceb", "#c0392b")
txt(50, 56.9, "④  장중 1~5분 가격 감시 → 도달 즉시 청산", fs=15.6, color="#8c2018", bold=True)
txt(50, 51.9, "익절(TP)   +4% / +8% / +12%   →  지정가 청산", fs=12.4, color="#1f5530", bold=True)
txt(50, 48.1, "손절(SL)    -6% / -12% / -18%   →  즉시 청산", fs=12.4, color="#8c2018", bold=True)
txt(50, 44.2, "한 봉에서 둘 다 닿으면 손절 우선 · 갭이면 시가 체결", fs=10.8, color="#7a3a34")
badge(13.6, 51.1, "4", "#c0392b")

# 감시 루프
arrow(81, 56.4, 87.4, 56.4, color="#c0392b", lw=2.0)
arrow(87.4, 56.4, 87.4, 46.0, color="#c0392b", lw=2.0)
arrow(87.4, 46.0, 81, 46.0, color="#c0392b", lw=2.0)
txt(89.4, 51.2, "1~5분 반복", fs=10.2, color="#c0392b", ha="left")

arrow(50, 42.0, 50, 36.0)

# ------------------------------------------------------------------ 5
box(19, 24.6, 81, 36.0, "#eef1f5", "#4a5563")
txt(50, 32.6, "⑤  안전장치 — 4연패면 봇 일시정지", fs=15.2, color="#2b333d", bold=True)
txt(50, 28.6, "누적 -8%(1배 기준)에서 정지 → 규칙·종목 점검 후 재가동", fs=11.6, color="#39424e")
txt(50, 25.9, "신호·체결·슬리피지 로그 필수, 최소 6개월은 모의투자", fs=10.6, color=GREY)
badge(13.6, 30.3, "5", "#4a5563")

# 복귀 루프 (점선)
arrow(81, 30.3, 92.0, 30.3, color="#98a0aa", lw=1.7, ls="--")
arrow(92.0, 30.3, 92.0, 112.2, color="#98a0aa", lw=1.7, ls="--")
arrow(92.0, 112.2, 81, 112.2, color="#98a0aa", lw=1.7, ls="--")
txt(95.8, 71.0, "청산 후 다음 봉부터 반복", fs=9.4, color="#7d858f", rot=90)

# ------------------------------------------------------------------ footer
ax.plot([10, 90], [20.4, 20.4], color="#dde1e6", lw=1.2)
txt(W / 2, 17.0, "백테스트(2024-02-14~2026-12-11 · 9종목 · 왕복 0.30%):  승률 72.9% · PF 2.38 · MDD -16.0% · 최대 연속손실 4연패",
    fs=11.4, color=INK)
txt(W / 2, 13.0, "표본 59거래·29개 진입일 — 미래 수익을 보장하지 않습니다. 투자 판단과 책임은 투자자 본인에게 있습니다.",
    fs=10.4, color=GREY)

fig.subplots_adjust(left=0.01, right=0.99, top=0.995, bottom=0.005)
from pathlib import Path
out = str(Path(__file__).resolve().parent / "autotrading_flow_diagram.png")
fig.savefig(out, facecolor="white")
print("saved", out)
