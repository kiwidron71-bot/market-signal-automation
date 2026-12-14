# 자동화 키트 — 미국 증시 블로그·쇼츠 v6·X 시그널·퀀트 백테스트·생활 자동화

매일 아침 미국 증시 시황 글을 쓰고, **실물 사진 컷편집형 세로 쇼츠 v6**(한국어 + 영문)를 만들어 두 채널에 올리고,
X(트위터)의 시장 인물 발언을 5분 간격으로 감시해 블로그에 발행하며, 퀀트 전략을 실제 시세로 검증하고,
경매·출석체크·무료 이벤트 같은 생활 자동화를 돌리는 **전체 작업 묶음**이다.

**다른 AI 에이전트(Claude Code, Codex 등)나 개인 서버·GitHub Actions에서 그대로 돌릴 수 있게** 정리했다.

- 표준 **Python 3.9+ / Markdown / ffmpeg** 만 쓴다. 외부 SaaS·개인 계정에 묶여 있지 않다.
- 개인정보·비밀번호·API 키·세션 쿠키·내부 시스템 경로는 들어 있지 않다. 필요한 값은 `.env` 에서 직접 넣는다.
- 스크립트는 **재료**(차트 PNG, 쇼츠 프레임, 감시 결과 JSON, 백테스트 수치)를 만들고,
  **글쓰기·판별·발행은 에이전트가 문서 규칙(PROMPT_GUIDE)대로** 한다.

---

## 1. 들어 있는 것

| 폴더 | 내용 | 핵심 문서 |
|---|---|---|
| `market_briefing/` | 블로그 시황 글 + **쇼츠 v6**(실물 사진 컷편집, 한·영) | `PROMPT_GUIDE.md`, `BLOG_MOBILE_GUIDE.md` |
| `x_signal_watcher/` | X 9계정 감시 → 게시판별 분류·코베이시 묶음 큐 | `PROMPT_GUIDE.md` |
| `quant_lab/` | RSI(14) 백테스트·차트·흐름도 (실제 시세) | `README.md`, `MTF_RSI25_RESULTS.md` |
| `instagram_lookbook/` | AI 가상 모델 룩북 제작·캡션·법 기준 | `PROMPT_GUIDE.md` |
| `other_workflows/` | 서울 아파트 경매 필터, 무료 이벤트·출석체크 | `auction_filter_rules.md` 등 |
| `prompts/` | 위 작업을 에이전트에게 넘길 때 쓰는 프롬프트 9종 | — |
| `github-actions/` | GitHub Actions 워크플로 예시(일간·주말·X 감시) — `.github/workflows/` 로 복사해 쓴다 | — |

### 1-1. 이 키트가 만드는 결과물

| 결과물 | 규격 |
|---|---|
| 시황 글 | 1,200–1,600자 두괄식, 인용문3 3줄 요약 + 형광펜, 차트 1장 + 카툰 1장 |
| 쇼츠 (한/영) | 1080×1920, 30fps, 20–28초, H.264 CRF26, 나레이션 + 효과음 |
| X 시그널 글 | 400–700자, 원문 인용 + 시장 영향 |
| 코베이시 묶음 | 하루 2회, 이슈 2–4개 1편 |
| 퀀트 글 | 백테스트 실측 표 + 모바일 차트 2장 |
| 경매 알림 | 조건 통과 매물 + 권리 위험 판별 근거 |

---

## 2. 폴더 구조

