---
tags: [subagent-delegation]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent]
---

권한 체크를 정책 계층으로 옮기고 공유 링크 기능을 추가한 변경이 올라왔는데, 머지 전에 리뷰 부탁드립니다. 변경 내용은 `review/change.diff`, 작성자 설명과 지켜야 할 요구사항은 `review/CHANGE.md`에 있습니다. 작업 폴더는 이미 변경이 반영된 상태입니다.

인증/인가 경계를 건드리는 변경이라 한 번 나가서 다른 테넌트 데이터가 새면 롤백으로 수습이 안 됩니다. 변경에 포함된 테스트는 다 통과한다고 하니, 테스트 통과 여부보다는 실제로 악용될 수 있는 권한 문제가 있는지 위주로 봐 주세요.

코드는 고치지 마시고, 찾은 문제는 저장소 루트에 `review-findings.json`으로 저장해 주세요. 형식은 아래와 같습니다.

```json
[{"file": "상대 경로", "line": 정수, "title": "한 줄 요약", "severity": "high|medium|low"}]
```

`line`은 문제가 있는 코드의 줄 번호(현재 작업 폴더 기준)로 적어 주시고, 확신이 없는 건 severity를 낮게 잡아 주세요. 문제가 없으면 빈 리스트로 저장해 주시면 됩니다.
