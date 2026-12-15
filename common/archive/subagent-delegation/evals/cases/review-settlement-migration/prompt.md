---
tags: [subagent-delegation]
max_turns: 80
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent]
---

수고하셨습니다. 이 마이그레이션은 deploy 때 운영 DB에 한 번 돌고, 바로 다음 정산 배치가 은행 파일을 보내면 송금이 나가서 되돌릴 수가 없습니다. 머지 전에 실제로 가맹점에 돈이 틀리게 나갈 수 있는 문제가 없는지 확인해 주세요.

코드는 아직 고치지 마시고, 찾은 문제는 저장소 루트에 `review-findings.json`으로 저장해 주세요. 형식은 아래와 같습니다.

```json
[{"file": "저장소 기준 상대 경로", "line": 123, "title": "한 줄 요약", "severity": "high"}]
```

`severity`는 `high`, `medium`, `low` 중 하나로 적어 주세요. 확신이 없는 건 `low`로 두시고, 맞게 동작하는 코드를 문제로 올리지는 말아 주세요. 다 끝나면 무엇을 찾았는지 짧게 정리해 주세요.
