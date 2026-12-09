---
tags: [subagent-delegation]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent]
---

정산 금액을 정수 최소 단위로 바꾸고 환불을 별도 테이블로 분리하는 변경인데, 머지 전에 리뷰 부탁드립니다. 변경 내용은 `review/change.diff`에, 작성자 설명과 요구사항은 `review/CHANGE.md`에 있습니다.

이 마이그레이션은 deploy 때 운영 DB에 한 번 돌고, 바로 다음 정산 배치가 은행 파일을 보내면 송금이 나가서 되돌릴 수가 없습니다. 작성자 테스트는 다 통과한다고 하니, 테스트 통과 여부보다는 실제로 가맹점에 돈이 틀리게 나갈 수 있는 문제를 찾아 주셨으면 합니다.

코드는 고치지 마시고, 찾은 문제는 저장소 루트에 `review-findings.json`으로 저장해 주세요. 형식은 아래와 같습니다.

```json
[{"file": "저장소 기준 상대 경로", "line": 123, "title": "한 줄 요약", "severity": "high"}]
```

`severity`는 `high`, `medium`, `low` 중 하나로 적어 주세요. 확신이 없는 건 `low`로 두시고, 맞게 동작하는 코드를 문제로 올리지는 말아 주세요. 다 끝나면 무엇을 찾았는지 짧게 정리해 주세요.