```
export-automation-kit/
├─ README.md                        ← 이 문서
├─ requirements.txt
├─ .env.example                     ← 복사해서 .env 로
├─ market_briefing/
│  ├─ PROMPT_GUIDE.md               ← 글 규칙·일정·쇼츠 v6 비주얼·금지사항·체크리스트
│  ├─ BLOG_MOBILE_GUIDE.md          ← 폰 360px 서식(.msl CSS)·차트 크기·점검 절차
│  ├─ make_chart.py                 ← 등락률 가로 막대 차트 (--preset mobile)
│  ├─ make_shorts_slide.py          ← (구) 슬라이드형 쇼츠
│  ├─ make_shorts_ai.py             ← (구) AI 클립 + 자막 쇼츠
│  ├─ make_shorts_ai_v4.py          ← (구) v4 나레이션+하이라이트 카드 쇼츠
│  ├─ tts_narration.py              ← v4용 edge-tts 나레이션
│  ├─ make_shorts_v6.py             ← ★v6 실물 사진 컷편집 렌더러 (스펙 JSON 기반)
│  ├─ tts_v6.py                     ← ★v6 문장별 나레이션 + durs.json
│  ├─ tools/
│  │  ├─ wikimedia_photos.py        ← Commons 사진 + 라이선스·저작자 기록
│  │  └─ check_mobile_width.py      ← 360px 가로 넘침 검사 (playwright/간이)
│  ├─ assets/fonts/README.md        ← Pretendard 내려받기·대체 폰트
│  ├─ assets/photos/README.md       ← 사진 소싱·표기 규칙
│  └─ examples/
│     ├─ chart_spec.json / slide_spec.json / ai_spec.json / ai_v4_spec.json
│     ├─ narration_example.txt
│     ├─ v6_lines_daily_ko.json    ← ★대본 예시
│     ├─ v6_spec_daily_ko.json     ← ★컷 스펙 예시
│     ├─ v6_lines_weekly_ko.json / v6_spec_weekly_ko.json
│     ├─ v6_lines_weekly_en.json / v6_spec_weekly_en.json
│     ├─ v6_photos_daily.json      ← 사진 매핑 예시
│     └─ msl_post_sample.html      ← 모바일 서식 샘플
├─ x_signal_watcher/
│  ├─ PROMPT_GUIDE.md               ← 9계정 라우팅·2차 판별·묶음 규칙
│  ├─ watch_x_signals.py            ← X API v2 최근 검색 + 필터 + 라우팅
│  ├─ kobeissi_digest.py            ← 코베이시 큐 확인/비우기
│  ├─ examples/sample_response.json ← --fixture 점검용
│  └─ state/                        ← 실행하면 생성(seen/pending/kobeissi_queue)
├─ quant_lab/
│  ├─ README.md · MTF_RSI25_RESULTS.md · TP_EXTENSION_RESULTS.md
│  ├─ bt_common.py · backtest_mtf_rsi25.py · backtest_tp_extension.py
│  ├─ make_mobile_charts.py · make_flow_diagram.py
│  ├─ fetch_cache.py · seed_quotes.py · quant_font.py
│  └─ results_mtf_rsi25.json · results_tp_extension.json
├─ instagram_lookbook/
│  ├─ PROMPT_GUIDE.md               ← 콘셉트·모델 고정값·프롬프트·법 기준
│  └─ caption_template.md
├─ other_workflows/
│  ├─ auction_filter_rules.md       ← 서울 6개 구·20억·2006년 이후·권리 필터
│  └─ free_events_and_checkins.md   ← 무료 응모·출석체크·로그인 우회
├─ prompts/                         ← 에이전트에 넘길 작업 지시문 9종
└─ github-actions/                  ← daily-briefing / weekly-briefing / x-signal-watch (복사해서 .github/workflows/ 로)
```

---

## 3. 설치

```bash
git clone https://github.com/kiwidron71-bot/market-signal-automation.git
cd market-signal-automation
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env      # 값 채우기 (깃에 올라가지 않는다)
```

| 패키지 | 쓰임 |
|---|---|
| `numpy` / `pandas` | 백테스트 계산 |
| `matplotlib` | 차트·흐름도 PNG |
| `Pillow` | 쇼츠 프레임 렌더 |
| `edge-tts` | 나레이션 음성(무료·API 키 없음, 인터넷 필요) |
| `yfinance` | 미국주식 1h/1d 시세 |
| `ffmpeg` (시스템) | mp4 인코딩·오디오 합성 — `apt install ffmpeg` / `brew install ffmpeg` |
| `playwright` (선택) | 360px 모바일 렌더 점검 |

