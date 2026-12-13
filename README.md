# 자동화 키트 — 미국 증시 시황 블로그 · 쇼츠 · X 시그널 · 생활 자동화

매일 아침 시황 글을 쓰고, 세로 쇼츠(슬라이드형·AI 클립형·나레이션+하이라이트 종목형)를 만들고, X(트위터)의 시장 인물 발언을 5분 간격으로 감시하는
자동화를 **다른 AI 에이전트(Claude Code, Codex 등)나 개인 서버에서 그대로 돌릴 수 있게** 묶은 패키지다.

- 표준 **Python 3.9+ / Markdown** 만 쓴다. 외부 SaaS·개인 계정에 묶여 있지 않다.
- 개인정보·비밀번호·API 키·내부 시스템 경로는 들어 있지 않다. 필요한 값은 `.env` 에서 직접 넣는다.
- 스크립트는 "재료"(차트 PNG, 쇼츠 프레임, 감시 결과 JSON)를 만들고, **글쓰기·발행은 에이전트가 문서 규칙대로** 한다.

> 최종본: 쇼츠 **v4 포맷**(나레이션 문장 동기화 + 하이라이트 종목 카드 + 오디오 합치기)과
> 블로그 **🔥 하이라이트 종목·출처 기록** 규칙까지 반영했다.

---

## 1. 폴더 구조

```
export-automation-kit/
├─ README.md                      ← 이 문서
├─ requirements.txt               ← 필요한 파이썬 패키지
├─ .env.example                   ← 환경변수 예시 (복사해서 .env 로)
├─ .gitignore
├─ market_briefing/               ← 블로그 시황 + 세로 쇼츠
│  ├─ PROMPT_GUIDE.md             ← 글 작성 규칙(분량·두괄식·형광펜·하이라이트 종목·TTS 대본·금지사항·체크리스트)
│  ├─ make_chart.py               ← 등락률 가로 막대 차트 PNG
│  ├─ make_shorts_slide.py        ← 슬라이드 브리핑형 세로 쇼츠(1080×1920)
│  ├─ make_shorts_ai.py           ← AI 클립 + 자막 + 마무리 조립 쇼츠
│  ├─ make_shorts_ai_v4.py        ← 나레이션 + 하이라이트 종목 카드 쇼츠 (v4 포맷, 오디오 합치기 포함)
│  ├─ tts_narration.py            ← edge-tts 나레이션 + 문장 타임스탬프 + 발음 치환
│  └─ examples/                   ← 각 스크립트의 입력 JSON 예시
│     ├─ chart_spec.json
│     ├─ slide_spec.json
│     ├─ ai_spec.json
│     ├─ ai_v4_spec.json
│     └─ narration_example.txt   ← v4 나레이션 대본 예시(7문장)
├─ x_signal_watcher/              ← X 시장 인물 발언 감시
│  ├─ PROMPT_GUIDE.md             ← '빅마우스 시그널' 판별·작성 기준
│  ├─ watch_x_signals.py          ← X API v2 최근 검색 + 중복 방지
│  └─ state/                      ← 실행하면 생성 (seen.json, pending.json)
└─ other_workflows/
   ├─ auction_filter_rules.md     ← 서울 아파트 경매 매물 필터·안전 판별 기준
   └─ free_events_and_checkins.md ← 무료 이벤트 응모·출석체크 자동화 흐름
```

---

## 2. 설치

```bash
git clone <이 저장소 URL>
cd export-automation-kit
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env      # 값 채우기 (깃에 올리지 않음)
```

| 패키지 | 쓰임 |
|---|---|
| `matplotlib` | 차트 PNG 생성 |
| `Pillow` | 쇼츠 프레임 생성 |
| `edge-tts` | 나레이션 음성 생성 (TTS) — 인터넷 연결 필요, 무료·API 키 없음 |
| `ffmpeg` (시스템) | 쇼츠 mp4 인코딩·오디오 합치기 — `apt install ffmpeg` / `brew install ffmpeg` |

한글 폰트가 없으면 차트·쇼츠의 한글이 네모로 나온다. 리눅스는 `fonts-noto-cjk` 또는 `fonts-nanum`,
macOS·Windows는 기본 폰트를 자동으로 찾는다. 못 찾으면 `.env` 의 `CHART_FONT` 또는 `--font` 로 경로를 준다.

