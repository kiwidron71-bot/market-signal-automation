# 폰트 (쇼츠 v6 자막용)

v6 자막은 **Pretendard Black**(굵은 고딕) + 두꺼운 검은 외곽선으로 그린다.
아래 두 파일을 이 폴더에 두면 스크립트가 자동으로 찾는다.

```
market_briefing/assets/fonts/Pretendard-Black.otf
market_briefing/assets/fonts/Pretendard-Bold.otf
```

## 받는 곳

- GitHub 릴리스: https://github.com/orioncactus/pretendard/releases
  (`Pretendard-1.3.9.zip` 같은 릴리스의 `public/static/Pretendard-Black.otf`)
- 라이선스: **SIL Open Font License 1.1** — 영상·상업적 사용 포함 자유 사용 가능
  (폰트 파일 자체를 단독으로 재판매하는 것만 금지)

## 다른 폰트를 쓸 때

굵은 한글 고딕이면 무엇이든 된다. 경로만 알려 주면 된다.

```bash
python3 make_shorts_v6.py --spec ... --font-black /경로/NotoSansCJKkr-Black.otf
# 또는 환경변수
export SHORTS_FONT_BLACK=/경로/NotoSansCJKkr-Black.otf
export SHORTS_FONT_BOLD=/경로/NotoSansCJKkr-Bold.otf
```

- 리눅스: `fonts-noto-cjk` 패키지의 `NotoSansCJK-Black.ttc` / `NanumGothicExtraBold.ttf`
- macOS: `AppleSDGothicNeo-Heavy` 계열 ttc
- Windows: `C:/Windows/Fonts/malgunbd.ttf` (맑은 고딕 Bold)

폰트 파일(otf/ttf)은 이 저장소에 커밋하지 않는다(각자의 라이선스·용량). `.gitignore` 에 이미 들어 있다.
