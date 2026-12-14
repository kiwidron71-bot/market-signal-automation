#!/usr/bin/env python3
"""시장 등락률 가로 막대 차트 생성기.

지수·원자재·변동성지수 등의 등락률(%)을 받아 블로그·쇼츠에 바로 쓸 수 있는
PNG 차트를 만든다. 표준 matplotlib만 사용한다.

사용 예
-------
# 1) 인자로 바로
python3 make_chart.py \
  --title "12월 11일(금) 미국 증시 등락률" \
  --subtitle "종가 기준 · 지수 3개는 반등, 유가·변동성지수는 급락" \
  --source "Source: 공개 보도 종가 기준" \
  --data "필라델피아 반도체=4.24,나스닥=1.09,S&P 500=0.28,다우존스=-0.31,WTI 유가=-5.75,브렌트유=-6.00,VIX=-11.36" \
  --accent "필라델피아 반도체" \
  --out chart.png

# 2) JSON 스펙 파일로 (권장: 자동화 파이프라인)
python3 make_chart.py --json chart_spec.json --out chart.png

chart_spec.json 예시
--------------------
{
  "title": "12월 11일(금) 미국 증시 등락률",
  "subtitle": "종가 기준 · 지수 3개는 반등, 유가·변동성지수는 급락",
  "source": "Source: 공개 보도 종가 기준",
  "sort": "desc",            // desc(위에서부터 큰 값) | asc | none
  "unit": "%",
  "items": [
    {"name": "필라델피아 반도체", "value": 4.24, "color": "accent"},
    {"name": "나스닥", "value": 1.09},
    {"name": "WTI 유가", "value": -5.75}
  ]
}
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

UP = "#1B9E77"        # 상승(초록)
UP_TEXT = "#1B7A5E"
DOWN = "#E74C3C"      # 하락(빨강)
DOWN_TEXT = "#C0392B"
ACCENT = "#2E86DE"    # 강조(파랑)
ACCENT_TEXT = "#1F5FA8"

# 한글 폰트 후보 (앞에서부터 있는 것을 사용)
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/unfonts-core/UnDotum.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/malgunbd.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
    "/Library/Fonts/AppleGothic.ttf",
]


# 설치된 폰트 중 한글을 담고 있는 패밀리 이름 (앞에서부터 우선)
FONT_FAMILIES = [
    "Noto Sans CJK KR", "Noto Sans KR", "Noto Serif CJK KR", "NanumGothic",
    "NanumBarunGothic", "Malgun Gothic", "Apple SD Gothic Neo", "AppleGothic",
    "Source Han Sans KR", "UnDotum", "WenQuanYi Zen Hei",
]


def resolve_font(explicit: str | None) -> str | None:
    """폰트 경로 결정: --font > CHART_FONT > 후보 경로 > matplotlib에 등록된 한글 폰트."""
    for cand in [explicit, os.environ.get("CHART_FONT")]:
        if cand and os.path.exists(cand):
            return cand
    for cand in FONT_CANDIDATES:
        if os.path.exists(cand):
            return cand
    installed: dict[str, str] = {}
    for entry in fm.fontManager.ttflist:
        installed.setdefault(entry.name, entry.fname)
    for family in FONT_FAMILIES:
        if family in installed and os.path.exists(installed[family]):
            return installed[family]
    return None


def apply_font(explicit: str | None) -> None:
    path = resolve_font(explicit)
    if path:
        fm.fontManager.addfont(path)
        prop = fm.FontProperties(fname=path)
        plt.rcParams["font.family"] = prop.get_name()
    else:
        print(
            "경고: 한글 폰트를 찾지 못했습니다. 한글이 네모로 보이면 --font 로 "
            "Noto Sans CJK KR, 나눔고딕, 맑은고딕 등의 경로를 지정하세요.",
            file=sys.stderr,
        )
    plt.rcParams["axes.unicode_minus"] = False


def parse_data(text: str) -> list[dict]:
    """'이름=값,이름=값' 문자열을 항목 목록으로."""
    items = []
    for chunk in text.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "=" not in chunk:
            raise SystemExit(f"--data 형식 오류: '{chunk}' (이름=값 형태여야 합니다)")
        name, value = chunk.rsplit("=", 1)
        try:
            v = float(value.strip().replace("%", ""))
        except ValueError:
            raise SystemExit(f"--data 값 오류: '{chunk}' (숫자가 아닙니다)")
        items.append({"name": name.strip(), "value": v})
    if not items:
        raise SystemExit("--data 에 항목이 없습니다")
    return items


def sort_items(items: list[dict], mode: str) -> list[dict]:
    if mode == "none":
        return items
    # barh는 첫 항목이 맨 아래로 간다 → desc 정렬하면 큰 값이 위로 온다
    return sorted(items, key=lambda d: d["value"], reverse=(mode != "asc"))


def nice_ticks(lo: float, hi: float) -> list[float]:
    """lo~hi 범위를 덮는 보기 좋은 눈금(step 1/2/2.5/5/10...)."""
    span = max(hi - lo, 0.001)
    raw = span / 6.0
    mag = 10 ** (len(str(int(abs(raw)))) - 1) if raw >= 1 else 1
    step = mag
    for mult in (1, 2, 2.5, 5, 10):
        step = mag * mult
        if span / step <= 7:
            break
    start = int(lo // step) * step
    ticks = []
    v = start
    while v <= hi + 1e-9:
        ticks.append(round(v, 4))
        v += step
    return ticks


def fmt(v: float, unit: str) -> str:
    return f"{v:+.2f}{unit}" if abs(v) < 1000 else f"{v:+,.2f}{unit}"


def build_chart(
    items: list[dict],
    *,
    title: str = "",
    subtitle: str = "",
    source: str = "",
    unit: str = "%",
    sort: str = "desc",
    accent: str | None = None,
    figsize: tuple[float, float] = (9.2, 5.6),
    dpi: int = 200,
    out: str = "market-chart.png",
    font: str | None = None,
    scale: float = 1.0,
) -> str:
    apply_font(font)
    data = sort_items(items, sort)

    labels = [d["name"] for d in data]
    vals = [float(d["value"]) for d in data]

    colors, text_colors = [], []
    for d in data:
        name, v = d["name"], float(d["value"])
        forced = d.get("color")
        is_accent = forced == "accent" or (accent is not None and name == accent and v >= 0)
        if forced in ("green", "up"):
            colors.append(UP)
            text_colors.append(UP_TEXT)
        elif forced in ("red", "down"):
            colors.append(DOWN)
            text_colors.append(DOWN_TEXT)
        elif is_accent:
            colors.append(ACCENT)
            text_colors.append(ACCENT_TEXT)
        elif v >= 0:
            colors.append(UP)
            text_colors.append(UP_TEXT)
        else:
            colors.append(DOWN)
            text_colors.append(DOWN_TEXT)

    fig, ax = plt.subplots(figsize=figsize, dpi=dpi)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    bars = ax.barh(labels, vals, color=colors, height=0.62, zorder=3)
    ax.axvline(0, color="#3C3C3C", linewidth=1.1, zorder=4)

    vmax = max([abs(v) for v in vals] + [1.0])
    pad = max(vmax * 0.055, 0.25)
    for bar, v, tc in zip(bars, vals, text_colors):
        y = bar.get_y() + bar.get_height() / 2
        if v >= 0:
            ax.text(v + pad, y, fmt(v, unit), va="center", ha="left",
                    fontsize=13 * scale, fontweight="bold", color=tc, zorder=5)
        else:
            ax.text(v - pad, y, fmt(v, unit), va="center", ha="right",
                    fontsize=13 * scale, fontweight="bold", color=tc, zorder=5)

    lo_need = min(vals + [0]) - pad * 3.2
    hi_need = max(vals + [0]) + pad * 4.6  # 값 라벨이 잘리지 않도록 오른쪽 여유
    ticks = nice_ticks(lo_need, hi_need)
    step = ticks[1] - ticks[0] if len(ticks) > 1 else 1
    while ticks[0] > lo_need:
        ticks.insert(0, round(ticks[0] - step, 4))
    while ticks[-1] < hi_need:
        ticks.append(round(ticks[-1] + step, 4))
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{t:g}{unit}" for t in ticks])
    ax.set_xlim(ticks[0], ticks[-1])

    ax.grid(axis="x", color="#E6E8EB", linewidth=0.9, zorder=1)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#C9CDD2")
    ax.tick_params(axis="y", length=0, labelsize=12.5 * scale, colors="#26282B")
    ax.tick_params(axis="x", length=0, labelsize=10.5 * scale, colors="#8A8F98")

    if title:
        # 긴 제목은 글자를 줄여 한 줄에 맞춘다
        base = 19 * scale
        tsize = base if len(title) <= 34 else max(13 * scale, int(base * 34 / len(title)))
        ax.set_title(title, fontsize=tsize, fontweight="bold", color="#111315",
                     loc="left", pad=46)
    if subtitle:
        ssize = 11.5 * scale if len(subtitle) <= 70 else max(9 * scale, int(11.5 * scale * 70 / len(subtitle)))
        ax.text(0, 1.028, subtitle, transform=ax.transAxes, fontsize=ssize,
                color="#6B7078", ha="left", va="bottom")
    if source:
        fig.text(0.012, 0.018, source, fontsize=9 * scale, color="#9AA0A6", ha="left")

    fig.tight_layout(rect=[0, 0.03, 1, 1])
    out_dir = os.path.dirname(os.path.abspath(out))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="시장 등락률 가로 막대 차트 PNG 생성")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--data", help='이름=값,이름=값 형식 (예: "나스닥=1.09,WTI=-5.75")')
    src.add_argument("--json", help="차트 스펙 JSON 파일 경로")
    p.add_argument("--title", default="", help="차트 제목")
    p.add_argument("--subtitle", default="", help="제목 아래 보조 문구")
    p.add_argument("--source", default="", help="좌하단 출처 문구")
    p.add_argument("--unit", default="%", help="단위 (기본 %%)")
    p.add_argument("--sort", default="desc", choices=["desc", "asc", "none"],
                   help="정렬: desc=큰 값이 위(기본), asc, none")
    p.add_argument("--accent", default=None, help="파란색으로 강조할 항목 이름")
    p.add_argument("--preset", default="default", choices=["default", "mobile"],
                   help="mobile: 폰 화면용 큰 글씨·좁은 폭(1080px) 프리셋. --width/--height 로 덮어쓸 수 있다")
    p.add_argument("--width", type=float, default=None, help="가로 인치 (기본 9.2, mobile 프리셋 5.4)")
    p.add_argument("--height", type=float, default=None, help="세로 인치 (기본 5.6, mobile 프리셋 3.7)")
    p.add_argument("--dpi", type=int, default=200)
    p.add_argument("--font", default=None, help="한글 폰트 파일 경로")
    p.add_argument("--out", default="market-chart.png", help="출력 PNG 경로")
    a = p.parse_args(argv)

    title, subtitle, source = a.title, a.subtitle, a.source
    unit, sort, accent = a.unit, a.sort, a.accent
    items: list[dict]
    if a.json:
        with open(a.json, encoding="utf-8") as f:
            spec = json.load(f)
        items = spec.get("items") or []
        if not items:
            raise SystemExit(f"{a.json}: items 가 비어 있습니다")
        title = title or spec.get("title", "")
        subtitle = subtitle or spec.get("subtitle", "")
        source = source or spec.get("source", "")
        unit = spec.get("unit", unit)
        sort = spec.get("sort", sort)
        accent = accent or spec.get("accent")
    else:
        items = parse_data(a.data)

    mobile = a.preset == "mobile"
    width = a.width if a.width is not None else (5.4 if mobile else 9.2)
    height = a.height if a.height is not None else (3.7 if mobile else 5.6)
    out = build_chart(items, title=title, subtitle=subtitle, source=source, unit=unit,
                      sort=sort, accent=accent, figsize=(width, height), scale=1.2 if mobile else 1.0,
                      dpi=a.dpi, out=a.out, font=a.font)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
