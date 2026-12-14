"""미니앱 시세 캐시 시드 — quant-lab CSV(야후 파생)를 미니앱 DATA_DIR/quotes 로 복사한다.

사용: python3 quant-lab/seed_quotes.py /workspace/.mini-apps/<id>
야후 API 가 429 로 막혔을 때도 9종목 백테스트가 저장된 시세로 돌아가게 한다.
fetched_at 을 0 으로 두어 '오래된 캐시'로 취급하고, 네트워크가 살아나면 새 시세로 덮어쓴다.
"""
import csv
import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
SRC1H = "quant-lab/data_4h_cache"
SRC1D = "quant-lab/data_1d_cache"
TICKERS = ["SPY", "QQQ", "NVDA", "AAPL", "TSLA", "QLD", "GDXU", "TQQQ", "SOXL"]


def read_1h(t):
    rows = []
    with open(f"{SRC1H}/{t}_1h.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ts = int(datetime.fromisoformat(row["Datetime"]).timestamp())
            rows.append([ts, float(row["Open"]), float(row["High"]),
                         float(row["Low"]), float(row["Close"])])
    rows.sort()
    return rows


def read_1d(t):
    rows = []
    with open(f"{SRC1D}/{t}_1d.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d = datetime.fromisoformat(row["Date"][:10])
            ts = int(d.replace(hour=9, minute=30, tzinfo=ET).timestamp())
            rows.append([ts, float(row["Open"]), float(row["High"]),
                         float(row["Low"]), float(row["Close"])])
    rows.sort()
    return rows


def write(target, ticker, interval, bars):
    os.makedirs(target, exist_ok=True)
    payload = {
        "ticker": ticker, "interval": interval, "tz": "America/New_York",
        "bars": bars, "fetched_at": 0,
        "asof": datetime.fromtimestamp(bars[-1][0], ET).strftime("%Y-%m-%d"),
        "seed": f"quant-lab {interval} cache",
    }
    path = os.path.join(target, f"{ticker}_{interval}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))
    return path, len(bars)


def main():
    if len(sys.argv) < 2:
        print("usage: seed_quotes.py <DATA_DIR>"); return 1
    target = os.path.join(sys.argv[1], "quotes")
    total = 0
    for t in TICKERS:
        for interval, reader in (("1h", read_1h), ("1d", read_1d)):
            try:
                bars = reader(t)
            except FileNotFoundError:
                print("skip", t, interval); continue
            p, n = write(target, t, interval, bars)
            total += os.path.getsize(p)
            print(f"{p}  {n} bars  {os.path.getsize(p)//1024}KB")
    print(f"total {total//1024}KB")


if __name__ == "__main__":
    raise SystemExit(main())
