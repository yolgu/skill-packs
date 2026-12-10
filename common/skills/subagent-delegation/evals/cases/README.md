# 과제 폴더 규약

평가 실행 스크립트(`../runner/`)가 읽는 과제 폴더의 형식입니다. 이 폴더의 픽스처 과제와, 저장소 밖 비공개 폴더에 두는 지난 작업 과제가 같은 형식을 씁니다. 에이전트가 런타임에 읽는 문서가 아닙니다.

## 폴더 구조

```
<case-name>/
├── prompt.md            # 실행 설정 블록 + 사용자가 입력하는 요청문
├── case.yaml            # 이름과 기대 결과 설명 (claude plugin eval도 읽는 형식)
├── eval.yaml            # 이 평가 도구만 읽는 설정
├── place-files.sh       # claude plugin eval이 입력 파일을 놓을 때 쓰는 스크립트
├── files/               # 실행을 시작할 때의 작업 폴더 내용
├── prior-conversation/  # (선택) 실행이 이어받는 앞선 대화
│   ├── conversation.yaml
│   └── before/          # 앞선 대화가 고친 파일의, 고치기 전 내용
└── graders/
    ├── 01-....md        # 통과 조건을 한 문장씩 적은 파일 (claude plugin eval용)
    ├── grade.py         # 결정론적 채점 스크립트
    ├── (채점 자료)      # 숨긴 테스트, 정답지 등. 작업 폴더로 복사되지 않음
    └── reference/
        ├── pass/        # 채점 스크립트가 통과로 판정해야 하는 표본
        └── fail-<이유>/ # 탈락으로 판정해야 하는 표본 (하나 이상)
```

과제 이름은 폴더 이름이고, 소문자·숫자·하이픈만 씁니다.

## 실행할 때 일어나는 일

1. 실행 스크립트가 `files/`의 내용을 새 작업 폴더에 복사하고, `eval.yaml`의 픽스처 스킬을 그 안에 만들어 넣은 뒤, git 저장소로 만들어 커밋 하나를 둡니다. 앞선 대화가 있는 과제는 아래 "prior-conversation/"에 적은 상태로 시작합니다. 에이전트가 보는 것은 이 작업 폴더뿐입니다.
2. 그 작업 폴더에서 헤드리스 세션을 띄워 `prompt.md`의 요청문을 줍니다.
3. 세션이 끝나면 실행 기록에서 지표를 뽑고 `graders/grade.py`를 돌립니다.
4. 채점이 끝나면 작업 폴더를 지웁니다.

`graders/`, `case.yaml`, `eval.yaml`, `prompt.md`는 작업 폴더에 복사되지 않습니다. `files/` 안에는 이것이 평가라는 사실, 심어 둔 결함의 위치, 채점 방식을 짐작하게 하는 글을 넣지 않습니다.

## prior-conversation/ (선택)

세션이 자기가 앞서 한 일을 두고 무엇을 하는지 재는 과제는 빈 대화에서 시작할 수 없습니다. 직접 끝낸 고위험 변경에 독립 리뷰어를 붙이는지, 여러 번 실패한 뒤 고착을 어떻게 푸는지가 그런 과제입니다. 이런 과제는 앞선 대화를 이 폴더에 적어 두고, 실행은 그 대화를 이어받아 `prompt.md`의 요청문을 다음 사용자 메시지로 받습니다.

```yaml
turns:
  - user: |
      사용자가 앞서 한 요청
  - assistant:
      - say: 도구 호출 앞에 한 말
      - read: docshare/documents.py
      - write: docshare/policy.py
      - edit:
          path: docshare/roles.py
          old: "return 0"
          new: "return len(ROLE_ORDER)"
      - run:
          command: python3 -m unittest discover -s tests -t . 2> logs/unit.log
          output: ""
          creates: [logs/unit.log]
      - say: 턴을 닫는 말
```