---

## 3. 환경변수 (`.env`)

| 변수 | 필수 | 설명 |
|---|---|---|
| `X_BEARER_TOKEN` | X 감시 사용 시 | X API v2 Bearer Token. **최근 검색은 Basic 티어 이상**에서 열린다 |
| `X_API_BASE` | 아니오 | 기본 `https://api.x.com/2`. 호환 프록시를 쓸 때만 변경 |
| `CHART_FONT` | 아니오 | 한글 폰트 파일 경로 (자동 탐색 실패 시) |
| `BLOG_PLATFORM` / `BLOG_DOMAIN` | 아니오 | 에이전트가 발행할 블로그 정보 (스크립트는 읽지 않음) |
| `BLOG_CATEGORY_DAILY` / `BLOG_CATEGORY_SIGNAL` | 아니오 | 카테고리 이름 |
| `SHORTS_BRAND` / `SHORTS_TAGLINE` | 아니오 | 쇼츠 마무리 화면 문구 |
| `TTS_VOICE` / `TTS_RATE` | 아니오 | 나레이션 기본값 메모용. `tts_narration.py`는 `--voice` / `--rate` 인자를 쓴다(기본 `ko-KR-HyunsuMultilingualNeural`, `+20%`) |

`.env` 는 `.gitignore` 에 들어 있다. 토큰을 코드·문서·이미지에 적지 않는다.

---

## 4. 빠른 시작

### 4-1. 시황 차트

```bash
cd market_briefing
python3 make_chart.py --json examples/chart_spec.json --out 2026-12-15-market-chart.png

# 인자로 바로 (JSON 없이)
python3 make_chart.py \
  --title "12월 15일(화) 미국 증시 등락률" \
  --subtitle "종가 기준 · 반도체 강세, 유가 약세" \
  --data "나스닥=1.09,S&P 500=0.28,다우존스=-0.31,WTI 유가=-5.75,VIX=-11.36" \
  --accent "나스닥" --out chart.png
```

주요 옵션: `--sort desc|asc|none`, `--unit %`, `--accent "항목명"`(파란 강조), `--width/--height`, `--dpi`, `--font`.

### 4-2. 슬라이드 브리핑형 쇼츠

```bash
python3 make_shorts_slide.py \
  --spec examples/slide_spec.json \
  --chart 2026-12-15-market-chart.png \
  --cartoon 2026-12-15-market-cartoon.png \
  --out-dir _frames_slide --video shorts_slide.mp4
```

- 기본 23초(요약 6s + 차트 7s + 체크포인트 6s + 마무리 4s). `durations` 로 조절한다.
- `chart`/`visual` 이 없으면 그 장면을 자동으로 건너뛴다.
- 프레임만 필요하면 `--video` 를 빼고 `--out-dir` 만 준다. 나중에 묶을 때:

```bash
ffmpeg -y -framerate 30 -i _frames_slide/f_%05d.jpg -c:v libx264 -pix_fmt yuv420p -crf 20 shorts_slide.mp4
```

### 4-3. AI 클립 쇼츠

AI 영상 도구로 만든 8초 안팎의 세로 클립을 프레임으로 풀어 둔 뒤 조립한다.

```bash
# 1) 클립 → 30fps 세로 프레임
mkdir -p ai_frames
ffmpeg -i ai_clip.mp4 -vf fps=30,scale=-2:1920 ai_frames/a_%04d.jpg

# 2) 오프닝 + 자막 + 마무리 입히기
python3 make_shorts_ai.py --spec examples/ai_spec.json --out-dir _frames_ai --video shorts_ai.mp4
```

자막은 `captions` 의 `start`/`end`(클립 기준 초)로 넣는다. `label` 은 상단 고정 라벨(기준일 등).
나레이션·하이라이트 종목 카드까지 넣은 매일 쇼츠는 **4-4 v4 포맷**을 쓴다.

### 4-4. 나레이션 + 하이라이트 종목 쇼츠 (v4 포맷 · 권장)

확정된 매일 쇼츠 포맷이다. AI 클립 위에 인트로 → 수치 → 차트 → **하이라이트 종목 카드** →
급락 종목 → 이미지 → 다음 주 체크리스트를 문장 경계에 맞춰 입히고, 나레이션 음성까지 합쳐 mp4로 만든다.

