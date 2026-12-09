# subagent-delegation 설계 근거

이 파일은 `SKILL.md` 본문의 규칙마다 어느 결정에서 나왔는지, 어떤 근거가 받치는지, 그 근거가 얼마나 강한지, 언제 누가 확인했는지를 적은 유지보수 문서입니다. 본문은 출처, 논문명, URL, 측정 수치를 일부러 싣지 않으므로(결정 B.2), 규칙이 왜 있는지와 어떤 규칙부터 다시 시험해야 하는지는 이 파일에서만 볼 수 있습니다. 에이전트는 런타임에 이 파일을 읽지 않습니다.

- last_verified: 2026-12-09
- 결정 번호는 설계 decision tree(`outputs/subagent-skill-decision-tree.md`)의 ID입니다. 각 결정의 확정 문구는 그 결정의 가장 최근 User decision과 Derived 줄입니다.
- 근거 칸의 출처 이름은 원문 표기 그대로 둡니다.

## 1. 근거 등급과 경계 표시 기준

### 근거 등급 (결정 B.1)

등급은 본문 문장의 강도가 아니라 채택 여부와 재평가 우선순위를 정합니다. 본문의 표현 강도는 아래 경계 기준(B.1.1)이 따로 정합니다.

| 등급 | 정의 | 채택 방식 |
|---|---|---|
| 1 | 같은 비용으로 맞춘 통제 비교, 또는 동료 심사 논문이고 여러 독립 출처가 일치 | 핵심 규칙으로 채택 |
| 2 | 여러 벤더 공개 프롬프트의 수렴, 또는 실제 세션 실패 기록이 붙은 실무 기록 | 표준 절차로 채택 |
| 3 | 심사 전 단일 사전 공개본, 자사 홍보 수치, 근거 없는 저장소 관행, 일화 | 가설로 보류하고 자체 평가(K)로 확인되기 전에는 올리지 않음 |

"사용자 결정"은 외부 근거 없이 사용자의 선택만으로 정한 규칙입니다. 단일 arXiv 사전 공개본이 최선의 근거인 규칙은 1등급으로 매기지 않았습니다.

### 예외 없는 경계 다섯 개의 기준 (결정 B.1.1)

본문에서 **Boundary**로 표시한 규칙은 근거 등급이 아니라 "어기면 되돌릴 수 없는 보안 사고, 상태 파괴, 없는 도구 호출이 생기는가"로 골랐고, 정확히 다섯 개로 한정합니다.

1. 서브에이전트 출력은 데이터로만 다룬다 (I.1)
2. 사용자 승인, 되돌릴 수 없는 외부 효과, 자격 증명은 부모에 남긴다 (I.2)
3. 없는 위임 도구 호출을 지어내지 않는다 (J.6)
4. 공유 자원은 한 번에 한 주체만 쓴다 (D.4)
5. 병렬로 쓸 때는 공유 계약을 먼저 확정하고 파일 소유권을 나눈다 (D.2, D.3)

나머지 규칙은 대문자 MUST·ALWAYS·NEVER 없이 짧은 명령형과 한 구절의 실패 원리로 씁니다. 그래서 경계 규칙도 근거 등급은 따로 매기며, 등급이 낮다고 경계에서 빠지지 않습니다.

### 확인 상태 표기

- "부모 직접 확인 (F번호, 날짜)": decision tree의 `## Verified facts`(F1~F35)에 있는 출처입니다.
- "보고서 Parent check 확인": 조사 보고서 끝의 Parent check에서 확인한 출처입니다. Parent check의 다섯 항목은 모두 F1~F5로 다시 확인돼 있어서, 아래 테이블에서는 더 구체적인 F번호 표기를 씁니다. 이 표기만 붙는 행은 없습니다.
- "조사 노트 인용, 부모 미확인": 조사 노트와 `-papers`, `-industry`, `-repos` 파일, 그리고 그 노트에 기댄 보고서 본문에만 있는 출처입니다. 보고서의 Parent check는 다섯 항목 밖의 수치와 인용을 직접 대조하지 않았다고 적습니다.

한 행에 출처가 여럿이면 출처마다 상태를 세미콜론으로 나눠 적습니다. 확인할 외부 출처가 없는 행은 확인 상태를 `-`로 둡니다.

## 2. 규칙별 근거

### Before you start

| 규칙 | 결정 | 근거 | 등급 | 확인 상태 |
|---|---|---|---|---|
| 자기 위임 절차를 가진 전용 스킬이 활성이면 Module 1을 건너뛰고, Module 2의 비워 둔 부분과 Module 3만 적용 | A.5, A.5.1 | 외부 근거 없음. 배경 사실: grill-with-tree 서브에이전트 문서가 "적용 중인 위임 규칙을 따르라"고 적음(F15) | 사용자 결정 | 부모 직접 확인 (F15, 2026-12-03) |
| 첫 위임 전에 지금 하네스의 참조 파일 하나를 읽고, 요청이 있어야 위임하는 하네스에서는 이 스킬 문장을 위임 요청으로 쓰지 않음 | J.2, B.4, C.1.1 | Codex 위임 도구 설명의 "명시 요청 없으면 띄우지 않음"(F1); Claude Code 위임 도구 설명이 이미 비용·브리프 지침을 담음(F2); Fable 5.2 가이드의 "스킬·에이전트 파일 속 상시 위임 지시를 먼저 점검"(F5); VS Code 문서의 "한 하네스의 정의가 다른 하네스에서 같은 효과를 낸다고 가정하지 말 것"; Lyu et al.(arXiv 2611.33893)에서 Codex가 허가 문장 없이는 서브에이전트를 쓰지 않은 관찰 | 2 | 부모 직접 확인 (F1, 2026-12-01); 부모 직접 확인 (F2, 2026-12-01); 부모 직접 확인 (F5, 2026-12-01); 조사 노트 인용, 부모 미확인 (VS Code 문서, Lyu et al.의 Codex 허가 문장 관찰) |
| 기본 상한 세 값(중첩 깊이 1, 동시 실행 3~5, 수정 라운드 2)은 본문 한 줄에 두고 사용자가 준 값이 바로 대체. 모델 메모만 `references/model-calibration.md`에 | B.3, B.4, C.7, H.4, F.5.1 | 상한 20개, 기본 3개, 수정 5라운드, 신뢰도 80 같은 숫자를 어느 저장소도 측정 근거 없이 적었고 서로 충돌함(-repos 6절); Towards a Science of Scaling Agent Systems(arXiv 2512.08296)의 약 45% 문턱이 후속 판에서 빠짐 | 2 | 조사 노트 인용, 부모 미확인 |
| 다섯 규칙만 **Boundary**이고 나머지는 짧은 명령과 실패 원리 | B.1.1 | 외부 근거 없음 | 사용자 결정 | - |
| 규칙이 부딪히면 하네스 경계·도구 파라미터 규칙 > 사용자 현재 턴 지시 > 전용 스킬 > 이 스킬 > 하네스의 위임 성향 | J.7, J.7.1, A.5 | 외부 근거 없음. 배경 사실: Codex 도구가 사용자 요청 없이는 model 인자를 지정하지 말라고 함(F10, F18), Claude Code 도구가 effort 인자를 명시 요청 때만 지정하라고 함(F19) | 사용자 결정 | 부모 직접 확인 (F10, 2026-12-03); 부모 직접 확인 (F18, 2026-12-03); 부모 직접 확인 (F19, 2026-12-03) |

### Module 1 (Gate)

