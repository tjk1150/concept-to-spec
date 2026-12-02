아래 절은 concept-to-spec 설치 스킬(`setup-concept-to-spec`)이 쓴다. 다시 설치하면 이 표시 안은 새 판으로 바뀐다. 프로젝트만의
지침은 이 표시 밖에 쓴다.

## 먼저 읽는 것

기획 문서는 모두 [docs/README.md](docs/README.md)(기획 문서 목차)에 있다. 문서를 새로 만들거나 옮기면 그 목차에 한 줄을 더한다.

1. [docs/decisions.tsv](docs/decisions.tsv): 확정·제안 결정
2. [docs/open-questions.md](docs/open-questions.md): 아직 답이 없는 질문
3. [docs/policy/README.md](docs/policy/README.md): 정책의 틀과 영역
4. [docs/baseline/findings.md](docs/baseline/findings.md): 참고 분석의 발견 목록. 원칙이나 규칙을 설계하기 전에 `baseline` 스킬로 대조한다
5. [rag/README.md](rag/README.md): 대화를 저장하고 정책과 함께 찾아 주는 도구
6. [project.config.json](project.config.json): 프로젝트 이름과 발견 접두어

## 정책은 결정과 함께 고친다

- 정책 문서를 쓰거나 고칠 때, 결정이 생겨 정책이 바뀔 때 `policy` 스킬을 부른다. 문장은 `spec-review` 스킬로 검토한다.
- 첫 인터뷰(`docs/intent/` 에 의도 문서가 아직 없을 때)는 묻기만 한다. 의도가 약 95% 확정되어 소유자가 요약에 "예"라고 하면,
  그때 결정 행과 정책 항목(규칙이 아니면 정책 밖 표)을 한꺼번에 쓰고 앞선 답들을 장부에 잇는다(`interview` 스킬). 그동안 대화는
  훅이 저장한다.
- 의도 문서가 생긴 뒤 대화에서 규칙이 정해지거나 바뀌면 그 턴에 결정 행과 정책을 고친다. 같은 턴에 소유자 말을 장부에
  적는다: `python3 rag/ledger.py mark-last <세션 id> linked D-NNN --source interview`.
- 규칙은 코드나 지침에만 쓰지 않는다. 규칙을 담은 값과 줄에는 정책 번호를 단다.
- 결정이 생기면 `docs/decisions.tsv` 에 행을 더한다. 행은 지우지 않는다. 틀린 결정은 새 행이 `supersedes` 칸으로 대체하고, 문장에
  "D-NNN 를 대체한다"를 쓴다.
- 근거가 없는 까닭을 지어 넣지 않는다. 까닭이 기록에 없으면 소유자에게 묻는다.
- 세팅이나 구현 중 Claude 가 값이나 규칙을 정해야 하면, 제안 결정 행을 먼저 쓰고 소유자에게 묻는다.

## 인터뷰

- 오타 수정, 단순 조회, 지시가 명확한 작업은 질문 없이 바로 한다.
- 요청에 Why, Who, Success, Constraint 가운데 하나라도 빠져 방향이 달라질 수 있으면, 계획과 코드 전에 `interview` 스킬을 먼저
  부른다.
- 인터뷰로 의도가 확정되면 Why 와 범위 밖(Out of scope)을 `docs/intent/` 에 저장하고 새 세션에서 구현할 수 있도록 그 턴을 멈춘다.

## 단계별 스킬

단계를 시작할 때 담당 스킬을 부른다. 스킬은 concept-to-spec 플러그인이나 스킬 폴더에서 온다. 담당이 없는 단계를 만나면
소유자에게 알린다.

| 단계 | 담당 스킬 |
| --- | --- |
| 인터뷰 질문과 의도 확정 | `interview` |
| 결정 행, 정책 항목, 장부 기록 | `policy` |
| 정책 문장 검토 | `spec-review` |
| 참고 분석의 발견과 대조, 새 발견 더하기 | `baseline` |

## 검사

```bash
npm test
```

```bash
npm run kb:gate
```

`kb:gate` 는 `check.mjs --strict`, `rag-chain.mjs --strict`, `skills.mjs` 를 차례로 돌린다. 인터뷰를 마치거나 정책을 확정하기 전에
모두 ok 여야 한다.