```bash
# 1) 대본 작성 — PROMPT_GUIDE.md 9장(TTS 대본 규칙)을 따른다. 예) examples/narration_example.txt
# 2) 나레이션: edge-tts로 읽히고 문장 타임스탬프를 함께 저장한다
python3 tts_narration.py narration.txt 2026-12-15-narration.mp3 --rate +20%
#    → 2026-12-15-narration.mp3, 2026-12-15-narration.mp3.marks.json

# 3) AI 클립을 프레임으로 풀어 두기 (24fps 권장)
mkdir -p ai_frames
ffmpeg -i ai_clip.mp4 -vf fps=24,scale=-2:1920 ai_frames/a_%04d.jpg

# 4) 스펙 작성(examples/ai_v4_spec.json 복사) 후 렌더 + 오디오 합치기
python3 make_shorts_ai_v4.py --spec ai_v4_spec.json --out-dir _frames_v4 --video shorts_v4.mp4
```

- **문장 동기화**: `marks.json`의 문장 시작 시각이 곧 씬 경계다. 대본을 고치면 TTS만 다시 뽑고
  스펙의 `"from": {"sentence": n}`을 그대로 두면 타임라인이 자동으로 따라온다.
- **발음 치환**: `tts_narration.py`의 기본 사전(`유가→유까`, `BOJ→일본은행`)이 음성만 바꾸고
  화면 자막은 원표기(`유가`, `BOJ`)를 유지한다. 다른 단어는 `--subs "키=값"`으로 추가한다.
- **오디오 합치기**: `--video`를 주면 프레임 인코딩 후 나레이션을 AAC로 합친다(`-af apad -shortest`).
  배경음은 `--bgm bgm.mp3`(스펙 `bgm.volume`, 기본 0.12)로 깔린다.
- 프레임만 다시 만들 때: `--start 600 --end 700`(프레임 번호).
- 스펙의 `from`/`to`는 초(숫자) 또는 `{"sentence": 문장번호, "offset": 초}`다.

장면 타입: `intro`, `metric`(수치 카드), `chart`(차트+칩), `highlights`(종목 카드),
`rows`(급락/상승 목록), `image`(이미지+칩), `checklist`(다음 일정+브랜드).

### 4-5. X 시장 인물 감시

```bash
cd x_signal_watcher
python3 watch_x_signals.py --once                 # 1회 검사
python3 watch_x_signals.py --interval 300         # 5분 간격 무한 루프
python3 watch_x_signals.py --print-query          # 검색 질의 확인
python3 watch_x_signals.py --fixture my.json --dry-run   # 네트워크 없이 필터 점검
```

- 기본 감시 계정 9개: `realDonaldTrump, SecScottBessent, NickTimiraos, elonmusk, sama, saylor, BillAckman, DeItaone, KobeissiLetter`
  (`--accounts` 로 교체)
- 시장 키워드가 걸린 글만 남기고, 이미 본 글은 `state/seen.json` 으로 거른다.
- 새 글이 있으면 stdout 으로 JSON + `state/pending.json` 에 기록하고 **종료 코드 0**, 없으면 **1**, 오류는 **2**.
  → 크론/스케줄러가 0일 때만 에이전트를 깨우면 된다.

출력 예:

```json
{"new_market_posts": [
  {"id": "9001", "author": "DeItaone", "name": "Walter Bloomberg",
   "time": "2026-12-12T21:30:00.000Z",
   "url": "https://x.com/DeItaone/status/9001",
   "text": "*FED'S WILLIAMS: FURTHER RATE CUTS POSSIBLE ...",
   "matched": ["fed", "inflation", "tariff"], "score": 3}
], "checked": 42, "skipped": 39}
```

---

## 5. 다른 AI 에이전트에게 그대로 넘기기

### 5-1. Claude Code

```bash
cd export-automation-kit
claude
```

프롬프트(복사해서 붙여넣기):