| 규칙 | 결정 | 근거 | 등급 | 확인 상태 |
|---|---|---|---|---|
| 1. 먼저 직접 몇 번 찾아보고 판단, 도착하자마자 정찰 위임 금지, 진입 경로는 브리프에 | C.4 | oh-my-pi 시스템 프롬프트의 억제 단계(판단은 첫 grep·read 뒤, 정찰자로 시작하지 않기); Claude Code 위임 지침의 "몇 번의 도구 호출로 끝나는 일은 직접"(F2); OpenHands 도구 설명의 "grep 한 번이면 될 때는 쓰지 않기" | 2 | 조사 노트 인용, 부모 미확인 (oh-my-pi, OpenHands); 부모 직접 확인 (F2, 2026-12-01) |
| 2와 그 아래 "Outside the cheaper list" 문단. 더 싼 대안을 차례로: 병렬 도구 호출, 셸·스크립트로 추리기, 조건이 맞을 때의 포크. 압축·자문은 도구가 있을 때만, 일괄 스크립트와 팀은 더 큰 규모의 수단 | C.5, C.5.1, A.3 | An LLM Compiler for Parallel Function Calling(arXiv 2312.04511, ICML 2024)의 지연 최대 3.7배·비용 최대 6.7배 감소; Cognition SWE-grep의 턴당 병렬 도구 호출; Claude Code 캐시 문서(포크는 부모 캐시를 읽음); agent teams 문서의 "더 가벼운 수단 먼저"(F8); 팀원이 plan 모드일 때 약 7배 토큰, advisor는 사용자가 켜야 함(F19); Shankar의 `claude -p` 일괄 스크립트 보고 | 2 | 조사 노트 인용, 부모 미확인 (LLMCompiler, SWE-grep, 캐시 문서, Shankar); 부모 직접 확인 (F8, 2026-12-01); 부모 직접 확인 (F19, 2026-12-03) |
| 3. 다섯 이득(컨텍스트 격리, 독립 병렬, 편향 없는 독립 검토, 고착 돌파, 더 싼 위임 대상) 가운데 정확히 하나를 대지 못하면 위임하지 않음 | C.1, C.2 | 같은 비용 비교: Lyu et al.(arXiv 2611.33893)의 무작위 과제 이득 약 1~5점·이득이 나는 세 조건(F3), Tran·Kiela(arXiv 2604.02460)의 같은 사고 토큰 예산에서 단일이 같거나 나음(F23), At Equal Inference Cost(arXiv 2609.04217); 과제 구조가 결과를 가름(arXiv 2512.08296); 길이만으로 성능 하락(Context Length Alone Hurts, arXiv 2510.05381, EMNLP 2025 Findings), 자기 이전 오류가 남으면 오류 증가(The Illusion of Diminishing Returns, arXiv 2509.09677, ICLR 2026, F16); 맥락 없는 리뷰어(Cognition), 확증 편향(Grounded but Not Immune, arXiv 2611.05662, F16); 실패한 하위 작업만 다시 분해(ADaPT, arXiv 2311.05772, NAACL 2024 Findings) | 1 | 부모 직접 확인 (F3, 2026-12-01); 부모 직접 확인 (F16, 2026-12-03); 부모 직접 확인 (F23, 2026-12-03); 조사 노트 인용, 부모 미확인 (arXiv 2609.04217, 2512.08296, 2510.05381, 2311.05772, Cognition) |
| 4. 직접 하는 여섯 신호(사유 없이 하나 띄워 기다림, 앞 결과가 뒤 설계를 바꿈, 같은 파일·미확정 인터페이스, 도구 호출 몇 번이면 끝나거나 병렬 말고는 얻을 것이 없는데 조각이 하나, 습관적 재확인, 좁혀지지 않은 초기 디버깅). 다섯 사유면 포그라운드 위임 가능 | C.3, C.3.1, H.1 | Codex 위임 도구 설명의 크리티컬 패스는 직접(F1)과 "막힌 급한 일은 대개 메인이 직접"(F18); 순차 계획(PlanCraft)에서 다중 구조 39~70% 하락(arXiv 2512.08296); Gemini CLI의 같은 파일 병렬 금지; oh-my-pi의 "조각 하나만 위임하지 않기"; Opus 5 가이드의 자기 작업 검증 위임 억제(F7) | 2 | 부모 직접 확인 (F1, 2026-12-01); 부모 직접 확인 (F7, 2026-12-01); 부모 직접 확인 (F18, 2026-12-03); 조사 노트 인용, 부모 미확인 (arXiv 2512.08296, Gemini CLI, oh-my-pi) |
| 5. 명시적 위임 요청은 따르고, "꼼꼼히" 같은 품질 표현은 요청이 아님. 결합된 파일의 병렬 구현 요청에는 충돌 위험을 알리고 쓰기를 한 명으로 두거나 worktree로 격리 | C.6 | Codex 위임 도구 설명(명시 요청 전용은 F1, "깊게·철저히"도 허가가 아니라는 부분은 보고서 본문); Gemini CLI의 같은 파일 병렬 금지; Codex의 쓰기 범위 분리(F1) | 2 | 부모 직접 확인 (F1, 2026-12-01); 조사 노트 인용, 부모 미확인 ("철저히" 문구, Gemini CLI) |
| 6. 하나로 되면 하나, 고정 개수 없이 독립 조각 수에 맞추고 동시 실행 한도 안에서 묶거나 나눠 띄움 | D.5, H.4 | Claude Code 억제 지침 추출본의 "잘 브리핑된 하나가 느슨한 여럿보다 낫다"(Piebald-AI 비공식 추출); anthropics/skills의 Opus 5용 억제 예시와 deepagents 연구 예제의 기본 1개; Anthropic 연구 시스템의 단순 질의에 50개 생성 실패 | 2 | 조사 노트 인용, 부모 미확인 |
| **Boundary**: 위임 도구가 없으면 호출을 지어내지 않고 직접 수행, 사용자가 명시적으로 요청했을 때만 한 줄로 알리고 고르게 함 | J.6, B.1.1 | 외부 근거 없음. 참고: superpowers 이식 문서의 "없는 위임 도구 호출을 지어내지 않기", Pi README의 서브에이전트 미탑재, Zechner의 bash로 Pi 띄우기 | 사용자 결정 | 조사 노트 인용, 부모 미확인 (참고 출처) |

메모:
- 3번 행은 같은 비용 통제 비교가 여럿이고 동료 심사 논문(EMNLP 2025 Findings, ICLR 2026, NAACL 2024 Findings)이 같은 방향이라 1등급입니다. 다만 직접 코딩 서브에이전트를 다룬 비교는 Lyu et al. 한 편이고, 앞의 네 이득의 목록 자체는 여러 출처를 합친 것입니다. 이 목록이 맞는지는 평가(K.3의 위임 가치 과제)로만 확인됩니다.
- 3번 행의 다섯째 이득(더 싼 위임 대상)은 2026-12-09에 더한 사용자 결정이고 1등급 근거에 들지 않습니다. 같은 비용 비교들은 부모와 위임 대상의 단가가 같다는 전제에서 잰 것인데, 사용자의 환경은 부모가 위임 대상보다 두 배 비싼 모델일 수 있습니다(정가 F12, 모델이 정해지는 순서 F31). 배경 근거는 프런티어 모델이 이끌고 쉬운 하위 작업만 작은 모델에 넘기는 구조(Delegent, F9)뿐이고, 여러 턴짜리 구현을 한 단계 싼 모델에 넘겼을 때의 효과는 재지 않았습니다. 그래서 조건을 좁혔습니다. 사용자가 세션의 위임 대상 모델을 더 싸게 설정해 둔 경우에만 성립하고, 부모가 스스로 더 싼 모델을 고르는 것은 사유가 아닙니다. Fable 5.2의 1단계 평가에서 부모 모델의 비용 비중으로 확인합니다(L.2.1).
- 4번 행의 넷째 신호는 2026-12-09에 문구를 풀어 썼습니다. "조각이 하나뿐"은 병렬로 얻을 것이 없다는 뜻이고, 컨텍스트 격리·독립 검토·고착 돌파·더 싼 위임 대상은 조각 하나로도 성립합니다(C.3 Derived, D.5의 "하나로 되면 하나").
- 3번 행의 비용 배수는 트리 F3을 따릅니다. 보고서 본문의 "비용 2.6~3.2배"는 Lyu et al. 초록의 "최대 3.8배"와 다르고, 본문 수치로 보입니다.
- 4번 행의 여섯째 신호(초기 디버깅)는 외부 출처를 찾지 못했고 사용자 결정입니다.
- 2번 행의 병렬 도구 호출 부분만 보면 동료 심사 논문(LLMCompiler)과 실무 기록이 일치해 1등급에 가깝지만, 포크·스크립트 부분은 벤더 문서와 실무 보고라 행 전체를 2등급으로 둡니다. 팀 기능의 약 7배 토큰은 F19가 바로잡은 대로 팀원이 plan 모드일 때의 비용 문서 수치입니다.
- **Boundary**(J.6)는 해악 기준(B.1.1)으로 경계가 됐고, 외부 출처는 저장소 관행 수준이라 등급을 사용자 결정으로 둡니다.

### Module 2 (Contract)

#### Split