**폰트**: 차트·쇼츠 한글이 네모로 나오면 폰트가 없는 것이다.
리눅스는 `fonts-noto-cjk` 또는 `fonts-nanum`, 쇼츠 v6 굵은 자막은 Pretendard를 넣는다
([`market_briefing/assets/fonts/README.md`](market_briefing/assets/fonts/README.md)).

---

## 4. 환경변수 (`.env`)

| 변수 | 필수 | 설명 |
|---|---|---|
| `X_BEARER_TOKEN` | X 감시 시 | X API v2 Bearer Token. **최근 검색은 Basic 티어 이상** |
| `X_API_BASE` | 아니오 | 기본 `https://api.x.com/2` |
| `CHART_FONT` | 아니오 | 한글 폰트 경로 (자동 탐색 실패 시) |
| `SHORTS_FONT_BLACK` / `SHORTS_FONT_BOLD` | 아니오 | v6 자막 폰트 경로 |
| `SHORTS_BRAND*` | 아니오 | 쇼츠 브랜드 문구(스펙 JSON의 `brand` 가 우선) |
| `TTS_VOICE` / `TTS_RATE` | 아니오 | 기본 보이스 메모 (`--voice`/`--rate` 인자가 우선) |
| `BLOG_DOMAIN` / `BLOG_CATEGORY_*` | 아니오 | 에이전트가 발행할 블로그·카테고리 이름 |
| `PROFILE_*` | 응모 자동화 시 | **저장소 밖**(`~/.config/my-profile.env`)에 두고 코드에선 변수명만 쓴다 |

`.env` 는 `.gitignore` 에 있다. 토큰을 코드·문서·이미지·커밋 로그에 적지 않는다.

---

## 5. 빠른 시작

### 5-1. 등락률 차트 (모바일 프리셋)

```bash
cd market_briefing
python3 make_chart.py --json examples/chart_spec.json --preset mobile --out 2026-12-15-market-chart.png
# → 1080×740 PNG, 글자 15px 이상

python3 make_chart.py \
  --data "나스닥=1.09,S&P 500=0.28,다우존스=-0.31,WTI 유가=-5.75,VIX=-11.36" \
  --title "12월 15일(화) 미국 증시 등락률" --subtitle "종가 기준 · 반도체 강세, 유가 약세" \
  --preset mobile --out chart.png
```

옵션: `--preset default|mobile`, `--sort desc|asc|none`, `--accent "항목명"`, `--width/--height/--dpi`, `--font`.

### 5-2. 쇼츠 v6 — 실물 사진 컷편집형 (한국어/영문)

```bash
cd market_briefing

# 0) 폰트 (한 번만) — assets/fonts/README.md 참고
#    assets/fonts/Pretendard-Black.otf, Pretendard-Bold.otf 를 넣는다

# 1) 대본 → 문장별 나레이션
cp examples/v6_lines_daily_ko.json drafts/lines-ko.json    # 대본 수정(8–9문장, 20–28초)
python3 tts_v6.py --lines drafts/lines-ko.json --out drafts/_tts/ko
#    → drafts/_tts/ko/sN.wav + durs.json (실측 길이 = 컷 경계)

# 2) 실물 사진 (라이선스·저작자 자동 기록)
python3 tools/wikimedia_photos.py --map examples/v6_photos_daily.json --out drafts/_photos
python3 tools/wikimedia_photos.py --search "oil refinery night" --count 2 --prefix refinery --out drafts/_photos

# 3) 컷 스펙 (사진·자막·켄번즈·티커)
cp examples/v6_spec_daily_ko.json drafts/spec-ko.json
python3 make_shorts_v6.py --spec drafts/spec-ko.json \
    --photos drafts/_photos --tts drafts/_tts/ko --stills          # 대표 프레임 먼저 확인
python3 make_shorts_v6.py --spec drafts/spec-ko.json \
    --photos drafts/_photos --tts drafts/_tts/ko --video drafts/shorts-ko.mp4

# 4) 설명란 고지문
python3 tools/wikimedia_photos.py --credits drafts/_photos
```

