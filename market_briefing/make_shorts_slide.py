#!/usr/bin/env python3
"""세로 쇼츠(1080x1920) '슬라이드 브리핑형' 영상 생성기.

타이틀 → 3줄 요약 카드 → 차트 + 핵심 수치 → 이미지 + 체크리스트 → 브랜드 마무리
순서의 20~30초 세로 영상을 만든다. 프레임(JPEG)을 먼저 만들고 ffmpeg로 mp4로 묶는다.
Pillow만 있으면 되고, 영상 인코딩에는 ffmpeg가 필요하다.

사용 예
-------
python3 make_shorts_slide.py --spec slide_spec.json --out-dir _frames_slide --video shorts.mp4

slide_spec.json (모든 키는 선택, 없는 장면은 자동으로 건너뜀)
--------------------------------------------------------------
{
  "kicker": "미국 증시 1분 브리핑",
  "title": {"line1": "유가 급락이", "line2": "살린 나스닥"},
  "subtitle": "그래도 2주 연속 주간 하락",
  "summary": [
    {"mark": "①", "head": "유가 -6% 급락이 지수를 살렸다",
     "head_highlight": "-6%", "sub": "WTI 77.20달러 · 8월 이후 최저", "color": "green"},
    {"mark": "②", "head": "3대 지수는 2주 연속 주간 하락",
     "sub": "나스닥 +1.09% 반등은 추세 아님", "color": "red"},
    {"mark": "③", "head": "다음 주 변수는 실적·소매판매·금리",
     "sub": "연준은 여전히 매파", "color": "gold"}
  ],
  "chart": {
    "image": "chart.png", "label": "12월 11일(금) 종가 기준", "heading": "무엇이 올랐나",
    "chips": [{"label": "반도체", "value": "+4.24%", "color": "green"},
              {"label": "브렌트 유가", "value": "-6.00%", "color": "red"}]
  },
  "visual": {
    "image": "cartoon.png", "heading": "다음 주 체크포인트",
    "items": [{"head": "마이크론 실적", "sub": "18일 새벽 · HBM 수주잔고"}]
  },
  "outro": {"brand": "YOUR CHANNEL", "tagline": "매일 아침 1분 시황",
            "note": "수치는 12월 11일(금) 종가 기준\n투자 권유가 아닙니다"},
  "durations": {"summary": 6, "chart": 7, "visual": 6, "outro": 4},
  "fps": 30
}
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FPS = 30

NAVY_TOP = (7, 12, 24)
NAVY_BOT = (16, 27, 48)
WHITE = (255, 255, 255)
GREEN = (43, 214, 138)
RED = (255, 90, 82)
GOLD = (245, 194, 74)
BLUE = (76, 141, 255)
GRAY = (154, 167, 189)
CARD = (18, 28, 46, 235)

COLORS = {"green": GREEN, "red": RED, "gold": GOLD, "blue": BLUE,
          "white": WHITE, "gray": GRAY}

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Supplemental/AppleGothic.ttf",
]

_FONT_PATH: str | None = None
_BASE: Image.Image | None = None
_FONT_CACHE: dict[int, ImageFont.FreeTypeFont] = {}


def find_font() -> str | None:
    """후보 경로 → 배포판별 glob 순으로 한글 폰트를 찾는다."""
    for cand in FONT_CANDIDATES:
        if os.path.exists(cand):
            return cand
    patterns = ["NotoSansCJKkr-Regular.ttf", "NotoSansCJK-Regular.ttc",
                "NanumGothic.ttf", "NanumBarunGothic.ttf", "malgun.ttf"]
    for pat in patterns:
        hits = sorted(glob.glob(f"/usr/share/fonts/**/{pat}", recursive=True))
        if hits:
            return hits[0]
    return None


def set_font(path: str | None) -> None:
    """사용할 한글 폰트 파일 지정 (없으면 후보 경로 자동 탐색)."""
    global _FONT_PATH, _FONT_CACHE
    if path is None:
        path = find_font()
    if path and not os.path.exists(path):
        raise SystemExit(f"폰트 파일이 없습니다: {path}")
    _FONT_PATH = path
    _FONT_CACHE = {}


def f(size: int) -> ImageFont.FreeTypeFont:
    if size not in _FONT_CACHE:
        if _FONT_PATH:
            _FONT_CACHE[size] = ImageFont.truetype(_FONT_PATH, size)
        else:
            try:
                _FONT_CACHE[size] = ImageFont.truetype("NotoSansCJK-Regular.ttc", size)
            except OSError:
                print("경고: 한글 폰트를 찾지 못했습니다. --font 로 폰트 경로를 지정하세요.",
                      file=sys.stderr)
                _FONT_CACHE[size] = ImageFont.load_default(size)
    return _FONT_CACHE[size]


def bg_image() -> Image.Image:
    """세로 그라데이션 + 은은한 상단 글로우 (한 번만 계산)."""
    global _BASE
    if _BASE is not None:
        return _BASE
    base = Image.new("RGB", (1, H))
    px = base.load()
    for y in range(H):
        t = (y / (H - 1)) ** 0.85
        px[0, y] = tuple(int(NAVY_TOP[i] + (NAVY_BOT[i] - NAVY_TOP[i]) * t) for i in range(3))
    base = base.resize((W, H))

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse([-320, -520, W + 320, 380], fill=(40, 90, 190, 90))
    g.ellipse([W - 520, H - 420, W + 420, H + 320], fill=(20, 120, 110, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    base = Image.alpha_composite(base.convert("RGBA"), glow).convert("RGB")

    noise = Image.effect_noise((W, H), 6).convert("L")
    _BASE = Image.composite(Image.new("RGB", (W, H), (255, 255, 255)), base,
                            noise.point(lambda v: int(v * 0.03)))
    return _BASE


def card_mask(size: tuple[int, int], radius: int) -> Image.Image:
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    return m


def contain(img: Image.Image, box_w: int, box_h: int) -> Image.Image:
    r = min(box_w / img.width, box_h / img.height)
    return img.resize((max(1, int(img.width * r)), max(1, int(img.height * r))), Image.LANCZOS)


def ken_burns(img: Image.Image, card_size: tuple[int, int], zoom_from: float,
              zoom_to: float, p: float) -> Image.Image:
    """카드 영역에 이미지를 채우고(cover) 중앙 크롭 + 확대."""
    cw, ch = card_size
    z = zoom_from + (zoom_to - zoom_from) * p
    r = max(cw / img.width, ch / img.height) * z
    nw, nh = max(cw, int(img.width * r)), max(ch, int(img.height * r))
    im = img.resize((nw, nh), Image.LANCZOS)
    left = (nw - cw) // 2
    top = int((nh - ch) / 2 + math.sin(p * math.pi) * -8)
    return im.crop((left, max(0, top), left + cw, max(0, top) + ch))


def fit_card(img: Image.Image, card_size: tuple[int, int], zoom_from: float,
             zoom_to: float, p: float, pad: int = 0) -> Image.Image:
    """카드 안에 전체가 보이도록(contain) 맞추고 확대."""
    cw, ch = card_size
    z = zoom_from + (zoom_to - zoom_from) * p
    base = contain(img, cw - pad * 2, ch - pad * 2)
    return base.resize((max(1, int(base.width * z)), max(1, int(base.height * z))), Image.LANCZOS)


def draw_text(d: ImageDraw.ImageDraw, xy, text: str, size: int, color=WHITE,
              anchor: str = "la", bold: int = 0, spacing: int = 12,
              align: str = "left", alpha: int = 255) -> None:
    font = f(size)
    col = color + (alpha,) if len(color) == 3 else color
    if "\n" in text:
        d.multiline_text(xy, text, font=font, fill=col, anchor=anchor, align=align,
                         spacing=spacing, stroke_width=bold, stroke_fill=col)
    else:
        d.text(xy, text, font=font, fill=col, anchor=anchor,
               stroke_width=bold, stroke_fill=col)


def text_width(text: str, size: int) -> float:
    return f(size).getlength(text)


def fit_size(text: str, max_width: int, size: int, min_size: int = 24) -> int:
    """한 줄이 max_width를 넘지 않도록 글자 크기를 줄인다."""
    while size > min_size and text_width(text, size) > max_width:
        size -= 2
    return size


def fit_text(d: ImageDraw.ImageDraw, xy, text: str, size: int, color=WHITE,
             max_width: int = W - 216, bold: int = 0, alpha: int = 255,
             min_size: int = 24) -> None:
    draw_text(d, xy, text, fit_size(text, max_width, size, min_size), color,
              bold=bold, alpha=alpha)


def ease_out(p: float) -> float:
    return 1 - (1 - p) ** 3


def appear(p: float) -> tuple[int, int]:
    """0~1 진행도를 (alpha, dy)로."""
    p = max(0.0, min(1.0, p))
    e = ease_out(p)
    return int(255 * e), int((1 - e) * 34)


def col_of(name: str | None, default=WHITE) -> tuple[int, int, int]:
    if not name:
        return default
    return COLORS.get(name.lower(), default)


def load_image(path: str | None) -> Image.Image | None:
    if not path:
        return None
    if not os.path.exists(path):
        raise SystemExit(f"이미지가 없습니다: {path}")
    return Image.open(path).convert("RGB")


# ---------------------------------------------------------------- 장면들

def scene_summary(t: float, dur: float, spec: dict) -> Image.Image:
    """타이틀 + 3줄 요약 카드."""
    img = bg_image().convert("RGBA")
    title = spec.get("title") or {}
    line1 = title.get("line1", "") if isinstance(title, dict) else str(title)
    line2 = title.get("line2", "") if isinstance(title, dict) else ""
    kicker = spec.get("kicker", "")
    subtitle = spec.get("subtitle", "")
    items = spec.get("summary") or []

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if kicker:
        a, dy = appear((t - 0.05) / 0.5)
        w = int(text_width(kicker, 30)) + 56
        d.rounded_rectangle([72, 208 + dy, 72 + w, 208 + dy + 62], radius=31,
                            fill=(43, 214, 138, int(0.16 * 255 * a / 255)))
        draw_text(d, (96, 222 + dy), kicker, 30, GREEN, alpha=a)

    y = 300
    for i, (line, col) in enumerate([(line1, WHITE), (line2, GREEN)]):
        if not line:
            continue
        a, dy = appear((t - 0.25 - i * 0.15) / 0.7)
        size = fit_size(line, W - 144, 116, 64)
        draw_text(d, (72, y + dy), line, size, col, bold=2, alpha=a)
        y += int(size * 1.12)

    if subtitle:
        a2, _ = appear((t - 0.8) / 0.6)
        lw = int(300 * ease_out(max(0.0, min(1.0, (t - 1.0) / 0.5))))
        d.rounded_rectangle([76, y + 24, 76 + lw, y + 32], radius=4, fill=GOLD + (a2,))
        draw_text(d, (72, y + 66), subtitle, fit_size(subtitle, W - 144, 52, 34),
                  (215, 224, 238), alpha=a2)

    if items:
        n = len(items)
        top_limit = y + (150 if subtitle else 110)
        bottom = H - 110
        pitch = min(250, (bottom - top_limit) // n)
        ch = pitch - 36
        # 카드 묶음을 남는 공간의 세로 가운데에 둔다
        start = top_limit + max(0, ((bottom - top_limit) - n * pitch) // 2) + 10
        for i, item in enumerate(items):
            a, dy = appear((t - 1.6 - i * 0.55) / 0.55)
            if a <= 0:
                continue
            c = col_of(item.get("color"), GOLD)
            top = start + i * pitch + dy
            d.rounded_rectangle([64, top, W - 64, top + ch], radius=28, fill=CARD,
                                outline=c + (int(a * 0.55),), width=2)
            d.rounded_rectangle([64, top, 76, top + ch], radius=6, fill=c + (a,))
            tx = 108
            mark = item.get("mark", "")
            if mark:
                draw_text(d, (tx, top + 26), mark, 38, c, alpha=a)
            head = item.get("head", "")
            head_top = top + 76 if ch >= 190 else top + 30
            fit_text(d, (tx, head_top), head, 46, WHITE, max_width=W - 200,
                     bold=1, alpha=a, min_size=30)
            sub = item.get("sub", "")
            if sub:
                fit_text(d, (tx, head_top + 62), sub, 32, GRAY, max_width=W - 200,
                         alpha=a, min_size=22)
    img = Image.alpha_composite(img, ov)
    return img


def scene_chart(t: float, dur: float, spec: dict) -> Image.Image:
    """차트 줌 + 핵심 수치 칩."""
    img = bg_image().convert("RGBA")
    chart = spec.get("chart") or {}
    p = max(0.0, min(1.0, t / dur))

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a, dy = appear(t / 0.5)
    if chart.get("label"):
        draw_text(d, (W // 2, 196 + dy), chart["label"], 40, GRAY, anchor="ma", alpha=a)
    if chart.get("heading"):
        draw_text(d, (W // 2, 252 + dy), chart["heading"], 72, WHITE, anchor="ma",
                  bold=2, alpha=a)
    img = Image.alpha_composite(img, ov)

    img_obj = chart.get("_image")
    if img_obj is not None:
        cw, ch = W - 96, 720
        card = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
        inner = fit_card(img_obj, (cw, ch), 1.0, 1.06, p, pad=18)
        ox, oy = (cw - inner.width) // 2, (ch - inner.height) // 2
        card.paste(inner, (ox, oy))
        card.putalpha(card_mask((cw, ch), 26))
        pos_y = 410 + int((1 - ease_out(min(1, t / 0.6))) * 24)
        img.alpha_composite(card, (48, pos_y))
        chips_top = pos_y + ch + 60
    else:
        chips_top = 520

    chips = chart.get("chips") or []
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    max_chips = max(1, min(len(chips), (H - 90 - chips_top) // 150))
    for i, chip in enumerate(chips[:max_chips]):
        col = col_of(chip.get("color"), GREEN if str(chip.get("value", "")).startswith("+") else RED)
        a, dy = appear((t - 1.1 - i * 0.35) / 0.45)
        if a <= 0:
            continue
        top = chips_top + i * 150 + dy
        d.rounded_rectangle([64, top, W - 64, top + 126], radius=24, fill=CARD,
                            outline=col + (int(a * 0.5),), width=2)
        label = chip.get("label", "")
        draw_text(d, (104, top + 40), label, fit_size(label, 520, 46, 28),
                  (215, 224, 238), alpha=a)
        value = str(chip.get("value", ""))
        draw_text(d, (W - 104, top + 34), value, fit_size(value, 400, 58, 30), col,
                  anchor="ra", bold=1, alpha=a)
    img = Image.alpha_composite(img, ov)
    return img


def scene_visual(t: float, dur: float, spec: dict) -> Image.Image:
    """이미지 + 체크리스트."""
    img = bg_image().convert("RGBA")
    vis = spec.get("visual") or {}
    p = max(0.0, min(1.0, t / dur))

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a, dy = appear(t / 0.5)
    if vis.get("heading"):
        draw_text(d, (W // 2, 170 + dy), vis["heading"], 68, WHITE, anchor="ma",
                  bold=2, alpha=a)
    img = Image.alpha_composite(img, ov)

    img_obj = vis.get("_image")
    items = vis.get("items") or []
    cards_top = 1060
    if img_obj is not None:
        cw, ch = W - 96, 660
        card = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
        inner = ken_burns(img_obj, (cw, ch), 1.02, 1.12, p)
        card.paste(inner, (0, 0))
        card.putalpha(card_mask((cw, ch), 26))
        img.alpha_composite(card, (48, 300))
        cards_top = 1020

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    if items:
        n = len(items)
        bottom = H - 90
        pitch = min(190, max(120, (bottom - cards_top) // n))
        for i, item in enumerate(items):
            a, dy = appear((t - 0.8 - i * 0.4) / 0.45)
            if a <= 0:
                continue
            top = cards_top + i * pitch + dy
            d.ellipse([72, top + 14, 96, top + 38], fill=GOLD + (a,))
            head = item.get("head", "")
            draw_text(d, (120, top), head, fit_size(head, W - 180, 52, 28), WHITE,
                      bold=1, alpha=a)
            if item.get("sub"):
                draw_text(d, (120, top + 66), item["sub"],
                          fit_size(item["sub"], W - 180, 34, 20), GRAY, alpha=a)
    img = Image.alpha_composite(img, ov)
    return img


def scene_outro(t: float, dur: float, spec: dict) -> Image.Image:
    """브랜드 마무리."""
    img = bg_image().convert("RGBA")
    outro = spec.get("outro") or {}
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    a, dy = appear(t / 0.6)
    lw = int(160 * ease_out(min(1, t / 0.6)))
    d.rounded_rectangle([W // 2 - lw // 2, 720, W // 2 + lw // 2, 727], radius=4,
                        fill=GOLD + (a,))
    brand = outro.get("brand", "")
    if brand:
        draw_text(d, (W // 2, 790 + dy), brand, fit_size(brand, W - 120, 92, 48),
                  WHITE, anchor="ma", bold=2, alpha=a)

    if outro.get("tagline"):
        a2, dy2 = appear((t - 0.4) / 0.6)
        draw_text(d, (W // 2, 930 + dy2), outro["tagline"],
                  fit_size(outro["tagline"], W - 140, 54, 30), GREEN, anchor="ma", alpha=a2)

    if outro.get("note"):
        a3, dy3 = appear((t - 0.9) / 0.6)
        draw_text(d, (W // 2, 1080 + dy3), outro["note"], 30, GRAY, anchor="ma",
                  align="center", spacing=14, alpha=a3)
    img = Image.alpha_composite(img, ov)
    return img


SCENE_BUILDERS = {
    "summary": scene_summary,
    "chart": scene_chart,
    "visual": scene_visual,
    "outro": scene_outro,
}


def build_scenes(spec: dict) -> list[tuple[float, float, str]]:
    """스펙에 실제 데이터가 있는 장면만 시간표로 만든다."""
    durations = {"summary": 6.0, "chart": 7.0, "visual": 6.0, "outro": 4.0}
    durations.update(spec.get("durations") or {})
    order = []
    if spec.get("summary") or spec.get("title"):
        order.append("summary")
    if (spec.get("chart") or {}).get("_image") is not None:
        order.append("chart")
    if (spec.get("visual") or {}).get("_image") is not None or (spec.get("visual") or {}).get("items"):
        order.append("visual")
    order.append("outro")

    scenes, t0 = [], 0.0
    for key in order:
        dur = float(durations.get(key, 5.0))
        scenes.append((t0, t0 + dur, key))
        t0 += dur
    return scenes


def render_frame(t: float, scenes: list[tuple[float, float, str]], spec: dict) -> Image.Image:
    fade = float(spec.get("fade", 0.45))
    for i, (s, e, key) in enumerate(scenes):
        if s <= t < e or (i == len(scenes) - 1 and t >= e):
            dur = max(e - s, 0.001)
            cur = SCENE_BUILDERS[key](t - s, dur, spec)
            if i + 1 < len(scenes):
                ns, ne, nkey = scenes[i + 1]
                if e - t < fade:
                    p = ease_out((t - (e - fade)) / fade)
                    nxt = SCENE_BUILDERS[nkey](0.0, max(ne - ns, 0.001), spec)
                    return Image.blend(cur, nxt, p)
            return cur
    return bg_image().convert("RGBA")


def total_duration(spec: dict) -> float:
    scenes = build_scenes(spec)
    return scenes[-1][1] if scenes else 0.0


def load_spec(path: str | None) -> dict:
    spec: dict = {}
    base_dir = os.path.dirname(os.path.abspath(path)) if path else os.getcwd()
    if path:
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
    if spec.get("font"):
        set_font(spec["font"])

    def resolve(p: str | None) -> str | None:
        """스펙 파일 기준 상대 경로도 찾아 준다."""
        if not p:
            return None
        if os.path.isabs(p) or os.path.exists(p):
            return p
        alt = os.path.join(base_dir, p)
        return alt if os.path.exists(alt) else p

    for section in ("chart", "visual"):
        block = spec.get(section) or {}
        image = resolve(block.get("image"))
        if image:
            try:
                block["_image"] = load_image(image)
            except SystemExit as e:
                print(f"경고: {section} 이미지를 건너뜁니다 ({e})", file=sys.stderr)
                block.pop("_image", None)
        spec[section] = block
    return spec


def encode_video(frames_dir: str, pattern: str, fps: int, out: str) -> bool:
    """ffmpeg로 프레임을 mp4로 묶는다. ffmpeg가 없으면 False."""
    exe = shutil.which("ffmpeg")
    if not exe:
        print("ffmpeg를 찾을 수 없습니다. 프레임만 생성했습니다. "
              "ffmpeg 설치 후 다음으로 묶으세요:\n"
              f"  ffmpeg -y -framerate {fps} -i {os.path.join(frames_dir, pattern)} "
              f"-c:v libx264 -pix_fmt yuv420p -crf 20 {out}", file=sys.stderr)
        return False
    cmd = [exe, "-y", "-loglevel", "error", "-framerate", str(fps),
           "-i", os.path.join(frames_dir, pattern), "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-crf", "20", out]
    subprocess.run(cmd, check=True)
    return True


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="세로 쇼츠(슬라이드 브리핑형) 생성")
    p.add_argument("--spec", help="슬라이드 스펙 JSON 경로")
    p.add_argument("--chart", help="차트 이미지 경로 (스펙보다 우선)")
    p.add_argument("--cartoon", help="카툰/인포그래픽 이미지 경로 (스펙보다 우선)")
    p.add_argument("--out-dir", default="_frames_slide", help="프레임 출력 폴더")
    p.add_argument("--video", help="완성 mp4 경로 (지정 시 ffmpeg로 인코딩)")
    p.add_argument("--fps", type=int, default=None, help="초당 프레임 (기본 30)")
    p.add_argument("--font", default=None, help="한글 폰트 파일 경로")
    p.add_argument("--start", type=int, default=0, help="시작 프레임 번호")
    p.add_argument("--end", type=int, default=None, help="끝 프레임 번호(제외)")
    a = p.parse_args(argv)

    set_font(a.font)
    spec = load_spec(a.spec)
    if a.font:
        set_font(a.font)
        spec["font"] = a.font
    # --chart / --cartoon 은 이미지 경로만 덮어쓴다(제목·칩 등 다른 설정은 유지)
    if a.chart:
        spec.setdefault("chart", {})["_image"] = load_image(a.chart)
    if a.cartoon:
        spec.setdefault("visual", {})["_image"] = load_image(a.cartoon)
    if not spec.get("summary") and not spec.get("title"):
        raise SystemExit("--spec 파일에 title 또는 summary 가 필요합니다")
    fps = int(a.fps or spec.get("fps") or FPS)
    if fps <= 0:
        raise SystemExit("--fps 는 1 이상이어야 합니다")

    os.makedirs(a.out_dir, exist_ok=True)
    scenes = build_scenes(spec)
    total = int(round(scenes[-1][1] * fps)) if scenes else 0
    end = min(a.end or total, total)
    for n in range(a.start, end):
        frame = render_frame(n / fps, scenes, spec)
        frame.convert("RGB").save(os.path.join(a.out_dir, "f_%05d.jpg" % n),
                                  quality=93, subsampling=1)
    print(json.dumps({"frames": [a.start, end], "fps": fps,
                      "seconds": round((end - a.start) / fps, 2),
                      "scenes": [k for _, _, k in scenes]}, ensure_ascii=False))

    if a.video:
        encode_video(a.out_dir, "f_%05d.jpg", fps, a.video)
        print(a.video)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
