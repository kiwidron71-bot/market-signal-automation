#!/usr/bin/env python3
"""X(트위터) '빅마우스 시그널' 감시기 — X API v2 최근 검색 기반 독립 스크립트.

주요 미국 시장 영향력 인물·속보 계정의 새 글 중 '시장에 영향을 줄 만한' 글만
골라 JSON으로 내보내고, 이미 본 글은 state 파일로 걸러 낸다. 외부 라이브러리 없이
표준 라이브러리만 쓴다.

준비물
------
  X API v2 Bearer Token (환경변수 X_BEARER_TOKEN)
  * 최근 검색(/2/tweets/search/recent)은 X API 유료 티어(Basic 이상)에서 열린다.
    Free 티어는 검색이 막혀 있어 403이 돌아온다.

사용 예
-------
# 한 번만 검사 (크론에서 5분마다 호출하는 형태)
X_BEARER_TOKEN=... python3 watch_x_signals.py --once

# 5분 간격 무한 루프
X_BEARER_TOKEN=... python3 watch_x_signals.py --interval 300

# 네트워크 없이 필터만 점검 (저장해 둔 API 응답 JSON 사용)
python3 watch_x_signals.py --fixture sample_response.json --dry-run

종료 코드 (에이전트·크론 연동용)
  0  바로 발행할 글(인물 발언·@DeItaone 속보)이 있음 → state/pending.json
  1  없음. @KobeissiLetter 글만 있으면 state/kobeissi_queue.json 에 쌓고 1로 끝난다
     (묶음 발행 일정이 따로 돌기 때문에 에이전트를 깨우지 않는다)
  2  오류 (토큰 없음, API 오류, 429 등)

출력 JSON
---------
{"new_market_posts": [
   {"id": "123", "author": "DeItaone", "name": "Walter Bloomberg",
    "time": "2026-12-13T01:20:00.000Z", "url": "https://x.com/DeItaone/status/123",
    "text": "...", "matched": ["tariff", "fed"], "score": 2}
], "checked": 42, "skipped": 40}
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time as _time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_ACCOUNTS = [
    "realDonaldTrump",   # 미국 대통령
    "SecScottBessent",   # 미 재무장관
    "NickTimiraos",      # WSJ 연준 담당 기자
    "elonmusk",          # 테슬라·xAI·스페이스X
    "sama",              # 오픈AI
    "saylor",            # 스트래티지(비트코인)
    "BillAckman",        # 헤지펀드 퍼싱스퀘어
    "DeItaone",          # 월터 블룸버그 속보
    "KobeissiLetter",    # 시장 속보·해설
]

# 게시판 라우팅 — 계정별로 결과를 어디로 보낼지 정한다.
#   big_mouth       : 인물 발언 → '빅마우스 시그널' 카테고리에 즉시 발행
#   market_data     : 속보 계정 → '마켓 데이터 속보' 카테고리에 즉시 발행
#   kobeissi_queue  : 코베이시 → 큐에만 쌓고, 하루 2회(08:30·16:00) 묶음 발행
DEFAULT_ROUTES = {
    "realdonaldtrump": "big_mouth",
    "secscottbessent": "big_mouth",
    "nicktimiraos": "big_mouth",
    "elonmusk": "big_mouth",
    "sama": "big_mouth",
    "saylor": "big_mouth",
    "billackman": "big_mouth",
    "deitaone": "market_data",
    "kobeissiletter": "kobeissi_queue",
}

# 시장 영향성 키워드 (기본값). --keywords-file 로 완전히 바꾸거나 --extra-keywords 로 추가.
DEFAULT_KEYWORDS = [
    r"tariffs?", r"trade war", r"fed", r"fomc", r"powell", r"rate (?:cut|hike|decision)",
    r"rates", r"inflation", r"cpi", r"ppi", r"pce", r"gdp", r"jobs report", r"payrolls?",
    r"unemployment", r"recession", r"oil", r"wti", r"brent", r"opec", r"gas prices?",
    r"dollar", r"treasur(?:y|ies)", r"yields?", r"bonds?", r"debt", r"deficit", r"tax(?:es)?",
    r"stocks?", r"markets?", r"nasdaq", r"s&p ?500", r"dow", r"wall street",
    r"tesla", r"tsla", r"nvidia", r"nvda", r"apple", r"aapl", r"microsoft", r"msft",
    r"meta", r"amazon", r"amzn", r"google", r"googl", r"openai", r"anthropic",
    r"ai (?:chips?|capex|spending|bubble)", r"chips?", r"semiconductors?", r"data cent(?:er|re)s?",
    r"bitcoin", r"btc", r"crypto", r"stablecoin", r"etf", r"sec", r"earnings", r"guidance",
    r"china", r"iran", r"russia", r"sanctions?", r"export controls?", r"imports?", r"energy",
    r"nuclear", r"power grid", r"shutdown", r"stimulus", r"buyback", r"ipo",
]


def build_query(accounts: list[str], extra: list[str] | None = None) -> str:
    """계정 목록으로 X API v2 검색 질의를 만든다."""
    froms = " OR ".join(f"from:{a.lstrip('@')}" for a in accounts)
    q = f"({froms}) -is:retweet"
    for term in extra or []:
        q += f" {term}"
    return q


def compile_keywords(patterns: list[str]) -> re.Pattern:
    return re.compile(r"(?<!\w)(" + "|".join(f"(?:{p})" for p in patterns) + r")(?!\w)",
                      re.IGNORECASE)


def http_get_json(url: str, token: str, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "User-Agent": "big-mouth-signal-watcher/1.0",
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:800]
        if e.code == 429:
            raise RuntimeError(f"X API 요청 한도 초과(429). Retry-After={e.headers.get('Retry-After')} "
                               f"body={body}") from e
        if e.code in (401, 403):
            raise RuntimeError(f"X API 인증/권한 오류({e.code}). 토큰과 API 티어(최근 검색 권한)를 "
                               f"확인하세요. body={body}") from e
        raise RuntimeError(f"X API 오류({e.code}): {body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"네트워크 오류: {e.reason}") from e


def fetch_posts(accounts: list[str], token: str, *, base: str = "https://api.x.com/2",
                limit: int = 25, since: datetime | None = None,
                max_pages: int = 2) -> list[dict]:
    """최근 검색으로 글을 모아 (id, author, name, time, text, url) 목록으로 돌려준다."""
    query = build_query(accounts)
    url = (f"{base.rstrip('/')}/tweets/search/recent?"
           f"query={urllib.parse.quote(query)}&max_results={max(10, min(limit, 100))}"
           "&tweet.fields=created_at,text,public_metrics,lang"
           "&expansions=author_id&user.fields=username,name")
    if since:
        url += f"&start_time={urllib.parse.quote(since.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))}"

    posts: list[dict] = []
    next_token = None
    for _ in range(max_pages):
        page_url = url + (f"&next_token={urllib.parse.quote(next_token)}" if next_token else "")
        data = http_get_json(page_url, token)
        users = {u["id"]: u for u in (data.get("includes") or {}).get("users", [])}
        for tw in data.get("data") or []:
            user = users.get(tw.get("author_id"), {})
            handle = user.get("username", "unknown")
            posts.append({
                "id": tw["id"],
                "author": handle,
                "name": user.get("name", ""),
                "time": tw.get("created_at", ""),
                "text": (tw.get("text") or "").strip(),
                "url": f"https://x.com/{handle}/status/{tw['id']}",
            })
        next_token = (data.get("meta") or {}).get("next_token")
        if not next_token or len(posts) >= limit:
            break
    return posts[:limit]


def load_state(state_dir: Path) -> dict:
    path = state_dir / "seen.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {"ids": [], "last_check": None}
    return {"ids": [], "last_check": None}


def atomic_write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# 유료 멤버십·제품 단순 홍보 (2차 판별 전에 걸러 낸다)
PROMO = re.compile(
    r"(membership|subscribe (?:now|today|here)|link in bio|premium (?:members?|access)|"
    r"sign up (?:now|today)|our (?:course|newsletter|discord|community)|"
    r"(?:join|try) (?:our|the) (?:premium|pro|vip)|referral code|affiliate)",
    re.IGNORECASE,
)


def route_for(handle: str, routes: dict[str, str]) -> str:
    return routes.get((handle or "").lstrip("@").lower(), "big_mouth")


def filter_posts(posts: list[dict], seen: set[str], kw: re.Pattern,
                 min_len: int, allow_replies: bool = True,
                 routes: dict[str, str] | None = None,
                 allow_promo: bool = False) -> tuple[list[dict], int, int]:
    """중복·잡담을 걸러 시장 영향 글만 남긴다. (matched, checked, skipped) 반환."""
    matched, skipped = [], 0
    for p in posts:
        text = p["text"]
        if p["id"] in seen or p["url"] in seen:
            skipped += 1
            continue
        if not allow_replies and text.startswith("@"):
            skipped += 1
            continue
        if len(text) < min_len:
            skipped += 1
            continue
        if not allow_promo and PROMO.search(text):
            skipped += 1
            continue
        hits = sorted({m.group(0).lower() for m in kw.finditer(text)})
        if not hits:
            skipped += 1
            continue
        p = dict(p, matched=hits, score=len(hits),
                 route=route_for(p.get("author", ""), routes or DEFAULT_ROUTES))
        matched.append(p)
    matched.sort(key=lambda d: (d["score"], d["time"]), reverse=True)
    return matched, len(posts), skipped


def run_once(args, kw: re.Pattern) -> int:
    state_dir = Path(args.state_dir)
    state = load_state(state_dir)
    seen = set(state.get("ids", []))

    if args.fixture:
        payload = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
        users = {u["id"]: u for u in (payload.get("includes") or {}).get("users", [])}
        posts = []
        for tw in payload.get("data") or []:
            user = users.get(tw.get("author_id"), {})
            handle = user.get("username", "unknown")
            posts.append({"id": tw["id"], "author": handle, "name": user.get("name", ""),
                          "time": tw.get("created_at", ""), "text": (tw.get("text") or "").strip(),
                          "url": f"https://x.com/{handle}/status/{tw['id']}"})
    else:
        token = os.environ.get("X_BEARER_TOKEN", "").strip()
        if not token:
            print("X_BEARER_TOKEN 환경변수가 없습니다. X API v2 Bearer Token을 설정하세요.",
                  file=sys.stderr)
            return 2
        since = None
        if state.get("last_check"):
            try:
                since = datetime.fromisoformat(state["last_check"]) - timedelta(minutes=10)
            except ValueError:
                since = None
        if since is None:
            since = datetime.now(timezone.utc) - timedelta(minutes=15)
        posts = fetch_posts(args.accounts, token, base=args.api_base,
                            limit=args.limit, since=since)

    matched, checked, skipped = filter_posts(posts, seen, kw, args.min_len,
                                             routes=args.routes or DEFAULT_ROUTES,
                                             allow_promo=args.allow_promo)

    urgent = [m for m in matched if m.get("route") != "kobeissi_queue"]
    queued = [m for m in matched if m.get("route") == "kobeissi_queue"]

    if urgent and not args.dry_run:
        pending_path = state_dir / "pending.json"
        pending = []
        if pending_path.exists():
            try:
                pending = json.loads(pending_path.read_text(encoding="utf-8"))
            except Exception:
                pending = []
        known = {p.get("url") for p in pending}
        pending.extend(m for m in urgent if m["url"] not in known)
        atomic_write(pending_path, pending[-200:])

    if queued and not args.dry_run:
        queue_path = state_dir / "kobeissi_queue.json"
        queue = []
        if queue_path.exists():
            try:
                queue = json.loads(queue_path.read_text(encoding="utf-8"))
            except Exception:
                queue = []
        known_q = {q.get("url") for q in queue}
        queue.extend(m for m in queued if m["url"] not in known_q)
        atomic_write(queue_path, queue[-300:])

    if not args.dry_run:
        ids = list(seen) + [p["id"] for p in posts]
        state.update({"ids": sorted(set(ids))[-1000:],
                      "last_check": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        atomic_write(state_dir / "seen.json", state)

    print(json.dumps({"new_market_posts": urgent, "queued_kobeissi": queued,
                      "checked": checked, "skipped": skipped},
                     ensure_ascii=False, indent=2))
    # 0 = 바로 발행할 글이 있음 / 1 = 없음(코베이시 큐 적재만 한 경우 포함) / 2 = 오류
    return 0 if urgent else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="X 시장 인물 발언 감시 (X API v2 최근 검색)")
    p.add_argument("--once", action="store_true", help="한 번만 검사하고 끝낸다")
    p.add_argument("--interval", type=int, default=300, help="반복 간격(초). 기본 300(5분)")
    p.add_argument("--limit", type=int, default=25, help="한 번에 가져올 최대 글 수(10~100)")
    p.add_argument("--accounts", nargs="*", default=None,
                   help="감시할 계정(공백 구분, @ 없이). 생략 시 기본 9개 계정")
    p.add_argument("--keywords-file", default=None,
                   help="시장 키워드 정규식 목록 파일(한 줄에 하나). 기본 목록을 대체")
    p.add_argument("--extra-keywords", nargs="*", default=[],
                   help="기본 키워드 목록에 추가할 정규식")
    p.add_argument("--min-len", type=int, default=25, help="이보다 짧은 글은 잡담으로 간주")
    p.add_argument("--state-dir", default="state", help="state 폴더 (seen.json, pending.json)")
    p.add_argument("--api-base", default=os.environ.get("X_API_BASE", "https://api.x.com/2"),
                   help="API 기본 URL (기본 https://api.x.com/2)")
    p.add_argument("--routes-json", default=None,
                   help="계정→게시판 라우팅 JSON 파일 (기본: 9계정 기본값)")
    p.add_argument("--fixture", help="저장된 API 응답 JSON으로 네트워크 없이 검사")
    p.add_argument("--dry-run", action="store_true", help="state를 쓰지 않고 결과만 출력")
    p.add_argument("--allow-promo", action="store_true",
                   help="멤버십·제품 홍보 글도 후보에 넣는다(기본은 제외)")
    p.add_argument("--print-query", action="store_true", help="검색 질의만 출력하고 끝낸다")
    a = p.parse_args(argv)

    if a.print_query:
        print(build_query(a.accounts or DEFAULT_ACCOUNTS))
        return 0

    a.routes = None
    if a.routes_json:
        a.routes = {k.lstrip("@").lower(): v for k, v in
                    json.loads(Path(a.routes_json).read_text(encoding="utf-8")).items()
                    if not k.startswith("_")}
    patterns = DEFAULT_KEYWORDS
    if a.keywords_file:
        raw = Path(a.keywords_file).read_text(encoding="utf-8").splitlines()
        patterns = [line.strip() for line in raw if line.strip() and not line.startswith("#")]
    patterns = patterns + [kw for kw in a.extra_keywords if kw]
    kw = compile_keywords(patterns)
    a.accounts = a.accounts or DEFAULT_ACCOUNTS

    if a.once or a.fixture:
        try:
            return run_once(a, kw)
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            return 2

    print(f"감시 시작: {len(a.accounts)}개 계정, {a.interval}초 간격, state={a.state_dir}",
          file=sys.stderr)
    while True:
        try:
            run_once(a, kw)
        except RuntimeError as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] {e}", file=sys.stderr)
        except KeyboardInterrupt:
            return 0
        _time.sleep(a.interval)


if __name__ == "__main__":
    raise SystemExit(main())