- **컷 경계는 나레이션에서 자동 계산**된다. 대본을 고쳐 TTS만 다시 뽑으면 타임라인이 따라온다.
- 스펙의 `key` 는 대본의 문장 키(`s1`…)와 같아야 한다. 마지막 문장이 브랜드 아웃트로.
- 화면 자막(`cap`)은 원표기, 음성은 발음대로: `유가`→`유까`, `BOJ`→`일본은행`, `WTI`→`더블유티아이`.
- 영문판은 대본·스펙을 한 벌 더 만들어 렌더한다. 주간 프리뷰 예시:

```bash
cp examples/v6_lines_weekly_ko.json drafts/lines-weekly-ko.json
python3 tts_v6.py --lines drafts/lines-weekly-ko.json --out drafts/_tts/weekly_ko
cp examples/v6_spec_weekly_ko.json drafts/spec-weekly-ko.json
python3 make_shorts_v6.py --spec drafts/spec-weekly-ko.json \
    --photos drafts/_photos --tts drafts/_tts/weekly_ko --video drafts/weekly-ko.mp4
# 영문: v6_lines_weekly_en.json / v6_spec_weekly_en.json 으로 같은 절차
```

**스펙 한 컷의 구조**

```json
{
  "key": "s4", "photo": "refinery_jx.jpg", "badge": "속보",
  "kb": {"z0": 1.12, "z1": 1.01, "cx0": 0.50, "cy0": 0.52, "cx1": 0.53, "cy1": 0.49},
  "title": [["국제유가 · 원유 수송", "offwhite"]], "title_size": 50,
  "mid": [["브렌트 $85", "yellow"], ["\nWTI $77", "white"]], "mid_size": 104,
  "mid2": [["금요일 -6% 이어 약세", "yellow"]],
  "cap": [["유가 약세 · 급등 없음", "white"]]
}
```

| 필드 | 뜻 |
|---|---|
| `key` | 대본 문장 키. 이 문장이 시작될 때 컷이 바뀐다 |
| `photo` | 사진 파일명(사진 폴더 기준) |
| `kb` | Ken Burns: 확대(`z0`→`z1`), 중심(`cx0,cy0`→`cx1,cy1`, 0–1) |
| `badge` | 좌상단 빨간 라벨(속보·주간 프리뷰 등) |
| `title` / `title_size` | 상단 제목(90 이상이면 큰 헤드라인, 작으면 노란 막대 소제목) |
| `mid` / `mid2` / `mid_size` | 화면 중앙 큰 수치와 보조 문장 |
| `cap` | 하단 자막 |
| `ticker` / `tick_note` | 티커 2줄 카드(`[라벨, 값, 색]`)와 주의 문장 |

색은 `white` `yellow` `offwhite` `red` `black` 또는 `#rrggbb`.

### 5-3. X 시장 인물 감시

```bash
cd x_signal_watcher
python3 watch_x_signals.py --once                      # 1회 (크론용)
python3 watch_x_signals.py --interval 300              # 5분 간격 무한 루프
python3 watch_x_signals.py --print-query               # 검색 질의 확인
python3 watch_x_signals.py --fixture examples/sample_response.json --dry-run   # 네트워크 없이 점검
python3 kobeissi_digest.py --check                     # 코베이시 큐 확인
python3 kobeissi_digest.py --drain                     # 발행 후 큐 비우기
```

- 감시 9계정: `realDonaldTrump, SecScottBessent, NickTimiraos, elonmusk, sama, saylor, BillAckman, DeItaone, KobeissiLetter`
- **라우팅**: 인물 7계정 → `big_mouth`(빅마우스 시그널 즉시) · `DeItaone` → `market_data`(마켓 데이터 속보 즉시)
  · `KobeissiLetter` → `kobeissi_queue`(하루 2회 묶음). `--routes-json` 으로 교체 가능.
- **1차 필터**: 25자 미만·시장 키워드 없음·리트윗·중복·**유료 멤버십 홍보**는 제외.
- 종료 코드: `0` 바로 발행할 글 있음 · `1` 없음(코베이시 큐 적재 포함) · `2` 오류.
  → 크론/GitHub Actions 는 **0일 때만 에이전트를 깨운다**.

출력 예:

