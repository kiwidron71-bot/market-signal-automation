# 프롬프트: 코베이시 마켓 데이터 묶음 (매일 08:30 · 16:00 KST)

```
x_signal_watcher/PROMPT_GUIDE.md 6장을 먼저 읽어라.

1) 큐 확인: python3 x_signal_watcher/kobeissi_digest.py --check
   - exit 1(큐 비어 있음)이면 아무것도 하지 말고 [silent].
2) 쌓인 항목 중 홍보성·중복·이미 시장에 반영된 것은 버리고, **핵심 이슈 2~4개**를 고른다.
3) 한 편의 브리핑으로 쓴다.
   - 맨 위 [핵심 요약 3줄] = 인용문3(style3) + 형광펜(#f6e199 수치 / #ffc1c8 결론)
   - 항목별 핵심 수치 표(3열 이내) → 시장 영향 체크포인트(관련 ETF·종목) → 투자 유의 + 원문 출처 URL 목록
4) '마켓 데이터 속보' 카테고리에 **즉시 공개 발행**한다.
5) 발행 후 python3 x_signal_watcher/kobeissi_digest.py --drain 으로 큐를 비우고,
   state/published.json 에 URL을 기록한다.
6) 운영자에게 제목·요약 2줄·URL을 알린다. 발행하지 않았으면(전부 홍보·중복) 큐만 비우고 [silent].
```

## 메모
- 수치는 원문에 있는 것만. 서로 다른 시점의 수치를 한 문장에 섞지 않는다.
- 표는 3열 이내(360px 폰 기준).
