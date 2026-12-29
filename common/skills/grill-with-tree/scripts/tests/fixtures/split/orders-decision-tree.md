# 주문 취소 결정 트리

## Constraints

## Interview state

- Position: B.2

## Decision tree

- A [settled] 취소 가능 시점
  User decision (2026-10-05, as recommended): 출고 전까지 취소할 수 있다.

- [[orders-decision-tree.B]]

- C [blocked] 환불 수단
  Prerequisite: [[orders-decision-tree.B.2]] 부분 취소 금액 계산
