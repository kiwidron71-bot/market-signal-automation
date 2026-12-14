#!/usr/bin/env python3
"""백테스트용 시세 캐시 만들기 (yfinance → CSV).

`backtest_mtf_rsi25.py` 등은 `data_4h_cache/*_1h.csv`(1시간봉)와 `data_1d_cache/*_1d.csv`(일봉)를
읽는다. 이 스크립트로 한 번 받아 두면 이후 백테스트는 네트워크 없이 돈다.

사용
    python3 fetch_cache.py                 # 9종목 기본
    python3 fetch_cache.py --tickers SPY QQQ --period 730d

주의
- yfinance 1시간봉은 최근 **730일**까지만 준다(무료).
- 야후가 429(요청 한도)를 주면 몇 분 뒤 다시 실행한다. 이미 받은 파일은 건너뛴다( --force 로 덮어쓰기).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
CACHE_1H = BASE / "data_4h_cache"
CACHE_1D = BASE / "data_1d_cache"

TICKERS = ["SPY", "QQQ", "NVDA", "AAPL", "TSLA", "QLD", "GDXU", "TQQQ", "SOXL"]
DATA_START = "2024-01-17"  # 1d 캐시 시작(1h 최대 구간과 맞춘다)


def flatten(df):
    if df is None or len(df) == 0:
        return None
    if getattr(df.columns, "nlevels", 1) > 1:
        df.columns = df.columns.get_level_values(0)
    df.columns = [str(c).strip().title() for c in df.columns]
    keep = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    return df[keep].dropna(how="all")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="yfinance 시세 캐시 생성")
    ap.add_argument("--tickers", nargs="*", default=TICKERS)
    ap.add_argument("--period", default="730d", help="1시간봉 기간 (최대 730d)")
    ap.add_argument("--start", default=DATA_START, help="일봉 시작일")
    ap.add_argument("--force", action="store_true", help="이미 있는 파일도 다시 받는다")
    a = ap.parse_args(argv)

    try:
        import yfinance as yf
    except ImportError:
        print("yfinance 가 없습니다: pip install yfinance", file=sys.stderr)
        return 2

    CACHE_1H.mkdir(exist_ok=True)
    CACHE_1D.mkdir(exist_ok=True)

    ok, fail = 0, []
    for t in a.tickers:
        p1h = CACHE_1H / f"{t}_1h.csv"
        if a.force or not p1h.exists():
            try:
                df = flatten(yf.download(t, interval="1h", period=a.period,
                                         auto_adjust=True, progress=False))
                if df is None:
                    raise RuntimeError("빈 응답")
                df.to_csv(p1h, index_label="Datetime")
                print(f"1h  {t}: {len(df)}봉 → {p1h.name}")
                ok += 1
            except Exception as e:
                print(f"1h  {t}: 실패({e})", file=sys.stderr)
                fail.append(t)
            time.sleep(1.0)  # 야후 요청 한도 배려
        else:
            print(f"1h  {t}: 이미 있음(건너뜀)")

        p1d = CACHE_1D / f"{t}_1d.csv"
        if a.force or not p1d.exists():
            try:
                df = flatten(yf.download(t, start=a.start, interval="1d",
                                         auto_adjust=False, progress=False))
                if df is None:
                    raise RuntimeError("빈 응답")
                df.to_csv(p1d, index_label="Datetime")
                print(f"1d  {t}: {len(df)}봉 → {p1d.name}")
            except Exception as e:
                print(f"1d  {t}: 실패({e})", file=sys.stderr)
                fail.append(t)
            time.sleep(1.0)

    print(f"완료 — 새로 받음 {ok}건, 실패 {len(fail)}건" + (f": {', '.join(fail)}" if fail else ""))
    return 0 if not fail else 1


if __name__ == "__main__":
    raise SystemExit(main())
