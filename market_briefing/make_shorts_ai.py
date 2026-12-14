#!/usr/bin/env python3
"""AI 숏클립형 쇼츠 조립: 오프닝 카드 + AI 영상 클립 + 자막 + 마무리.

AI 영상 생성 도구(또는 Sora·Kling·Runway 등)로 만든 세로 클립을 프레임 이미지로
풀어 둔 뒤, 이 스크립트가 오프닝·자막·마무리를 입혀 하나의 mp4로 묶는다.
같은 폴더의 make_shorts_slide.py 테마(배경·폰트·색·애니메이션)를 그대로 쓴다.

사용 예
-------
1) AI 클립을 30fps JPEG 프레임으로 추출 (ffmpeg)
   ffmpeg -i ai_clip.mp4 -vf fps=30,scale=-2:1920 ai_frames/a_%04d.jpg
2) 조립
   python3 make_shorts_ai.py --spec ai_spec.json --out-dir _frames_ai --video shorts_ai.mp4

ai_spec.json (모든 키는 선택)
-----------------------------
{
  "clip_dir": "ai_frames",
  "intro": {"kicker": "AI 클립 · 1분 시황",
            "title": {"line1": "유가 급락이", "line2": "살린 나스닥"},
            "subtitle": "그래도 2주 연속 주간 하락"},
  "label": "12월 11일(금) 종가 기준",
  "captions": [{"start": 0, "end": 2.8, "text": "반도체 +4.24% · 나스닥 +1.09%", "color": "green"},
               {"start": 2.8, "end": 5.6, "text": "WTI -5.75% · 브렌트 -6.00%", "color": "red"}],
  "outro": {"heading": "다음 주 체크포인트",
            "items": [{"head": "마이크론 실적", "sub": "18일 새벽 · HBM 수주잔고"}],
            "brand": "YOUR CHANNEL", "tagline": "매일 아침 1분 시황",
            "note": "수치는 12월 11일(금) 종가 기준\\n투자 권유가 아닙니다"},
  "durations": {"intro": 2.5, "clip": 8.0, "outro": 5.0}
}

나레이션 음성과 하이라이트 종목 카드까지 넣은 매일 쇼츠는 `make_shorts_ai_v4.py`(+`tts_narration.py`)를 쓴다.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

from PIL import Image, ImageDraw

import make_shorts_slide as S

W, H = S.W, S.H


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    """화면을 꽉 채우도록(cover) 중앙 크롭."""
    r = max(w / img.width, h / img.height)
    nw, nh = max(w, int(img.width * r)), max(h, int(img.height * r))
    im = img.resize((nw, nh), Image.LANCZOS)
    return im.crop(((nw - w) // 2, (nh - h) // 2, (nw - w) // 2 + w, (nh - h) // 2 + h))


def intro(t: float, spec: dict) -> Image.Image:
    cfg = spec.get("intro") or {}
    title = cfg.get("title") or {}
    img = S.bg_image().convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if cfg.get("kicker"):
        a, dy = S.appear((t - 0.05) / 0.45)
        w = int(S.text_width(cfg["kicker"], 30)) + 56
        d.rounded_rectangle([72, 700 + dy, 72 + w, 700 + dy + 62], radius=31,
                            fill=(43, 214, 138, int(40 * a / 255)))
        S.draw_text(d, (96, 714 + dy), cfg["kicker"], 30, S.GREEN, alpha=a)

    y = 800
    for i, (line, col) in enumerate([(title.get("line1", ""), S.WHITE),
                                    (title.get("line2", ""), S.GREEN)]):
        if not line:
            continue
        a, dy = S.appear((t - 0.2 - i * 0.1) / 0.55)
        size = S.fit_size(line, W - 144, 104, 60)
        S.draw_text(d, (72, y + dy), line, size, col, bold=2, alpha=a)
        y += int(size * 1.2)

    if cfg.get("subtitle"):
        a2, _ = S.appear((t - 0.8) / 0.5)
        lw = int(300 * S.ease_out(max(0.0, min(1.0, (t - 0.85) / 0.45))))
        d.rounded_rectangle([76, y + 40, 76 + lw, y + 48], radius=4, fill=S.GOLD + (a2,))
        S.draw_text(d, (72, y + 86), cfg["subtitle"],
                    S.fit_size(cfg["subtitle"], W - 144, 50, 32), (215, 224, 238), alpha=a2)
    return Image.alpha_composite(img, ov)


def footage(t: float, frame: Image.Image, spec: dict) -> Image.Image:
    img = frame.convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    if spec.get("label"):
        a, _ = S.appear((t - 0.15) / 0.4)
        label = spec["label"]
        w = int(S.text_width(label, 34)) + 80
        d.rounded_rectangle([W // 2 - w // 2, 128, W // 2 + w // 2, 128 + 66], radius=33,
                            fill=(6, 10, 20, int(150 * a / 255)))
        S.draw_text(d, (W // 2, 143), label, 34, (226, 233, 245), anchor="ma", alpha=a)

    for cap in spec.get("captions") or []:
        s, e = float(cap.get("start", 0)), float(cap.get("end", 0))
        if not (s <= t < e):
            continue
        fin = S.ease_out(max(0.0, min(1.0, (t - s) / 0.28)))
        fout = S.ease_out(max(0.0, min(1.0, (e - t) / 0.28)))
        al = int(255 * min(fin, fout))
        dy = int((1 - fin) * 26)
        text = cap.get("text", "")
        col = S.col_of(cap.get("color"), S.WHITE)
        size = S.fit_size(text, W - 160, 56, 30)
        tw = d.textlength(text, font=S.f(size))
        bw = int(tw + 96)
        top = 1402 + dy
        d.rounded_rectangle([W // 2 - bw // 2, top, W // 2 + bw // 2, top + 118], radius=26,
                            fill=(8, 13, 24, int(205 * al / 255)))
        d.rounded_rectangle([W // 2 - bw // 2, top, W // 2 + bw // 2, top + 118], radius=26,
                            outline=col + (int(140 * al / 255),), width=2)
        S.draw_text(d, (W // 2, top + 28), text, size, col, anchor="ma", bold=1, alpha=al)
    return Image.alpha_composite(img, ov)


def outro(t: float, dur: float, spec: dict) -> Image.Image:
    cfg = spec.get("outro") or {}
    items = cfg.get("items") or []
    img = S.bg_image().convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # 앞부분: 체크리스트 / 뒷부분: 브랜드
    split = dur * (0.55 if items and cfg.get("brand") else 0.0)
    if items and t < split:
        a, dy = S.appear(t / 0.4)
        if cfg.get("heading"):
            S.draw_text(d, (W // 2, 620 + dy), cfg["heading"],
                        S.fit_size(cfg["heading"], W - 120, 66, 40), S.WHITE,
                        anchor="ma", bold=2, alpha=a)
        n = len(items)
        top0 = 790 if n <= 3 else 700
        pitch = min(230, (H - 260 - top0) // max(n, 1))
        for i, item in enumerate(items):
            a, dy = S.appear((t - 0.4 - i * 0.35) / 0.4)
            if a <= 0:
                continue
            top = top0 + i * pitch + dy
            d.ellipse([96, top + 16, 120, top + 40], fill=S.GOLD + (a,))
            head = item.get("head", "")
            S.draw_text(d, (148, top), head, S.fit_size(head, W - 220, 58, 32),
                        S.WHITE, bold=1, alpha=a)
            if item.get("sub"):
                S.draw_text(d, (148, top + 74), item["sub"],
                            S.fit_size(item["sub"], W - 220, 36, 22), S.GRAY, alpha=a)
    else:
        tt = t - split
        a, dy = S.appear(tt / 0.45)
        lw = int(180 * S.ease_out(max(0.0, min(1.0, tt / 0.5))))
        d.rounded_rectangle([W // 2 - lw // 2, 760, W // 2 + lw // 2, 768], radius=4,
                            fill=S.GOLD + (a,))
        if cfg.get("brand"):
            S.draw_text(d, (W // 2, 832 + dy), cfg["brand"],
                        S.fit_size(cfg["brand"], W - 120, 92, 48), S.WHITE,
                        anchor="ma", bold=2, alpha=a)
        if cfg.get("tagline"):
            a2, dy2 = S.appear((tt - 0.35) / 0.45)
            S.draw_text(d, (W // 2, 968 + dy2), cfg["tagline"],
                        S.fit_size(cfg["tagline"], W - 140, 54, 30), S.GREEN,
                        anchor="ma", alpha=a2)
        if cfg.get("note"):
            a3, dy3 = S.appear((tt - 0.8) / 0.45)
            S.draw_text(d, (W // 2, 1120 + dy3), cfg["note"], 30, S.GRAY, anchor="ma",
                        align="center", spacing=14, alpha=a3)
    return Image.alpha_composite(img, ov)


def find_clip_frames(clip_dir: str) -> list[str]:
    frames: list[str] = []
    for pattern in ("a_*.jpg", "a_*.jpeg", "a_*.png", "*.jpg", "*.jpeg", "*.png"):
        found = sorted(glob.glob(os.path.join(clip_dir, pattern)))
        if found:
            frames = found
            break
    return frames

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="AI 숏클립형 쇼츠 조립")
    p.add_argument("--spec", help="조립 스펙 JSON 경로")
    p.add_argument("--clip-dir", help="AI 클립 프레임 폴더 (스펙보다 우선)")
    p.add_argument("--out-dir", default="_frames_ai", help="프레임 출력 폴더")
    p.add_argument("--video", help="완성 mp4 경로")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--font", default=None, help="한글 폰트 파일 경로")
    a = p.parse_args(argv)

    spec: dict = {}
    if a.spec:
        with open(a.spec, encoding="utf-8") as f:
            spec = json.load(f)
    S.set_font(a.font or spec.get("font"))

    clip_dir = a.clip_dir or spec.get("clip_dir") or "ai_frames"
    if not os.path.isdir(clip_dir) and a.spec:
        alt = os.path.join(os.path.dirname(os.path.abspath(a.spec)), clip_dir)
        if os.path.isdir(alt):
            clip_dir = alt
    frames = find_clip_frames(clip_dir)
    if not frames:
        raise SystemExit(f"AI 클립 프레임이 없습니다: {clip_dir}/ (a_0001.jpg 형식 권장)")

    durations = {"intro": 2.5, "clip": 8.0, "outro": 5.0}
    durations.update(spec.get("durations") or {})
    fps = a.fps or 30
    n_intro = int(round(float(durations["intro"]) * fps))
    n_clip = int(round(float(durations["clip"]) * fps))
    n_outro = int(round(float(durations["outro"]) * fps))

    os.makedirs(a.out_dir, exist_ok=True)
    n = 0
    for i in range(n_intro):
        intro(i / fps, spec).convert("RGB").save(
            os.path.join(a.out_dir, "f_%05d.jpg" % n), quality=93, subsampling=1)
        n += 1
    for i in range(n_clip):
        raw = Image.open(frames[min(i, len(frames) - 1)]).convert("RGB")
        footage(i / fps, cover(raw, W, H), spec).convert("RGB").save(
            os.path.join(a.out_dir, "f_%05d.jpg" % n), quality=93, subsampling=1)
        n += 1
    for i in range(n_outro):
        outro(i / fps, float(durations["outro"]), spec).convert("RGB").save(
            os.path.join(a.out_dir, "f_%05d.jpg" % n), quality=93, subsampling=1)
        n += 1

    print(json.dumps({"frames": n, "fps": fps, "seconds": round(n / fps, 2),
                      "clip_frames": len(frames)}, ensure_ascii=False))
    if a.video:
        S.encode_video(a.out_dir, "f_%05d.jpg", fps, a.video)
        print(a.video)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
