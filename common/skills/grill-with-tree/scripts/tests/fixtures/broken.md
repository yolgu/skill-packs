# 깨진 트리

## Decision tree

- A [settled] 첫 축
  Superseded: 날짜가 빠진 대체 줄
  Recommendation: 날짜가 빠진 추천 줄

  - A.1 [open] 선행이 안 풀렸는데 열림
    Prerequisite: B.1 순환 하나

  - A.2 [blocked] 선행 줄 없이 막힘

  - A.3 [blocked] 선행이 모두 정해졌는데 막힘
    Prerequisite: A 첫 축

  - A.4 [done] 모르는 상태 낱말

  - A.5 [open] 없는 선행
    Prerequisite: Z.9 없는 결정

  - A.6 [open] 아이디 없는 선행
    Prerequisite: 기본 채널

- B [open] 둘째 축
  Model interpretation: 표지가 틀린 해석

  - B.1 [blocked] 순환 하나
    Prerequisite: B.2 순환 둘

  - B.2 [blocked] 순환 둘
    Prerequisite: B.1 순환 하나

  - B.1 [open] 같은 번호
