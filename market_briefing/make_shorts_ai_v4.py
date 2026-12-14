#!/usr/bin/env python3
"""나레이션 + 하이라이트 카드 쇼츠 (v4 포맷) — 1080×1920, 30fps.

`tts_narration.py`가 만든 나레이션 mp3와 문장 타임스탬프(marks.json)를 받아
문장 경계에 맞춰 씬과 자막을 입히고, 마지막에 나레이션 오디오까지 합쳐 mp4로 만든다.
테마(배경·폰트·색·애니메이션)는 `make_shorts_slide.py`를 그대로 쓴다.

쇼츠 v4 확정 구성
-----------------
인트로(AI 클립) → 수치 카드 → 차트 → **하이라이트 종목 카드**(우량주 급등·연속 상승) →
급락 종목 → 이미지 카드 → 다음 주 체크리스트 → 브랜드.
자막은 나레이션 문장 시각에 맞춰 하단에 뜨고, 화면 표기는 대본 원문(유가·BOJ)을 그대로 쓴다.

사용 예
-------
    # 1) AI 클립 → 프레임
    ffmpeg -i ai_clip.mp4 -vf fps=24,scale=-2:1920 ai_frames/a_%04d.jpg
    # 2) 나레이션 (문장 타임스탬프 포함)
    python3 tts_narration.py narration.txt narration.mp3 --rate +20%
    # 3) 렌더 + 오디오 합치기
    python3 make_shorts_ai_v4.py --spec ai_v4_spec.json --out-dir _frames_v4 --video shorts_v4.mp4

스펙(JSON) 형식 — 모든 키는 선택. `examples/ai_v4_spec.json` 참고
---------------------------------------------------------------
{
  "clip_dir": "ai_frames", "clip_fps": 24, "slow": 0.72,
  "narration": {"audio": "narration.mp3", "marks": "narration.mp3.marks.json"},
  "tail": 0.6,                          // 마지막 문장 뒤 여운(초)
  "bgm": {"audio": "bgm.mp3", "volume": 0.12},   // 선택
  "scenes": [
    {"type": "intro", "from": {"sentence": 0},
     "kicker": "미국 증시 30초 마감", "title": ["유가 급락이", "살린 반도체"],
     "subtitle": "12월 11일(금) 미국 정규장 종가 기준", "footnote": "오늘의 하이라이트 종목 3"},
    {"type": "metric", "from": {"sentence": 1}, "heading": "유가가 이번 주를 흔들었습니다",
     "cards": [{"label": "WTI 서부텍사스유", "value": "-5.75%", "color": "red",
                "note": "77.20달러 · 8월 초 이후 최저"}],
     "note": "이란 긴장 완화 → 위험 프리미엄 축소"},
    {"type": "chart", "from": {"sentence": 2}, "title": "무엇이 올랐나",
     "subtitle": "12월 11일(금) 종가 · 등락률", "image": "chart.png", "crop": [0, 252, 1840, 1104],
     "chips": [{"label": "나스닥", "value": "+1.09%", "color": "green"}], "note": "S&P500 +0.28%"},
    {"type": "highlights", "from": {"sentence": 3}, "kicker": "오늘의 하이라이트",
     "title": "종목별로 보면", "cards": [
       {"tag": "우량주 급등", "tag_color": "green", "name": "마이크론  MU", "value": "+6.62%",
        "color": "green", "right": "756.75달러", "note": "차량용 D램 LPDDR6 인증 샘플 출하"},
       {"tag": "4거래일 연속 상승", "tag_color": "gold", "name": "브로드컴  AVGO", "value": "+8.72%",
        "color": "green", "right": "350.80달러", "note": "AI 칩 매출 +245% · 주간 +10.6%"}],
     "footnote": "지수가 3% 빠진 한 주, 브로드컴은 두 자릿수 상승"},
    {"type": "rows", "from": {"sentence": 4}, "title": "반대로 유가에 직격탄",
     "subtitle": "우량 에너지주 5%대 급락",
     "rows": [{"name": "셰브론  CVX", "value": "-5.50%", "color": "red"}],
     "note": "유가 하락 → 정유주 약세 · 항공주 급등"},
    {"type": "image", "from": {"sentence": 5}, "title": "그래도 2주 연속 하락",
     "image": "cartoon.png",
     "pills": [{"label": "다우", "value": "-3.48%", "color": "gold"}], "note": "연준의 매파적 인상도 부담"},
    {"type": "checklist", "from": {"sentence": 6}, "title": "다음 주 체크포인트",
     "subtitle": "방향을 가를 세 가지",
     "items": [{"date": "12/15", "head": "오라클 실적", "sub": "클라우드 성장·데이터센터 자금조달"}],
     "note": "수치는 12월 11일 종가 기준 · 투자 권유 아님", "brand": "YOUR CHANNEL"}
  ],
  "captions": [
    {"from": {"sentence": 0, "offset": 0.15}, "to": {"sentence": 1, "offset": -0.05},
     "text": "유가 급락이 뉴욕 증시를 살렸습니다", "color": "white"}
  ]
}

`from`/`to`는 초(숫자) 또는 `{"sentence": 문장번호, "offset": 초}`로 쓴다.
문장번호는 marks.json 순서(0부터)이고, offset으로 조금 앞/뒤로 민다.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter

import make_shorts_slide as S

W, H = S.W, S.H
FPS = 30
FADE = 0.3


# ---------------------------------------------------------------- 입력
def load_marks(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        marks = json.load(fh)
    if not isinstance(marks, list) or not marks:
        raise SystemExit(f"marks.json 형식이 아닙니다: {path}")
    out = []
    for m in marks:
        out.append({"t": float(m["t"]), "d": float(m.get("d", 0)),
                    "text": m.get("text", ""), "display": m.get("display", m.get("text", ""))})
    return out


def ref_time(ref, marks: list[dict], total: float) -> float | None:
    if ref is None:
        return None
    if isinstance(ref, (int, float)):
        return float(ref)
    if isinstance(ref, dict):
        i = int(ref.get("sentence", 0))
        off = float(ref.get("offset", 0))
        if 0 <= i < len(marks):
            return marks[i]["t"] + off
        return total + off
    raise SystemExit(f"from/to 형식이 잘못됐습니다: {ref!r}")


def build_timeline(spec: dict, marks: list[dict], total: float) -> list[dict]:
    scenes = spec.get("scenes") or []
    if not scenes:
        raise SystemExit("스펙에 scenes 가 없습니다")
    for sc in scenes:
        if sc.get("type") not in BUILDERS:
            raise SystemExit(f"모르는 scene type: {sc.get('type')} (가능: {', '.join(BUILDERS)})")
    starts, prev = [], 0.0
    for sc in scenes:
        t0 = ref_time(sc.get("from"), marks, total)
        t0 = prev if t0 is None else max(t0, prev)
        starts.append(t0)
        prev = t0 + 0.4
    tl = []
    for i, sc in enumerate(scenes):
        s = starts[i]
        e = starts[i + 1] if i + 1 < len(scenes) else total
        if e - s < 0.6:
            e = s + 0.6
        tl.append({"start": s, "end": e, "scene": sc})
    return tl


class Assets:
    """AI 클립 프레임과 이미지 파일을 필요할 때 읽는다."""

    def __init__(self, spec: dict, base_dir: str):
        self.spec = spec
        self.base_dir = base_dir
        clip_dir = self.resolve(spec.get("clip_dir") or "ai_frames")
        pattern = spec.get("clip_pattern") or "a_*.jpg"
        self.frames: list[str] = []
        for pat in (pattern, "a_*.jpg", "a_*.jpeg", "a_*.png", "*.jpg", "*.png"):
            found = sorted(glob.glob(os.path.join(clip_dir, pat))) if os.path.isdir(clip_dir) else []
            if found:
                self.frames = found
                break
        self.clip_fps = float(spec.get("clip_fps") or 24)
        self.slow = float(spec.get("slow") or 1.0)
        self._blur: dict[int, Image.Image] = {}
        self._images: dict[str, Image.Image | None] = {}

    def resolve(self, path: str | None) -> str | None:
        if not path:
            return None
        if os.path.isabs(path) or os.path.exists(path):
            return path
        alt = os.path.join(self.base_dir, path)
        return alt if os.path.exists(alt) else path

    def image(self, path: str | None, crop=None) -> Image.Image | None:
        path = self.resolve(path)
        if not path:
            return None
        key = f"{path}|{crop}"
        if key in self._images:
            return self._images[key]
        if not os.path.exists(path):
            print(f"경고: 이미지가 없습니다 → {path}", file=sys.stderr)
            self._images[key] = None
            return None
        im = Image.open(path).convert("RGB")
        if crop and len(crop) == 4:
            im = im.crop(tuple(int(v) for v in crop))
        self._images[key] = im
        return im

    def _frame_index(self, t: float) -> int:
        idx = int(t / self.slow * self.clip_fps)
        return max(0, min(len(self.frames) - 1, idx))

    def frame(self, t: float) -> Image.Image | None:
        if not self.frames:
            return None
        im = Image.open(self.frames[self._frame_index(t)]).convert("RGB")
        return im.resize((W, H), Image.LANCZOS)

    def footage(self, t: float) -> Image.Image:
        fr = self.frame(t)
        if fr is None:
            return S.bg_image().convert("RGBA")
        return Image.alpha_composite(fr.convert("RGBA"), GRAD)

    def blurred(self, t: float) -> Image.Image:
        fr = self.frame(t)
        if fr is None:
            return S.bg_image().convert("RGBA")
        key = self._frame_index(t) // 6
        if key not in self._blur:
            im = fr.filter(ImageFilter.GaussianBlur(18))
            dark = Image.new("RGBA", (W, H), (6, 11, 22, 190))
            self._blur[key] = Image.alpha_composite(im.convert("RGBA"), dark)
        return self._blur[key]


def _grad() -> Image.Image:
    g = Image.new("L", (1, H))
    px = g.load()
    for y in range(H):
        p = y / (H - 1)
        if p < 0.55:
            v = 0.45 + (0.10 - 0.45) * (p / 0.55)
        else:
            v = 0.10 + (0.80 - 0.10) * ((p - 0.55) / 0.45)
        px[0, y] = int(v * 255)
    g = g.resize((W, H))
    ov = Image.new("RGBA", (W, H), (4, 8, 16, 255))
    ov.putalpha(g)
    return ov


GRAD = _grad()


# ---------------------------------------------------------------- 공통 조각
def pace(dur: float) -> float:
    """짧은 씬에서는 등장 애니메이션 간격을 줄인다."""
    return max(0.35, min(1.0, dur / 6.0))


def pill(d, x, y, w, h, label, value, col, alpha=255, lsize=30, vsize=44):
    d.rounded_rectangle([x, y, x + w, y + h], radius=22, fill=(14, 22, 38, int(225 * alpha / 255)),
                        outline=col + (int(140 * alpha / 255),), width=2)
    S.draw_text(d, (x + 26, y + 16), label, lsize, (198, 210, 228), alpha=alpha)
    S.draw_text(d, (x + 26, y + 14 + lsize + 12), value, vsize, col, bold=1, alpha=alpha)


def tag(d, x, y, text, col, alpha=255, size=26) -> int:
    tw = d.textlength(text, font=S.f(size))
    d.rounded_rectangle([x, y, x + tw + 44, y + size + 24], radius=25,
                        fill=col + (int(38 * alpha / 255),), outline=col + (int(120 * alpha / 255),),
                        width=2)
    S.draw_text(d, (x + 22, y + 10), text, size, col, bold=1, alpha=alpha)
    return int(tw + 44)


def header(d, t, k, title, kicker=None, kicker_col=None, title_size=66, title_y=208):
    if kicker:
        a, dy = S.appear((t - 0.05 * k) / (0.4 * k))
        S.draw_text(d, (72, title_y - 52 + dy), kicker, 34, kicker_col or S.GOLD, bold=1, alpha=a)
    a, dy = S.appear((t - 0.15 * k) / (0.4 * k))
    S.draw_text(d, (72, title_y + dy), title, S.fit_size(title, W - 144, title_size, 40),
                S.WHITE, bold=2, alpha=a)


def card(d, top, height, outline, alpha, fill_alpha=232):
    d.rounded_rectangle([56, top, W - 56, top + height], radius=30,
                        fill=(14, 22, 38, int(fill_alpha * alpha / 255)),
                        outline=outline + (int(150 * alpha / 255),), width=3)


# ---------------------------------------------------------------- 장면들
def scene_intro(t, dur, sc, A: Assets) -> Image.Image:
    k = pace(dur)
    img = A.footage(t)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    a0, _ = S.appear((t - 0.02 * k) / (0.5 * k))
    d.rounded_rectangle([40, 240, W - 40, 900], radius=40, fill=(5, 9, 18, int(160 * a0 / 255)))

    if sc.get("kicker"):
        a, dy = S.appear((t - 0.05 * k) / (0.45 * k))
        w = S.text_width(sc["kicker"], 30) + 72
        d.rounded_rectangle([72, 276 + dy, 72 + w, 336 + dy], radius=30,
                            fill=(43, 214, 138, int(40 * a / 255)))
        S.draw_text(d, (96, 289 + dy), sc["kicker"], 30, S.GREEN, alpha=a)

    y = 382
    lines = sc.get("title") or []
    if isinstance(lines, str):
        lines = [lines]
    for i, line in enumerate(lines):
        a, dy = S.appear((t - (0.22 + i * 0.12) * k) / (0.55 * k))
        size = S.fit_size(line, W - 144, 112, 56)
        S.draw_text(d, (72, y + dy), line, size, S.WHITE if i == 0 else S.GREEN, bold=2, alpha=a)
        y += int(size * 1.18)

    if sc.get("subtitle"):
        a2, _ = S.appear((t - 0.85 * k) / (0.5 * k))
        lw = int(300 * S.ease_out(max(0.0, min(1.0, (t - 0.9 * k) / (0.45 * k)))))
        d.rounded_rectangle([76, y + 24, 76 + lw, y + 32], radius=4, fill=S.GOLD + (a2,))
        S.draw_text(d, (72, y + 66), sc["subtitle"],
                    S.fit_size(sc["subtitle"], W - 144, 44, 26), (236, 242, 250), alpha=a2)
        y += 130

    if sc.get("footnote"):
        a3, dy3 = S.appear((t - 1.4 * k) / (0.5 * k))
        S.draw_text(d, (72, y + 20 + dy3), sc["footnote"],
                    S.fit_size(sc["footnote"], W - 144, 42, 24), S.GOLD, bold=1, alpha=a3)
    return Image.alpha_composite(img, ov)


def scene_metric(t, dur, sc, A: Assets) -> Image.Image:
    k = pace(dur)
    img = A.footage(t)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    y = 150
    if sc.get("heading"):
        a, _ = S.appear((t - 0.05 * k) / (0.35 * k))
        w = S.text_width(sc["heading"], 34) + 120
        d.rounded_rectangle([W // 2 - int(w) // 2, 150, W // 2 + int(w) // 2, 214], radius=32,
                            fill=(6, 10, 20, int(165 * a / 255)))
        S.draw_text(d, (W // 2, 166), sc["heading"], 34, (226, 233, 245), anchor="ma", alpha=a)
        y = 280

    cards = sc.get("cards") or []
    top = y
    for i, c in enumerate(cards):
        col = S.col_of(c.get("color"), S.RED)
        a, dy = S.appear((t - (0.12 + i * 0.5) * k) / (0.45 * k))
        tall = bool(c.get("note"))
        h = 350 if tall else 170
        if a > 0:
            card(d, top + dy, h, col, a)
            S.draw_text(d, (100, top + 32 + dy), c.get("label", ""), 38, (198, 210, 228), alpha=a)
            if tall:
                S.draw_text(d, (100, top + 104 + dy), c.get("value", ""), 120, col, bold=2, alpha=a)
                S.draw_text(d, (100, top + 268 + dy), c.get("note", ""),
                            S.fit_size(c.get("note", ""), W - 220, 36, 22), S.WHITE, alpha=a)
            else:
                S.draw_text(d, (100, top + 80 + dy), c.get("value", ""),
                            S.fit_size(c.get("value", ""), W - 200, 56, 28), col, bold=1, alpha=a)
        top += h + 30

    if sc.get("note"):
        a, dy = S.appear((t - 1.0 * k) / (0.45 * k))
        top = min(H - 120, top + 10)
        d.rounded_rectangle([64, top + dy, W - 64, top + 72 + dy], radius=22,
                            fill=(8, 13, 24, int(190 * a / 255)))
        S.draw_text(d, (100, top + 16 + dy), sc["note"],
                    S.fit_size(sc["note"], W - 220, 38, 24), S.WHITE, alpha=a)
    return Image.alpha_composite(img, ov)


def scene_chart(t, dur, sc, A: Assets) -> Image.Image:
    k = pace(dur)
    img = S.bg_image().convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    a, dy = S.appear((t - 0.05 * k) / (0.4 * k))
    S.draw_text(d, (W // 2, 176 + dy), sc.get("title", ""),
                S.fit_size(sc.get("title", ""), W - 120, 70, 40), S.WHITE,
                anchor="ma", bold=2, alpha=a)
    if sc.get("subtitle"):
        a2, _ = S.appear((t - 0.2 * k) / (0.4 * k))
        S.draw_text(d, (W // 2, 264 + dy), sc["subtitle"], 34, S.GRAY, anchor="ma", alpha=a2)
    img = Image.alpha_composite(img, ov)

    chips = sc.get("chips") or []
    img_obj = A.image(sc.get("image"), sc.get("crop"))
    if img_obj is not None:
        cw = W - 112
        ch = int(sc.get("chart_height") or (596 if chips else 820))
        p = max(0.0, min(1.0, (t - 0.2 * k) / max(0.6, dur * 0.6)))
        cardimg = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
        inner = S.fit_card(img_obj, (cw, ch), 1.0, 1.05, p, pad=14)
        cardimg.paste(inner, ((cw - inner.width) // 2, (ch - inner.height) // 2))
        cardimg.putalpha(S.card_mask((cw, ch), 26))
        pos_y = 322 + int((1 - S.ease_out(min(1, (t - 0.1 * k) / 0.5))) * 26)
        img.alpha_composite(cardimg, (56, pos_y))
        chips_top = pos_y + ch + 54
    else:
        chips_top = 420

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    if chips:
        per_row = 3 if len(chips) >= 3 else max(1, len(chips))
        gap = 18
        cwid = int((W - 128 - gap * (per_row - 1)) / per_row)
        for i, chip in enumerate(chips):
            col = S.col_of(chip.get("color"), S.GREEN if str(chip.get("value", "")).startswith("+") else S.RED)
            a, dy = S.appear((t - (0.55 + i * 0.22) * k) / (0.4 * k))
            if a <= 0:
                continue
            row, col_i = divmod(i, per_row)
            x = 64 + col_i * (cwid + gap)
            pill(d, x, chips_top + row * 156 + dy, cwid, 138, chip.get("label", ""),
                 chip.get("value", ""), col, alpha=a, lsize=28, vsize=40)

    if sc.get("note"):
        a, dy = S.appear((t - 1.2 * k) / (0.4 * k))
        rows = (len(chips) + 2) // 3 if chips else 0
        ny = min(H - 90, chips_top + rows * 156 + 6)
        S.draw_text(d, (W // 2, ny + dy), sc["note"], 34, (206, 216, 232), anchor="ma", alpha=a)
    return Image.alpha_composite(img, ov)


def scene_highlights(t, dur, sc, A: Assets) -> Image.Image:
    """하이라이트 종목 카드 — 우량주 급등/급락, 연속 상승 추세."""
    k = pace(dur)
    img = S.bg_image().convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    header(d, t, k, sc.get("title", "종목별로 보면"), sc.get("kicker"), S.GOLD, 66, 208)

    cards = sc.get("cards") or []
    top0 = 320
    foot = 110 if sc.get("footnote") else 60
    avail = H - 90 - foot - top0
    pitch = min(366, avail // max(1, len(cards)))
    h = min(330, pitch - 36)
    for i, c in enumerate(cards):
        a, dy = S.appear((t - (0.25 + i * 0.45) * k) / (0.45 * k))
        if a <= 0:
            continue
        top = top0 + i * pitch + dy
        col = S.col_of(c.get("color"), S.GREEN)
        card(d, top, h, col, a)
        if c.get("tag"):
            tag(d, 88, top + 24, c["tag"], S.col_of(c.get("tag_color"), S.GOLD), alpha=a)
        S.draw_text(d, (88, top + 88), c.get("name", ""), 34, (198, 210, 228), alpha=a)
        vs = 104 if h >= 300 else 84
        S.draw_text(d, (88, top + 132), c.get("value", ""), vs, col, bold=2, alpha=a)
        if c.get("right"):
            S.draw_text(d, (W - 88, top + 162), c["right"], 42, S.WHITE, anchor="ra", bold=1, alpha=a)
        if c.get("note"):
            S.draw_text(d, (88, top + h - 72), c["note"],
                        S.fit_size(c["note"], W - 220, 34, 22), (214, 224, 240), alpha=a)

    if sc.get("footnote"):
        a, dy = S.appear((t - (0.25 + len(cards) * 0.45) * k) / (0.45 * k))
        top = min(H - 150, top0 + len(cards) * pitch + 10)
        d.rounded_rectangle([56, top + dy, W - 56, top + 80 + dy], radius=22,
                            fill=(8, 13, 24, int(200 * a / 255)))
        S.draw_text(d, (88, top + 18 + dy), sc["footnote"],
                    S.fit_size(sc["footnote"], W - 220, 33, 22), S.GOLD, alpha=a)
    return Image.alpha_composite(img, ov)


def scene_rows(t, dur, sc, A: Assets) -> Image.Image:
    k = pace(dur)
    img = S.bg_image().convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    a, dy = S.appear((t - 0.05 * k) / (0.4 * k))
    S.draw_text(d, (72, 200 + dy), sc.get("title", ""),
                S.fit_size(sc.get("title", ""), W - 144, 62, 38), S.WHITE, bold=2, alpha=a)
    if sc.get("subtitle"):
        a2, _ = S.appear((t - 0.2 * k) / (0.4 * k))
        S.draw_text(d, (72, 288 + dy), sc["subtitle"],
                    S.fit_size(sc["subtitle"], W - 144, 40, 26), S.RED, alpha=a2)

    rows = sc.get("rows") or []
    top0 = 470
    pitch = min(200, (H - 260 - top0) // max(1, len(rows)))
    for i, r in enumerate(rows):
        a, dy = S.appear((t - (0.3 + i * 0.3) * k) / (0.45 * k))
        if a <= 0:
            continue
        top = top0 + i * pitch + dy
        col = S.col_of(r.get("color"), S.RED)
        d.rounded_rectangle([56, top, W - 56, top + 168], radius=26, fill=(14, 22, 38, int(230 * a / 255)),
                            outline=col + (int(120 * a / 255),), width=2)
        S.draw_text(d, (92, top + 58), r.get("name", ""), 44, (214, 224, 240), alpha=a)
        S.draw_text(d, (W - 92, top + 48), r.get("value", ""), 68, col, anchor="ra", bold=1, alpha=a)

    if sc.get("note"):
        a, dy = S.appear((t - (0.3 + len(rows) * 0.3 + 0.4) * k) / (0.4 * k))
        S.draw_text(d, (W // 2, 1072 + dy), sc["note"],
                    S.fit_size(sc["note"], W - 140, 34, 22), S.GRAY, anchor="ma", alpha=a)
    return Image.alpha_composite(img, ov)


def scene_image(t, dur, sc, A: Assets) -> Image.Image:
    k = pace(dur)
    img = S.bg_image().convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    a, dy = S.appear((t - 0.05 * k) / (0.35 * k))
    S.draw_text(d, (W // 2, 172 + dy), sc.get("title", ""),
                S.fit_size(sc.get("title", ""), W - 120, 68, 40), S.WHITE,
                anchor="ma", bold=2, alpha=a)
    img = Image.alpha_composite(img, ov)

    pills = sc.get("pills") or []
    img_obj = A.image(sc.get("image"), sc.get("crop"))
    if img_obj is not None:
        cw = W - 112
        ch = int(sc.get("image_height") or (540 if pills else 900))
        p = max(0.0, min(1.0, (t - 0.1 * k) / max(0.6, dur * 0.8)))
        cardimg = Image.new("RGBA", (cw, ch), (255, 255, 255, 255))
        if (sc.get("fit") or "cover").lower() == "contain":
            inner = S.fit_card(img_obj, (cw, ch), 1.0, 1.02, p, pad=20)
        else:
            inner = S.ken_burns(img_obj, (cw, ch), 1.02, 1.08, p)
        cardimg.paste(inner, ((cw - inner.width) // 2, (ch - inner.height) // 2))
        cardimg.putalpha(S.card_mask((cw, ch), 26))
        img.alpha_composite(cardimg, (56, 300))

    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    if pills:
        n = len(pills)
        per_row = 3 if n >= 3 else n
        gap = 28
        w = int((W - 128 - gap * (per_row - 1)) / per_row)
        for i, p_ in enumerate(pills):
            a, dy = S.appear((t - (0.4 + i * 0.25) * k) / (0.45 * k))
            if a <= 0:
                continue
            row, ci = divmod(i, per_row)
            x = 64 + ci * (w + gap)
            top = 900 + row * 150 + dy
            col = S.col_of(p_.get("color"), S.GOLD)
            d.rounded_rectangle([x, top, x + w, top + 132], radius=24,
                                fill=(14, 22, 38, int(228 * a / 255)),
                                outline=col + (int(120 * a / 255),), width=2)
            S.draw_text(d, (x + w // 2, top + 22), p_.get("label", ""), 30, (198, 210, 228),
                        anchor="ma", alpha=a)
            S.draw_text(d, (x + w // 2, top + 62), p_.get("value", ""), 46, col,
                        anchor="ma", bold=1, alpha=a)

    if sc.get("note"):
        a, dy = S.appear((t - 1.1 * k) / (0.4 * k))
        S.draw_text(d, (W // 2, 1080 + dy), sc["note"],
                    S.fit_size(sc["note"], W - 140, 34, 22), (196, 208, 226), anchor="ma", alpha=a)
    return Image.alpha_composite(img, ov)


def scene_checklist(t, dur, sc, A: Assets) -> Image.Image:
    k = pace(dur)
    img = A.blurred(t)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    a, dy = S.appear((t - 0.05 * k) / (0.4 * k))
    S.draw_text(d, (W // 2, 186 + dy), sc.get("title", ""),
                S.fit_size(sc.get("title", ""), W - 120, 64, 38), S.WHITE, anchor="ma", bold=2, alpha=a)
    if sc.get("subtitle"):
        a2, _ = S.appear((t - 0.2 * k) / (0.4 * k))
        S.draw_text(d, (W // 2, 276 + dy), sc["subtitle"], 36, S.GOLD, anchor="ma", alpha=a2)

    items = sc.get("items") or []
    for i, it in enumerate(items):
        a, dy = S.appear((t - (0.35 + i * 0.4) * k) / (0.45 * k))
        if a <= 0:
            continue
        top = 388 + i * 232 + dy
        d.rounded_rectangle([64, top, W - 64, top + 200], radius=28, fill=(12, 19, 33, int(234 * a / 255)),
                            outline=S.GOLD + (int(90 * a / 255),), width=2)
        if it.get("date"):
            d.rounded_rectangle([88, top + 38, 268, top + 102], radius=18,
                                fill=(245, 194, 74, int(38 * a / 255)))
            S.draw_text(d, (178, top + 50), it["date"], 40, S.GOLD, anchor="ma", bold=1, alpha=a)
            tx = 300
        else:
            tx = 92
        S.draw_text(d, (tx, top + 42), it.get("head", ""),
                    S.fit_size(it.get("head", ""), W - tx - 60, 46, 26), S.WHITE, bold=1, alpha=a)
        if it.get("sub"):
            S.draw_text(d, (92, top + 128), it["sub"],
                        S.fit_size(it["sub"], W - 184, 30, 20), (196, 208, 226), alpha=a)

    if sc.get("note"):
        a, dy = S.appear((t - (0.6 + len(items) * 0.4) * k) / (0.45 * k))
        S.draw_text(d, (W // 2, 1102 + dy), sc["note"],
                    S.fit_size(sc["note"], W - 140, 28, 18), S.GRAY, anchor="ma", alpha=a)
    if sc.get("brand"):
        a4, dy4 = S.appear((t - (0.9 + len(items) * 0.4) * k) / (0.5 * k))
        S.draw_text(d, (W // 2, 1150 + dy4), sc["brand"], 44, S.WHITE, anchor="ma", bold=2, alpha=a4)
    return Image.alpha_composite(img, ov)


BUILDERS = {
    "intro": scene_intro,
    "metric": scene_metric,
    "chart": scene_chart,
    "highlights": scene_highlights,
    "rows": scene_rows,
    "image": scene_image,
    "checklist": scene_checklist,
}


# ---------------------------------------------------------------- 자막
def caption(img: Image.Image, t: float, caps: list[dict]) -> Image.Image:
    for cap in caps:
        if not (cap["start"] <= t < cap["end"]):
            continue
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        fin = S.ease_out(max(0.0, min(1.0, (t - cap["start"]) / 0.22)))
        fout = S.ease_out(max(0.0, min(1.0, (cap["end"] - t) / 0.22)))
        al = int(255 * min(fin, fout))
        if al <= 2:
            return img
        dy = int((1 - fin) * 24)
        text = cap.get("text", "")
        col = S.col_of(cap.get("color"), S.WHITE)
        size = 58
        while d.textlength(text, font=S.f(size)) > 840 and size > 36:
            size -= 2
        tw = d.textlength(text, font=S.f(size))
        bw = int(tw + 88)
        top = 1302 + dy
        bh = size + 62
        d.rounded_rectangle([W // 2 - bw // 2, top, W // 2 + bw // 2, top + bh], radius=24,
                            fill=(8, 13, 24, int(212 * al / 255)))
        d.rounded_rectangle([W // 2 - bw // 2, top, W // 2 + bw // 2, top + bh], radius=24,
                            outline=col + (int(120 * al / 255),), width=2)
        S.draw_text(d, (W // 2, top + 28), text, size, col, anchor="ma", bold=1, alpha=al)
        return Image.alpha_composite(img, ov)
    return img


def render_frame(t: float, tl: list[dict], A: Assets, caps: list[dict]) -> Image.Image:
    idx = len(tl) - 1
    for i, seg in enumerate(tl):
        if seg["start"] <= t < seg["end"]:
            idx = i
            break
    seg = tl[idx]
    cur = BUILDERS[seg["scene"]["type"]](t - seg["start"], seg["end"] - seg["start"], seg["scene"], A)
    if idx + 1 < len(tl):
        b = seg["end"]
        if b - t < FADE:
            nxt = tl[idx + 1]
            p = S.ease_out((t - (b - FADE)) / FADE)
            nimg = BUILDERS[nxt["scene"]["type"]](0.0, nxt["end"] - nxt["start"], nxt["scene"], A)
            cur = Image.blend(cur, nimg, p)
    return caption(cur, t, caps)


# ---------------------------------------------------------------- 오디오
def mux_audio(frames_dir: str, pattern: str, fps: int, out: str, audio: str,
              bgm: str | None = None, bgm_volume: float = 0.12, crf: int = 20) -> bool:
    """프레임 + 나레이션(+BGM)을 한 mp4로 합친다. 오디오가 짧으면 무음으로 채운다."""
    exe = shutil.which("ffmpeg")
    if not exe:
        print("ffmpeg를 찾을 수 없습니다. 프레임만 생성했습니다. 설치 후 다음으로 묶으세요:\n"
              f"  ffmpeg -y -framerate {fps} -i {os.path.join(frames_dir, pattern)} -i {audio} "
              f"-af apad -shortest -c:v libx264 -pix_fmt yuv420p -crf {crf} -c:a aac -b:a 192k {out}",
              file=sys.stderr)
        return False
    cmd = [exe, "-y", "-loglevel", "error", "-framerate", str(fps),
           "-i", os.path.join(frames_dir, pattern), "-i", audio]
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", bgm]
        fc = (f"[2:a]volume={bgm_volume}[bg];"
              f"[1:a][bg]amix=inputs=2:duration=longest:normalize=0,apad[a]")
        cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a", "-af", "apad"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf),
            "-c:a", "aac", "-b:a", "192k", "-shortest", out]
    subprocess.run(cmd, check=True)
    return True


# ---------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="나레이션 + 하이라이트 카드 쇼츠(v4 포맷)")
    p.add_argument("--spec", required=True, help="스펙 JSON 경로")
    p.add_argument("--out-dir", default="_frames_v4", help="프레임 출력 폴더")
    p.add_argument("--video", help="완성 mp4 경로")
    p.add_argument("--audio", help="나레이션 mp3 (스펙보다 우선)")
    p.add_argument("--bgm", help="배경음 mp3 (스펙보다 우선)")
    p.add_argument("--no-audio", action="store_true", help="영상만 만든다")
    p.add_argument("--fps", type=int, default=None, help="초당 프레임 (기본 30)")
    p.add_argument("--font", default=None, help="한글 폰트 파일 경로")
    p.add_argument("--start", type=int, default=0, help="시작 프레임 번호")
    p.add_argument("--end", type=int, default=None, help="끝 프레임 번호(제외)")
    a = p.parse_args(argv)

    base_dir = os.path.dirname(os.path.abspath(a.spec))
    with open(a.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    S.set_font(a.font or spec.get("font"))

    narration = spec.get("narration") or {}
    audio = a.audio or narration.get("audio")
    marks_path = narration.get("marks") or (f"{audio}.marks.json" if audio else None)
    if not marks_path:
        raise SystemExit("스펙 narration.marks(또는 narration.audio)가 필요합니다")
    marks_path = marks_path if os.path.isabs(marks_path) or os.path.exists(marks_path) \
        else os.path.join(base_dir, marks_path)
    marks = load_marks(marks_path)

    tail = float(spec.get("tail", 0.6))
    total = round(marks[-1]["t"] + marks[-1]["d"] + tail, 3)
    tl = build_timeline(spec, marks, total)

    caps = []
    for c in spec.get("captions") or []:
        start = ref_time(c.get("from"), marks, total)
        end = ref_time(c.get("to"), marks, total)
        if start is None or end is None or end <= start:
            continue
        caps.append({"start": start, "end": end, "text": c.get("text", ""), "color": c.get("color")})

    A = Assets(spec, base_dir)
    if not A.frames:
        print("경고: AI 클립 프레임이 없어 배경으로 대체합니다 (clip_dir 확인)", file=sys.stderr)

    fps = int(a.fps or spec.get("fps") or FPS)
    os.makedirs(a.out_dir, exist_ok=True)
    n_total = int(round(total * fps))
    end = min(a.end if a.end is not None else n_total, n_total)
    for n in range(a.start, end):
        render_frame(n / fps, tl, A, caps).convert("RGB").save(
            os.path.join(a.out_dir, "f_%05d.jpg" % n), quality=92, subsampling=1)

    print(json.dumps({"frames": [a.start, end], "fps": fps, "seconds": round((end - a.start) / fps, 2),
                      "total_seconds": total,
                      "scenes": [{"type": s["scene"]["type"], "start": round(s["start"], 2),
                                  "end": round(s["end"], 2)} for s in tl]},
                     ensure_ascii=False))

    if a.video:
        bgm = a.bgm or ((spec.get("bgm") or {}).get("audio") and A.resolve((spec["bgm"]).get("audio")))
        bgm_vol = float((spec.get("bgm") or {}).get("volume", 0.12))
        if a.no_audio or not audio:
            S.encode_video(a.out_dir, "f_%05d.jpg", fps, a.video)
        else:
            mux_audio(a.out_dir, "f_%05d.jpg", fps, a.video, A.resolve(audio), bgm, bgm_vol,
                      int(spec.get("crf", 20)))
        print(a.video)
    return 0


if __name__ == "__main__":
    sys.exit(main())