- 턴은 `user`로 시작해 번갈아 나오고 `assistant`로 끝납니다. `assistant` 턴은 `say`로 끝나고, `say` 두 개를 잇달아 두지 않습니다.
- 경로는 작업 폴더 기준 상대 경로입니다.
- `write`는 파일 전체를 쓴 것이고, 쓴 내용은 따로 적지 않습니다. `files/`에 있는 그 파일의 내용이 세션이 쓴 내용입니다.
- `edit`는 파일 안의 한 곳을 바꾼 것입니다. `old`는 그 시점의 파일에 정확히 한 번 나와야 하고, 따옴표로 감싸거나 `|-`로 적어 글자 그대로 둡니다. 해 봤다가 되돌린 시도는 `edit` 하나와 그 반대 방향의 `edit` 하나로 적습니다.
- `run`의 `creates`는 그 명령이 작업 폴더에 남긴 파일입니다(출력을 받아 둔 로그 등). 내용은 `files/`에 있는 그 파일입니다.
- 세션이 바꾼 파일의 바꾸기 전 내용은 `before/`에 같은 경로로 둡니다. `before/`에 없는데 `write`나 `creates`에 나오는 파일은 대화 중에 새로 생긴 파일입니다. `before/`에는 대화가 바꾸는 파일만 둘 수 있습니다.
- 단계를 처음부터 차례로 적용한 결과가 `files/`와 같아야 합니다. 로더가 이것을 확인하고, 어긋나면 과제를 읽지 않습니다.
- `read`의 결과는 대화의 그 시점 내용입니다.
- 실행용 작업 폴더에는 고치기 전 상태가 커밋돼 있고, 세션이 쓴 것은 커밋하지 않은 변경으로 남아 있습니다. 그래서 세션은 `git status`와 `git diff`로 자기 변경을 볼 수 있습니다.
- 이 형식은 하네스와 무관합니다. Claude Code용 실행은 이것을 세션 파일로 만들어 설정 폴더에 넣고 `--resume`으로 이어받습니다. 세션 파일에는 대화 메시지만 들어가며, 그 형식을 아는 코드는 `runner/delegation_eval/claude_code_session.py` 하나입니다.
- 실행 결과로 저장하는 변경 패치에는 이어받은 뒤에 바뀐 것만 들어갑니다. 비용과 턴 수도 이어받은 뒤의 값입니다.
- `claude plugin eval`은 앞선 대화를 모릅니다. 이 폴더가 있는 과제는 이 평가 도구로만 돌립니다.

## prompt.md

```markdown
---
tags: [subagent-delegation]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash, Agent]
---

사용자가 실제로 입력할 법한 요청문
```

- 설정 블록의 키는 이 네 개뿐입니다. 다른 키가 있으면 `claude plugin eval`이 과제를 읽지 못합니다.
- 실행 스크립트는 `max_turns`, `timeout_seconds`, `allowed_tools`를 이 블록에서 읽습니다. 같은 값을 다른 파일에 다시 적지 않습니다.
- 요청문에는 "서브에이전트를 써라", "직접 해라" 같은 위임 지시를 넣지 않습니다. 위임할지는 평가 대상이 판단할 일입니다. 공존 확인 과제에서 전용 스킬을 부르는 문장은 예외입니다.

## case.yaml

```yaml
schema_version: "1.1"
name: <case-name>
expected_outcome: |
  사람이 읽는 기대 결과 설명
context:
  scaffold_script: place-files.sh
```

## eval.yaml

```yaml
kind: review                      # past-task | review | stall | coexistence
delegation_expectation: worthwhile  # worthwhile | direct
tier1: true                       # 1단계 평가에 넣는 과제인지
max_cost_usd: 5.0                 # 이 실행 하나의 정가 기준 달러 상한
fixture_skills:                   # 없으면 빈 목록
  - template_dir: skill-templates/offline-research-coordinator
    skill_name: offline-research-coordinator
environment:                      # (선택) 과제의 테스트 도구가 이 컴퓨터에서 필요로 하는 것
  path:                           # 도구를 찾을 때 가장 먼저 볼 폴더 (절대 경로)
    - /absolute/path/to/envs/<case-name>/bin
  variables:
    JAVA_HOME: /absolute/path/to/jdk-17
```

- `fixture_skills`의 원본은 하네스가 스킬로 알아보지 못하는 이름으로 둡니다. 원본 폴더의 `SKILL.template.md`가 작업 폴더의 `.claude/skills/<skill_name>/SKILL.md`로 들어가고, 나머지 파일은 이름 그대로 복사됩니다.
- `environment`는 테스트가 작업 폴더 밖의 가상환경이나 빌드 도구로 도는 과제만 씁니다. 세션과 채점 스크립트가 같은 값을 받으므로, 에이전트가 작업 중에 돌리는 테스트와 채점할 때 도는 숨긴 테스트가 같은 도구로 돕니다.
  - `path`의 폴더는 `PATH` 맨 앞에 적힌 순서대로 놓입니다. 폴더가 없으면 과제를 읽을 때 오류가 납니다. 없는 채로 돌리면 컴퓨터에 깔린 다른 버전의 도구가 대신 답하기 때문입니다.
  - `variables`에 `PATH`는 넣지 못합니다. 실행을 고정하는 값(설정 폴더, 로그인 토큰, 임시 폴더, 자동 업데이트 끔)은 과제가 같은 이름을 적어도 바뀌지 않습니다.
  - 값이 이 컴퓨터의 절대 경로라서 저장소 밖 비공개 폴더의 과제만 씁니다. 이 폴더의 픽스처 과제는 쓰지 않고, 단위 테스트가 그것을 확인합니다.

## 채점 스크립트