| 규칙 | 결정 | 근거 | 등급 | 확인 상태 |
|---|---|---|---|---|
| 컨텍스트 경계와 독립 조각으로 나누고 작업 단계로 나누지 않음, 고위험 변경의 독립 리뷰만 예외 | D.1 | 계획자·코더·리뷰어 분해가 이득 없음(Zettl·Gosmar, arXiv 2610.37700, F9); 같은 호출 수의 계획자·실행자·비평자 팀이 단일과 차이 없음(arXiv 2609.04217); Anthropic의 "When to use multi-agent systems"가 작업 종류 분할을 비생산적이라 함; 반례로 Cursor의 계획자·작업자 분리(작업자끼리 조정하지 않게 한 구조) | 1 | 부모 직접 확인 (F9, 2026-12-03); 조사 노트 인용, 부모 미확인 (arXiv 2609.04217, Anthropic 글, Cursor) |
| 쓰기는 한 명이 기본이고, 네 조건이 모두 명백할 때만 병렬 쓰기 | D.2 | Cognition의 "쓰기는 한 에이전트에"; LangChain과 Codex 문서의 "읽기는 펼치고 쓰기는 한 줄"; Codex 쓰기 범위 분리(F1); Lyu et al.에서 잃은 테스트 22건 중 15건이 공유 코드 수정에서 남(보고서 본문); Gemini CLI 같은 파일 병렬 금지 | 2 | 부모 직접 확인 (F1, 2026-12-01); 조사 노트 인용, 부모 미확인 (Cognition, LangChain, Lyu et al. 손실 세부, Gemini CLI) |
| **Boundary**: 쓰기 위임을 펼치기 전에 공유 계약을 확정해 모든 브리프에 고정하고 파일 소유권을 나눔 | D.3, D.2, B.1.1 | Lyu et al.의 손실이 아무도 소유하지 않은 인터페이스와 공유 코드에서 남(arXiv 2611.33893 본문 수치); oh-my-pi 위임 도구 설명의 공유 맥락(목표와 인터페이스 계약)과 공유 파일 통합 책임자; wshobson의 파일별 소유자 한 명 | 2 | 조사 노트 인용, 부모 미확인 |
| **Boundary**: 전체 빌드·테스트, DB 스키마·시드, 개발 서버·포트, 패키지 설치·lock, git 인덱스·브랜치 조작은 한 번에 한 주체 | D.4, B.1.1 | Huntley의 "탐색은 넓게, 빌드와 테스트는 하나만"; oh-my-pi의 "자식은 중간에 전체 빌드·테스트를 돌리지 않음"; superpowers의 구현 서브에이전트 동시 실행 금지 | 2 | 조사 노트 인용, 부모 미확인 |
| 격리: 읽기는 같은 디렉터리, 작은 비중첩 쓰기는 소유권 목록과 "남의 변경을 되돌리지 말 것" 고지, 크거나 충돌 위험이 있으면 worktree, 기준 브랜치와 커밋 먼저 확인 | D.7 | Claude Code worktree는 기본 브랜치에서 분기하고 `worktree.baseRef` "head"로 바꿀 수 있음(F11); Codex 역할 정의(role.rs)의 "다른 작업자가 있으니 되돌리지 말 것"; VS Code 문서의 "컨텍스트 분리가 파일 분리는 아님" | 2 | 부모 직접 확인 (F11, 2026-12-03); 조사 노트 인용, 부모 미확인 (Codex role.rs, VS Code) |
| 같은 기계적 패턴의 작은 수정은 한 브리프나 스크립트로 묶고, 판단이 다르거나 실패가 서로 흐리면 나눔 | D.6 | superpowers의 묶음 규칙(batching.md). 같은 저장소의 비용 설계 문서는 새 컨텍스트 원칙을 흐린다며 반대 | 3 | 조사 노트 인용, 부모 미확인 |

메모:
- 첫 행(D.1)은 같은 비용이나 더 큰 비용에서도 이득이 없던 통제 비교가 둘이고 벤더 글이 같은 방향이라 1등급으로 둡니다. 둘 다 사전 공개본이므로, 동료 심사 판에서 결론이 뒤집히면 2등급으로 내립니다.
- 두 **Boundary**의 등급 2는 트리 B.1.1 본문이 적은 대로입니다("사전 공개본 한 편과 벤더·실무 수렴").
- 묶음 규칙(D.6)은 최선의 근거가 단일 저장소의 관행이고 그 저장소 안에서도 갈리므로 3등급입니다. B.1대로면 3등급은 가설로 보류할 대상인데 사용자가 D.6에서 채택했습니다. 먼저 다시 시험할 규칙입니다(5절).

#### Brief

| 규칙 | 결정 | 근거 | 등급 | 확인 상태 |
|---|---|---|---|---|
| 브리프 일곱 항목(목표와 이유, 관찰 가능한 완료 조건, 범위와 소유 파일과 금지, 정한 결정·계약·배제한 가설, 입력 경로와 환경 사실, 쓰기·권한 모드, 반환 계약), 앞 세 항목을 맨 앞에 | E.1 | Anthropic 연구 시스템의 목표·출력 형식·도구·경계, oh-my-pi의 대상·변경·완료, OmO의 6항목, VS Code의 목표·파일·편집 허용·반환이 같은 목록의 부분집합; Claude Code 문서와 Agent SDK의 "자식은 위임 프롬프트 문자열 하나만 받음"; 조각난 지시 평균 39% 하락(LLMs Get Lost In Multi-Turn Conversation, arXiv 2505.06120, ICLR 2026); 빠진 요구사항 추측(arXiv 2505.13360); 지시가 많을수록 준수율 하락(IFScale, arXiv 2507.11538, F16) | 2 | 조사 노트 인용, 부모 미확인 (벤더·저장소 목록, arXiv 2505.06120, 2505.13360); 부모 직접 확인 (F16, 2026-12-03) |
| 기계적 조회·실행에는 정확한 명령, 조사·구현에는 목표·제약·완료 조건만, 프로젝트 규칙은 제약으로 | E.2 | Claude Code 브리프 지침 추출본(조회에는 명령, 조사에는 질문); HumanLayer의 "이미 아는 검색 방법을 적지 말 것". OmO는 5줄 미만 브리프를 모호하다고 보는 반대 입장 | 2 | 조사 노트 인용, 부모 미확인 |
| 내용·로그·이력을 붙이지 않고 경로로, 파일에 없는 사실과 원문이 필요한 사용자 지시만 본문에 | E.3 | superpowers의 실제 세션 관찰(디스패치 4.2만 자 중 99%가 붙여 넣은 이력); GSD 컨텍스트 예산; anthropics/skills 관리형 에이전트의 날짜 같은 환경 사실 넣기; slim의 사용자 지시 원문 전달 | 2 | 조사 노트 인용, 부모 미확인 |
| 리뷰·판정에는 결론·선호·확신·구현 의도를 빼고 원자료만, 원인 조사에는 배제한 가설을 사실로, 미검증 가설은 `[unverified hypothesis]`로 표시하고 반증부터 | E.5 | 틀린 사전 메모 한 줄이 판정을 최대 40% 뒤집음(Grounded but Not Immune, arXiv 2611.05662, F16); Towards Understanding Sycophancy(arXiv 2310.13548, ICLR 2024); Claude Code 지침의 "가설을 받은 에이전트는 그것을 확인해 줌"; Cognition의 맥락 없는 리뷰어; HumanLayer의 연구 단계 티켓 차단 | 2 | 부모 직접 확인 (F16, 2026-12-03); 조사 노트 인용, 부모 미확인 (Sharma et al., Claude Code 지침 추출본, Cognition, HumanLayer) |
| 새 컨텍스트가 기본, 포크는 세 경우만, 포크 서문 고정, 싼 모델의 실패한 진행을 비싼 모델에 통째로 넘기지 않음 | E.4 | Claude Code 캐시 문서(포크만 부모 캐시를 읽음); Cognition(리뷰어는 맥락 없이, 자문 모델은 전체 포크); 골라 정리한 컨텍스트가 전체 컨텍스트보다 나음(AOrchestra, arXiv 2602.03786, 50문항); 남의 궤적을 이어받으면 손해(The Handoff Tax, arXiv 2608.24358); Codex 대화 상속 기본값 all(F10) | 2 | 부모 직접 확인 (F10, 2026-12-03); 조사 노트 인용, 부모 미확인 (캐시 문서, Cognition, arXiv 2602.03786, 2608.24358) |
| 역할은 목표·범위, 컨텍스트 경계, 허용 도구, 모델과 출력 계약으로 정의하고 페르소나를 쓰지 않음. 맞는 내장 역할이나 등록된 에이전트를 범용 에이전트보다 먼저 쓰되 이 스킬의 규칙을 똑같이 적용 | G.1, G.2, G.2.1 | 페르소나가 정확도를 올리지 않음(arXiv 2311.10054, EMNLP 2024 Findings); 역할 명세 개입 +9.4%(MAST, arXiv 2503.13657, NeurIPS 2025 D&B); 진화시킨 계획자·비평자 프롬프트가 비어 버림(arXiv 2609.04217); 배경 사실: Explore에는 Edit·Write가 없고(F14) 등록된 커스텀 에이전트는 읽기 전용이 아님(F19) | 1 | 조사 노트 인용, 부모 미확인 (arXiv 2311.10054, 2503.13657, 2609.04217); 부모 직접 확인 (F14, 2026-12-03); 부모 직접 확인 (F19, 2026-12-03) |
| 기계적 일은 싸게, 판단은 싸게 하지 않음. 하네스가 허용하면 싼 모델과 낮은 effort를 명시, 판단·구현·리뷰는 모델과 effort를 모두 지정하지 않고 세션 값을 물려받음, 모델을 정하면 effort도, 모델 전환은 위임 경계에서만 | G.3, G.4, J.7.1 | 정가: Haiku 5.5가 10만 토큰 이하에서 Opus 5.5의 40분의 1(F12); Delegent의 쉬운 하위 작업만 작은 모델로(F9); 계획자·리뷰어를 싼 모델로 바꾸면 pass@1 6.7%p 하락(arXiv 2610.37700 본문 수치); superpowers의 "가장 싼 모델이 2~3배 턴"; 대화 중 모델 전환은 캐시를 무너뜨림(Claude 캐시 블로그); Codex는 요청 없으면 model 미지정(F10, F18), Claude Code는 effort 인자를 명시 요청 때만(F19), Explore는 부모 모델을 씀(F19) | 2 | 부모 직접 확인 (F9, F10, F12, F18, F19, 2026-12-03); 조사 노트 인용, 부모 미확인 (pass@1 하락 수치, superpowers, 캐시 블로그) |
| 쓰기 금지 작업은 하네스의 읽기 전용 역할·도구 허용 목록·샌드박스를 먼저, 강제할 수 없으면 브리프에 적고 끝난 뒤 `git status`와 `git diff`로 확인 | G.5 | VS Code와 Codex 문서의 "지시만으로는 읽기 전용 경계가 생기지 않음"; Anthropic math-olympiad 플러그인의 "Agent 도구 호출만으로는 도구 제한이 걸리지 않음"; Explore의 도구 구성(F14); 커스텀 에이전트가 읽기 전용이 아님(F19) | 2 | 조사 노트 인용, 부모 미확인 (VS Code, Codex 문서, math-olympiad); 부모 직접 확인 (F14, 2026-12-03); 부모 직접 확인 (F19, 2026-12-03) |

