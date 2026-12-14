#!/usr/bin/env python3
"""쇼츠 v6 — 실물 사진 컷편집형 (캡컷 수동편집 느낌) 렌더러.

1080x1920 / 30fps / 나레이션 문장 경계에 맞춘 컷편집.
- Wikimedia Commons·백악관·미 국방부 등 **실제 사진**을 풀스크린 cover 크롭 + Ken Burns
  (네온 박스·점선 UI 카드 없음. AI 티 나는 그래픽 0%)
- Pretendard Black 굵은 자막 + 두꺼운 검은 외곽선, 핵심어 노랑(#FFE600)/일반어 흰색
- whoosh / shutter / boom 효과음만 절제해서 믹싱
- 2프레임 화이트 플래시, 비네팅, 그레인
- H.264 CRF 26 (유튜브 웹 업로드용, faststart)

사용법
------
  # 1) 대본 → 나레이션 wav + durs.json
  python3 tts_v6.py --lines examples/v6_lines_daily_ko.json --out _tts/daily_ko

  # 2) 사진 내려받기(라이선스·저작자 기록)
  python3 tools/wikimedia_photos.py --map examples/v6_photos_daily.json --out _photos

  # 3) 스펙(컷 구성)대로 렌더
  python3 make_shorts_v6.py --spec examples/v6_spec_daily_ko.json \
      --photos _photos --tts _tts/daily_ko --stills          # 대표 프레임만 확인
  python3 make_shorts_v6.py --spec ... --video out/shorts.mp4 # MP4 렌더

스펙(JSON) 형식은 examples/v6_spec_daily_ko.json 주석 참고.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
SR = 44100
PREP = 1.14  # 켄번즈 오버스캔 배율

COLORS = {
    "white": (255, 255, 255),
    "yellow": (255, 230, 0),
    "red": (229, 50, 45),
    "offwhite": (243, 245, 248),
    "black": (0, 0, 0),
}
WHITE = COLORS["white"]
YELLOW = COLORS["yellow"]
RED = COLORS["red"]
OFFWHITE = COLORS["offwhite"]

# 실행 중 main()이 채우는 전역 상태
PHOTO_DIR = "_v6_photos"
TTS_DIR = "_v6_tts"
FONT_BLACK: str | None = None
FONT_BOLD: str | None = None
BRAND = {"name": "YOUR CHANNEL", "sub": "", "credit": ""}
SHOTS: list[dict] = []
STARTS: dict[str, float] = {}
END = 0.0
DURS: dict[str, dict] = {}
BRAND_KEY = ""


def die(msg: str) -> None:
    print(f"오류: {msg}", file=sys.stderr)
    raise SystemExit(2)


# ------------------------------------------------------------------ 스펙
def color_of(name) -> tuple[int, int, int] | None:
    if name is None:
        return None
    if isinstance(name, (list, tuple)):
        return tuple(int(v) for v in name)
    key = str(name).strip().lower()
    if key.startswith("#"):
        h = key.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    if key in COLORS:
        return COLORS[key]
    return WHITE


def to_segs(raw) -> list[tuple[str, tuple[int, int, int]]] | None:
    """[["텍스트","yellow"], ...] / "한 줄" / {"text":..,"color":..} 를 세그먼트 목록으로."""
    if raw is None:
        return None
    if isinstance(raw, str):
        return [(raw, WHITE)]
    out = []
    for item in raw:
        if isinstance(item, str):
            out.append((item, WHITE))
        elif isinstance(item, dict):
            out.append((item.get("text", ""), color_of(item.get("color"))))
        else:
            text, col = (list(item) + [None])[:2]
            out.append((text, color_of(col)))
    return out


def load_spec(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    if not spec.get("shots"):
        die(f"{path}: shots 가 비어 있습니다")
    return spec


def key_index(k: str) -> int:
    m = re.search(r"(\d+)$", k)
    return int(m.group(1)) if m else 0


def build_timeline(durs: dict, lead: float, gap: float, gaps: dict, tail: float,
                   brand_key: str) -> tuple[dict[str, float], float]:
    keys = sorted(durs.keys(), key=key_index)
    starts, t = {}, float(lead)
    for k in keys:
        starts[k] = round(t, 3)
        t += float(durs[k]["dur"]) + float(gaps.get(k, gap))
    end = round(starts[brand_key] + float(durs[brand_key]["dur"]) + tail, 3)
    return starts, end


def layout_shots(spec: dict, starts: dict, end: float, brand_key: str, pad: float) -> list[dict]:
    raw = spec["shots"]
    shots = []
    for i, sh in enumerate(raw):
        s = {
            "key": sh["key"],
            "photo": sh["photo"],
            "kb": sh.get("kb") or {},
            "badge": sh.get("badge"),
            "title": to_segs(sh.get("title")),
            "title_size": int(sh.get("title_size", 92)),
            "mid": to_segs(sh.get("mid")),
            "mid_size": int(sh.get("mid_size", 96)),
            "mid2": to_segs(sh.get("mid2")),
            "cap": to_segs(sh.get("cap")),
            "ticker": sh.get("ticker"),
            "tick_note": to_segs(sh.get("tick_note")),
        }
        s["start"] = 0.0 if i == 0 else round(starts[sh["key"]] - pad, 3)
        s["end"] = end if i == len(raw) - 1 else round(starts[raw[i + 1]["key"]] - pad, 3)
        if i == len(raw) - 1 and brand_key in starts:
            s["outro_at"] = round(starts[brand_key] - pad, 3)
        shots.append(s)
    return shots


# ------------------------------------------------------------------ 폰트/텍스트
_fc: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}


def resolve_fonts(spec: dict, black: str | None, bold: str | None) -> tuple[str, str]:
    here = os.path.dirname(os.path.abspath(__file__))
    cand_black = [black, os.environ.get("SHORTS_FONT_BLACK"),
                  spec.get("font_black"),
                  os.path.join(here, "assets", "fonts", "Pretendard-Black.otf"),
                  "/usr/share/fonts/truetype/noto/NotoSansCJK-Black.ttc",
                  "/usr/share/fonts/truetype/nanum/NanumGothicExtraBold.ttf",
                  "C:/Windows/Fonts/malgunbd.ttf"]
    cand_bold = [bold, os.environ.get("SHORTS_FONT_BOLD"),
                 spec.get("font_bold"),
                 os.path.join(here, "assets", "fonts", "Pretendard-Bold.otf"),
                 "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
                 "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
                 "C:/Windows/Fonts/malgunbd.ttf"]
    fb = next((p for p in cand_black if p and os.path.exists(p)), None)
    fbo = next((p for p in cand_bold if p and os.path.exists(p)), None) or fb
    if not fb:
        die("굵은 한글 폰트를 찾지 못했습니다. market_briefing/assets/fonts/Pretendard-Black.otf 를 "
            "내려받거나 --font-black / SHORTS_FONT_BLACK 로 지정하세요. (assets/fonts/README.md)")
    return fb, fbo


def font(size: int, black: bool = True) -> ImageFont.FreeTypeFont:
    k = (size, black)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FONT_BLACK if black else FONT_BOLD, size)
    return _fc[k]


def line_width(segs, size: int, black: bool = True) -> float:
    f = font(size, black)
    return sum(f.getlength(t) for t, _ in segs)


def draw_segs(layer, segs, size, cx=None, left=None, y=0, stroke=None, shadow=True, black=True):
    """segs: [(text, color)] 한 줄. cx면 가운데 정렬, left면 좌측 정렬."""
    f = font(size, black)
    stroke = int(round(size * 0.105)) if stroke is None else stroke
    total = line_width(segs, size, black)
    x = (cx - total / 2) if cx is not None else left
    if shadow:
        sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(sh)
        xx = x
        for txt, _ in segs:
            d.text((xx, y + max(3, size * 0.055)), txt, font=f, fill=(0, 0, 0, 165),
                   stroke_width=stroke, stroke_fill=(0, 0, 0, 165))
            xx += f.getlength(txt)
        sh = sh.filter(ImageFilter.GaussianBlur(max(3, size * 0.05)))
        layer.alpha_composite(sh)
    d = ImageDraw.Draw(layer)
    xx = x
    for txt, col in segs:
        d.text((xx, y), txt, font=f, fill=tuple(col) + (255,),
               stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
        xx += f.getlength(txt)


def split_lines(segs, size, max_w=930):
    """세그먼트 목록을 폭에 맞춰 줄바꿈. '\\n'은 강제 개행, 단어 단위로 넘긴다."""
    f = font(size)
    lines, cur, curw = [], [], 0.0

    def push():
        nonlocal cur, curw
        if cur:
            lines.append(cur)
            cur, curw = [], 0.0

    for txt, col in segs:
        for pi, part in enumerate(str(txt).split("\n")):
            if pi > 0:
                push()
            for tok in re.findall(r"\s*\S+\s*", part):
                w = f.getlength(tok)
                if curw + w > max_w and cur:
                    push()
                    tok = tok.lstrip()
                    w = f.getlength(tok)
                if w > max_w:  # 한 단어가 한 줄보다 길면 글자로 쪼갠다
                    buf = ""
                    for ch in tok:
                        cw = f.getlength(ch)
                        if curw + cw > max_w and (cur or buf):
                            if buf:
                                cur.append((buf, col))
                                buf = ""
                            push()
                            cw = f.getlength(ch)
                        buf += ch
                        curw += cw
                    if buf:
                        cur.append((buf, col))
                else:
                    cur.append((tok, col))
                    curw += w
    push()
    out = []
    for ln in lines:
        if not ln:
            continue
        if ln[0][0].strip() == "":
            ln[0] = (ln[0][0].lstrip(), ln[0][1])
        if ln[-1][0].strip() == "":
            ln[-1] = (ln[-1][0].rstrip(), ln[-1][1])
        if any(t for t, _ in ln):
            out.append([(t, c) for t, c in ln if t])
    return out


def text_block(layer, lines, size, y0, cx=W // 2, lh=1.16, **kw):
    y = y0
    for ln in lines:
        if ln:
            if ln[0][0].startswith(" "):
                ln[0] = (ln[0][0].lstrip(), ln[0][1])
            if ln[-1][0].endswith(" "):
                ln[-1] = (ln[-1][0].rstrip(), ln[-1][1])
            if len(ln) == 1 and ln[0][0] == "":
                continue
        draw_segs(layer, ln, size, cx=cx, y=y, **kw)
        y += int(size * lh)
    return y


# ------------------------------------------------------------------ 사진
_photo_cache: dict[str, Image.Image] = {}


def load_photo(name: str) -> Image.Image:
    if name in _photo_cache:
        return _photo_cache[name]
    path = name if os.path.isabs(name) else os.path.join(PHOTO_DIR, name)
    if not os.path.exists(path):
        die(f"사진이 없습니다: {path} (tools/wikimedia_photos.py 로 내려받으세요)")
    im = Image.open(path).convert("RGB")
    tw, th = int(W * PREP), int(H * PREP)
    sw, sh = im.size
    scale = max(tw / sw, th / sh)
    nw, nh = max(tw, int(round(sw * scale))), max(th, int(round(sh * scale)))
    im = im.resize((nw, nh), Image.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    im = im.crop((left, top, left + tw, top + th))
    # 색 보정: 대비/채도 살짝, 전체 톤은 조금 어둡게
    a = np.asarray(im).astype(np.float32) / 255.0
    mean = a.mean()
    a = (a - mean) * 1.07 + mean * 0.94
    lum = a @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    a = lum[..., None] + (a - lum[..., None]) * 1.12
    a = np.clip(a, 0, 1)
    im = Image.fromarray((a * 255).astype(np.uint8))
    _photo_cache[name] = im
    return im


def ken_burns(im: Image.Image, p: float, kb: dict) -> Image.Image:
    """p: 0..1 컷 진행도 → 1080x1920 프레임."""
    kb = {"z0": 1.0, "z1": 1.0, "cx0": 0.5, "cy0": 0.5, "cx1": 0.5, "cy1": 0.5, **kb}
    e = 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, p)))  # ease in-out
    z = kb["z0"] + (kb["z1"] - kb["z0"]) * e
    cx = kb["cx0"] + (kb["cx1"] - kb["cx0"]) * e
    cy = kb["cy0"] + (kb["cy1"] - kb["cy0"]) * e
    pw, ph = im.size
    ww, wh = pw / z, ph / z
    x = min(max(0.0, cx * pw - ww / 2), pw - ww)
    y = min(max(0.0, cy * ph - wh / 2), ph - wh)
    crop = im.crop((int(round(x)), int(round(y)), int(round(x + ww)), int(round(y + wh))))
    return crop.resize((W, H), Image.BILINEAR)


# ------------------------------------------------------------------ 오버레이(자막판)
def build_overlay(shot: dict, phase: str = "main") -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if phase == "brand":
        name = BRAND.get("name") or ""
        sub = BRAND.get("sub") or ""
        credit = BRAND.get("credit") or ""
        text_block(layer, [[(name, WHITE)]], 104 if len(name) <= 10 else 84, 760, cx=W // 2)
        if sub:
            text_block(layer, [[(sub, YELLOW)]], 52, 906, cx=W // 2)
        if credit:
            d = ImageDraw.Draw(layer)
            f = font(26, black=False)
            tw_credit = f.getlength(credit)
            d.rounded_rectangle([(W - tw_credit) / 2 - 22, 1798, (W + tw_credit) / 2 + 22, 1846],
                                radius=8, fill=(0, 0, 0, 120))
            d.text(((W - tw_credit) / 2, 1806), credit, font=f, fill=(228, 231, 236, 200))
        return layer

    if shot.get("badge"):
        d = ImageDraw.Draw(layer)
        f = font(34)
        txt = shot["badge"]
        bw = f.getlength(txt) + 44
        d.rounded_rectangle([76, 168, 76 + bw, 168 + 58], radius=6, fill=RED + (255,))
        d.text((76 + 22, 168 + 8), txt, font=f, fill=WHITE + (255,))

    if shot.get("title"):
        size = shot["title_size"]
        y0 = 262 if shot.get("badge") else 186
        if size >= 90:  # 좌측 정렬 큰 헤드라인
            lines = split_lines(shot["title"], size, max_w=930)
            yy = y0
            for ln in lines:
                draw_segs(layer, ln, size, left=76, y=yy, cx=None)
                yy += int(size * 1.14)
        else:  # 작은 제목 + 노란 세로 막대
            d = ImageDraw.Draw(layer)
            d.rectangle([76, y0 + 6, 76 + 7, y0 + size + 10], fill=YELLOW + (255,))
            lines = split_lines(shot["title"], size, max_w=880)
            yy = y0
            for ln in lines:
                draw_segs(layer, ln, size, left=104, y=yy, cx=None)
                yy += int(size * 1.2)

    if phase == "main" and shot.get("ticker"):
        rows = shot["ticker"]
        lab_size, val_size, gap = 54, 96, 32
        while True:
            fl, fv = font(lab_size, black=False), font(val_size)
            lab_w = max(fl.getlength(r[0]) for r in rows)
            val_w = max(fv.getlength(r[1]) for r in rows)
            if lab_w + gap + val_w <= 900 or val_size <= 60:
                break
            val_size -= 4
        x0 = (W - (lab_w + gap + val_w)) / 2
        line_h = int(val_size * 1.3)
        y0 = int(H * 0.365)
        d = ImageDraw.Draw(layer)
        yy = y0
        for lab, val, col in rows:
            col = color_of(col)
            ly = yy + int((val_size - lab_size) * 0.80)
            sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
            ds = ImageDraw.Draw(sh)
            ds.text((x0, ly + 4), lab, font=fl, fill=(0, 0, 0, 170),
                    stroke_width=4, stroke_fill=(0, 0, 0, 170))
            ds.text((x0 + lab_w + gap, yy + 6), val, font=fv, fill=(0, 0, 0, 170),
                    stroke_width=10, stroke_fill=(0, 0, 0, 170))
            layer.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
            d.text((x0, ly), lab, font=fl, fill=OFFWHITE + (255,),
                   stroke_width=4, stroke_fill=(0, 0, 0, 255))
            d.text((x0 + lab_w + gap, yy), val, font=fv, fill=col + (255,),
                   stroke_width=10, stroke_fill=(0, 0, 0, 255))
            yy += line_h
        d.rectangle([x0 - 26, y0 + int(val_size * 0.18), x0 - 21,
                     yy - line_h + int(val_size * 0.92)], fill=YELLOW + (235,))
        if shot.get("tick_note"):
            text_block(layer, split_lines(shot["tick_note"], 52, max_w=900), 52, yy + 92, cx=W // 2)

    if phase == "main" and shot.get("mid"):
        size = shot["mid_size"]
        lines = split_lines(shot["mid"], size, max_w=900)
        n = len(lines)
        y = int(H * 0.38) - (n - 1) * int(size * 1.14) // 2
        text_block(layer, lines, size, y, cx=W // 2)
        if shot.get("mid2"):
            text_block(layer, split_lines(shot["mid2"], 58, max_w=900), 58,
                       y + n * int(size * 1.14) + 26, cx=W // 2)

    if phase == "main" and shot.get("cap"):
        lines = split_lines(shot["cap"], 58, max_w=930)
        y = 1600 - (len(lines) - 1) * int(58 * 1.22) // 2
        text_block(layer, lines, 58, y, cx=W // 2)

    return layer


_overlays: dict[tuple[str, str], tuple[np.ndarray, np.ndarray]] = {}


def overlay_for(shot: dict, phase: str):
    k = (shot["key"], phase)
    if k not in _overlays:
        arr = np.asarray(build_overlay(shot, phase)).astype(np.float32)
        _overlays[k] = (arr[..., :3], arr[..., 3:4] / 255.0)
    return _overlays[k]


# ------------------------------------------------------------------ 비네팅/그레인
def build_vignette() -> np.ndarray:
    y = np.arange(H, dtype=np.float32)[:, None]
    x = np.arange(W, dtype=np.float32)[None, :]
    top = np.clip((560 - y) / 560, 0, 1) * 0.62
    bot = np.clip((y - 1180) / 620, 0, 1) * 0.72
    cx, cy = W * 0.5, H * 0.46
    d = np.sqrt(((x - cx) / (W * 0.62)) ** 2 + ((y - cy) / (H * 0.62)) ** 2)
    edge = np.clip((d - 0.62) / 0.75, 0, 1) * 0.42
    mask = 1.0 - np.clip(np.maximum(np.maximum(top, bot), edge), 0, 0.94)
    return mask[..., None].astype(np.float32)


VIG = build_vignette()
_rng = np.random.default_rng(7)
GRAIN = [(_rng.standard_normal((H // 2, W // 2)).astype(np.float32)) for _ in range(6)]


def add_grain(arr, idx, strength=2.7):
    g = GRAIN[idx % len(GRAIN)]
    g = np.repeat(np.repeat(g, 2, axis=0), 2, axis=1)[:H, :W]
    return arr + g[..., None] * strength


# ------------------------------------------------------------------ 프레임
def shot_at(t: float) -> dict:
    for s in SHOTS:
        if s["start"] <= t < s["end"]:
            return s
    return SHOTS[-1]


def frame(t: float) -> np.ndarray:
    shot = shot_at(t)
    p = (t - shot["start"]) / max(1e-3, (shot["end"] - shot["start"]))
    base = np.asarray(ken_burns(load_photo(shot["photo"]), p, shot["kb"])).astype(np.float32)
    base *= VIG
    base = add_grain(base, int(t * FPS))

    phase, phase_start = "main", shot["start"]
    if shot.get("outro_at") is not None and t >= shot["outro_at"]:
        phase, phase_start = "brand", shot["outro_at"]
    rgb, a = overlay_for(shot, phase)
    m = min(1.0, max(0.0, (t - phase_start) / 0.12))  # 컷 시작 0.12초 동안 살짝 떠오름
    aa = a * (0.35 + 0.65 * m if m < 1.0 else 1.0)
    out = base * (1.0 - aa) + rgb * aa

    for s in SHOTS[1:]:  # 컷 전환 플래시 (2프레임)
        dt = t - s["start"]
        if 0 <= dt < 0.07:
            out = out + (255 - out) * ((1 - dt / 0.07) * 0.30)
    return np.clip(out, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ 오디오
def sfx_whoosh(dur=0.55, sr=SR, seed=1):
    rng = np.random.default_rng(seed)
    n = int(dur * sr)
    x = rng.standard_normal(n).astype(np.float32)
    y = np.zeros_like(x)
    prev = 0.0
    for i in range(n):
        p = i / n
        fc = 900 + 5200 * math.sin(math.pi * p) ** 1.4
        a = math.exp(-2 * math.pi * fc / sr)
        prev = (1 - a) * x[i] + a * prev
        y[i] = prev
    env = np.sin(np.pi * np.linspace(0, 1, n)) ** 2.2
    return (y * env).astype(np.float32)


def sfx_boom(dur=0.55, sr=SR):
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = 72 * np.exp(-t * 3.2) + 38
    ph = 2 * np.pi * np.cumsum(f) / sr
    body = np.sin(ph) * np.exp(-t * 7.0)
    click = np.random.default_rng(3).standard_normal(n).astype(np.float32) * np.exp(-t * 90) * 0.5
    return (0.9 * body + click).astype(np.float32)


def sfx_shutter(sr=SR):
    n = int(0.22 * sr)
    rng = np.random.default_rng(5)
    x = rng.standard_normal(n).astype(np.float32)
    x = np.diff(x, prepend=0)
    t = np.arange(n) / sr
    env = np.exp(-t * 55) + 0.75 * np.exp(-np.clip(t - 0.085, 0, None) * 70) * (t > 0.085)
    return (x * env).astype(np.float32)


def build_audio(path: str, boom_cuts: tuple[int, ...], bgm: str | None, bgm_vol: float) -> None:
    total = END + 0.2
    n = int(total * SR)
    voice = np.zeros(n, dtype=np.float32)
    for k, st in STARTS.items():
        wav = os.path.join(TTS_DIR, k + ".wav")
        if not os.path.exists(wav):
            die(f"나레이션이 없습니다: {wav} (tts_v6.py 로 먼저 만드세요)")
        raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", wav, "-f", "f32le",
                                       "-ac", "1", "-ar", str(SR), "-"])
        seg = np.frombuffer(raw, dtype=np.float32).copy()
        i0 = int(st * SR)
        voice[i0:i0 + len(seg)] += seg[:max(0, n - i0)]

    sfx = np.zeros(n, dtype=np.float32)

    def put(sig, at, gain):
        i0 = int(at * SR)
        seg = sig[:max(0, n - i0)] * gain
        sfx[i0:i0 + len(seg)] += seg

    put(sfx_boom(), 0.05, 0.40)
    put(sfx_shutter(), 0.10, 0.16)
    for i, s in enumerate(SHOTS[1:], start=1):
        put(sfx_whoosh(seed=i), s["start"] - 0.12, 0.30)
        if i in boom_cuts:
            put(sfx_boom(0.45), s["start"], 0.18)
    put(sfx_boom(0.7), SHOTS[-1]["start"], 0.22)
    if BRAND_KEY in STARTS:
        put(sfx_boom(0.5), SHOTS[-1].get("outro_at", END), 0.16)

    mix = voice + sfx
    if bgm and os.path.exists(bgm):
        raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", bgm, "-f", "f32le",
                                       "-ac", "1", "-ar", str(SR), "-"])
        b = np.frombuffer(raw, dtype=np.float32).copy()
        if len(b):
            reps = int(np.ceil(n / len(b)))
            b = np.tile(b, reps)[:n] * float(bgm_vol)
            mix = mix + b
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / max(1.0, peak / 0.97)
    pcm = (mix * 32767).astype(np.int16)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ac", "1", "-ar", str(SR),
                    "-i", "-", "-c:a", "pcm_s16le", path], input=pcm.tobytes(), check=True)
    print(f"audio: {path} ({total:.2f}s)")


# ------------------------------------------------------------------ 렌더
def render_video(out_path: str, audio_path: str, crf: int) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    total_frames = int(round(END * FPS))
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", audio_path,
           "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-level", "4.2", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
           "-shortest", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    for i in range(total_frames):
        t = i / FPS
        proc.stdin.write(frame(t).tobytes())
        if i % 120 == 0:
            print(f"  frame {i}/{total_frames} ({t:.1f}s)", flush=True)
    proc.stdin.close()
    err = proc.stderr.read().decode()
    ret = proc.wait()
    if ret != 0:
        print(err[-3000:], file=sys.stderr)
        die("ffmpeg 렌더 실패")
    print(f"video: {out_path}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="쇼츠 v6 실물 사진 컷편집 렌더러")
    ap.add_argument("--spec", required=True, help="컷 구성 스펙 JSON")
    ap.add_argument("--photos", default=None, help="사진 폴더 (기본: 스펙의 photos_dir 또는 _v6_photos)")
    ap.add_argument("--tts", default=None, help="나레이션 폴더 — durs.json 이 있는 곳 (필수)")
    ap.add_argument("--out", default=None, help="출력 폴더 (기본: 현재 폴더)")
    ap.add_argument("--font-black", default=None, help="Pretendard Black 같은 굵은 폰트 경로")
    ap.add_argument("--font-bold", default=None, help="Pretendard Bold 경로 (없으면 Black 사용)")
    ap.add_argument("--crf", type=int, default=26, help="H.264 품질 (기본 26, 업로드용)")
    ap.add_argument("--bgm", default=None, help="배경음 파일 (스펙 bgm_volume, 기본 0.10)")
    ap.add_argument("--stills", action="store_true", help="대표 프레임 PNG만 저장")
    ap.add_argument("--audio", action="store_true", help="나레이션+효과음 wav만 생성")
    ap.add_argument("--video", nargs="?", const="", default=None,
                    help="mp4 렌더 (경로 생략 시 <spec이름>.mp4)")
    a = ap.parse_args(argv)

    global PHOTO_DIR, TTS_DIR, FONT_BLACK, FONT_BOLD, BRAND, SHOTS, STARTS, END, DURS, BRAND_KEY
    spec = load_spec(a.spec)
    here = os.path.dirname(os.path.abspath(a.spec))

    PHOTO_DIR = a.photos or spec.get("photos_dir") or "_v6_photos"
    TTS_DIR = a.tts or spec.get("tts_dir") or "_v6_tts"
    if not os.path.isabs(PHOTO_DIR) and not os.path.isdir(PHOTO_DIR):
        PHOTO_DIR = os.path.join(here, PHOTO_DIR)
    if not os.path.isabs(TTS_DIR) and not os.path.isdir(TTS_DIR):
        TTS_DIR = os.path.join(here, TTS_DIR)
    durs_path = os.path.join(TTS_DIR, "durs.json")
    if not os.path.exists(durs_path):
        die(f"durs.json 이 없습니다: {durs_path} (tts_v6.py 로 나레이션을 먼저 만드세요)")
    DURS = json.load(open(durs_path, encoding="utf-8"))

    BRAND = {"name": spec.get("brand", {}).get("name", "YOUR CHANNEL"),
             "sub": spec.get("brand", {}).get("sub", ""),
             "credit": spec.get("brand", {}).get("credit", "")}
    FONT_BLACK, FONT_BOLD = resolve_fonts(spec, a.font_black, a.font_bold)

    keys = sorted(DURS.keys(), key=key_index)
    BRAND_KEY = spec.get("brand_line") or keys[-1]
    if BRAND_KEY not in DURS:
        die(f"brand_line '{BRAND_KEY}' 이 durs.json 에 없습니다 (있는 키: {', '.join(keys)})")
    STARTS, END = build_timeline(DURS, spec.get("lead", 0.30), spec.get("gap", 0.14),
                                 spec.get("gaps", {}) or {}, spec.get("tail", 0.62), BRAND_KEY)
    SHOTS = layout_shots(spec, STARTS, END, BRAND_KEY, float(spec.get("cut_pad", 0.06)))

    print(f"lang={spec.get('lang','ko')}  shots={len(SHOTS)}  length={END:.2f}s  brand={BRAND_KEY}")
    for s in SHOTS:
        print(f'  cut {s["key"]}: {s["start"]:.2f}-{s["end"]:.2f} '
              f'({s["end"] - s["start"]:.2f}s) {s["photo"]}')

    out_dir = a.out or "."
    os.makedirs(out_dir, exist_ok=True)
    boom_cuts = tuple(spec.get("boom_cuts", [3, 5]))

    if a.stills:
        d = os.path.join(out_dir, "_stills")
        os.makedirs(d, exist_ok=True)
        picks = [s["start"] + min(0.9, (s["end"] - s["start"]) / 2) for s in SHOTS]
        picks += [max(0.1, END - 0.4)]
        for t in picks:
            p = os.path.join(d, f"t{t:05.2f}.png")
            Image.fromarray(frame(t)).save(p)
            print("still", p)

    if a.audio or a.video is not None:
        mix = os.path.join(TTS_DIR, "mix.wav")
        build_audio(mix, boom_cuts, a.bgm or spec.get("bgm"),
                    float(spec.get("bgm_volume", 0.10)))
    if a.video is not None:
        out = a.video or os.path.join(
            out_dir, os.path.splitext(os.path.basename(a.spec))[0].replace("v6_spec_", "") + ".mp4")
        render_video(out, os.path.join(TTS_DIR, "mix.wav"), a.crf)
    if not (a.stills or a.audio or a.video is not None):
        print("(렌더 옵션이 없어 구성만 출력했습니다: --stills / --audio / --video)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