```
이 저장소는 미국 증시 시황 블로그·쇼츠·X 시그널 자동화 키트다.
먼저 README.md, market_briefing/PROMPT_GUIDE.md, x_signal_watcher/PROMPT_GUIDE.md 를 읽어라.

오늘 할 일:
1) 직전 미국 정규장 마감 수치를 공개 보도 2곳 이상에서 교차 확인한다.
2) market_briefing/make_chart.py 로 차트를 만든다 (examples/chart_spec.json 형식).
3) PROMPT_GUIDE.md 규칙대로 1,200~1,600자 두괄식 원고를 drafts/{오늘}-us-market.md 에 쓴다.
   맨 위 3줄 요약은 인용문3 박스 + 굵게 + 형광펜(#f6e199 수치 / #ffc1c8 결론).
   🔥 일간 하이라이트 종목(우량주 급등/급락 + 연속 상승 추세)과 그 출처를 반드시 넣는다.
   유튜버·방송 채널명은 쓰지 않는다.
4) 쇼츠는 v4 포맷으로 만든다: narration.txt 작성 → tts_narration.py --rate +20%
   → make_shorts_ai_v4.py --spec ai_v4_spec.json --video shorts_v4.mp4.
5) 결과(제목, 3줄 요약, 하이라이트 종목과 출처, 이미지·영상 경로)를 보고한다. 발행은 내가 요청할 때만 한다.
```

비대화형(크론용):

```bash
claude -p "$(cat prompts/daily_briefing.md)" --allowedTools "Bash,Read,Write,WebSearch"
```

### 5-2. Codex

```bash
codex exec "README.md와 market_briefing/PROMPT_GUIDE.md를 읽고, 직전 미국 정규장 시황 글을 써서 drafts/2026-12-15-us-market.md로 저장해. 차트는 make_chart.py로 만들어."
```

### 5-3. 그 밖의 에이전트

- 시스템 프롬프트에 `PROMPT_GUIDE.md` 내용을 넣고, 도구로 `python3 make_chart.py ...` 실행 권한만 주면 된다.
- 발행 권한(블로그 로그인)은 **에이전트에게 직접 주지 말고**, 운영자가 확인 후 하는 편이 안전하다.

---

## 6. 크론 스케줄 예시 (한국시간 기준)

```cron
# 한국시간 기준으로 돌리려면 (cronie/dcron 계열)
CRON_TZ=Asia/Seoul
KIT=/opt/automation/export-automation-kit
PATH=/usr/local/bin:/usr/bin:/bin

# 화~토 08:30 — 전날 미국 정규장 일간 시황 글 + 차트
30 8 * * 2-6   cd $KIT && claude -p "$(cat prompts/daily_briefing.md)" >> logs/daily.log 2>&1

# 토 14:00 — 한 주간 결산
0 14 * * 6     cd $KIT && claude -p "$(cat prompts/weekly_recap.md)" >> logs/weekly.log 2>&1

# 일 14:00 — 다음 주 주요 일정 프리뷰
0 14 * * 0     cd $KIT && claude -p "$(cat prompts/weekly_preview.md)" >> logs/preview.log 2>&1

# 5분 간격 — X 속보 감지 (새 글이 있을 때만 에이전트 호출)
*/5 * * * *    cd $KIT/x_signal_watcher && python3 watch_x_signals.py --once >> ../logs/x.log 2>&1 && cd $KIT && claude -p "$(cat prompts/x_signal.md)" >> logs/x_publish.log 2>&1
```

요일 표기: `0=일, 1=월, … 6=토`. 화~토는 `2-6` 이다.
`CRON_TZ` 를 지원하지 않는 cron이면 서버 시간대를 `Asia/Seoul` 로 맞추거나 **systemd timer** 를 쓴다.

systemd timer 예:

```ini
# /etc/systemd/system/market-daily.service
[Service]
Type=oneshot
WorkingDirectory=/opt/automation/export-automation-kit
ExecStart=/usr/bin/python3 market_briefing/make_chart.py --json market_briefing/examples/chart_spec.json --out drafts/chart.png
```

```ini
# /etc/systemd/system/market-daily.timer
[Timer]
OnCalendar=Tue..Sat 08:30 Asia/Seoul
Persistent=true
[Install]
WantedBy=timers.target
```

`prompts/*.md` 는 위 5-1의 프롬프트를 파일로 저장해 두면 된다(없으면 `claude -p "..."` 를 직접 넣어도 된다).

---

## 7. 운영 메모