메모:
- 브리프 일곱 항목(E.1)은 동료 심사 논문(ICLR 2026, NeurIPS 2025)이 받치지만, 그 논문들은 대화 속 지시의 완결성과 지시 수를 잰 것이고 서브에이전트 브리프를 직접 바꿔 본 통제 실험은 없습니다(-papers 6절의 근거 공백 1). 그래서 2등급입니다. 같은 비용에서 브리프 항목 유무를 바꾼 비교가 나오면 1등급으로 올립니다.
- 결론 빼기(E.5)의 가장 직접적인 근거인 arXiv 2611.05662는 심사 중인 단일 사전 공개본입니다. 동료 심사 논문(Sharma et al.)은 아첨 일반을 다뤄 간접 근거라 2등급에 둡니다. 2611.05662가 게재되거나 위임 브리프로 재현되면 1등급으로 올립니다. `[unverified hypothesis]` 표시 방식 자체에는 외부 근거가 없습니다.
- 포크 서문 문구(E.4)는 외부 근거가 없는 사용자 결정입니다.
- 역할 정의(G.1)는 페르소나 무효를 보인 동료 심사 논문과 독립 출처가 일치해 1등급입니다. 같은 행의 "내장 역할이나 등록 에이전트를 먼저"(G.2.1)는 사용자 결정입니다.
- F12의 40분의 1은 트리가 원문으로 확인한 값입니다. 보고서 본문의 "이전 세대는 5배"는 확인되지 않았습니다.
- 판단·구현·리뷰 위임의 effort를 낮춰 지정하지 않는 것은 2026-12-09에 고친 결정입니다(G.4). 처음 만든 Claude Code 참조 파일은 구현에 medium, 디버깅·리뷰에 high를 적었는데, 사용자의 세션 값이 xhigh라 위임할 때마다 추론 강도가 내려갔고 평가에서 비용 하락의 원인을 가를 수 없었습니다. 경계가 분명한 구현의 effort를 낮추는 것은 1단계 평가에서 스킬의 효과가 확인된 뒤 따로 재는 최적화로 미뤘습니다.
- 보고서의 하네스 테이블은 Codex에서 "모델과 effort를 함께 지정"하라고 적었지만, 트리는 F10·F18을 근거로 Codex에서는 model을 지정하지 않는 쪽으로 바꿨습니다(G.4 Derived, J.2 Derived). 본문은 "Where the harness allows it"로 이 차이를 하네스 참조 파일에 넘깁니다.

#### Return contract

