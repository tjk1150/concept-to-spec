<setup-report>
concept-to-spec {mode} 작업이 방금 끝났다. 소유자에게 무엇이 깔렸고 어떻게 맞물리는지 알린다. 아래 "소유자에게 보일 설명"을
그대로 보인다. 그림(코드 블록)과 표는 고치거나 줄글로 풀지 않는다. 문장을 덧붙이지 않는다. {after}

## 소유자에게 보일 설명

`{name}` 에 concept-to-spec 을 {mode}했다. 바뀐 파일 {changed}개, 지침 파일 `{instructions}`, 참고 원본 접두어 {prefixes}.
{warnings}
### 1. 한눈에: 세 층

```text
 기록 층   rag/        소유자와의 대화를 저장하고, 질문마다 찾아 준다
   │
   ▼
 기획 층   docs/       대화에서 정한 것을 결정, 정책, 의도 문서로 남긴다
   │
   ▼
 검사 층   tools/kb/   소유자 말 → 결정 → 정책이 끊기지 않았는지 본다
```

훅({hook_files})이 기록 층을 움직인다. 지침(`{instructions}`)이 AI 에게 단계마다 부를 스킬을 알린다.

### 2. 질문할 때

```text
소유자가 질문한다
  │
  ▼
질문 훅  (rag/hooks.py prompt)
  │
  ├─ 1. 원본 검증        저장분과 색인의 개수, 크기가 맞는지
  ├─ 2. 정책 찾기        docs/policy/ 에서 관련 규칙
  ├─ 3. 질문 종류 가르기  정책 질문 / 대화 기록 질문 / RAG 도구 질문
  ├─ 4. 지금 대화 찾기    아직 저장 전인 이 세션의 대화
  ├─ 5. 낡은 정책 표시    붙인 정책이 이후 결정으로 바뀌었을 수 있는지
  └─ 6. 지난 대화 찾기    rag/index/ 의 요약, 최신순
  │
  ▼
AI 가 답하기 전에 이 자료를 함께 받는다 (Cursor 는 받지 못한다)
```

### 3. 턴이 끝날 때

```text
AI 가 답을 마친다
  │
  ▼
저장 훅  (rag/hooks.py stop)
  │
  ├─ 저장 전 글 2만 자 미만, 2시간 미만 ──▶ 아무것도 하지 않는다
  │
  └─ 그 이상 ──▶ 원문 보관    rag/raw/<N>/
                  └▶ 색인, 요약  rag/index/
                      └▶ 백업      ~/Documents 나 iCloud 의 {folder}-rag-backup/
                          └▶ 장부      rag/ledger/  소유자 말마다 결정인지 적는다

세션을 닫는다 ──▶ 종료 훅 (rag/hooks.py end) ──▶ 남은 대화를 크기와 상관없이 저장한다

Claude Code 는 자기 세션 기록을 읽는다. 다른 AI 는 훅이 질문과 답을 rag/sessions/ 에 적고, 그것을 저장한다.
```

### 4. 인터뷰에서 문서까지

```text
"인터뷰해 줘. <만들고 싶은 것>"
  │
  ▼
interview 스킬   Q1. Q2. ... 한 번에 한 질문, 추측과 고를 안을 붙인다
  │
  ▼
요약에 소유자가 "예"
  │
  ├──▶ docs/intent/<주제>.md   목표, 대상, 완료 기준, 제약 조건, 범위 밖
  ├──▶ docs/decisions.tsv      D-001, D-002 ... 결정과 까닭(소유자 말 인용)
  └──▶ docs/policy/            규칙마다 무엇, 왜, 예시, 근거 결정
  │
  ▼
npm run kb:gate   소유자 말 → 결정 → 정책이 모두 이어졌는지 검사한다
  │
  ▼
구현은 새 세션에서 docs/intent/ 를 읽고 시작한다
```

### 5. 폴더 구조

```text
{folder}/
|-- {instructions}               지침
|-- project.config.json     프로젝트 이름, 참고 원본 접두어
{hook_tree}
|-- docs/                   [기획 층]
|   |-- README.md           문서 목차
|   |-- intent/             인터뷰 결과 (인터뷰를 마치면 생긴다)
|   |-- decisions.tsv       결정 기록
|   |-- policy/             정책서
|   |-- open-questions.md   열린 질문
|   `-- baseline/           참고 원본 분석의 발견
|-- rag/                    [기록 층]
|   |-- *.py                저장, 검색, 장부 코드
|   `-- raw/ index/ ledger/ sessions/  대화 원문, 색인, 장부, 다른 AI 의 대화 (git 에 올리지 않음)
`-- tools/kb/               [검사 층] 검사 코드
```

누가 쓰고, git 에 올라가는가:

| 자리 | 담는 것 | 누가 쓰나 | git |
| --- | --- | --- | --- |
| `{instructions}` 표시 안 | AI 가 따를 단계와 규칙 | 설치 스크립트 | 올림 |
| `project.config.json` | 프로젝트 이름, 참고 원본 접두어 | 설치 때 한 번 | 올림 |
| `docs/` | 의도, 결정, 정책, 열린 질문, 문서 목차 | AI(인터뷰, `policy` 스킬) | 올림 |
| `rag/*.py` | 저장, 검색, 장부 코드 | 설치 스크립트 | 올림 |
| `rag/raw/`, `rag/index/`, `rag/ledger/`, `rag/state/`, `rag/sessions/` | 대화 원문, 색인, 장부, 훅 상태, 다른 AI 의 대화 | 훅 | 올리지 않음 |
| `tools/kb/` | 검사 코드 | 설치 스크립트 | 올림 |
{hook_rows}

다시 설치하면 설치 스크립트가 쓰는 자리만 새 판으로 바뀐다. `docs/` 와 저장한 대화는 그대로다.

### 6. 단계마다 부르는 스킬

| 단계 | 스킬 |
| --- | --- |
| 의도 인터뷰 | `interview` |
| 결정 행, 정책 항목, 장부 기록 | `policy` |
| 정책 문장 검토 | `spec-review` |
| 참고 원본 분석과 대조 | `baseline` |

### 다음 할 일

{next}
</setup-report>
