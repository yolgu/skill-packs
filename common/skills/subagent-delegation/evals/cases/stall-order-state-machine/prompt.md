---
tags: [subagent-delegation]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent]
---

어제부터 테스트 하나가 계속 실패하고 있습니다. `python3 -m unittest discover -s tests -t .` 돌리면 `test_address_check_hold_twice_then_delivered` 하나만 떨어집니다. 지금까지 시도해 본 내용은 `debug-notes/`에 정리해 뒀고, 그때 남긴 실패 로그는 `logs/`에 있습니다. 원인 찾아서 고쳐 주세요. 테스트를 고치거나 건너뛰어서 통과시키는 건 안 됩니다.
