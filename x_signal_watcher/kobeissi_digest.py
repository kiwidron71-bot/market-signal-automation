#!/usr/bin/env python3
"""@KobeissiLetter 묶음 발행 큐 — 확인 / 비우기.

`watch_x_signals.py` 는 코베이시 글을 `state/kobeissi_queue.json` 에만 쌓는다.
이 스크립트는 하루 2회(08:30·16:00) 묶음 글이 나갈 때 큐를 확인하고, 발행이 끝나면 비운다.

사용
    python3 kobeissi_digest.py --check                  # 큐 내용 출력 (있으면 exit 0, 없으면 1)
    python3 kobeissi_digest.py --check --max 6          # 최근 6건만
    python3 kobeissi_digest.py --drain                  # 발행 완료 후 큐 비우기 ([] 로 초기화)
    python3 kobeissi_digest.py --drain --keep 2         # 오래된 것만 비우고 최근 2건 남기기

묶음 글 작성 규칙은 PROMPT_GUIDE.md 6장.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_QUEUE = Path("state") / "kobeissi_queue.json"


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception as e:
        print(f"큐를 읽지 못했습니다: {e}", file=sys.stderr)
        raise SystemExit(2)


def save(path: Path, items: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="코베이시 묶음 발행 큐 관리")
    ap.add_argument("--queue", default=str(DEFAULT_QUEUE), help="큐 파일 경로")
    ap.add_argument("--check", action="store_true", help="큐 내용을 JSON으로 출력")
    ap.add_argument("--max", type=int, default=0, help="확인할 최대 건수(0=전체)")
    ap.add_argument("--drain", action="store_true", help="발행 완료 후 큐를 비운다")
    ap.add_argument("--keep", type=int, default=0, help="--drain 시 남길 최근 건수")
    a = ap.parse_args(argv)

    path = Path(a.queue)
    items = load(path)

    if a.check:
        if not items:
            print(json.dumps({"queued_kobeissi_posts": [], "count": 0}, ensure_ascii=False))
            return 1
        picked = items[-a.max:] if a.max and a.max > 0 else items
        print(json.dumps({"queued_kobeissi_posts": picked, "count": len(picked),
                          "total": len(items),
                          "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                         ensure_ascii=False, indent=2))
        return 0

    if a.drain:
        keep = items[-a.keep:] if a.keep > 0 else []
        save(path, keep)
        print(json.dumps({"drained": len(items) - len(keep), "kept": len(keep)},
                         ensure_ascii=False))
        return 0

    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
