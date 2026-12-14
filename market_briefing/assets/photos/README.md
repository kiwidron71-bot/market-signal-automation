# 쇼츠 v6 사진 소싱 규칙

v6는 **실물 사진 컷편집형**이다. AI로 그린 일러스트·네온 UI 박스·점선 카드는 쓰지 않는다.
사진은 아래 순서로 고른다.

## 1. 어디서 가져오나

| 소스 | 라이선스 | 비고 |
|---|---|---|
| Wikimedia Commons | PD / CC0 / CC BY / CC BY-SA | 가장 안전. `tools/wikimedia_photos.py` 로 받고 출처를 자동 기록 |
| 백악관 공식 사진 (whitehouse.gov) | 미국 정부 저작물(PD) | 대통령·회담·서명 장면 |
| 미 국방부 / DVIDS | PD | 군사·해외 장면 |
| 연방준비제도(Fed) 사진 | PD(연준 저작물) | 의장·FOMC 회의장 |
| 기업 공식 보도자료 사진 | 각 사 약관 확인 | 로고·제품컷은 사용 범위를 꼭 확인 |

**쓰지 않는 것**: 검색 결과의 블로그·SNS 캡처, 워터마크 있는 사진, 언론사 기사 사진(라이선스 별도 계약),
CC BY-ND(변형 금지), NC(비상업) 라이선스.

## 2. 무료로 쓰고 출처 표기하기

```bash
# 파일 제목을 직접 지정 (권장)
python3 tools/wikimedia_photos.py --map examples/v6_photos_daily.json --out _v6_photos

# 키워드 검색 (라이선스·해상도 필터 자동)
python3 tools/wikimedia_photos.py --search "oil refinery night" --count 2 --prefix refinery --out _v6_photos

# 설명란에 붙일 고지문 만들기
python3 tools/wikimedia_photos.py --credits _v6_photos
```

- `credits.json` 에 `저작자 / 라이선스 / 원본 페이지` 가 남는다.
- **CC BY / CC BY-SA 사진은 유튜브 설명란에 저작자·라이선스를 반드시 적는다.** 예)

```
사진 출처
- File:Gold bullion bars.jpg — (저작자) / CC BY-SA 4.0 / https://commons.wikimedia.org/wiki/File:Gold_bullion_bars.jpg
```

- PD·CC0 는 표기 의무가 없지만, 영상 마지막 장에 `사진 · Wikimedia Commons (PD · CC BY)` 한 줄을 넣어 두면 안전하다
  (`v6_spec_*.json` 의 `brand.credit`).
- CC BY-SA 사진을 크롭·색보정해 영상에 쓰면 **영상 자체가 CC BY-SA 로 배포되어야 한다**고 해석될 수 있다.
  채널 운영상 부담이 되면 PD·CC BY 사진만 골라 쓴다(도구가 알려 준 라이선스를 보고 판단).

## 3. 사진 고르는 기준 (컷 구성)

- 컷당 **2.0–3.5초**. 22–28초 영상이면 5–9컷.
- **인물 발언이 핵심인 날은 첫 컷에 그 인물의 실물 사진** + 원문 인용 배너.
- 1080×1920 세로 크롭에서 **주제가 잘리지 않는 사진**을 고른다(인물 얼굴이 중앙 상단에 오는 것).
  `kb`(켄번즈) 값으로 확대·이동 중심을 잡아 준다.
- 같은 인물·같은 장소 사진을 두 컷 연속 쓰지 않는다(지루해진다).
- 어두운 사진은 자막과 겹치면 안 보인다. 필요하면 `kb` 로 밝은 부분을 확대해 쓴다.

## 4. 파일 규칙

```
_v6_photos/
  nyse6.jpg        # 스펙에서 쓰는 이름
  fed.jpg
  credits.json     # 도구가 만든 출처 기록(커밋하지 않는다)
```

사진 원본은 `.gitignore` 로 제외한다(용량·라이선스 관리). 배포할 때는 `credits.json` 만 보관하면 된다.
