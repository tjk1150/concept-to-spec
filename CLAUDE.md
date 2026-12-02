# concept-to-spec 저장소 지침

이 저장소는 concept-to-spec 스킬을 만들고 배포한다. 스킬을 쓰는 프로젝트가 아니다. 프로젝트에 깔리는 지침은
`skills/setup-concept-to-spec/templates/claude-block.md` 에 있다.

## 구성

| 자리 | 담는 것 |
| --- | --- |
| `skills/` | 배포하는 스킬. 설치(`setup-concept-to-spec`)와 단계 스킬(`interview`, `policy`, `spec-review`, `baseline`) |
| `skills/setup-concept-to-spec/assets/` | 프로젝트에 깔리는 코드(`rag/`, `tools/kb/`)와 기획 문서 틀(`docs/`, `project.config.json`) |
| `skills/setup-concept-to-spec/templates/` | 설치가 합치는 조각: 지침 절, 훅, `package.json` 명령, `.gitignore` 줄 |
| `skills/setup-concept-to-spec/scripts/install.py` | 설치와 갱신을 하는 스크립트. 시험은 `tests/test_install.py` |
| `.claude/skills/` | 이 저장소를 고칠 때만 쓰는 스킬(`skill-authoring`, `retrieval-eval`). 배포하지 않는다 |
| `.claude-plugin/` | 플러그인 설정과 이 저장소 자체의 마켓플레이스 |

## 지킬 것

- 배포하는 스킬은 `skills/<이름>/` 에 두고, `.claude-plugin/plugin.json` 의 `skills` 와 `README.md` 에 함께 적는다. 개발용 스킬은
  어느 쪽에도 적지 않는다.
- 스킬마다 `agents/openai.yaml` 을 둔다. 사람만 부르는 스킬은 `SKILL.md` 의 `disable-model-invocation: true` 와
  `policy.allow_implicit_invocation: false` 를 함께 둔다.
- 단계 스킬을 더하거나 이름을 바꾸면 `templates/claude-block.md` 의 단계 표도 고친다.
- 이 저장소는 공개 라이브러리다. 어느 파일에도 특정 프로젝트나 참고 대상의 이름, 세션 번호, 만든 사람의 이력을 넣지 않는다.
  설치가 사용자 프로젝트로 복사하는 문서(`assets/` 의 README 등)도 같다. `tests/test_public_text.py` 가 검사한다. 프로젝트마다
  다른 값은 `project.config.json` 에 둔다.
- 설치 스크립트를 고치면 시험부터 고친다. 프로젝트 데이터(`docs/` 의 내용, `rag/raw` 같은 저장한 대화)를 덮는 변경은 하지 않는다.
- 배포할 때 `package.json` 과 `.claude-plugin/plugin.json` 의 `version` 을 함께 올린다.

## 검사

```bash
npm test
```

```bash
npm run kb:gate
```

```bash
npm run plugin:validate
```
