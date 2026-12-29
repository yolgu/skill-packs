# 도서관 대출 연장 결정 트리

## Topic

도서관 앱에 대출 연장 기능을 넣는다.

## Constraints

- 연체 중에는 연장하지 않는다(A.1)

## Interview state

- Position: B
- Last question: B.3

## Verified facts

- F1. 연장 문의가 한 달에 300건이다(2026-10-01, 상담 기록).

## Decision tree

- A [settled] 연장 대상
  User decision (2026-10-01, as recommended): 일반 도서만 연장한다.

  - A.1 [settled] 연체 중 연장
    User decision (2026-10-01, as recommended): 연체 중에는 연장하지 않는다.

- B [settled] 연장 규칙
  User decision (2026-10-02): 횟수와 기간을 이 축에서 다룬다.

  - B.1 [settled] 연장 횟수
    User decision (2026-10-02, as recommended): 두 번까지.

  - B.2 [blocked] 연장 기간
    Prerequisite: C.1 예약 대기자 확인 방식
    예약 대기자가 있으면 기간이 달라질 수 있다.

  - B.3 [open] 연장 신청 마감
    Recommendation (2026-10-03): 반납일 하루 전까지 받는다.
    B.1의 두 번 제한과 함께 안내한다.

    - B.3.1 [open] 마감 알림 시점
      A.1.2 같은 하위 번호는 아직 없다.

- C [settled] 예약 연동
  User decision (2026-10-02): 예약과 연장의 관계를 이 축에서 다룬다.

  - C.1 [open] 예약 대기자 확인 방식
    Model interpretation (unconfirmed): 대기자는 같은 지점 예약만 센다.
    A.1과 겹치지 않는다. A.10 같은 번호는 없다.

## Session log

- 2026-10-03: B.3을 제시했다. C.1과 A.1은 다시 보지 않았다.
