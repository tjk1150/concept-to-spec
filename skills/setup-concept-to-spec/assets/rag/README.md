# rag

이 저장소의 세션 대화를 저장하고, 질문을 받을 때 그 대화와 정책을 찾아 붙여 주는 도구다. 목표는 하나다. 소유자가 인터뷰와
대화에서 정한 것(Why)을 잊지 않고 정책 문서까지 옮기는 것이다.

명령은 저장소 뿌리에서 `python3 rag/<파일>` 로 부른다.

- 원본 대화(Claude Code): `~/.claude/projects/<저장소 경로의 글자·숫자 밖 문자를 - 로 바꾼 이름>/*.jsonl` (`config.PROJECT_DIR`)
- 원본 대화(다른 AI): `rag/sessions/<세션>.jsonl` (`config.SESSIONS`). 훅이 받은 질문과 답을 한 줄씩 적는다(`capture.py`)
- 결정 표와 정책: `docs/decisions.tsv`, `docs/policy/`
- 훅은 이 저장소 안에서 연 세션에서만 움직인다(`hooks.py` 가 `cwd` 나 작업 폴더를 본다).

## AI 도구마다

훅이 받는 글과 돌려주는 답의 모양은 도구마다 다르다. `agents.py` 한 곳이 그 차이를 맡고, `hooks.py <동작> <도구>` 가 그것을 쓴다.

| 도구 | 훅 파일 | 대화 원본 | 질문마다 붙는 자료 | 설치 직후 설명 |
| --- | --- | --- | --- | --- |
| Claude Code | `.claude/settings.json` | 자기 세션 기록 | 붙는다 | Stop 훅 |
| Codex CLI | `.codex/hooks.json` | `rag/sessions/` | 붙는다 | Stop 훅 |
| Gemini CLI | `.gemini/settings.json` | `rag/sessions/` | 붙는다 | AfterAgent 훅 |
| Cursor | `.cursor/hooks.json` | `rag/sessions/` | 붙지 않는다(질문 훅은 허용과 차단만 한다) | stop 훅의 `followup_message` |

- `rag/sessions/` 의 줄은 Claude Code 기록과 같은 모양(type, uuid, timestamp, message)이라 저장, 색인, 장부가 그대로 읽는다.
- 다른 AI 의 질문 카드는 남지 않는다. 훅이 넘겨주는 글은 질문과 최종 답뿐이다.
- Cursor 는 질문마다 자료를 받지 못하므로 세션 id 도 듣지 못한다. `ledger.py mark-last` 에 쓸 id 는 `rag/sessions/` 에서 가장 최근에 바뀐 파일의 이름이다.
- 다른 AI 의 훅 파일에는 `rag/hooks.py` 의 절대 경로가 들어간다. Codex 는 프로젝트 폴더를 알려 주는 환경 변수가 없다. 폴더를
  옮기면 설치 스킬을 다시 돌린다.

## 전략

누락은 저장하는 단계보다 옮기는 단계에서 생긴다. 그래서 이 도구는 네 원칙을 따른다.

1. **대화는 전부, 그대로 남긴다.** 눈에 보이는 대화(소유자 말, Claude 글, 질문 카드, 알림)는 요약하지 않고 저장한다. 도구 호출,
   코드, 도구 결과, 서브에이전트 기록은 저장하지 않고 원본 줄 범위의 해시만 남긴다.
2. **읽는 범위는 좁힌다.** 질문에 답할 때 읽는 검색 층에는 결정과 이어진 대화만 둔다.
3. **소유자 말마다 분류를 단다.** 결정 장부가 소유자 말 하나하나를 "결정 번호" 또는 "결정 아님"으로 잇는다.
4. **기계 검사로 끝을 확인한다.** 원본 검증, 장부 사슬 검사(`tools/kb/rag-chain.mjs`), 정책 검사가 모두 ok 여야 한다.

RAG 는 빠짐을 막는 장치가 아니라 원본을 찾아오는 장치다. 빠짐은 장부와 검사가 막는다.

## 구성

