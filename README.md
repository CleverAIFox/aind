# aind

AIND 플랫폼 저장소 템플릿. 새 저장소를 검증된 설정으로 시작하고, 플랫폼이 바뀌면 모든 저장소가 따라오게 한다.

## 배경

프로젝트를 할 때마다 훅, CI, 룰셋, 양식을 손으로 복사하면 저장소마다 조금씩 달라지고 곧 낡는다. 이 저장소는 그 설정의 원본 하나다. [copier](https://copier.readthedocs.io/) 템플릿이라 처음 생성할 때뿐 아니라, 템플릿이 바뀐 뒤에도 각 저장소가 변경을 받아 갈 수 있다. Renovate가 새 버전 태그를 보고 각 저장소에 갱신 PR을 연다.

## 설치

| 도구 | 용도 |
| --- | --- |
| uv | copier 실행(`uvx copier`) |
| gh | 저장소 생성과 설정 |
| just | 저장소 명령 진입점 |
| pre-commit | 커밋 전 검사 |
| mise | 언어 도구 버전 관리(코드 저장소) |

각 저장소에 [Renovate](https://github.com/apps/renovate) GitHub 앱을 설치해야 템플릿 갱신과 의존성 갱신 PR이 자동으로 열린다.

## 사용법

### 새 저장소 만들기

```sh
uvx copier copy gh:CleverAIFox/aind maat
cd maat
git init -b main
git add -A
git commit -m "chore: aind 템플릿으로 저장소 생성"
gh repo create maat --public --source=. --push
bash scripts/github-settings.sh
just setup
```

### 언어 층 켜기

언어 층은 그 언어의 프로젝트 뼈대(uv init, Spring Initializr, create-next-app)를 먼저 만든 뒤 켠다. 매니페스트(pyproject.toml, build.gradle.kts, package.json)는 각 생태계의 공식 생성기가 만들고, 이 템플릿은 검사·CI·도구 버전만 더한다.

```sh
uvx copier update --defaults --vcs-ref=:current: --data 'languages=["python"]' --data python_dir=services/judge
bash scripts/github-settings.sh
```

설정 스크립트를 다시 돌려야 새 필수 검사(python 등)가 GitHub 룰셋에 반영된다.

### 템플릿 갱신 받기

Renovate가 갱신 PR을 연다. 손으로 받으려면 저장소에서 `uvx copier update`를 실행한다. 갱신으로 `.github/ruleset.json`이 바뀌었으면 병합 뒤 `bash scripts/github-settings.sh`를 다시 돌린다.

## 구조

| 경로 | 내용 |
| --- | --- |
| `copier.yml` | 생성 시 묻는 질문 |
| `template/` | 생성되는 파일. 질문 답에 따라 켜지고 꺼진다 |
| `licenses/` | 템플릿이 불러 쓰는 라이선스 원문 |
| `tests/` | 조합별 생성 시험 |

### 층

| 층 | 켜지는 조건 | 더하는 것 |
| --- | --- | --- |
| 공통 | 항상 | 위생 훅, gitleaks, 커밋 메시지 검사, CI(check, pr-title), main 룰셋, 이슈·PR 양식, 저장소 설정 스크립트, Renovate, 커밋·README 규칙 |
| 지식 | `kind=knowledge` | CC BY 4.0, Obsidian 설정 파일 제외 규칙 |
| 코드 | `kind=code` | MIT, 버그·기능·조사 이슈 양식, 의존성 검토(취약점·GPL 계열 차단), CodeQL, ADR 양식과 기준, 문서 주석 규칙 |
| Python | `python` 선택 | ruff(훅), pyright·pytest(CI), ruff·pyright 설정 |
| Java | `java` 선택 | Spotless·Error Prone·시험(CI, Gradle) |
| Node | `node` 선택 | Biome(훅·CI), tsc·시험(CI) |

### 파일 소유

| 소유 | 파일 | 갱신 시 |
| --- | --- | --- |
| 프로젝트 | README.md, AGENTS.md, .gitignore | 처음 한 번만 생성하고 덮어쓰지 않음 |
| 템플릿 | 그 밖의 모든 파일 | 템플릿 갱신이 반영됨 |

## 기여

규칙은 [AGENTS.md](AGENTS.md)에 있다. 템플릿을 바꾸면 `tests/`도 함께 바꾼다.

```sh
uv sync
uv run pytest
```

## 라이선스

[MIT](LICENSE)