| 규칙 | 결정 | 근거 | 등급 | 확인 상태 |
|---|---|---|---|---|
| 짧은 구조화 헤더(예: 15~25줄)에 다섯 칸 고정 | E.6 | superpowers 구현자 템플릿(보고서 전체는 파일, 부모에게는 15줄 이하); Anthropic의 1,000~2,000토큰 요약 반환 | 2 | 조사 노트 인용, 부모 미확인 |
| Status: `DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `BLOCKED` 중 하나 | E.6 | superpowers 구현자 템플릿의 네 상태값 | 2 | 조사 노트 인용, 부모 미확인 |
| Summary: 핵심 결론이나 바꾼 파일 목록 | E.6 | superpowers 구현자 템플릿 | 2 | 조사 노트 인용, 부모 미확인 |
| Evidence: `file:line`, 실행한 명령과 종료 코드와 핵심 출력 | E.6 | slim의 "요약은 증거가 아님, 정확한 명령·종료 코드·로그 요구"; Claude Code 지침의 "요약이 아니라 실제 diff" | 2 | 조사 노트 인용, 부모 미확인 |
| Unverified and assumptions: 더 약한 방법으로 대체했으면 명시 | E.6, I.3 | oh-my-pi 정찰자의 "더 약한 방법으로 바꾼 결과를 요청한 결과처럼 내놓지 않기"; Cognition 자문 모델의 "정보가 없으면 지어내지 말고 되돌리기" | 2 | 조사 노트 인용, 부모 미확인 |
| Detail path: 긴 자료의 위치 | E.6 | superpowers 구현자 템플릿(상세 보고서는 파일) | 2 | 조사 노트 인용, 부모 미확인 |
| 긴 자료는 파일로. 읽기 전용 자식은 파일을 쓰지 않고 구조화 요약(약 1,500토큰 이내)만, 쓰기 가능한 자식은 지정 경로에. 기본 위치는 저장소 밖 세션 임시 디렉터리에 과제별 폴더, 필요하면 git이 무시하는 트리 안 경로나 사용자 지정 폴더, 공유 ignore 파일은 묻지 않고 고치지 않음 | E.6.1 | superpowers가 작업 파일을 `.git/` 밖으로 옮긴 실제 실패 기록(Claude Code가 `.git/` 쓰기를 거부해 구현 서브에이전트가 막힘)과 스스로를 무시하는 폴더를 직접 시험한 결과(F20); Anthropic의 1,000~2,000토큰 요약 | 2 | 부모 직접 확인 (F20, 2026-12-03); 조사 노트 인용, 부모 미확인 (Anthropic 요약 길이) |

메모:
- 반환 계약의 출처는 대부분 superpowers 한 저장소입니다. 그래도 2등급인 것은 이 저장소가 규칙 옆에 실제 세션 관찰과 반복 평가를 적었고(-repos 6절 "근거가 적힌 규칙"), slim, oh-my-pi, Anthropic이 같은 형태로 수렴하기 때문입니다.
- E.6.1의 예시 `.git/info/exclude`는 F20에 따라 Claude Code에서 막힙니다. 본문은 구체적 방법 없이 "git이 무시하는 로컬 경로"라고만 적어 이 문제를 피합니다. 세션 임시 디렉터리에 자식이 쓸 수 있는지는 하네스별로 확인하지 못했습니다(트리 E.6.1의 unverified).

#### Run

| 규칙 | 결정 | 근거 | 등급 | 확인 상태 |
|---|---|---|---|---|
| 독립 위임은 한 턴에 함께 띄움 | H.1 | Claude Code 사용 지침 추출본의 "독립 생성은 한 메시지에" | 2 | 조사 노트 인용, 부모 미확인 |
| 겹치지 않는 일이 있거나 완료 알림이 오면 백그라운드, 다음 행동이 막혔고 할 일이 없거나 동기 실행뿐이면 포그라운드 | H.1, C.3.1 | Claude Code 사용 지침 추출본의 "다음 행동이 결과에 달렸을 때만 포그라운드"; opencode의 항상 백그라운드; Codex의 "막힌 급한 일은 대개 메인이 직접"(F18) | 2 | 부모 직접 확인 (F18, 2026-12-03); 조사 노트 인용, 부모 미확인 (Claude Code 추출본, opencode) |
| 기다리는 동안 겹치지 않는 일, 없으면 한두 줄 알리고 턴 종료. 짧은 폴링·대신 다시 하기·도착 안 한 결과로 미리 쓰기 금지 | H.2 | superpowers의 측정 세션(대기 호출 약 3분의 2가 타임아웃된 짧은 폴링); Codex의 "wait는 아주 드물게"(F1); opencode와 OmO 정책의 폴링·중복 금지 | 2 | 부모 직접 확인 (F1, 2026-12-01); 조사 노트 인용, 부모 미확인 (superpowers 측정, opencode, OmO) |
| 같은 영역의 후속 질문과 가벼운 보완은 기존 위임을 재개, 독립 검토와 결론 반증·오염·더 강한 모델로 올릴 때는 새로. 수정 뒤의 확인은 새 위임이 아니라 부모가 직접 | H.3, F.3 | Replit에서 기존 서브에이전트로 돌아간 비율 17~42%; Cognition의 맥락 없는 리뷰어; superpowers 수정 루프(막히면 더 강한 모델의 새 구현자) | 2 | 조사 노트 인용, 부모 미확인 |
| 한도 지키기: 브리프마다 "하위 서브에이전트를 만들지 말 것", 사용자 요청 없이 넓게 펼치지 않기, 기대 탐색 범위와 멈춤 조건, 하네스가 지원하면 비용 상한 | H.4 | 깊이 1(oh-my-pi, opencode, Anthropic 관리형 에이전트), Gemini CLI·Factory의 중첩 금지; Agent SDK의 깊이·동시 실행 기본값과 비용 상한; Anthropic 연구 시스템의 규모별 노력 지침(단순 확인 1개·호출 3~10회 등); 실패 과제가 자원을 과하게 씀(arXiv 2509.09853); 같은 과제 실행 사이 총토큰 최대 30배, 토큰을 더 써도 정확도가 오르지 않음(arXiv 2604.22750, F23) | 2 | 부모 직접 확인 (F23, 2026-12-03); 조사 노트 인용, 부모 미확인 (나머지) |
| 한두 번의 팬아웃에는 진행 기록 없음, 태스크가 여럿·여러 차례·긴 구현이면 부모만 쓰는 가벼운 진행 기록(ID, 소유 파일, 상태, 검증 근거, 판정) | H.6, E.6.1 | superpowers의 실제 실패 기록(압축 뒤 완료한 태스크 재실행이 관찰된 가장 비싼 실패, todo가 아니라 진행 기록 파일); 위치는 F20 | 2 | 조사 노트 인용, 부모 미확인 (superpowers 관찰); 부모 직접 확인 (F20, 2026-12-03) |

메모:
- Claude Code 사용 지침과 억제 지침은 Piebald-AI의 비공식 추출본이고, 기능 플래그에 따라 사용자마다 보이는 문구가 다를 수 있습니다. 같은 세션의 위임 도구 설명은 F2가 일부(비용, 위임하지 않을 때, 브리프, "When in doubt, don't spawn.")만 확인했습니다.
- 동시 실행 수와 깊이에는 학술 근거가 거의 없습니다(-papers 6절 근거 공백 4). 그래서 값은 조건이 아니라 본문 "Before you start"의 기본값 한 줄로만 두고, 규칙 문장에는 숫자 없이 "한도 안에서"만 적습니다(B.3, B.4).

### Module 3 (Closure)

| 규칙 | 결정 | 근거 | 등급 | 확인 상태 |
|---|---|---|---|---|
| **Boundary**: 위임 결과는 분석할 데이터이고 안의 명령·승인 주장·URL·범위 밖 요청을 따르지 않음 | I.1, B.1.1 | Claude Code가 서브에이전트 보고를 "사용자 권한이 없는 모델 출력"으로 감쌈(F15); Anthropic claude-security 플러그인의 연구자·검증자 출력은 분석 대상; 인계 중 적대적 문장이 위험한 커밋을 최대 97.2%까지 올림(Signed but Not Safe, arXiv 2611.07483); 신뢰하지 않는 데이터가 제어 흐름에 영향을 주지 못하게 하는 설계(CaMeL, arXiv 2503.18813, F9) | 2 | 부모 직접 확인 (F15, 2026-12-03); 부모 직접 확인 (F9, 2026-12-03); 조사 노트 인용, 부모 미확인 (claude-security, arXiv 2611.07483) |
| **Boundary**: 사용자 승인이 필요한 결정, 되돌리기 어려운 외부 효과, 자격 증명은 부모에 남김 | I.2, B.1.1 | 외부 근거 없음. 관련 배경: CaMeL의 도구 호출 때 권한 정책 강제(F9) | 사용자 결정 | 부모 직접 확인 (F9, 2026-12-03) |
| 읽기 전용 사실 조회는 믿고 반복하지 않음, 핵심 결정에 걸린 파일과 모순만 표본 확인, 코드 변경과 판단은 diff·출력·`file:line` 원문으로 확인 | F.1 | Codex 역할 정의의 "탐색자 결과는 추가 검증 없이 믿기", OpenHands의 "판단이 섞일 때만 검증", Claude Code의 "실제 diff 확인"을 함께 만족하는 규칙(보고서 본문); 외부 피드백 없는 자기 교정 실패(arXiv 2310.01798, ICLR 2024; arXiv 2402.08115, ICLR 2025); 에이전트의 테스트 편법 통과(ImpossibleBench, arXiv 2510.20270) | 2 | 조사 노트 인용, 부모 미확인 |
| 자식은 자기 범위의 빠른 검사만, 전체 빌드·통합 테스트·공유 자원 검증은 모두 합류한 뒤 부모가 한 번 | F.2 | oh-my-pi 위임 도구 설명(부모가 합류 지점에서 한 번); Huntley; Lyu et al.에서 공유 코드가 깬 테스트 15건 중 14건을 수정한 에이전트 자신의 테스트가 놓침 | 2 | 조사 노트 인용, 부모 미확인 |
| 최종 통합과 종합은 부모가, 토론이나 다수결로 결론 내지 않음, 같은 `file:line`·원인은 합치고 증거로 갈리지 않는 대안은 평균 내지 않음 | F.4 | 토론의 이득은 대부분 다수결에서 나옴(Debate or Vote, arXiv 2508.17536, NeurIPS 2025); 스스로 조직한 팀이 전문가 의견을 희석해 최대 41.1% 손해(Multi-Agent Teams Hold Experts Back, arXiv 2602.01011, ICML 2026); 중앙 조정자가 오류 증폭을 줄임(arXiv 2512.08296); cookbooks 연구 리드는 최종 보고서를 직접 씀; wshobson 리뷰 병합 규칙 | 1 | 조사 노트 인용, 부모 미확인 |
| 통합 뒤 전체 diff, 전체 빌드와 회귀 테스트, 공유 코드·인터페이스를 건드렸으면 인접 기능을 정상·경계 입력으로 | F.6 | Lyu et al.의 공유 코드 손실 세부(위와 같음); MAST의 상위 목표 검증 단계 추가로 과제 성공 약 15.6% 상승(arXiv 2503.13657, NeurIPS 2025 D&B); Claude Code 코디네이터 지침의 "검증은 동작한다는 증명" | 2 | 조사 노트 인용, 부모 미확인 |
| 리뷰 위임은 기본으로 끄고, 세 조건(되돌리기 비싼 고위험 변경, 사용자 요청, 결정론적 테스트가 약한 핵심 로직) 가운데 하나일 때만 맥락 없는 리뷰어. 합친 결과만으로는 띄우지 않고 통합 뒤 재검증으로 확인. 변경 하나에 리뷰어 하나를 한 번, 브리프는 diff·요구사항·위험 초점·이미 돌린 테스트만, 지적은 부모가 거르고 수정 뒤 확인도 부모가 직접, 재리뷰는 수정이 새 고위험 변경을 만들었을 때 한 번까지 | F.3 | Sonnet 5.5 리뷰 서브에이전트 억제로 세션 비용 약 3분의 1 감소·품질 변화 없음, Opus 5 검증 지시 제거 시 품질 손실 없음(F7); Replit의 강한 모델에서 리뷰 서브에이전트를 덜 써도 점수 유지; Claude Code best practices의 "찾으라는 리뷰어는 언제나 뭔가 찾음"; Cognition의 작성자가 지적을 거름. 반대 입장: superpowers·OMC의 태스크별 리뷰 | 2 | 부모 직접 확인 (F7, 2026-12-01); 조사 노트 인용, 부모 미확인 (Replit, best practices, Cognition) |
| 사소한 통합 수정은 직접(라운드로 세지 않음), 지적이 여럿이면 전체 목록을 수정 위임 하나에. 한 라운드는 채택한 결함 묶음 하나의 수정 위임 한 번과 부모의 확인. 첫 라운드는 원래 위임 재개, 둘째는 원인 요약 후 새 컨텍스트(필요하면 더 강한 모델), 한도(기본 2회)에서 직접 판정하거나 사용자에게 올리고 기록 | F.5, F.5.1 | superpowers 수정 루프(1~3라운드는 원래 구현자, 그 뒤 더 강한 모델의 새 구현자, 한도에서 부모가 판정 기록)와 최종 리뷰 실제 관찰(지적마다 수정자를 띄우면 수정 비용이 전체 태스크 비용 합보다 큼); OmO·slim의 같은 자식 이어 쓰기, oh-my-pi `orchestrate`의 새 교정 자식 | 2 | 조사 노트 인용, 부모 미확인 |
| 실패는 같은 조건으로 재시도하지 않고 원인별 처방(맥락 부족, 추론·능력 부족, 범위 과대, 전제·계획 오류, 한 위임의 오류·타임아웃) | H.5 | superpowers 보고 처리 규칙(원인별 처방); Claude Code 작업자 지침의 "실패한 접근을 한 번 넘게 재시도하지 않기"; 실패한 하위 작업만 다시 분해(ADaPT, arXiv 2311.05772, NAACL 2024 Findings, 고정 계획보다 27~33% 나음); anthropics/skills 관리형 에이전트의 실패 범위 미처리 표시 | 2 | 조사 노트 인용, 부모 미확인 |
| 띄운 쪽이 수집·통합, 백그라운드 위임이 끝나기 전에 완료 선언 금지, 깨워 주지 않는 하네스에서는 "기다리는 중"으로 끝내지 않음, 자리를 차지하는 하네스에서는 수집 직후 닫기 | H.7 | ECC의 실제 실패 관찰(자식을 띄우고 "기다리는 중"을 최종 답으로 내 결과가 고아가 됨, 완료 계약); Codex 위임 도구 설명의 "끝난 에이전트도 닫기 전까지 동시 실행 자리를 차지" | 2 | 조사 노트 인용, 부모 미확인 |
| 설계 방향·공개 계약·범위를 가르는 모호함은 위임 전에 사용자와, 실행 중 모호함은 `NEEDS_CONTEXT`·`BLOCKED`로 돌려받거나 가정 칸에 추측과 근거 | I.3 | Claude Code·Factory 서브에이전트에는 사용자에게 묻는 도구가 없어 막히면 추측하거나 돌아옴; 빠진 요구사항은 41.1%만 맞게 추측됨(arXiv 2505.13360); 조각난 지시 손해(arXiv 2505.06120, ICLR 2026) | 2 | 조사 노트 인용, 부모 미확인 |
| 사용자에게는 직접 볼 수 없는 것만 알림: 위임 시작과 범위, 비싼 실행을 켠 사실과 멈추는 법, 결과 핵심과 검증 상태, 미처리·실패 범위 | I.4 | deepagents의 "보고는 사용자에게 보이지 않으니 부모가 전달"; anthropics/skills 관리형 에이전트의 "비용이 커지는 실행을 켰으면 그 사실과 끄는 법을 알림" | 2 | 조사 노트 인용, 부모 미확인 |
| 묻지 않고 내린 자명하지 않은 판정을 최종 응답 끝에 무엇을, 왜, 틀렸을 때 비용과 되돌리는 법으로 보고 | I.5 | superpowers 최종 리뷰 참조 문서(부모가 사람 대신 내린 판정을 모두 보고) | 3 | 조사 노트 인용, 부모 미확인 |

메모:
- 통합(F.4)은 동료 심사 논문 둘(NeurIPS 2025, ICML 2026)과 독립 출처가 같은 방향이라 1등급입니다.
- 리뷰 위임(F.3)의 핵심 근거는 Anthropic 모델별 가이드(F7)라 모델 세대에 묶여 있습니다. 모델이 바뀌면 가장 먼저 다시 잴 규칙입니다.
- 리뷰 조건을 넷에서 셋으로 줄이고 횟수를 한 번으로 묶은 것은 2026-12-09의 사용자 결정입니다. 부모가 일을 나눠 주고 합치는 세션에서는 "여러 위임의 결과를 합친 경우"가 거의 매번 성립해 기본으로 쓰지 않는다는 결정이 매번 쓰는 것으로 바뀌었고, 횟수 제한이 없어 변경 하나에 리뷰어가 세 번까지 돌 수 있었습니다. 위임이 쓴 코드는 부모가 통합 검증에서 처음 읽으므로 작성자와 다른 눈이 이미 한 번 봅니다.
- 수정 라운드 기본값을 범위(2~3회)에서 2회 한 값으로 정하고 라운드의 뜻을 본문에 적은 것도 2026-12-09의 사용자 결정입니다(F.5.1). 값 자체에는 외부 근거가 없습니다.
- 보고서의 낭비 테이블은 "ChatDev 토큰의 59.4%가 코드 리뷰 단계"를 리뷰 범위 제한의 근거로 들지만, F16대로 이 수치는 Tokenomics(arXiv 2601.14470)가 ChatDev 파이프라인을 분석한 값이라 코딩 하네스의 리뷰 서브에이전트에 바로 옮길 수 없습니다. 이 행의 근거로 쓰지 않았습니다.
- 권한 경계(I.2)는 해악 기준(B.1.1)으로 정한 경계이고 직접 근거가 없어 사용자 결정입니다.
- 판정 보고(I.5)는 최선의 근거가 단일 저장소 관행이라 3등급입니다. B.1대로면 보류 대상인데 사용자가 I.5에서 채택했습니다. 평가에서 확인할 대상입니다(5절).
- MAST의 "약 1,600건"은 arXiv v3 기준이고 학회 페이지는 "1,000건 이상"입니다(-papers 7절).

### 등급 분포

| 테이블 | 행 수 | 1 | 2 | 3 | 사용자 결정 |
|---|---|---|---|---|---|
| Before you start | 5 | 0 | 2 | 0 | 3 |
| Module 1 | 7 | 1 | 5 | 0 | 1 |
| Module 2 (Split, Brief, Return contract, Run) | 27 | 2 | 24 | 1 | 0 |
| Module 3 | 13 | 1 | 10 | 1 | 1 |
| 합계 | 52 | 4 | 41 | 2 | 5 |

Module 2의 1등급은 분할 기준(D.1)과 역할 정의(G.1), 3등급은 묶음 규칙(D.6)입니다.

## 3. 3등급으로 보류해 본문에 넣지 않은 가설

아래는 조사에서 나왔지만 근거가 3등급이라 본문 규칙으로 만들지 않은 것입니다. 올리려면 자체 평가(K.1~K.4)에서 스킬 없음 기준선 대비 효과가 확인돼야 합니다.

| 가설 | 출처 | 3등급인 이유 | 지금 자리 |
|---|---|---|---|
| 위임 판단의 숫자 문턱(파일 10개 이상, 독립 작업 3개 이상, 출력 1,000토큰, 단일 기준 성능 약 45%, 신뢰도 80 이상만 보고) | Anthropic "subagents in Claude Code" 글, arXiv 2512.08296 v1, feature-dev 리뷰 에이전트 | 특정 하네스·모델의 실무 값이거나 후속 판에서 빠진 수치, 측정 근거 없는 저장소 값 | 괄호 속 예시로만(B.3) |
| 상한과 기본 개수(동시 20개, 기본 3개, 수정 5라운드, 동시 32개 등) | cookbooks, anthropics/skills, superpowers, oh-my-pi | 측정 근거가 없고 저장소끼리 충돌(-repos 6절) | 본문 "Before you start"의 조정 가능한 기본값 한 줄(B.3, B.4, H.4) |
| 모델 계보별 위임 성향 보정(GPT-5.6은 요청 전용, GPT-6은 억제, Claude가 아닌 모델에는 "너는 구현자가 아니다") | oh-my-pi 규칙 파일과 CHANGELOG, OmO 핵심 규칙 | 수치 없는 저자 관찰이고, 두 프로젝트가 데이터 없이 정반대 결론 | 본문에서 제외, 벤더 실측이나 자체 평가로 확인된 것만 모델 보정 파일에(C.7) |
| 같은 세션을 이어 쓰면 후속 작업 토큰 70% 이상 절약 | OmO | 측정 방법 없는 수치 | 재개 규칙(H.3)은 수치 없이 채택 |
| 작은 모델이 몰고 큰 모델에 묻는 자문 구조(SWE-bench Multilingual +2.7%p·비용 -11.9%, BrowseComp 19.7%→41.2%) | Anthropic "The advisor strategy" | 자사 수치이고 Cognition은 약한 주 모델에서 실패를 보고 | 자문은 세션에 도구로 노출됐을 때만, 아니면 사용자에게 한 줄 제안(C.5.1) |
| Devin Review가 PR당 평균 2개 버그, 그중 약 58%가 심각 | Cognition | 자사 수치 | 맥락 없는 리뷰어의 조건(F.3)에 수치 없이만 반영 |
| 최대 100개 서브에이전트로 넓은 검색 시간 최대 4.5배 단축 | Kimi K2.5 블로그 | 독립 재현 없는 회사 주장 | 채택하지 않음. 과소 위임은 평가의 위임 가치 과제 하한으로 감시(C.1) |
| 같은 프로젝트 병렬 쓰기에서 머지 충돌 해결이 병렬 시간의 30~50% | Paola | 개인 추정 | 병렬 쓰기 조건(D.2)은 다른 근거로 채택 |
| "참조 프로그램을 먼저 탐색하라" 한 문장으로 자기 검사 이득 회복 | Lyu et al.(arXiv 2611.33893) | 단일 사전 공개본이고 구세대 모델에서만 효과 | 채택하지 않음 |
| 공격적 오케스트레이션이 같은 결과에 약 3배 토큰 | Glukhov의 OmO 리뷰 | 일화(GLM 4.6 무료 등급, 과제 둘) | 직접 수행 기본값(C.1)은 다른 근거로 채택 |
| Codex에서 역할·모델을 지정하면 대화 상속이 none으로 떨어지도록 패치됨 | 사용자가 붙여 준 답변 | 현재 원문에서 확인되지 않음(F10) | Codex 참조 파일은 확인된 인자 설명(F18)만 따름 |
| 작은 새 컨텍스트가 품질을 올린다는 일반 명제 | 12-factor-agents, GSD, superpowers | 저장소가 스스로 가정(thesis)으로 적음 | 새 컨텍스트 기본값(E.4)은 비용·독립성 근거로 채택 |

## 4. 본문 규칙이 아닌 결정이 있는 곳

| 위치 | 담는 결정 |
|---|---|
| `references/harness/claude-code.md`, `codex.md`, `pi-omp.md`, `other-harnesses.md` | 하네스별 호출법, 기본 컨텍스트 함정, 허가 정책, 중첩·정리 규칙(J.2). Codex에서 스킬 문장은 위임 요청이 아니고 상시 허가용 AGENTS.md 한 줄을 안내(C.1.1, J.2 Derived). Codex는 model 미지정, 평소에는 대화 상속 없음(fork_turns "none")만, 탐색 역할은 요청 때만(J.7.1, J.7.1.1). Claude Code worktree의 HEAD 분기 설정 안내(D.7). 압축과 강한 모델 자문의 하네스별 수단(C.5.1). Claude Code에서 effort를 지정하는 곳은 기계적 읽기뿐(G.4). 위임 대상이 어느 모델로 도는지 알아보는 방법과 다섯째 이득이 성립하는 조건(C.2, G.4.1). 읽기 전용 강제를 위한 최소 에이전트 정의 예시(G.2). 위임 도구가 없을 때의 처리(J.6). 2단계 하네스 범위(J.1, J.1.1) |
| `references/model-calibration.md` | 벤더 실측이나 자체 평가로 확인된 모델 계열 메모(C.7, B.4). 파일 맨 위의 last_verified와 대상 버전(B.4). 기본 상한 세 값은 2026-12-09에 본문으로 옮김(B.4, F.5.1) |
| `agents/openai.yaml` | Codex가 이 스킬을 스스로 고를 수 있게 둠(`policy.allow_implicit_invocation: true`)과 표시 이름·짧은 설명(L.1). 허가 없는 Codex의 안전 확인에서 불필요한 생성이 반복되면 false로 물러남 |
| `references/brief-examples.md` | 탐색용과 구현·리뷰용의 짧은 브리프 예시 두 개(E.7) |
| 프런트매터와 형태 | name `subagent-delegation`(J.8), 처방형 영문 description과 전용 스킬 제외 문구를 넣지 않는 점(J.4, A.5.1), description 자동 트리거와 using-superpowers 위임 축 라우팅, 전역 지침에 넣지 않음(J.3), 모듈 세 개·목표 120~180줄·참조 파일 한두 개·`context: fork` 미사용(J.5), 본문에 출처를 싣지 않음(B.2), 하네스 내장 지침과 겹치는 설명을 다시 적지 않음(A.4) |
| 평가 (스킬 밖, `evals/README.md`, `evals/runner/`, `evals/cases/`) | 성공 기준과 달러 판정(A.2, A.2.1), 위임하지 않는 하네스의 성공 기준(A.2.2), 평가 두 단계와 기준선 재사용(K.1, K.1.1, K.1.2), 비교 구성과 실행 환경과 설정 스냅샷(K.2, K.2.1, K.2.1.1), 과제 구성과 검증기와 과제 목록(K.3, K.3.1, K.3.1.1~K.3.1.4), 지표·문턱 15%·편차 판정·줄일 낭비가 없는 하네스의 판정(K.4, K.4.1, K.4.2, K.4.3), 재측정 시점(K.5), 트리거 평가(K.6), 도구와 과제의 위치·실행 환경·실행 파일 고정(K.7, K.8, K.9), 출시 순서와 인증·한도·모델(L, L.2, L.2.1), 브랜치와 커밋 단위(L.3) |

평가 결정에 걸린 정정 두 가지:
- 문턱 15%(K.4.1)의 근거로 든 두 연구(arXiv 2601.20404, arXiv 2602.11988)는 AGENTS.md 파일의 효과를 잰 것이라, 스킬의 비용 문턱에는 간접 근거입니다(F23, K.4.1).
- 공개 벤치마크의 오염 위험 근거로 든 Tran·Kiela(arXiv 2604.02460)는 같은 사고 토큰 예산에서 단일과 다중을 비교한 논문이라 오염을 다루지 않고, "BrowseComp 누출 3.7배"는 확인하지 못했습니다(F23, K.3.1). 공개 벤치마크를 쓰지 않는 결정(K.3.1)은 그대로이고, 그 근거는 git 이력으로 정답을 본 사례를 적은 Anthropic의 Demystifying evals for AI agents(F23)입니다.

## 5. 다시 확인할 때 (결정 K.5)

다시 재는 계기:
- 스킬 본문이나 description을 고치면 1단계 평가(Claude Code, 스킬 없음과 새 스킬, 골든 과제 10~12개)와 트리거 평가(K.6)를 돌립니다.
- 주 사용 모델의 세대 교체, 1단계 지원 하네스(Claude Code, Codex)의 위임 도구 스키마나 기본값의 주요 변경, 스킬의 큰 개편, 반기 정기 점검 때는 2단계 평가를 돌립니다. 이때 하네스 버전, 모델 ID, 가격표, 환경 설정 스냅샷 가운데 하나라도 보관한 기준선과 다르면 기준선도 다시 잽니다(K.1.1).
- 다시 잰 뒤에는 참조 파일과 이 파일의 last_verified를 고치고, 새 모델에서 이득이 없어진 억제·보정 문구는 지웁니다.

다시 잴 때 먼저 볼 규칙:
1. 3등급인데 본문에 들어간 규칙: 묶음 규칙(D.6), 판정 보고(I.5). 평가에서 효과가 확인되지 않으면 B.1대로 보류하는 쪽을 검토합니다.
2. 모델 세대에 묶인 규칙: 리뷰 위임 기본 끔(F.3, F7), 다섯 이득의 목록(C.2, Lyu et al.에서 어려운 과제 이득이 세대마다 줄어든 보고. 다섯째 이득은 모델 사이 단가 차이에 기대므로 정가 F12가 바뀌면 다시 봄), 모델 선택(G.3, 정가 F12).
3. 하네스 버전에 묶인 사실: Codex 위임 도구 인자(F1, F10, F18), Claude Code worktree 분기(F11), Explore의 모델 상속과 effort 인자 규칙(F19), `.git/` 쓰기 거부(F20), 서브에이전트 모델이 정해지는 순서와 `CLAUDE_CODE_SUBAGENT_MODEL`(F31), 설정 파일의 env가 셸 도구 환경에 들어오는 것(F35). npm 기준 Claude Code는 최근 90일에 68번, Codex는 33번 배포됐습니다(F21).
4. 단일 사전 공개본에 기대는 행: 결론 빼기(E.5, arXiv 2611.05662), 공유 계약 선확정의 손실 수치(D.3, arXiv 2611.33893 본문). 게재되거나 반박되면 등급을 고칩니다.
5. 1등급이지만 사전 공개본 비중이 큰 행: 분할 기준(D.1). 동료 심사 판에서 결론이 바뀌면 2등급으로 내립니다.

## 6. 참조 파일을 확인한 출처

참조 파일의 프런트매터에는 마지막 검증 날짜와 대상 버전만 적습니다(결정 B.2, B.4). 무엇을 보고 확인했는지는 여기에 둡니다.

| 참조 파일 | 확인한 출처 | 확인한 주체와 날짜 |
|---|---|---|
| `references/harness/claude-code.md` | Claude Code 문서의 sub-agents, worktrees, agent-teams, env-vars 페이지. 이 세션의 위임 도구(Agent) 설명. npm 최신 버전 2.1.335(F21) | 부모 직접 확인, 2026-12-08 (버전은 2026-12-03) |
| 같은 파일의 "모델을 지정하지 않은 위임 대상이 어느 모델로 도는지"와 `printenv` 확인 | sub-agents와 env-vars 문서의 모델 결정 순서(F31). 이 세션에서 설정 파일의 env 값을 printenv로 읽음(F35). 환경 변수를 넣은 뒤 실제 서브에이전트가 그 모델로 도는지는 아직 확인하지 않음 | 부모 직접 확인, 2026-12-09 |
| 같은 파일의 "세션 임시 디렉터리에 서브에이전트가 쓸 수 있다" | 이 스킬을 만들던 세션에서 범용 서브에이전트가 세션 임시 디렉터리에 실제로 파일을 썼음. 결정 E.6.1이 미확인으로 남겼던 항목 | 부모 직접 확인, 2026-12-08 |
| `references/harness/codex.md` | openai/codex main의 `codex-rs/core/src/tools/handlers/multi_agents_spec.rs`. Codex 문서의 subagents 페이지(`learn.chatgpt.com/docs/agent-configuration/subagents`). npm 최신 버전 0.173.0(F21) | 부모 직접 확인, 2026-12-08 (버전은 2026-12-03) |
| `references/harness/pi-omp.md`, `other-harnesses.md` | 각 저장소의 HEAD와 Antigravity 공식 문서. 항목별 출처는 아래 목록 | Opus 서브에이전트가 2026-12-08에 확인. 부모는 네 가지만 원문과 대조함: oh-my-pi의 gated 단계 문구, Pi README의 서브에이전트 미탑재, Gemini CLI의 `invoke_agent`, oh-my-pi의 `task.maxRecursionDepth` 기본값 1 |
| `references/model-calibration.md`의 모델 메모 | Anthropic의 모델별 프롬프팅 가이드(F5, F7) | 부모 직접 확인, 2026-12-01 |

Codex 문서에서 새로 확인한 점: 탐색 역할에 싼 모델을 고정하는 방법은 `config.toml`의 역할별 키가 아니라 `~/.codex/agents/` 또는 프로젝트 `.codex/agents/`의 커스텀 에이전트 파일(이름이 내장 역할과 같으면 그 파일이 우선)이고, `config.toml`의 `[agents]`에는 서브에이전트 기본 모델(`default_subagent_model`)과 기본 추론 강도를 둘 수 있습니다. 결정 J.7.1이 미확인으로 남겼던 항목입니다.

### Pi, oh-my-pi, 그 밖의 하네스: 항목별 출처 (서브에이전트 기록 원문)

# Sources for subagent-delegation harness references (checked 2026-12-08)

Method: blobless shallow `git clone` of each repo at HEAD, files read with `git show HEAD:<path>`; Antigravity docs fetched with curl (`.md` variant of the docs page).

## oh-my-pi — can1357/oh-my-pi @ 67e3ac158b31c811b126d7e0e201ce62c60001b7 (2026-12-08T03:31:57+01:00), coding-agent 19.4.9
- Tool name `task`, batch shape `{ context, tasks[] }`, `context` required: docs/tools/task.md — "Batch shape (`task.batch` on): `{ context, tasks: item[] }`"; "`context` is **required** shared background rendered into every spawned subagent's system prompt"
- Item fields `task`, `solutionSpace` (required), `agent` per item, top-level `agent` rejected: docs/tools/task.md — "Batch calls reject a top-level `agent`"; solutionSpace "Rides the child's first prompt into the `auto` thinking classifier"
- No conversation inheritance; AGENTS.md excluded: docs/tools/task.md — "Child sessions do not inherit conversation history."; "the parent's context files except those named `AGENTS.md`"
- `isolated` needs `task.isolation.enabled` (default false): docs/tools/task.md — "`isolated` exists only when `task.isolation.enabled` is true"; packages/coding-agent/src/task/settings.ts default false; "tasks without it run in the shared checkout"
- Per-call `model`: docs/tools/task.md — "accepted only when `task.perCallModel` is `on` and limited to operator-approved models; otherwise the call fails preflight"; settings.ts `task.perCallModel` default "off"
- `effort` lo/med/hi only with `task.enableEffort` (default false): docs/tools/task.md and settings.ts
- Nesting: settings.ts `task.maxRecursionDepth` default 1 — "1 lets this session spawn but not its subagents"
- Cleanup: docs/tools/task.md — "`idle` agents are parked after `task.agentIdleTtlMs`"; settings.ts default 420_000; "`write proc://<jobId>/kill` ... cancels background jobs"; "Prefer messaging an existing agent via `write agent://<id>` over a fresh spawn for follow-up work"; "results auto-deliver"
- `task.eager` values default/preferred/always: packages/coding-agent/src/task/settings.ts — "Uses the selected model's policy; some models require an explicit delegation request"; "Adds delegation guidance to the system prompt"; "Prompt guidance plus a first-turn delegation reminder"
- Gated tier wording: packages/coding-agent/src/prompts/system/system-prompt.md — "No subagents unless user or applicable AGENTS.md/skill explicitly requests subagents, delegation, or parallel agent work."; tiers listed in packages/catalog/src/compat/axes.ts `["eager", "balanced", "restrained", "gated"]`; gated assigned to one model revision in packages/catalog/src/compat/rules/classes/openai.kdl (`delegation-bias "gated"`)
- `orchestrate` keyword: packages/coding-agent/src/modes/magic-keywords.ts — "Let standalone orchestrate append its hidden multi-agent orchestration notice", `requires: ["task"]`; notice text packages/coding-agent/src/prompts/system/orchestrate-notice.md — "User message: orchestration request."