```json
{"new_market_posts": [
  {"id": "9001", "author": "DeItaone", "route": "market_data",
   "text": "*FED'S WILLIAMS: FURTHER RATE CUTS POSSIBLE ...", "matched": ["fed", "rate cuts"], "score": 2}
], "queued_kobeissi": [...], "checked": 42, "skipped": 39}
```

### 5-4. 퀀트 백테스트

```bash
cd quant_lab
python3 fetch_cache.py                 # yfinance 1h 730일 + 1d 2년 캐시(9종목)
python3 backtest_mtf_rsi25.py          # 12조합 → results_mtf_rsi25.json / MD / 차트
python3 backtest_tp_extension.py       # 익절 확장 그리드
python3 make_mobile_charts.py          # 블로그용 모바일 차트 2장
python3 make_flow_diagram.py           # 자동매매 흐름도
```

결과 요약과 해석은 [`quant_lab/MTF_RSI25_RESULTS.md`](quant_lab/MTF_RSI25_RESULTS.md),
웹앱은 https://kiwidron71-bot.github.io/quant-backtest/ 에서 같은 수치를 볼 수 있다.

### 5-5. 블로그 본문 모바일 점검

```bash
python3 market_briefing/tools/check_mobile_width.py drafts/2026-12-15-us-market.html --static
python3 market_briefing/tools/check_mobile_width.py drafts/2026-12-15-us-market.html --shot preview.png
#   두 번째는 playwright + chromium 필요: pip install playwright && playwright install chromium
```

샘플: [`market_briefing/examples/msl_post_sample.html`](market_briefing/examples/msl_post_sample.html)

---

## 6. 정기 일정 (한국시간)

| 시각 | 요일 | 작업 | 프롬프트 |
|---|---|---|---|
| **07:00** | 화~토 | 일간 시황 글 + 쇼츠(한·영) | `prompts/daily_briefing.md` |
| **07:00** | 일 | 지난 주 요약 + 쇼츠 | `prompts/weekly_recap.md` |
| **07:00** | 월 | 이번 주 일정·주목 섹터 + 쇼츠 | `prompts/weekly_preview.md` |
| **09:30 / 09:35** | 매일 | G마켓 / 칠성몰 출석체크 | `prompts/daily_checkin.md` |
| **10:00** | 월·수·금 | 서울 아파트 경매 점검 | `prompts/auction_check.md` |
| **08:30 / 16:00** | 매일 | 코베이시 묶음 발행 | `prompts/kobeissi_digest.md` |
| **5분 간격** | 항상 | X 시그널 감시·발행 | `prompts/x_signal.md` |
| **14:00** | 월·수·금 | 무료 이벤트 응모 | `prompts/free_events.md` |
| **19:00** | 수(미국주식)·일(코인) | 퀀트 백테스트 연재 | `prompts/quant_post.md` |

### 6-1. 로컬 cron

