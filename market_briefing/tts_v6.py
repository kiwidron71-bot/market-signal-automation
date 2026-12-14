#!/usr/bin/env python3
"""쇼츠 v6 나레이션 — 문장별 wav + 실측 길이(durs.json).

edge-tts(무료·API 키 없음, 인터넷 필요)로 문장을 하나씩 읽히고, 무음을 잘라낸 뒤
  1) `sN.wav`  — 문장 오디오 (make_shorts_v6.py 가 이 파일들을 타임라인에 얹는다)
  2) `durs.json` — {sN: {tts, cap, dur}} 실측 길이. 영상 길이·컷 경계가 여기서 나온다.

사용법
------
  python3 tts_v6.py --lines examples/v6_lines_daily_ko.json --out _tts/daily_ko
  python3 tts_v6.py --lines examples/v6_lines_weekly_en.json --out _tts/weekly_en --voice en-US-AndrewNeural

대본 규칙
- 한 문장에 한 가지. 숫자는 소리나는 대로(`4.08퍼센트`, `칠십칠 달러`).
- 화면 자막(cap)은 원표기 그대로. TTS가 어색하게 읽는 말은 tts 필드만 발음대로 바꾼다
  (예: `유가`→`유까`, `BOJ`→`일본은행`).
- 줄 수는 6~9개(마지막은 브랜드 한 줄). 22~28초가 되도록 문장을 짧게.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys

import edge_tts
import numpy as np

SR = 44100


def decode(path: str) -> np.ndarray:
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le",
                                   "-ac", "1", "-ar", str(SR), "-"])
    return np.frombuffer(raw, dtype=np.float32).copy()


def trim(x: np.ndarray, thresh_db: float = -42, pad: float = 0.035) -> np.ndarray:
    """앞뒤 무음을 잘라낸다(숨소리 ~-42dB 기준)."""
    a = np.abs(x)
    idx = np.where(a > 10 ** (thresh_db / 20))[0]
    if not len(idx):
        return x
    s = max(0, idx[0] - int(pad * SR))
    e = min(len(a), idx[-1] + int(pad * SR))
    seg = x[s:e]
    n = int(0.008 * SR)  # 8ms 페이드 인/아웃 (클릭 방지)
    r = np.ones(len(seg), dtype=np.float32)
    r[:n] = np.linspace(0, 1, n)
    r[-n:] = np.linspace(1, 0, n)
    return seg * r


async def synth(lines: list, voice: str, rate: str, out_dir: str, retries: int = 4) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    meta = {}
    for item in lines:
        key, text, cap = (list(item) + [""])[:3]
        raw = os.path.join(out_dir, key + "_raw.mp3")
        wav = os.path.join(out_dir, key + ".wav")
        for attempt in range(retries):
            try:
                await edge_tts.Communicate(text, voice, rate=rate).save(raw)
                break
            except Exception as ex:  # 네트워크·보이스 오류는 몇 번 재시도
                if attempt == retries - 1:
                    raise SystemExit(f"{key} 나레이션 실패: {ex}")
                print(f"retry {key} ({attempt + 1}/{retries}) {ex}", file=sys.stderr)
                await asyncio.sleep(2)
        seg = trim(decode(raw))
        peak = float(np.max(np.abs(seg))) or 1.0
        seg = seg / peak * 0.92
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ac", "1", "-ar", str(SR),
                        "-i", "-", "-c:a", "pcm_s16le", wav],
                       input=seg.astype(np.float32).tobytes(), check=True)
        meta[key] = {"tts": text, "cap": cap or "", "dur": round(len(seg) / SR, 3)}
        print(f"{key}\t{meta[key]['dur']:.2f}s\t{cap or text}")
    json.dump(meta, open(os.path.join(out_dir, "durs.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    total = sum(v["dur"] for v in meta.values())
    print(f"음성 합계 {total:.2f}s → 영상 약 {total + 8 * 0.14 + 0.30 + 0.62:.2f}s")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="쇼츠 v6 문장별 나레이션 + durs.json")
    ap.add_argument("--lines", required=True, help="대본 JSON (voice, rate, lines)")
    ap.add_argument("--out", required=True, help="출력 폴더 (durs.json 이 여기 생긴다)")
    ap.add_argument("--voice", default=None, help="edge-tts 보이스 (예: ko-KR-HyunsuMultilingualNeural)")
    ap.add_argument("--rate", default=None, help="속도 (예: +20%%)")
    a = ap.parse_args(argv)

    cfg = json.load(open(a.lines, encoding="utf-8"))
    lines = cfg.get("lines") or []
    if len(lines) < 2:
        print("대본 lines 가 부족합니다(최소 2줄).", file=sys.stderr)
        return 2
    voice = a.voice or cfg.get("voice") or "ko-KR-HyunsuMultilingualNeural"
    rate = a.rate or cfg.get("rate") or "+20%"
    asyncio.run(synth(lines, voice, rate, a.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