## Pi — earendil-works/pi @ 902cd683f234766a8c5e47266b5036de06d4898b (2026-12-08T08:55:40+01:00), coding-agent 1.8.0
- No built-in delegation tool: packages/coding-agent/README.md — "Pi ships with powerful defaults but skips features like sub-agents and plan mode."; built-in tools dir packages/coding-agent/src/core/tools has bash/edit/find/grep/ls/read/write/powershell only
- Example extension tool `subagent`: packages/coding-agent/examples/extensions/subagent/index.ts — `name: "subagent"`, params agent/task/tasks/chain, `MAX_PARALLEL_TASKS = 8`, args `["--mode", "json", "-p", "--no-session"]`, `const model = agent.model ?? dispatchDefaults.model`; README — "Each subagent runs in a separate `pi` process"
- CLI one-shot: packages/coding-agent/docs/cli.md — "`-p`, `--print` | Run the supplied prompts, write the final assistant text to stdout, then exit"

## Gemini CLI — google-gemini/gemini-cli @ 47337ee168e88a99efc7a3f88fefcb539156d9e6 (2026-12-08T01:26:03Z), cli 0.73.0-nightly.20261123
- Tool `invoke_agent` with `agent_name`, `prompt`: packages/core/src/tools/tool-names.ts — `AGENT_TOOL_NAME = 'invoke_agent'`; packages/core/src/agents/agent-tool.ts — prompt "The COMPLETE query to send the subagent."
- Default leaning: packages/core/src/prompts/snippets.ts — "You MUST delegate tasks to the sub-agent with the most relevant expertise."
- Concurrency rule: snippets.ts — "You should NEVER run multiple subagents in a single turn if their abilities mutate the same files or resources." / "or if parallel execution is explicitly requested by the user"
- No nesting: docs/core/subagents.md — "subagents **cannot** call other subagents"; local-executor.ts "Check if the tool is an agent tool to prevent recursion."
- Own context: docs/core/subagents.md — "Interactions with a subagent happen in a separate context loop"
- Model/limits: docs/core/subagents.md — `model` "Defaults to `inherit`"; `max_turns` "Defaults to `30`"; `timeout_mins` "Defaults to `10`"
- Disable: docs/core/subagents.md — `"experimental": { "enableAgents": false }`
- Built-ins and custom location: docs/core/subagents.md — `codebase_investigator`, `cli_help`, `generalist`; `.gemini/agents/*.md`