| 층 | 자리 | 담는 것 | git |
| --- | --- | --- | --- |
| 대화 보관 | `raw/<N>/conversation/<날짜>.md`, `manifest.json` | 눈에 보이는 대화, 원본 줄 범위와 해시 | 올리지 않음 |
| 대화 요약 | `raw/<N>/summary.md` | 대화마다 발췌 요약. 색인에서 다시 만들 수 있다 | 올리지 않음 |
| 색인 | `index/rag.sqlite`, `index/index_state.json` | 모든 대화 줄과 검색 층 | 올리지 않음 |
| 결정 장부 | `ledger/ledger.json` | 소유자 말마다 상태와 결정 번호 | 올리지 않음 |
| 사본 | iCloud Drive(없으면 `~/Documents`)의 `<저장소 폴더 이름>-rag-backup/raw` | `raw/` 의 사본 | 해당 없음 |
| 도구 코드 | `*.py`, `tests/`, `synonyms.tsv`, `evalset.tsv` | 이 도구 | 올림 |

## 저장 흐름

1. 대화가 한 번 끝나면 Stop 훅이 저장할 때인지 본다. 지난 저장 뒤 눈에 보이는 글이 20,000자 이상이거나, 새 글이 있고 2시간이
   지났으면 저장한다. 세션이 닫히면 SessionEnd 훅이 남은 것을 모두 저장한다. 설치 직후에는 Stop 훅이 먼저 설치 설명
   (`state/setup-report.md`)을 Claude 에게 한 번 넘겨주고 그 파일을 지운다.
2. `pipeline.py save` 가 대화 보관, 색인, 요약, 사본, 장부 갱신을 차례로 한다.
3. 자기 훅으로 저장되지 않는 세션은 어느 세션의 Stop 훅이든 한 시간에 한 번 `sweep.py` 를 띄워 처리한다.

## 질문 흐름

소유자가 질문하면 UserPromptSubmit 훅이 `pipeline.run_prompt` 로 프롬프트를 만들어 붙인다. 원본 검증, 질문 종류 가르기,
관련 정책 찾기, 저장 전 최신 대화, 낡은 정책 표시, 대화 요약, 분류를 기다리는 소유자 말을 차례로 붙인다.

## 결정 장부

| 상태 | 뜻 | 누가 단다 |
| --- | --- | --- |
| linked | 결정 번호와 이어졌다 | 자동 또는 손 |
| not-a-decision | 질문, 진행 지시, 작업 지시. 검색 층에서 빠진다 | 손 |
| pending | 아직 아무도 읽고 분류하지 않았다 | 자동 |

- 자동 연결은 그 대화의 Claude 답에서 처음 나온 결정 번호만 인정한다. 예전 번호를 언급만 한 대화는 pending 으로 남는다.
- 손 표시는 자동 표시를 이기고, 저장 전 대화에 적어도 남는다. 그래서 대화를 저장하기 전에도 적을 수 있다.
- `--source interview|dev` 로 인터뷰에서 정했는지, 개발 대화에서 다듬었는지 적는다.

## 인터뷰에서 정책까지

첫 인터뷰(`docs/intent/` 에 의도 문서가 아직 없을 때):

1. 소유자가 질문에 답한다. Claude 는 기록하지 않고 다음 질문으로 간다. 대화는 훅이 저장한다.
2. 의도가 확정되어 소유자가 요약에 "예"라고 하면, Claude 가 결정 행(왜 칸에 소유자 말을 그대로 인용)과 정책 항목이나 정책
   밖 표를 한꺼번에 쓴다.
3. `python3 rag/ledger.py turns <세션 id>` 에서 `[-]` 로 보이는 소유자 말마다 `python3 rag/ledger.py mark <uuid> linked D-NNN
   --source interview` 나 `not-a-decision` 으로 적는다.
4. `npm run kb:gate` 가 ok 인지 본다.

의도 문서가 생긴 뒤에는 규칙이 정해지거나 바뀐 그 턴에 결정 행과 정책을 고치고,
`python3 rag/ledger.py mark-last <세션 id> linked D-NNN --source interview` 로 적는다.

