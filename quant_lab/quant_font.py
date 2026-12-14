"""한글 폰트 자동 탐색 (모든 OS에서 차트 한글이 깨지지 않도록).

우선순위
1. 환경변수 `CHART_FONT` (또는 `QUANT_FONT`) — 폰트 파일 경로
2. 이 저장소의 `market_briefing/assets/fonts/` 안 폰트
3. OS 기본 경로 (리눅스 Noto CJK / 나눔, macOS Apple SD Gothic Neo, Windows 맑은 고딕)
4. matplotlib에 이미 등록된 한글 폰트 패밀리

사용법
    from quant_font import apply_korean_font
    apply_korean_font()
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ASSETS = HERE.parent / "market_briefing" / "assets" / "fonts"

CANDIDATES = [
    os.environ.get("CHART_FONT", ""),
    os.environ.get("QUANT_FONT", ""),
    str(REPO_ASSETS / "NotoSansCJKkr-Regular.otf"),
    str(REPO_ASSETS / "NotoSansCJKkr-Regular.ttf"),
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/malgun.ttc",
]

FAMILIES = [
    "Noto Sans CJK KR", "Noto Sans KR", "NanumGothic", "Nanum Gothic",
    "Malgun Gothic", "Apple SD Gothic Neo", "AppleGothic", "Source Han Sans KR",
]


def apply_korean_font(verbose: bool = True) -> str | None:
    """matplotlib에 한글 폰트를 적용하고 사용한 폰트 이름을 돌려준다."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import font_manager
    import matplotlib.pyplot as plt

    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    plt.rcParams["axes.unicode_minus"] = False

    path = next((p for p in CANDIDATES if p and os.path.exists(p)), None)
    if path:
        font_manager.fontManager.addfont(path)
        name = font_manager.FontProperties(fname=path).get_name()
        plt.rcParams["font.family"] = name
        if verbose:
            print(f"[font] {name} ({path})", file=sys.stderr)
        return name

    installed = {f.name for f in font_manager.fontManager.ttflist}
    for fam in FAMILIES:
        if fam in installed:
            plt.rcParams["font.family"] = fam
            if verbose:
                print(f"[font] {fam} (systems)", file=sys.stderr)
            return fam

    if verbose:
        print("경고: 한글 폰트를 찾지 못했습니다. 차트 한글이 네모로 보이면 "
              "CHART_FONT=/경로/NotoSansCJKkr-Regular.otf 로 지정하세요.", file=sys.stderr)
    return None