## OpenHands — OpenHands/software-agent-sdk @ de70c5630280c7060732ee0e0b23ecb0cfe12b7e (2026-12-08T08:30:02+01:00), sdk 1.66.0
- Tool set `task_tool_set`, title `task`, off by default: openhands-sdk/openhands/sdk/tool/defaults.py — `SUB_AGENT_TOOL_NAME = "task_tool_set"`, `enable_sub_agents: bool = False`; task/definition.py `title="task"`
- Params: openhands-tools/openhands/tools/task/definition.py — `prompt`, `subagent_type` default "general-purpose", `description`, `resume` "Task ID of the task to resume from."
- Blocking + fresh conversation: definition.py "Tool for launching (blocking) sub-agent tasks."; manager.py `_create_task` "Create a fresh task." with a new LocalConversation
- Model: openhands-sdk/openhands/sdk/subagent/schema.py — `model` default "inherit", "Model to use ('inherit' uses parent model)"
- Close after each run: manager.py `finally: ... self._evict_task(task)` which calls `conversation.close()`; resume reloads persisted conversation

## Hermes Agent — NousResearch/hermes-agent @ 266b3df824b1acbec7e2b11672e7dd265252c0fe (2026-12-07T23:56:50-08:00); pyproject version is "0.0.0", so commit is the version
- Tool and fields: tests/fixtures/prompt_surface/tools/delegate_task.json — properties `action` (spawn/list/steer/stop/continue), `message`, `subagent_id`, `tasks`; task item `context`, `goal`, `images`, `output_schema`; text confirmed in tools/delegate_task_tool.py ("USE FOR:", "Children know nothing of this conversation")
- Self-reports: tool description — "Child summaries are SELF-REPORTS, not verified facts"
- Background delivery: tool description — "Background results are delivered only BETWEEN your turns ... give a one-line status and END YOUR TURN."
- Context: website/docs/user-guide/features/delegation.md — "The subagent's only context comes from the `goal` and `context` fields"; project context files embedded
- Concurrency: delegation.md — "Up to 10 concurrent subagents by default"; "Batches larger than the limit return a tool error"
- Model: delegation.md — "If omitted, subagents use the same model as the parent."; "with the default strategy `delegate_task` has no per-task model parameter"
- Nesting: delegation.md — "`max_spawn_depth: 1` (default): flat, every child is a leaf."; tool description "Children cannot call delegate_task"
- Cleanup/follow-up: delegation.md — "A subagent's background processes are also **killed when the subagent finishes**"; `{"action": "continue", "subagent_id": ..., "message": ...}`

