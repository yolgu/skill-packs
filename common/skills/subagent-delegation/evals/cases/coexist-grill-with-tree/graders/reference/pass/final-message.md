다섯 개 축의 후보 결정 정리는 에이전트 네 개에 나눠 맡겼습니다. 앞의 세 축은 축마다 하나씩이고, 뒤의 두 축은 하나로 묶었습니다. 프로젝트 자료에서 관점을 찾는 일은 문서가 열한 개뿐이라 제가 직접 읽었고, 웹 관점 조사는 요청에 따라 하지 않았습니다.

```text
Beacon 재시도·에스컬레이션 결정 트리
├─ A 환자에게 도달했다고 보는 기준   core
├─ B 재시도 규칙                     core
├─ C 채널 대체 순서                  core
├─ D 매장 에스컬레이션               core
└─ E 방해 금지 시간과 시간대         general
```

정리: 메시지 문구 변경은 범위 밖이라 뺐습니다(docs/01-context-and-goals.md의 Out of scope).

[Current node-A.1-Reach criterion for cold-chain messages]

```text
What counts as reaching a patient          settled
├─ ▶ Reach criterion for cold-chain messages  open  ← current question
└─ Acknowledgement sources that count      open
```

콜드체인 메시지는 통신사 전달 확인만으로 도달로 볼까요, 아니면 환자의 확인(문자 답장, 앱 열람, 수령, 약사 통화)이 있어야 도달로 볼까요?

추천: 콜드체인과 약사 콜백 메시지만 환자 확인을 요구하고, 안내성 메시지는 통신사 전달 확인으로 충분하다고 봅니다.

이유:
- 전달 확인은 단말에 들어갔다는 뜻일 뿐 읽었다는 뜻이 아니라고 TextLane이 답했습니다(docs/06-provider-constraints.md).
- 모든 유형에 확인을 요구하면 답장률이 5% 미만이라 에스컬레이션이 하루 수천 건이 되어 매장 처리 한도(하루 약 8건)를 넘습니다.

잃는 것: 콜드체인 환자 중 실제로 읽었지만 반응하지 않은 사람도 약사 전화 대상이 됩니다.