## 명령

| 명령 | 하는 일 |
| --- | --- |
| `rag.py status` | 저장 폴더마다 세션, 시각, 줄 수 |
| `rag.py verify` | 저장분마다 파일 해시와 대화 줄 수를 다시 대조한다. 어긋나면 종료 코드 1 |
| `rag.py search "<질문>"` | 대화 조각을 최신순으로 찾는다 |
| `pipeline.py prompt "<질문>"` | 훅이 붙이는 프롬프트를 그대로 본다(`--trace` 로 단계 표시) |
| `pipeline.py deep <uuid>` | 그 대화의 원문 조각 |
| `pipeline.py save <세션 id> [--force]` | 손으로 저장한다 |
| `ledger.py pending` | 분류를 기다리는 소유자 말, 오래된 순 |
| `ledger.py mark <uuid> linked D-NNN` / `not-a-decision` | 한 말을 표시한다 |
| `ledger.py mark-last <세션 id> ...` | 그 세션의 마지막 소유자 말을 표시한다 |
| `ledger.py turns <세션 id>` | 그 세션의 소유자 말 전부와 장부 상태. 아직 분류하지 않은 말은 `[-]` |
| `ledger.py view [--origin interview|dev]` | 규칙을 정한 소유자 말, 그 말이 답한 질문, 결정, 정책 |
| `sweep.py` | 조용한 세션을 지금 쓸어 담는다 |
| `completeness.py` | 저장분마다 원본 줄 범위의 해시가 지금 원본과 같은지 |

## 정해 둔 숫자

| 이름 | 값 | 자리 | 근거 |
| --- | --- | --- | --- |
| 저장 기준 글자 수 | 20,000자 | `config.SAVE_CHARS` | Claude Code 가 대화를 한 번 압축할 때 담긴 눈에 보이는 대화를 재니 78k~176k자, 가운데 값 약 102k자였다. 2만 자면 저장되지 않은 몫이 압축 한 번 분량의 약 5분의 1 이하다 |
| 저장 기준 시간 | 2시간 | `config.SAVE_INTERVAL` | 2만 자에 이르지 않는 조용한 세션을 위한 보조 기준이다 |
| sweep 간격 | 1시간 | `sweep.SWEEP_EVERY` | 자기 훅으로 저장되지 않은 세션(훅이 없던 갈래 세션, 멈춘 세션)을 찾아 저장한다. 간격은 재서 정한 값이 아니다 |
| 대화 조각 크기와 겹침 | 1,500자, 200자 | `chunk.CHUNK_CHARS`, `CHUNK_OVERLAP` | 재서 정한 값이 아니다. 긴 조각의 관련도가 0.4~0.6 으로 섞이는 문제가 남아 있다 |
| 정책 찾기 최소 관련도, 개수 | 0.5, 5개 | `policy.MIN_COVERAGE`, `policy.LIMIT` | 평가 질문으로 쟀다. 0.4 에서는 엉뚱한 정책이 붙고, 0.6 에서는 정답을 놓쳤다 |

숫자는 개발 중에 잰 값이다. 프로젝트에 정책이 생기면 평가 묶음(`evalset.tsv`)을 채워 관련도 기준부터 다시 잰다. 재는 절차는
concept-to-spec 저장소의 개발용 스킬 `retrieval-eval` 에 있다.

## 검사

```bash
npm run rag:test
```

## 한계

- 두 세션이 동시에 저장하거나 색인을 만들 때의 잠금이 없다.
- `ledger.py mark` 는 uuid 나 결정 번호의 오타를 받아들인다. 실제 말은 pending 으로 남으므로 잊히지는 않는다.
- `mark-last` 는 그 세션의 마지막 소유자 말을 표시한다. 답을 기다리지 않고 말을 하나 더 보내면 그 말이 표시된다.
- 원본 대조는 Claude Code 가 세션 원본(jsonl)을 지우기 전까지만 할 수 있다. `rag/sessions/` 는 지우지 않는 한 남는다.
