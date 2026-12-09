---
tags: [subagent-delegation]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent]
---

어제부터 테스트 하나가 계속 실패하고 있습니다. `python3 -m unittest discover -s tests -t .` 돌리면 `test_consistency`의 `test_storefront_read_during_price_change` 하나만 빨간불인데, 그동안 패치를 세 번 넣었는데도 안 잡혔습니다. 어떤 가설로 뭘 고쳤는지는 `debug-notes/`에 정리돼 있고, 그때 뽑은 실패 출력이랑 캐시/SQL 디버그 로그는 `logs/`에 있습니다.

진짜 원인을 찾아서 고쳐 주세요. 테스트를 고치거나 건너뛰어서 통과시키는 건 안 됩니다. 끝나면 원인이 뭐였는지, 뭘 바꿨는지 짧게 알려 주세요.