- **중복 방지**: `x_signal_watcher/state/seen.json`(본 글 ID), `state/pending.json`(아직 글 안 쓴 항목).
  `state/` 는 커밋하지 않는다. 서버를 옮기면 같이 복사하면 중복 발행을 막을 수 있다.
- **로그**: `logs/` 에 날짜별로 쌓고, 실패(종료 코드 2)만 따로 알림을 걸어 둔다.
- **차트·원고 보관**: `drafts/{YYYY-MM-DD}-*` 규칙을 지키면 나중에 "그날 뭐라고 썼는지" 바로 찾을 수 있다.
- **블로그 발행**: 기본은 임시저장. 공개 발행은 운영자가 요청할 때만. (에이전트 지침에도 같은 문장을 넣어 둔다.)

---

## 8. 자주 막히는 곳

| 증상 | 원인 / 해결 |
|---|---|
| 한글이 네모(□□)로 나온다 | 한글 폰트 없음 → `fonts-noto-cjk` 설치 또는 `--font /경로/NotoSansCJKkr-Regular.ttf` |
| `ffmpeg를 찾을 수 없습니다` | 시스템에 ffmpeg 미설치 → `apt install ffmpeg`. 프레임은 이미 만들어져 있으니 나중에 묶으면 된다 |
| X API 403 | 무료 티어는 최근 검색 불가 → Basic 이상 티어 필요. 토큰 권한(Read) 확인 |
| X API 429 | 요청 한도 초과 → 간격을 5분 이상으로, `--limit` 를 줄인다. `Retry-After` 만큼 쉰다 |
| 차트 값 라벨이 잘린다 | `--width` 를 늘리거나 항목 수를 7개 내외로 줄인다 |
| 쇼츠 글자가 카드 밖으로 나간다 | 문구를 짧게. 스크립트가 자동 축소하지만 아주 긴 문장은 두 줄로 나눠 `head`/`sub` 에 넣는다 |
| 쇼츠에서 깨진 글자 | AI 이미지에 한글을 넣었을 때 발생 → 그림만 만들고 텍스트는 스크립트가 입히게 한다 |
| `edge-tts` 오류 / 무음 mp3 | 인터넷 차단 또는 보이스 이름 오타. `--voice ko-KR-HyunsuMultilingualNeural` 확인. 사내 프록시는 443 허용 필요 |
| 나레이션 발음이 이상하다 | 대본 표기를 발음대로 바꾼다(`유가→유까`, `BOJ→일본은행`). `tts_narration.py`가 이 치환을 자동 적용하고 화면 자막은 원표기를 유지한다 |
| 씬과 자막이 어긋난다 | 대본을 고쳤는데 예전 marks.json을 쓰는 경우 → TTS를 다시 뽑는다. 스펙의 `{"sentence": n}`은 새 타임스탬프를 자동으로 따라간다 |
| 오디오가 영상 끝에서 잘린다 | `--video` 경로를 쓰면 `-af apad -shortest`로 무음 패딩한다. 직접 묶을 때는 `-shortest`만 쓰면 나레이션 끝에서 잘린다 |
| 티스토리 서식이 저장 후 사라진다 | HTML 직접 주입 대신 편집기 툴바의 `인용`·`배경색` 으로 적용한다(티스토리 저장 필터 통과) |

---

## 9. 보안·개인정보 원칙

1. API 토큰·비밀번호·세션 쿠키는 `.env` 또는 비밀 관리 도구에만 둔다. 코드·문서·이미지·커밋 로그에 남기지 않는다.
2. 응모·예약 등에 쓰는 이름·연락처·주소는 `~/.config/...` 같은 **저장소 밖 파일**에서 읽는다(`other_workflows/free_events_and_checkins.md` 참고).
3. 자동 로그인이 막히거나 추가 인증이 필요하면 **멈추고 사람에게 넘긴다**. 계정을 새로 만들지 않는다.
4. 결제·예약·삭제처럼 되돌리기 어려운 행동은 자동화 범위에 넣지 않는다.
5. 스크레이핑·자동 조회는 대상 사이트의 이용약관과 요청 빈도를 지킨다.

---

## 10. 라이선스

개인 용도로 자유롭게 쓰고 고쳐 쓴다. 외부 데이터(시세·뉴스·X 게시물)는 각 제공자의 약관을 따른다.
