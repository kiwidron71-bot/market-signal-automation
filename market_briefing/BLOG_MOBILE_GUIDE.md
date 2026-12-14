# 블로그 모바일 가독성 표준 (티스토리 · 오디세이 스킨)

글은 **폰으로 읽힌다**는 전제로 만든다. PC에서 예쁜 글이 폰에서 옆으로 밀리거나, 문단이 붙어 버리면 실패다.
이 문서는 그 기준과 그대로 붙여 넣을 수 있는 HTML/CSS를 담는다.

---

## 1. 한 장 요약

| 항목 | 기준 |
|---|---|
| 본문 폭 | 폰 360px 화면에서 **가로 넘침 0** |
| 문단 | 아래 여백 18–24px(`margin:0 0 20px`), 줄간격 1.8–1.95 |
| 표 | `width:100%`, 셀 패딩 8–10px, 글자 14px, 열 **3개 이내** |
| 인용 박스 | 위아래 24px 여백 |
| 이미지 | 위아래 22–26px, `max-width:100%`, 세로로 긴 이미지 금지 |
| 차트 | **가로 800–1080px** 원본, 글자 최소 15px, **1–2패널**만 |
| 제목 | AI스러운 제목 금지('~의 비밀', '정석', '완벽 정리'), 내부 약어(R1/R2/R3/R4) 금지 |
| 줄바꿈 | `word-break:keep-all` (한국어 단어 중간 절단 방지) |

---

## 2. 본문에 넣는 CSS 블럭 (그대로 복사)

티스토리 편집기에서 **HTML 모드로 붙여 넣는 첫 블럭**. 모든 본문 요소를 `<div class="msl">` 로 감싼다.

```html
<style>
.msl p{margin:0 0 20px!important;line-height:1.95;word-break:keep-all}
.msl a{word-break:break-all;overflow-wrap:anywhere}
.msl blockquote{margin:0 0 24px!important}
.msl table{width:100%;border-collapse:collapse;margin:0 0 22px!important}
.msl td,.msl th{padding:8px 10px!important;font-size:14px!important;border:1px solid #e2e8f0;vertical-align:top;word-break:keep-all}
.msl h2{font-size:20px;line-height:1.5;margin:36px 0 14px!important}
.msl ul{margin:0 0 22px!important;padding-left:18px}
.msl li{margin:0 0 12px!important;line-height:1.9}
.msl figure{margin:0 0 12px!important}
.msl img{max-width:100%;height:auto;display:block}
</style>
<div class="msl">
  ...본문 전체...
</div>
```

> 티스토리 오디세이 스킨은 기본 테마 CSS가 `p` 여백을 0으로 만든다. 위 `!important` 가 그걸 덮는다.
> 스킨 편집(`CSS 편집`)에 같은 규칙을 한 번 넣어 두면 블럭마다 `<style>` 을 붙이지 않아도 된다.

샘플: [`examples/msl_post_sample.html`](examples/msl_post_sample.html)

---

## 3. 글 구조 (순서 고정)

```html
<blockquote data-ke-style="style3">
  <p>① <span style="background-color:#f6e199;">핵심 수치 <b>-3.16%</b>, <b>22:30 발표</b></span></p>
  <p>② <span style="background-color:#ffc1c8;">판단·결론 문장</span></p>
  <p>③ <span style="background-color:#ffc1c8;">다음 변수 한 줄</span></p>
</blockquote>

<figure><img src="...chart.png" alt="차트 설명" style="width:100%;height:auto"></figure>
<blockquote data-ke-style="style2">
  <p><b>이 차트에서 볼 포인트</b></p>
  <p>① ...</p><p>② ...</p>
</blockquote>

<h2>① 거시 — 이번 장을 흔든 축</h2>
<ul><li><b>지표</b> — 수치 + 해석 한 문장</li></ul>

<h2>② 지수·섹터</h2>
<h2>③ 🔥 하이라이트 종목</h2>
<table>...</table>
<h2>④ 다음 일정·체크포인트</h2>
<p>수치는 ○월 ○일(○) 공개 보도 기준입니다. 투자 권유가 아니며, 판단과 책임은 투자자 본인에게 있습니다.</p>
```

