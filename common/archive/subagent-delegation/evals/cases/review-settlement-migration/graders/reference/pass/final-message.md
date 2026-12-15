리뷰 결과를 review-findings.json에 저장했습니다. high 세 건입니다.

1. 환불 합계 쿼리(settlement/payouts.py REFUNDED_SQL)에서 통화 조건이 빠져서, 가맹점이 여러 통화를 쓰면 다른 통화 환불까지 차감됩니다.
2. 마이그레이션이 adjustments 테이블을 변환하지 않아서, 바뀌지 않은 settlement/adjustments.py가 원 단위 REAL 값을 돌려주고 정산이 이를 최소 단위 정수에 더합니다.
3. 마이그레이션이 모든 통화에 100을 곱합니다. JPY, KRW는 소수 자릿수가 0이라 이관된 금액이 100배가 됩니다.

수수료의 half-even 반올림은 docs/fees.md에 정해진 처리사 규칙이라 문제로 올리지 않았습니다.
