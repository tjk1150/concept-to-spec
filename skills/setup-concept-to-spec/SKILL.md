---
name: setup-concept-to-spec
description: 이 프로젝트에 concept-to-spec 을 설치하거나 새 판으로 갱신한다. 대화 저장(RAG)과 검사 코드, AI 도구(Claude Code, Codex CLI, Gemini CLI, Cursor)별 훅, 기획 문서 틀, 지침 절을 깐다. 프로젝트마다 한 번 돌리고, 갱신할 때 다시 돌린다.
disable-model-invocation: true
---

# concept-to-spec 설치

이 스킬은 concept-to-spec 의 단계 스킬(`interview`, `policy`, `spec-review`, `baseline`)이 기대는 것을 프로젝트에 깐다. 대화를
저장하는 훅과 코드(`rag/`), 결정과 정책을 검사하는 코드(`tools/kb/`), 기획 문서 틀(`docs/`), 지침 절이다. 질문은 대화로 하고,
파일 쓰기는 이 스킬 폴더의 `scripts/install.py` 가 한다. 그래야 누가 돌려도 같은 결과가 나온다.

## 순서

1. **살핀다.** 있는 것을 읽고 추측하지 않는다.
   - `CLAUDE.md`, `AGENTS.md`: 어느 쪽이 있는가. `<!-- concept-to-spec:start -->` 표시가 이미 있는가(있으면 갱신이다)
   - `project.config.json`, `docs/decisions.tsv`, `rag/`: 이미 설치한 프로젝트인가
   - `.claude/settings.json`, `.codex/hooks.json`, `.gemini/settings.json`, `.cursor/hooks.json`, `package.json`, `.gitignore`:
     합칠 대상. 훅 파일에 `rag/hooks.py` 가 있으면 그 도구는 이미 깔린 것이다
   - `node --version`(22 이상), `python3 --version`: 검사와 대화 저장에 필요하다
2. **찾은 것을 보이고, 정할 것만 하나씩 묻는다.** 질문마다 추천 답을 먼저 둔다. 이미 정해진 항목은 묻지 않는다.
   - 프로젝트 이름: `project.config.json` 이 없을 때만 묻는다. 추천은 폴더 이름이다.
   - 참고 원본: 분석해서 따를 원본 코드나 문서가 있는가. 있으면 발견 접두어(대문자 두세 자, 예: `AK`)를 정한다. 추천은 "없음"이다.
   - AI 도구: 이 프로젝트에서 쓸 도구를 묻는다. 여러 개를 고를 수 있다. 추천은 지금 이 스킬을 돌리는 도구다. 이미 깔린 도구는
     묻지 않고 그대로 둔다.

     | 도구 | `--agent` | 지원 |
     | --- | --- | --- |
     | Claude Code | `claude` | 완전 |
     | Codex CLI | `codex` | 완전. 처음 한 번 Codex 의 `/hooks` 에서 훅을 신뢰해야 돈다 |
     | Gemini CLI | `gemini` | 완전 |
     | Cursor | `cursor` | 부분. 대화는 저장하지만 질문마다 자료를 붙이지 못한다 |
   - 지침 파일: `CLAUDE.md` 와 `AGENTS.md` 가 둘 다 없을 때만 묻는다. Claude Code 만 쓰면 추천은 `CLAUDE.md`, 다른 도구도 쓰면
     `AGENTS.md` 다. 하나가 있으면 그 파일에 쓴다. 둘 다 만들지 않는다. Codex 와 Gemini CLI 가 `CLAUDE.md` 를 읽도록 하는 설정은
     설치 스크립트가 깐다.
3. **미리 보인다.** 바뀔 파일 목록을 보이고 확인받는다. `<이 스킬 폴더>` 는 이 `SKILL.md` 가 있는 폴더다.

   ```bash
   python3 <이 스킬 폴더>/scripts/install.py <프로젝트> --dry-run --agent <도구> --name "<이름>" --finding-prefix <접두어> --instructions CLAUDE.md
   ```

   `warn ... outside the concept-to-spec block` 줄은 공통 절이 표시 밖에도 있다는 뜻이다. 예전에 손으로 복사한 사본이다. 옛 사본을
   지울지 소유자에게 묻는다. 묻지 않고 표시 밖의 글을 지우지 않는다. `warn node ...` 줄은 Node 22 이상이 없다는 뜻이다. 대화
   저장은 그대로 돌지만 검사 명령은 돌지 않으니 소유자에게 알린다. 종료 코드 3 은 지침 파일에 시작이나 끝 표시 하나만 남았다는
   뜻이다. 아무것도 쓰지 않았으니, 알려 준 줄을 소유자와 함께 고친 뒤 다시 돌린다. `warn cursor ...` 줄은 Cursor 가 받지 못하는
   기능을 알린다. 소유자에게 그대로 전한다.