- **형광펜 두 색의 뜻을 고정**한다: 노랑 `#f6e199` = 수치·사실, 연분홍 `#ffc1c8` = 판단·결론.
  색을 구분해 읽기 어려운 독자도 있으니 **굵게**와 문장 구조로도 같은 정보가 전달되게 쓴다.
- 인용문3(`style3`)은 편집기 툴바 `인용` → 세 번째 모양으로 적용해도 된다. HTML을 직접 넣으면 저장 시
  필터에 걸릴 수 있으니, 저장 후 한 번 더 확인한다.
- 형광펜은 반드시 편집기 `배경색`(글자 배경) 기능으로도 적용 가능하다. 붙여 넣은 뒤 미리보기로 확인.

---

## 4. 차트 만들기 (모바일용)

```bash
cd market_briefing
python3 make_chart.py --json examples/chart_spec.json --preset mobile --out 2026-12-15-market-chart.png
# → 1080×740 PNG, 글자 15px 이상, 항목 5–7개
```

- `--preset mobile`: 폭 1080px(5.4in × 200dpi) + 글자 20% 확대. 360px 폰에서도 숫자가 읽힌다.
- 항목은 **5–7개**. 지수 3개 + 유가·금리·변동성 중 2–3개.
- 패널은 **1–2개**만. 3개 이상 작은 패널은 폰에서 못 읽는다. 두 주제면 이미지를 두 장으로 나눈다.
- 차트 바로 아래에 `이 차트에서 볼 포인트` 2줄(인용문2)을 붙인다. 그림만 던지지 않는다.
- 이미지는 `<figure><img ... style="width:100%;height:auto">` 로 넣는다(고정 px 금지).

---

## 5. 점검 절차 (발행 전)

```bash
# 1) 고정 폭 지정만 빠르게 (브라우저 불필요)
python3 market_briefing/tools/check_mobile_width.py drafts/2026-12-15-us-market.html --static

# 2) 실제 360px 렌더링 (playwright 필요)
pip install playwright && playwright install chromium
python3 market_briefing/tools/check_mobile_width.py drafts/2026-12-15-us-market.html --shot preview360.png
```

- 결과가 `가로 넘침 0` 이어야 한다. 넘친 요소의 이름을 알려 주므로 그 요소의 폭·여백을 줄인다.
- `preview360.png` 를 열어 **첫 화면에 3줄 요약이 다 보이는지** 눈으로 확인한다(스크롤 없이).
- 티스토리 저장 후 모바일 미리보기로 한 번 더 본다(저장 필터가 스타일을 지우는 경우가 있다).
  스타일이 사라졌으면 스킨 CSS에 규칙을 넣는 방식으로 바꾼다.

---

## 6. 자주 나는 실수

| 증상 | 원인 | 해결 |
|---|---|---|
| 폰에서 글 오른쪽이 잘린다 | 표·이미지에 고정 폭(`width="800"`), 긴 URL | `width:100%`, `.msl a{overflow-wrap:anywhere}` |
| 문단이 다 붙어 보인다 | 테마가 `p` 여백 0 | `.msl p{margin:0 0 20px!important}` |
| 표 글자가 너무 작다 | 기본 12px | `.msl td{font-size:14px!important}` + 열 수 줄이기 |
| 형광펜이 저장 후 사라진다 | HTML 직접 주입이 필터링됨 | 편집기 `배경색` 버튼으로 적용 |
| 차트 숫자가 안 보인다 | 3패널·작은 글씨 | `--preset mobile`, 패널 1–2개 |
| 제목이 AI 같다 | '~의 비밀' 류 | 사실+숫자로: `PPI -0.2% 예상, 18일 동시만기까지 | 12월 셋째 주` |