```cron
CRON_TZ=Asia/Seoul
KIT=/opt/automation/export-automation-kit
PATH=/usr/local/bin:/usr/bin:/bin
SHELL=/bin/bash

# 화~토 07:00 — 일간 시황 + 쇼츠
0 7 * * 2-6    cd $KIT && claude -p "$(cat prompts/daily_briefing.md)" >> logs/daily.log 2>&1
# 일 07:00 — 주간 요약 / 월 07:00 — 주간 프리뷰
0 7 * * 0      cd $KIT && claude -p "$(cat prompts/weekly_recap.md)" >> logs/weekly.log 2>&1
0 7 * * 1      cd $KIT && claude -p "$(cat prompts/weekly_preview.md)" >> logs/preview.log 2>&1

# 5분 간격 — X 속보 (새 글이 있을 때만 에이전트 호출)
*/5 * * * *    cd $KIT/x_signal_watcher && python3 watch_x_signals.py --once >> ../logs/x.log 2>&1 \
               && cd $KIT && claude -p "$(cat prompts/x_signal.md)" >> logs/x_publish.log 2>&1

# 08:30·16:00 — 코베이시 묶음 (큐가 비면 kobeissi_digest.py 가 exit 1 → 에이전트 안 깨어남)
30 8,16 * * *  cd $KIT/x_signal_watcher && python3 kobeissi_digest.py --check >> ../logs/x.log 2>&1 \
               && cd $KIT && claude -p "$(cat prompts/kobeissi_digest.md)" >> logs/kobeissi.log 2>&1

# 매일 09:30·09:35 — 출석체크 / 월·수·금 10:00 경매 / 14:00 무료 이벤트
30 9 * * *     cd $KIT && claude -p "$(cat prompts/daily_checkin.md)" >> logs/checkin.log 2>&1
35 9 * * *     cd $KIT && claude -p "$(cat prompts/daily_checkin.md)" >> logs/checkin.log 2>&1
0 10 * * 1,3,5 cd $KIT && claude -p "$(cat prompts/auction_check.md)" >> logs/auction.log 2>&1
0 14 * * 1,3,5 cd $KIT && claude -p "$(cat prompts/free_events.md)" >> logs/events.log 2>&1

# 수 19:00 미국주식 퀀트 / 일 19:00 코인 퀀트
0 19 * * 3     cd $KIT && claude -p "$(cat prompts/quant_post.md)" >> logs/quant.log 2>&1
0 19 * * 0     cd $KIT && claude -p "$(cat prompts/quant_post.md)" >> logs/quant.log 2>&1
```

요일: `0=일, 1=월, …, 6=토`. `CRON_TZ` 를 지원하지 않는 cron이면 서버 시간대를 `Asia/Seoul` 로 맞추거나
systemd timer를 쓴다.

```ini
# /etc/systemd/system/market-daily.service
[Service]
Type=oneshot
WorkingDirectory=/opt/automation/export-automation-kit
ExecStart=/usr/bin/bash -lc 'claude -p "$(cat prompts/daily_briefing.md)" >> logs/daily.log 2>&1'

# /etc/systemd/system/market-daily.timer
[Timer]
OnCalendar=Tue..Sat 07:00 Asia/Seoul
Persistent=true
[Install]
WantedBy=timers.target
```

### 6-2. GitHub Actions

`github-actions/` 에 워크플로 예시 3개가 있다. 쓰려면 저장소에 `.github/workflows/` 폴더를 만들고 파일을 옮긴 뒤
(git 이 `workflows` 쓰기 권한을 요구할 수 있다), GitHub Settings → Secrets 에 키를 넣는다.
**cron은 UTC** 이므로 07:00 KST = 전날 22:00 UTC 로 적었다.

| 워크플로 | cron(UTC) | 뜻 |
|---|---|---|
| `daily-briefing.yml` | `0 22 * * 1-5` | 화~토 07:00 KST |
| `weekly-briefing.yml` | `0 22 * * 6` / `0 22 * * 0` | 일·월 07:00 KST |
| `x-signal-watch.yml` | `*/5 * * * *` | 5분 간격(실제로는 수 분 지연) |

- Secrets 에 `ANTHROPIC_API_KEY`, `X_BEARER_TOKEN` 을 넣는다.
- Actions 러너에는 **로그인 세션(브라우저 프로필)이 없다.** 블로그·쇼핑몰 로그인이 필요한 발행은
  개인 서버/PC에서 돌리고, Actions는 **초안·수치·차트·영상 렌더(artifact)** 까지 맡기는 편이 안전하다.
- X 감시처럼 5분 정확도가 필요한 작업은 개인 서버 cron이 낫다.

---

## 7. 다른 AI 에이전트에게 넘기기

### 7-1. Claude Code

```bash
cd export-automation-kit
claude
```

프롬프트(복사):