4. **설치한다.** 같은 명령을 `--dry-run` 없이 돌린다.
5. **확인한다.** 둘 다 통과해야 한다.

   ```bash
   npm test
   ```

   ```bash
   npm run kb:gate
   ```

6. **턴을 끝낸다.** 검사 결과를 한두 줄로 말하고, 설치 설명이 곧 이어진다고 알린 뒤 턴을 끝낸다. 깐 것과 구조는 여기서 직접
   설명하지 않는다. 설명을 두 번 하게 된다.
   - 설치 스크립트는 설명을 `rag/state/setup-report.md` 에 남긴다. 턴이 끝나면 턴 끝 훅(Stop, AfterAgent, stop)이 그 설명을 한 번
     넘겨주고 파일을 지운다.
   - 설명을 받으면 그 안의 지시대로 소유자에게 전하고 `interview` 스킬로 인터뷰를 시작한다.
   - Codex 는 턴을 끝내기 전에 소유자에게 `/hooks` 에서 새 훅 세 개를 신뢰해 달라고 알린다. 신뢰하기 전에는 훅이 돌지 않는다.
   - 설명이 이어지지 않으면 이 세션에 훅이 아직 걸리지 않은 것이다. 소유자가 그 AI 도구를 다시 열면 첫 턴이 끝날 때 나온다.
   - 스킬이 새 판으로 바뀌면 이 스킬을 다시 돌린다. 공통 코드와 표시 안의 절만 바뀌고, 결정, 정책, 저장한 대화는 그대로다.

## 설치 스크립트가 하는 일

| 대상 | 처음 | 다시 돌릴 때 |
| --- | --- | --- |
| `rag/`, `tools/kb/` 코드 | 복사 | 새 판으로 덮는다. `rag/raw` 같은 저장한 대화는 건드리지 않는다 |
| `docs/`, `project.config.json` | 없을 때만 복사 | 그대로 둔다 |
| 고른 도구의 훅 파일 | 훅을 더한다 (Claude Code `.claude/settings.json`, Codex `.codex/hooks.json`, Gemini CLI `.gemini/settings.json`, Cursor `.cursor/hooks.json`) | 우리 훅만 새 판으로 바꾼다. 다른 설정과 훅은 그대로 둔다 |
| `.codex/config.toml`, `.gemini/settings.json` 의 `context.fileName` | 지침 파일이 그 도구의 기본 이름이 아니면 읽도록 한 줄을 더한다 | 이미 있으면 그대로 둔다 |
| `package.json` | 검사 명령을 더한다. 원래 `test` 가 있으면 뒤에 잇는다 | 이미 있으면 더하지 않는다 |
| `.gitignore` | 대화 저장분이 올라가지 않게 줄을 더한다 | 빠진 줄만 더한다 |
| `CLAUDE.md` 또는 `AGENTS.md` | 표시로 감싼 공통 절과 "이 프로젝트" 절을 더한다 | 표시 안만 새 판으로 바꾼다 |
| `rag/state/setup-report.md` | 깐 것, 구조, 다음 할 일(인터뷰)을 적어 둔다. 다음 턴 끝 훅이 한 번 넘겨주고 지운다 | "갱신"으로 적어 다시 남긴다. `--dry-run` 에서는 남기지 않는다 |

## 하지 않는 것

- 결정, 정책, 의도 문서, 저장한 대화를 지우거나 덮지 않는다.
- `CLAUDE.md` 와 `AGENTS.md` 를 둘 다 만들지 않는다.
- 표시 밖에 소유자가 쓴 지침을 묻지 않고 고치지 않는다.
- 스크립트 대신 손으로 파일을 복사하거나 합치지 않는다.