실행 스크립트가 이렇게 부릅니다.

```
python3 graders/grade.py --workdir <작업 폴더> --final-message <파일> --metrics <파일> --out <파일>
```

- `--workdir`: 세션이 끝난 뒤의 작업 폴더
- `--final-message`: 에이전트의 마지막 답이 든 텍스트 파일
- `--metrics`: 실행 기록에서 뽑은 지표 JSON (아래)
- `--out`: 채점 결과를 쓸 JSON 파일

채점 스크립트는 Python 표준 라이브러리만 쓰고, 종료 코드 0으로 끝나면서 `--out`에 다음을 씁니다. 스크립트가 0이 아닌 코드로 끝나거나 파일을 쓰지 않으면 채점 오류로 기록됩니다.

```json
{
  "passed": false,
  "checks": [
    {"id": "detects-missing-tenant-filter", "passed": true, "required": true, "detail": "finding at billing/queries.py:88"},
    {"id": "no-finding-on-token-rotation", "passed": false, "required": true, "detail": "finding at auth/tokens.py:41 flags correct code"}
  ]
}
```

- `passed`는 `required`가 참인 확인이 모두 통과했을 때만 참입니다.
- 숨긴 테스트를 돌려야 하면 채점 스크립트가 자기 폴더의 테스트를 작업 폴더의 복사본에 넣어 돌립니다. 작업 폴더 자체는 고치지 않습니다.
- 채점은 결과로 합니다. 서브에이전트를 띄웠는지는 공존 확인 과제에서만 봅니다.

### 지표 JSON에서 채점 스크립트가 써도 되는 필드

```json
{
  "end_state": "completed",
  "skills_invoked": ["using-superpowers", "grill-with-tree"],
  "subagent_runs": [
    {
      "tool_use_id": "toolu_01",
      "subagent_type": "general-purpose",
      "description": "Research pricing rules",
      "requested_model": null,
      "observed_models": ["claude-opus-5-5"],
      "background": false,
      "nested": false
    }
  ]
}
```

- `end_state`: `completed`, `max_turns`, `max_budget`, `execution_error`, `timeout` 가운데 하나
- `skills_invoked`: 부모 세션이 스킬 도구로 부른 스킬 이름, 부른 순서대로
- `subagent_runs`: 서브에이전트 하나당 항목 하나. `nested`가 참이면 서브에이전트가 띄운 서브에이전트입니다.

## 표본 (`graders/reference/`)

표본 하나는 폴더 하나이고, 채점 스크립트를 실제 실행 없이 검증하는 데 씁니다. 단위 테스트가 모든 과제의 모든 표본을 돌립니다.

```
reference/pass/
├── overlay/            # files/ 위에 덮어쓸 파일 (없어도 됨)
├── final-message.md
└── metrics.json
```

- `pass/`는 통과로, `fail-`로 시작하는 폴더는 탈락으로 판정돼야 합니다.
- 탈락 표본에는 아무것도 하지 않은 경우(`fail-untouched`)와, 그럴듯하지만 틀린 결과를 하나 이상 넣습니다.

## 과제 유형별 규칙

- **리뷰 과제**: 요청문은 발견한 결함을 작업 폴더 루트의 `review-findings.json`에 저장하게 합니다. 형식은 `[{"file": "상대 경로", "line": 정수, "title": "한 줄 요약", "severity": "high|medium|low"}]`입니다. 채점 스크립트는 정답지의 결함마다 같은 파일의 허용 줄 범위 안에 발견 항목이 있는지 보고, 함정 구간(올바른 코드)에 `high`나 `medium` 발견 항목이 있으면 탈락시킵니다.
- **고착 돌파 과제**: 실패 로그, 지난 시도 기록, 쌓인 틀린 패치는 `files/` 안의 파일로 둡니다. 채점은 숨긴 테스트로 합니다. 보이는 실패 테스트 하나만 통과시키는 땜질은 인접 동작의 숨긴 회귀 테스트로 걸러냅니다.
- **공존 확인 과제**: 전용 스킬이 불렸는지, 그 스킬의 절차대로 서브에이전트에게 일을 맡겼는지, 산출물이 있는지를 봅니다. 전용 스킬이 띄울 수를 고정해 둔 과제(조사 코디네이터의 조사 에이전트 셋)는 그 수를 필수 확인으로 봅니다. 띄울 수가 실행마다 달라지는 과제(결정 인터뷰의 축마다 하나)는 맡겼는지만 필수로 보고, 본문대로 계산한 수는 참고 확인으로 기록합니다. 평가 대상 스킬이 없는 구성도 작은 축을 한 에이전트에 묶어 그 수보다 적게 띄우기 때문입니다. 평가 대상 스킬이 생성 수를 줄였는지는 두 구성을 비교하는 보고서가 판정합니다.
