#!/usr/bin/env python3
"""블로그 본문 HTML이 360px 폰 화면에서 가로로 넘치지 않는지 확인한다.

티스토리 저장 후 폰에서 글이 옆으로 밀리는 사고를 막는 최종 점검용.

준비
    pip install playwright && playwright install chromium

사용
    python3 tools/check_mobile_width.py ../drafts/2026-12-15-us-market.html
    python3 tools/check_mobile_width.py post.html --width 390 --shot preview.png

출력
    넘친 요소가 없으면 exit 0, 있으면 목록을 보여 주고 exit 1.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

JS = """() => {
  const vw = document.documentElement.clientWidth;
  const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.width > vw + 1 || r.right > vw + 1) {
      let sel = el.tagName.toLowerCase();
      if (el.className && typeof el.className === 'string') sel += '.' + el.className.split(/\\s+/)[0];
      bad.push({el: sel, width: Math.round(r.width), right: Math.round(r.right)});
    }
  }
  return {vw, scrollWidth: document.documentElement.scrollWidth, count: bad.length, items: bad.slice(0, 15)};
}"""


FIXED = [
    (re.compile(r"width:\s*([0-9]{3,4})px"), "style width"),
    (re.compile(r"min-width:\s*([0-9]{3,4})px"), "style min-width"),
    (re.compile(r"<img[^>]*\swidth=[\"']?([0-9]{3,4})", re.IGNORECASE), "img width"),
    (re.compile(r"<table[^>]*\swidth=[\"']?([0-9]{3,4})", re.IGNORECASE), "table width"),
    (re.compile(r"<iframe[^>]*\swidth=[\"']?([0-9]{3,4})", re.IGNORECASE), "iframe width"),
]


def static_check(path: Path, viewport: int) -> int:
    """브라우저 없이 '고정 폭' 지정만 검사한다(이미지·표가 width:100%면 통과)."""
    html = path.read_text(encoding="utf-8", errors="replace")
    hits = []
    for rx, kind in FIXED:
        for m in rx.finditer(html):
            px = int(m.group(1))
            if px > viewport:
                hits.append({"kind": kind, "px": px, "at": max(0, m.start() - 30)})
    print(json.dumps({"file": str(path), "viewport": viewport, "fixed_width_over": len(hits),
                      "items": hits[:15]}, ensure_ascii=False, indent=1))
    if hits:
        print(f"고정 폭 {len(hits)}건이 {viewport}px 를 넘습니다 — width:100% 또는 더 작은 값으로 바꾸세요.",
              file=sys.stderr)
        return 1
    print(f"OK(간이 점검) — {viewport}px 를 넘는 고정 폭 지정이 없습니다. "
          f"실제 렌더링 확인은 --static 없이 실행하세요(playwright 필요).")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="블로그 본문 360px 가로 넘침 검사")
    ap.add_argument("html", help="검사할 HTML 파일")
    ap.add_argument("--width", type=int, default=360, help="뷰포트 폭 (기본 360)")
    ap.add_argument("--shot", default=None, help="미리보기 PNG 저장 경로(선택)")
    ap.add_argument("--static", action="store_true",
                    help="브라우저 없이 HTML의 고정 폭 지정만 훑는 간이 점검")
    a = ap.parse_args(argv)

    path = Path(a.html).resolve()
    if not path.exists():
        print(f"파일이 없습니다: {path}", file=sys.stderr)
        return 2

    if a.static:
        return static_check(path, a.width)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright 가 없습니다: pip install playwright && playwright install chromium",
              file=sys.stderr)
        return 2

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": a.width, "height": 900}, device_scale_factor=2)
        page.goto(path.as_uri(), wait_until="load")
        page.wait_for_timeout(600)  # 이미지·폰트 로딩 여유
        res = page.evaluate(JS)
        if a.shot:
            page.screenshot(path=a.shot, full_page=True)
            print(f"screenshot: {a.shot}")
        browser.close()

    print(json.dumps(res, ensure_ascii=False, indent=1))
    if res["count"] == 0 and res["scrollWidth"] <= a.width + 1:
        print(f"OK — {a.width}px 에서 가로 넘침 0")
        return 0
    print(f"넘침 {res['count']}건 — 위 요소의 폭/여백을 줄이세요.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
