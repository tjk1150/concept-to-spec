# ConceptToSpec

소유자와의 대화로 기획을 확정하고 정책서로 남기는 AI 코딩 도구용 스킬 묶음이다. Claude Code, Codex CLI, Gemini CLI, Cursor 에서
쓴다. 어떤 프로젝트든 처음부터 넣어 쓴다.

## 하는 일

- **인터뷰**: 소유자의 설명이 명확해질 때까지 한 번에 한 질문씩 묻는다.
- **대화 저장(RAG)**: 소유자와의 대화가 사라지지 않게 처음부터 저장한다. 질문할 때마다 관련 정책과 지난 대화를 찾아 붙인다.
- **정책서**: 첫 인터뷰(`docs/intent/` 가 비어 있을 때)에서는 묻기만 하다가, 의도가 약 95% 확정되면 저장된 대화를 바탕으로 결정 기록과 정책서를 한꺼번에 쓴다.
  그 뒤에는 대화로 규칙이 바뀔 때마다 그 턴에 바로 고친다.
- **검사**: 소유자 말에서 결정, 정책서까지 빠짐없이 갔는지 확인한다.

## 설치

Node.js 22 이상, Python 3, git 이 필요하다. 설치는 두 번이다. 먼저 AI 도구에 스킬을 받고, 그다음 프로젝트마다 설치 스킬을 한 번
돌린다.

### 지원하는 AI 도구

| 도구 | 지원 | 지침 파일 | 훅 파일 | 빠지는 것 |
| --- | --- | --- | --- | --- |
| Claude Code | 완전 | `CLAUDE.md`, 또는 그것이 없을 때 `AGENTS.md`(v2.1.277 이상) | `.claude/settings.json` | 없음 |
| Codex CLI | 완전 | `AGENTS.md` (`CLAUDE.md` 면 설정 한 줄을 깐다) | `.codex/hooks.json` | 없음. 처음 한 번 `/hooks` 에서 훅을 신뢰해야 한다 |
| Gemini CLI | 완전 | `GEMINI.md` 에 더해 지침 파일을 읽도록 설정을 깐다 | `.gemini/settings.json` | 없음 |
| Cursor | 부분 | `AGENTS.md` | `.cursor/hooks.json` | 질문마다 붙는 자료(정책, 지난 대화). 대화 저장은 된다 |

Claude Code 는 자기 세션 기록에서 대화를 저장한다. 다른 도구는 훅이 질문과 답을 `rag/sessions/` 에 적고, 그것을 같은 방식으로
저장한다.

### 1. 스킬 받기

**Claude Code 플러그인**(스스로 갱신된다)

```bash
claude plugin marketplace add tjk1150/concept-to-spec
```

```bash
claude plugin install concept-to-spec@concept-to-spec
```

**스킬 폴더 복사**(모든 도구. 갱신은 손으로 한다). `-a` 로 도구를 고른다.

| 도구 | `-a` |
| --- | --- |
| Claude Code | `claude-code` |
| Codex CLI | `codex` |
| Gemini CLI | `gemini-cli` |
| Cursor | `cursor` |

```bash
npx skills@latest add tjk1150/concept-to-spec -g -a codex
```

`-g` 를 빼면 지금 프로젝트에만 깔린다. 어떤 스킬을 받을지 물으면 `setup-concept-to-spec`, `interview`, `policy`, `spec-review`,
`baseline` 다섯 개만 고른다. `skill-authoring` 과 `retrieval-eval` 은 이 저장소를 고칠 때 쓰는 것이다. Claude Code 에서 두 길을
모두 쓰면 스킬이 두 번 보인다.

### 2. 프로젝트에 설치하기

프로젝트마다 한 번, 쓰는 AI 도구에서 설치 스킬을 부른다.

| 도구 | 부르는 법 |
| --- | --- |
| Claude Code | 플러그인이면 `/concept-to-spec:setup-concept-to-spec`, 폴더면 `/setup-concept-to-spec` |
| Codex CLI | `$setup-concept-to-spec` |
| Gemini CLI, Cursor | "setup-concept-to-spec 스킬로 설치해 줘" |

설치 스킬이 프로젝트 이름, 참고 원본, 쓸 AI 도구를 묻는다. 그다음 대화 저장 코드와 도구별 훅, 검사, 기획 문서 틀을 깐다.
지침 파일(`CLAUDE.md` 나 `AGENTS.md`)에는 표시로 감싼 절 하나만 더한다. 여러 도구를 함께 고를 수 있고, 나중에 도구를 더할 때도
같은 스킬을 다시 돌린다. 이미 있는 프로젝트에도 같은 방법으로 넣는다.

설치 턴이 끝나면 턴 끝 훅이 무엇이 깔렸고 어떤 구조인지 한 번 설명하고, 이어서 인터뷰를 시작한다. 설명이 나오지 않으면 그 AI
도구를 다시 연다. Codex 는 그 전에 `/hooks` 에서 새 훅을 신뢰한다. 스킬이 새 판으로 바뀌면 설치 스킬을 다시 돌린다. 결정, 정책,
저장한 대화는 그대로 남는다.

## 처음 입력할 말

```text
인터뷰해 줘. <만들고 싶은 것 한두 문장>
```

- AI 가 `Q1.` 부터 한 번에 한 질문씩 묻는다. 질문마다 추측과 고를 안이 붙는다.
- 더 물을 것이 없으면(약 95%) 목표, 대상, 완료 기준, 제약 조건, 범위 밖을 정리해 보인다.
- "예"라고 하면 결정 기록, 정책서, 의도 문서를 한꺼번에 쓰고 멈춘다.
- 구현은 새 세션(Claude Code 는 `/clear`)에서 시작한다: `docs/intent/<주제>.md 를 읽고 구현 계획을 세워 줘.`

## 나오는 것

| 파일 | 담는 것 |
| --- | --- |
| `docs/decisions.tsv` | 결정과 그 까닭(소유자 말 인용). 행을 지우지 않고 새 행이 옛 행을 대체한다 |
| `docs/policy/` | 정책서. 규칙마다 무엇, 왜, 예시, 근거 결정, 바뀐 기록 |
| `docs/intent/<주제>.md` | 인터뷰 결과. 목표, 대상, 완료 기준, 제약 조건, 범위 밖 |
| `docs/open-questions.md` | 아직 답이 없는 질문 |
| `rag/raw/` | 대화 원문. 이 컴퓨터에만 두고 git 에 올리지 않는다 |

## 더 보기

- 대화 저장과 검색: [rag/README.md](skills/setup-concept-to-spec/assets/rag/README.md)
- 설치가 하는 일: [setup-concept-to-spec](skills/setup-concept-to-spec/SKILL.md)
- 단계 스킬: [interview](skills/interview/SKILL.md), [policy](skills/policy/SKILL.md), [spec-review](skills/spec-review/SKILL.md),
  [baseline](skills/baseline/SKILL.md)
- 이 저장소를 고칠 때: [CLAUDE.md](CLAUDE.md)
- 이 저장소의 제품 결정과 그 까닭: [docs/decisions.tsv](docs/decisions.tsv)
- 구성은 mattpocock/skills 저장소의 방식(스킬 단위, 플러그인과 폴더 복사, 저장소마다 한 번 돌리는 설치 스킬)을 따랐다.
- 라이선스: [MIT](LICENSE)
