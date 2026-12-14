#!/usr/bin/env python3
"""Wikimedia Commons 실물 사진 내려받기 + 라이선스·저작자 기록.

쇼츠 v6는 AI로 그린 그림 대신 **실제 사진**(백악관·미 국방부·Commons 등)을 쓴다.
그럴 때 필요한 두 가지를 한 번에 처리한다.

1) 사진 내려받기 (지정한 파일 / 키워드 검색)
2) `credits.json` 에 파일별 **저작자·라이선스·원본 페이지** 를 남기고,
   유튜브 설명란에 그대로 붙일 수 있는 고지문을 만들어 준다(CC 라이선스 준수).

사용법
------
  # 1) 파일 제목을 직접 지정 (권장: 매체·인물·장소가 정확히 정해진 경우)
  python3 tools/wikimedia_photos.py --map examples/v6_photos_daily.json --out _v6_photos

  # 2) 키워드로 검색해서 상위 결과 내려받기 (라이선스 필터)
  python3 tools/wikimedia_photos.py --search "New York Stock Exchange floor" --count 3 \
      --prefix nyse --out _v6_photos

  # 3) 설명란 고지문 출력
  python3 tools/wikimedia_photos.py --credits _v6_photos

라이선스 원칙
- PD(퍼블릭 도메인)·CC0 → 고지 의무 없음(그래도 저작자 표기는 권장)
- CC BY / CC BY-SA → **저작자·라이선스 이름·원본 링크**를 설명란에 표기(필수)
- CC BY-ND(변형 금지)는 크롭·자막 합성과 충돌하므로 쓰지 않는다.
- 출처가 불분명한 사진(검색 결과의 블로그·SNS)은 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = os.environ.get("HTTP_USER_AGENT", "automation-kit/1.0 (Wikimedia Commons photo fetch)")
BAD_LICENSE = re.compile(r"(-ND|-NC|non[- ]?commercial|no ?deriv)", re.IGNORECASE)


def api(params: dict, retries: int = 5) -> dict:
    """Commons API 호출 — 짧은 간격으로 몰리면 rate limit(429)이 걸리므로 쉬어 가며 재시도한다."""
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json"})
    last = None
    for attempt in range(retries):
        time.sleep(0.35 if attempt == 0 else min(20, 4 * attempt))
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as ex:
            last = ex
            if ex.code == 429:
                time.sleep(5)
            continue
        except Exception as ex:  # 네트워크·파싱 오류
            last = ex
            continue
        if "error" in data:  # rate limit / 권한 등 API 레벨 오류
            last = RuntimeError(str(data.get("error"))[:200])
            continue
        return data
    raise SystemExit(f"Commons API 호출 실패: {last}")


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s or "")
    return re.sub(r"\s+", " ", s).strip()


def image_info(title: str, width: int = 2400) -> dict | None:
    data = api({"action": "query", "titles": title, "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata", "iiurlwidth": width})
    pages = (data.get("query") or {}).get("pages") or {}
    for page in pages.values():
        info = (page.get("imageinfo") or [None])[0]
        if not info:
            continue
        md = info.get("extmetadata") or {}
        return {
            "title": page.get("title", title),
            "src": info.get("thumburl") or info.get("url"),
            "width": info.get("width"),
            "height": info.get("height"),
            "mime": info.get("mime"),
            "license": strip_html((md.get("LicenseShortName") or {}).get("value", "")),
            "license_url": (md.get("LicenseUrl") or {}).get("value", ""),
            "artist": strip_html((md.get("Artist") or {}).get("value", "")),
            "page": info.get("descriptionurl", ""),
        }
    return None


def search_files(query: str, count: int, min_width: int) -> list[str]:
    data = api({"action": "query", "list": "search", "srsearch": query,
                "srnamespace": "6", "srlimit": str(max(count * 4, 12))})
    out = []
    for hit in (data.get("query") or {}).get("search") or []:
        title = hit.get("title", "")
        if not title.lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        info = image_info(title, width=1600)
        if not info:
            continue
        if BAD_LICENSE.search(info["license"]):
            continue
        if (info.get("width") or 0) < min_width:
            continue
        out.append(title)
        if len(out) >= count:
            break
    return out


def download(url: str, path: str, retries: int = 4) -> int:
    """업로드 서버(429) 레이트리밋을 피해 조금씩 쉬며 재시도한다."""
    last = None
    for attempt in range(retries):
        time.sleep(0.6 if attempt == 0 else 2.0 * attempt)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
                f.write(r.read())
            return os.path.getsize(path)
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429:
                continue
            raise
        except Exception as e:  # 네트워크 끊김 등
            last = e
            continue
    raise RuntimeError(f"다운로드 실패({last})")


def load_credits(out_dir: str) -> dict:
    p = os.path.join(out_dir, "credits.json")
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_credits(out_dir: str, credits: dict) -> None:
    os.makedirs(out_dir, exist_ok=True)
    json.dump(credits, open(os.path.join(out_dir, "credits.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


def fetch_one(title: str, name: str, out_dir: str, credits: dict, force: bool = False) -> None:
    dst = os.path.join(out_dir, name)
    if os.path.exists(dst) and os.path.getsize(dst) > 0 and not force:
        if name not in credits:  # 파일은 있는데 기록이 없으면 기록만 채운다
            info = image_info(title)
            if info:
                credits[name] = info
        print(f"{name}\t이미 있음(건너뜀)")
        return
    info = image_info(title)
    if not info:
        print(f"건너뜀(찾을 수 없음): {title}", file=sys.stderr)
        return
    if BAD_LICENSE.search(info["license"]):
        print(f"건너뜀(변형 금지·비상업 라이선스: {info['license']}): {title}", file=sys.stderr)
        return
    try:
        size = download(info["src"], dst)
    except Exception as e:
        print(f"건너뜀(다운로드 실패: {e}): {title}", file=sys.stderr)
        return
    credits[name] = info
    print(f"{name}\t{size / 1024:.0f}KB\t{info['license']}\t{info['artist'][:40]}\t{title}")


def print_credits(out_dir: str) -> None:
    credits = load_credits(out_dir)
    if not credits:
        print(f"{out_dir}/credits.json 이 없습니다. 먼저 사진을 내려받으세요.", file=sys.stderr)
        return
    lines = []
    for name, c in sorted(credits.items()):
        lic = c.get("license") or ""
        if re.search(r"(public domain|cc0)", lic, re.IGNORECASE) and not c.get("artist"):
            continue
        lines.append(f"- {c.get('title', name)} — {c.get('artist') or 'unknown'} / {lic} / "
                     f"{c.get('page', '')}")
    if lines:
        print("사진 출처 (영상 설명란에 붙여넣기)")
        print("\n".join(lines))
    else:
        print("표기할 사진 출처가 없습니다(모두 PD·CC0).")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Wikimedia Commons 사진 내려받기 + 출처 기록")
    ap.add_argument("--map", help='{"File:제목.jpg": "저장이름.jpg"} 형식의 JSON')
    ap.add_argument("--search", help="Commons 키워드 검색")
    ap.add_argument("--count", type=int, default=3, help="검색 시 내려받을 장수 (기본 3)")
    ap.add_argument("--prefix", default="photo", help="검색 저장 파일 접두어")
    ap.add_argument("--min-width", type=int, default=1600, help="검색 시 최소 가로 픽셀")
    ap.add_argument("--out", default="_v6_photos", help="저장 폴더")
    ap.add_argument("--credits", metavar="DIR", help="이 폴더의 credits.json 으로 고지문 출력")
    ap.add_argument("--force", action="store_true", help="이미 있는 파일도 다시 내려받는다")
    a = ap.parse_args(argv)

    if a.credits:
        print_credits(a.credits)
        return 0

    out_dir = a.out
    os.makedirs(out_dir, exist_ok=True)
    credits = load_credits(out_dir)

    if a.map:
        mapping = json.load(open(a.map, encoding="utf-8"))
        for title, name in mapping.items():
            if title.startswith("_"):
                continue
            fetch_one(title, name, out_dir, credits, a.force)
    elif a.search:
        titles = search_files(a.search, a.count, a.min_width)
        if not titles:
            print("검색 결과가 없습니다(라이선스·해상도 조건 포함).", file=sys.stderr)
            return 1
        for i, title in enumerate(titles, start=1):
            name = f"{a.prefix}{i if a.count > 1 else ''}.jpg"
            fetch_one(title, name, out_dir, credits, a.force)
    else:
        ap.error("--map, --search, --credits 중 하나가 필요합니다")

    save_credits(out_dir, credits)
    print(f"credits: {os.path.join(out_dir, 'credits.json')} ({len(credits)}장)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