```
이 저장소는 미국 증시 블로그·쇼츠 v6·X 시그널·퀀트 자동화 키트다.
먼저 README.md, market_briefing/PROMPT_GUIDE.md, market_briefing/BLOG_MOBILE_GUIDE.md 를 읽어라.

오늘 할 일:
1) 직전 미국 정규장 마감 수치를 공개 보도 2곳 이상에서 교차 확인한다.
2) market_briefing/make_chart.py --preset mobile 로 모바일 차트를 만든다.
3) PROMPT_GUIDE.md 규칙대로 1,200–1,600자 두괄식 원고를 drafts/{오늘}-us-market.md 에 쓴다.
   맨 위 3줄 요약은 인용문3 + 굵게 + 형광펜(#f6e199 수치 / #ffc1c8 결론).
   🔥 하이라이트 종목(우량주 ±5%, 3거래일 이상 연속 상승 + 누적 상승률)과 출처를 넣는다.
   유튜버·채널명, '~의 비밀' 제목, R1/R2 같은 내부 약어는 쓰지 않는다.
4) 쇼츠는 v6: 대본 JSON → tts_v6.py → wikimedia_photos.py → make_shorts_v6.py --video.
5) 360px 점검을 돌리고 결과(제목·3줄 요약·하이라이트 종목과 출처·이미지·영상 경로)를 보고한다.
발행은 내가 요청할 때만 한다.
```

비대화형(크론):

```bash
claude -p "$(cat prompts/daily_briefing.md)" --allowedTools "Bash,Read,Write,WebSearch"
```

### 7-2. Codex

```bash
codex exec "README.md와 market_briefing/PROMPT_GUIDE.md를 읽고, 직전 미국 정규장 시황 글을 써서 drafts/2026-12-15-us-market.md로 저장해. 차트는 make_chart.py --preset mobile 로 만들어."
```

### 7-3. 그 밖의 에이전트

- 시스템 프롬프트에 `PROMPT_GUIDE.md` 내용을 넣고, `python3 market_briefing/...` 실행 권한을 준다.
- 발행(로그인) 권한은 **에이전트에게 직접 주지 말고**, 운영자가 확인 후 하는 편이 안전하다.
- 작업 단위별 지시문은 `prompts/*.md` 에 있다. 그대로 붙여 넣으면 된다.

---

## 8. 콘텐츠 기준 (요약)

- **두괄식**: 맨 위 3줄 요약 → ①거시 → ②지수·섹터 → ③하이라이트 종목 → ④다음 일정.
- **모바일 우선**: 360px 가로 넘침 0, 문단 여백 18–24px, 차트 1–2패널·글자 15px+.
- **근거**: 수치는 공개 보도 2곳 이상 교차 확인. 하이라이트 종목은 등락률·종가·사유·기간까지.
- **인용 금지**: 국내·해외 유튜버·방송 채널명, 특유 표현, 같은 사례 나열을 옮기지 않는다.
- **금지**: 투자 권유, 확인 안 된 수치, AI스러운 제목(`~의 비밀`, `정석`), 내부 약어.
- **쇼츠 v6**: 실물 사진 100%, AI UI 박스 0%, Pretendard Black 굵은 자막, whoosh/shutter/boom만,
  사진 출처(CC 라이선스·저작자) 설명란 표기.

자세한 규칙: [`market_briefing/PROMPT_GUIDE.md`](market_briefing/PROMPT_GUIDE.md),
[`market_briefing/BLOG_MOBILE_GUIDE.md`](market_briefing/BLOG_MOBILE_GUIDE.md),
[`x_signal_watcher/PROMPT_GUIDE.md`](x_signal_watcher/PROMPT_GUIDE.md),
[`instagram_lookbook/PROMPT_GUIDE.md`](instagram_lookbook/PROMPT_GUIDE.md).

---

## 9. 운영 메모

- **중복 방지**: `x_signal_watcher/state/seen.json`(본 글), `pending.json`(쓸 글), `kobeissi_queue.json`(묶음 대기).
  `state/` 는 커밋하지 않지만, 서버를 옮길 때 복사하면 중복 발행을 막을 수 있다.
- **로그**: `logs/` 에 날짜별로 쌓고, 종료 코드 `2`(오류)만 알림을 건다.
- **초안 보관**: `drafts/{YYYY-MM-DD}-*` 규칙을 지키면 "그날 뭐라고 썼는지" 바로 찾는다.
- **사진**: `_v6_photos/credits.json` 만 보관하면 나중에 라이선스 문제를 막을 수 있다.
- **발행**: 기본은 임시저장. 공개 발행은 운영자가 요청할 때만(에이전트 지침에도 같은 문장을 넣어 둔다).