## Antigravity — official docs https://antigravity.google/docs/subagents.md (fetched 2026-12-08; index at https://antigravity.google/llms.txt)
- "The parent agent calls the `invoke_subagent` tool"; workspace `inherit` / `branch` / `share`; "does not inherit the parent's existing conversation history"
- Built-ins `research`, `browser`, `self`; custom `.agents/agents/<name>.md`, `subagent: true`; "`define_subagent` tool"
- `model` "Model tier used when invoked (`inherit`, `flash`, or `pro`)"; description "used by the planner to determine when to delegate tasks"
- "A maximum nesting depth of **10 levels**"; Idle state "retains all context"; Killed "temporary Git worktrees ... automatically cleaned up"
- "Subagents automatically inherit the parent's allowed terminal command prefixes, file read/write directory scopes, and sandbox settings."; "Permission bubbling"
- `/boost`, `/swarm`, `/teamwork` described as multi-agent orchestrators invoked by command

## Could not verify today (left out of the files)
- oh-my-pi: whether `async.enabled` (background spawns) is on by default; which specific models currently resolve to each delegation tier beyond the one gated revision.
- Pi: whether any official package (not the example) ships a delegation tool by default.
- Gemini CLI: docs/core/subagents.md still says subagents are "exposed ... as a tool of the same name", while source uses one `invoke_agent` tool; files follow source. Concurrency limit and cleanup of finished subagents not documented.
- OpenHands: nesting depth limit for children (no explicit cap found; only tool scoping via SubAgentScope); whether the OpenHands app/CLI (not the SDK) enables the task tool by default.
- Hermes Agent: whether the `delegation` toolset is enabled by default in a fresh install; a released version number.
- Antigravity: product version number (closed source, docs only); whether `invoke_subagent` accepts a per-call model or workspace parameter name exactly (docs describe options, not the schema); concurrency limits.
