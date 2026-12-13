#!/usr/bin/env python3
"""나레이션 TTS + 문장 타임스탬프 (쇼츠 v4 포맷).

edge-tts로 대본을 읽혀 mp3와 문장 타임스탬프(marks.json)를 만든다.
marks.json의 문장별 시작·끝 시각을 `make_shorts_ai_v4.py`가 씬·자막 경계로 쓴다.
한국어 보이스(ko-KR-*)는 WordBoundary를 주지 않고 SentenceBoundary만 주므로,
문장 단위로 시각을 맞춘다(마크 1개 = 대본 한 문장).

사용 예
-------
python3 tts_narration.py narration.txt narration.mp3
python3 tts_narration.py narration.txt narration.mp3 --rate +20%
python3 tts_narration.py narration.txt narration.mp3 --voice ko-KR-HyunsuMultilingualNeural
python3 tts_narration.py narration.txt narration.mp3 --subs "유가=유까,BOJ=일본은행"
python3 tts_narration.py narration.txt narration.mp3 --no-default-subs

발음 치환
---------
- 음성은 spoken(치환한 표기)으로 읽고, 화면 자막은 display(원문 표기)를 쓴다.
  그래서 "유가 → 유까", "BOJ → 일본은행"처럼 발음만 바꾸고 자막은 그대로 둘 수 있다.
  marks.json의 각 항목이 `text`(읽은 말)와 `display`(화면 표기)를 함께 담는다.
- 기본 사전: `일본 BOJ → 일본은행`, `BOJ → 일본은행`, `유가 → 유까`.
  `--subs`는 기본 사전에 덧붙는다(같은 키는 덮어씀). `--no-default-subs`로 끈다.
- 치환은 긴 표기부터 적용된다("일본 BOJ"가 "일본 일본은행"이 되지 않게).

결과물
------
- `<out>.mp3`               : 나레이션 음성
- `<out>.marks.json`        : [{"t": 시작초, "d": 길이초, "text": 읽은 문장, "display": 화면 표기}, ...]
- 표준출력: 문장별 시작·끝 시각 표 (씬 경계를 잡을 때 그대로 참고)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys

DEFAULT_VOICE = "ko-KR-HyunsuMultilingualNeural"
DEFAULT_RATE = "+20%"
DEFAULT_SUBS = [
    ("일본 BOJ", "일본은행"),
    ("BOJ", "일본은행"),
    ("유가", "유까"),
]

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


def split_sentences(script: str) -> list[str]:
    """대본을 문장 단위로 나눈다. 숫자 속 마침표(5.75, 77.20)는 자르지 않는다."""
    out: list[str] = []
    for line in script.splitlines():
        line = line.strip()
        if not line:
            continue
        for part in SENT_SPLIT.split(line):
            part = part.strip()
            if part:
                out.append(part)
    return out


def parse_subs(raw: str | None) -> list[tuple[str, str]]:
    """`"유가=유까,BOJ=일본은행"` → [("유가","유까"), ("BOJ","일본은행")]"""
    pairs: list[tuple[str, str]] = []
    if not raw:
        return pairs
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "=" not in chunk:
            raise SystemExit(f"--subs 형식이 잘못됐습니다(키=값): {chunk}")
        k, v = chunk.split("=", 1)
        k, v = k.strip(), v.strip()
        if k:
            pairs.append((k, v))
    return pairs


def build_subs(raw: str | None, use_default: bool) -> list[tuple[str, str]]:
    subs = list(DEFAULT_SUBS) if use_default else []
    extra = parse_subs(raw)
    merged: dict[str, str] = {k: v for k, v in subs}
    for k, v in extra:
        merged[k] = v
    # 긴 표기부터 바꿔야 "일본 BOJ" → "일본 일본은행" 같은 겹침이 없다.
    return sorted(merged.items(), key=lambda kv: -len(kv[0]))


def apply_subs(text: str, subs: list[tuple[str, str]]) -> str:
    out = text
    for k, v in subs:
        if k and k in out:
            out = out.replace(k, v)
    return out


def reverse_subs(text: str, subs: list[tuple[str, str]]) -> str:
    """마크 텍스트에서 화면 표기를 되살린다(대본 문장 수와 마크 수가 다를 때의 대비책)."""
    out = text
    for k, v in sorted(subs, key=lambda kv: -len(kv[1])):
        if v and v in out:
            out = out.replace(v, k)
    return out


async def synthesize(text: str, out: str, voice: str, rate: str, pitch: str | None,
                     volume: str | None) -> list[dict]:
    import edge_tts

    kwargs: dict = {"rate": rate}
    if volume:
        kwargs["volume"] = volume
    if pitch:
        kwargs["pitch"] = pitch
    com = edge_tts.Communicate(text, voice, **kwargs)
    marks: list[dict] = []
    with open(out, "wb") as fh:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                fh.write(chunk["data"])
            elif chunk["type"] in ("SentenceBoundary", "WordBoundary"):
                marks.append({
                    "t": chunk["offset"] / 1e7,
                    "d": chunk["duration"] / 1e7,
                    "text": chunk["text"],
                })
    return marks


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="나레이션 TTS + 문장 타임스탬프")
    p.add_argument("script", help="대본 텍스트 파일 (UTF-8)")
    p.add_argument("out", help="출력 mp3 경로 (예: 2026-12-15-narration.mp3)")
    p.add_argument("--voice", default=DEFAULT_VOICE, help=f"보이스 (기본 {DEFAULT_VOICE})")
    p.add_argument("--rate", default=DEFAULT_RATE, help=f"속도 (기본 {DEFAULT_RATE.replace('%', '%%')})")
    p.add_argument("--pitch", default=None, help="음높이 (예: +2Hz, -2Hz)")
    p.add_argument("--volume", default=None, help="음량 (예: +0%%, -10%%)")
    p.add_argument("--subs", default=None, help='발음 치환 "유가=유까,BOJ=일본은행"')
    p.add_argument("--no-default-subs", action="store_true", help="기본 발음 사전을 쓰지 않는다")
    a = p.parse_args(argv)

    with open(a.script, encoding="utf-8") as fh:
        script = fh.read().strip()
    if not script:
        raise SystemExit(f"대본이 비어 있습니다: {a.script}")

    subs = build_subs(a.subs, not a.no_default_subs)
    spoken = apply_subs(script, subs)
    sentences = split_sentences(script)

    try:
        marks = asyncio.run(synthesize(spoken, a.out, a.voice, a.rate, a.pitch, a.volume))
    except ImportError:
        raise SystemExit("edge-tts가 없습니다. `pip install edge-tts` 후 다시 실행하세요.")
    except Exception as e:  # 네트워크·보이스 이름 오류 등
        raise SystemExit(f"TTS 실패: {type(e).__name__}: {e}")

    if not marks:
        raise SystemExit("문장 타임스탬프를 받지 못했습니다. 대본에 문장 부호(. ! ?)를 넣어 주세요.")

    # 마크 수와 대본 문장 수가 같으면 원문 문장을 그대로 화면 표기로 쓴다.
    if len(marks) == len(sentences):
        for m, s in zip(marks, sentences):
            m["display"] = s
    else:
        for m in marks:
            m["display"] = reverse_subs(m["text"], subs)

    with open(a.out + ".marks.json", "w", encoding="utf-8") as fh:
        json.dump(marks, fh, ensure_ascii=False, indent=1)

    end = marks[-1]["t"] + marks[-1]["d"]
    print(f"보이스 {a.voice} · 속도 {a.rate}")
    print(f"{'#':>2}  {'시작':>6}  {'끝':>6}  화면 표기 / 읽은 말")
    for i, m in enumerate(marks):
        print(f"{i:>2}  {m['t']:6.2f}  {m['t'] + m['d']:6.2f}  {m['display']}")
        if m["display"] != m["text"]:
            print(f"{'':>18}  ↳ 음성: {m['text']}")
    print(f"\n총 {end:.2f}초 · 문장 {len(marks)}개 · 저장: {a.out}, {a.out}.marks.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