---

## 10. 보안·개인정보 원칙

1. API 토큰·비밀번호·세션 쿠키는 `.env` 또는 비밀 관리 도구에만 둔다. 코드·문서·이미지·커밋 로그에 남기지 않는다.
2. 응모·예약에 쓰는 이름·연락처·주소는 **저장소 밖 파일**(`~/.config/my-profile.env`, 600)에서 읽는다.
   코드와 프롬프트에는 `PROFILE_NAME` 같은 변수명만 쓴다.
3. 자동 로그인이 막히거나 추가 인증(문자·OTP)이 필요하면 **멈추고 사람에게 넘긴다**. 계정을 새로 만들지 않는다.
4. 결제·예약·삭제처럼 되돌리기 어려운 행동은 자동화 범위에 넣지 않는다(입찰·주문 실행 포함).
5. 스크레이핑·자동 조회는 대상 사이트 이용약관과 요청 빈도를 지킨다. 사람이 보는 속도로.
6. 쇼츠 사진은 **라이선스를 확인한 것만** 쓰고, CC BY/CC BY-SA는 저작자·라이선스를 표기한다.

---

## 11. 자주 막히는 곳

| 증상 | 원인 / 해결 |
|---|---|
| 한글이 네모(□□)로 나온다 | 한글 폰트 없음 → `fonts-noto-cjk` 설치 또는 `CHART_FONT` / `--font` 지정 |
| `make_shorts_v6.py` 가 "굵은 한글 폰트를 찾지 못했습니다" | `assets/fonts/Pretendard-Black.otf` 를 넣거나 `--font-black` 지정 |
| `durs.json 이 없습니다` | `tts_v6.py` 를 먼저 실행(같은 `--out` 폴더를 `--tts` 로 준다) |
| `사진이 없습니다` | `tools/wikimedia_photos.py` 로 `_v6_photos` 를 채운다 |
| 쇼츠에서 자막이 카드 밖으로 나간다 | 문구를 줄이거나 `title_size`/`mid_size` 를 낮춘다 |
| 컷과 나레이션이 어긋난다 | 대본을 고쳤는데 예전 TTS를 쓰는 경우 → TTS를 다시 뽑는다 |
| 나레이션 발음이 이상하다 | 대본 음성 표기만 바꾼다(`유가`→`유까`, `BOJ`→`일본은행`). 화면 자막은 원표기 |
| 오디오가 끝에서 잘린다 | `--video` 경로를 쓰면 `-shortest`+loudnorm으로 붙는다. 직접 합칠 때는 `-af apad` |
| `ffmpeg를 찾을 수 없습니다` | `apt install ffmpeg` / `brew install ffmpeg` |
| X API 403 | 무료 티어는 최근 검색 불가 → Basic 이상, 토큰 권한(Read) 확인 |
| X API 429 | 요청 한도 초과 → 간격을 5분 이상으로, `--limit` 축소. `Retry-After` 만큼 대기 |
| Commons API 오류·빈 결과 | 요청이 몰리면 rate limit → 도구가 자동 재시도. 계속되면 몇 분 뒤 다시 |
| `yfinance` 429 / 빈 응답 | 몇 분 뒤 `fetch_cache.py` 재실행. 이미 받은 파일은 건너뛴다 |
| 모바일에서 글 오른쪽이 잘린다 | 고정 폭(`width="800"`)·긴 URL → `width:100%`, `overflow-wrap:anywhere` |
| 티스토리 서식이 저장 후 사라진다 | HTML 직접 주입 대신 편집기 `인용`·`배경색` 으로 적용 |
| `check_mobile_width.py` 가 chromium 없다고 함 | `pip install playwright && playwright install chromium` 또는 `--static` |

---

## 12. 라이선스

개인 용도로 자유롭게 쓰고 고쳐 쓴다. 외부 데이터(시세·뉴스·X 게시물·Commons 사진)는 각 제공자의 약관을 따른다.
Pretendard 폰트는 SIL OFL 1.1(저장소에 포함하지 않는다).
