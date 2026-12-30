<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/logo/aind-dark.svg">
  <img src="brand/logo/aind-light.svg" alt="쌓인 층을 품은 여우, aind 로고" width="160">
</picture>

# aind

저장소 생성·갱신용 AIND 플랫폼 템플릿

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

Renovate는 Mend 앱이 아니라 이 저장소의 `renovate` 워크플로가 직접 돌린다(아래 "Renovate 실행"). 각 저장소를 그 워크플로가 쓰는 GitHub App에 추가해야 템플릿 갱신과 의존성 갱신 PR이 열린다.

## 사용법

### 새 저장소 만들기

만들기 전에 이 저장소가 어디서 어떻게 돌지(정적, 서버리스, 로컬 앱)를 [배포 모양 고르기](docs/guides/deploy.md)의 세 질문으로 고른다.

aind 저장소에서 `just new <이름> <폴더>`가 아래 단계를 한 번에 한다: 생성, 첫 커밋과 GitHub 저장소(공개), `repos.txt`에 추가(같은 이름이 있으면 넣지 않음, 바뀐 `repos.txt`는 `just ship`으로 올림), `just setup`, 설정 스크립트, AIND-Bot에 저장소 추가(화면에서 한 번 누름), Renovate 첫 실행, Renovate가 새 저장소를 봤는지(대시보드 이슈) 확인. 예: `just new maat ~/dev/maat`. 손으로 할 때는 아래와 같다.

템플릿 주소는 `gh:` 줄임 주소가 아니라 전체 https 주소로 적는다. 생성 시 주소가 `.copier-answers.yml`에 기록되는데, Renovate는 줄임 주소로는 새 버전 태그를 찾지 못한다.

```sh
uvx copier copy https://github.com/CleverAIFox/aind.git maat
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

언어 폴더가 최상위가 아니면 그 폴더에 템플릿이 관리하는 `.gitignore`(`__pycache__/`, `node_modules/` 등)가 생긴다. 최상위 `.gitignore`는 프로젝트 소유라 나중에 켠 언어 층의 무시 규칙이 들어가지 않기 때문이다.

### 템플릿 갱신 받기

Renovate가 갱신 PR을 연다. 일정을 두지 않아 감지되면 바로 열리고, 필수 검사를 통과하면 Renovate의 다음 실행이 병합한다. GitHub 자동 병합을 쓰지 않는 것(`platformAutomerge: false`)은 승인 구역을 고치는 템플릿 갱신을 AIND-Bot이 룰셋 우회로 합치기 위해서다(ADR-0017). 외부 의존성은 공개 3일 뒤에 받고(`minimumReleaseAge`), 주 버전이 아닌 갱신은 PR 하나로 묶는다. aind 템플릿 갱신과 우리 액션(CleverAIFox)은 기다리지 않고, 템플릿 갱신은 묶지 않는다. 템플릿 충돌로 `.rej` 파일이 남으면 CI가 막는다. 릴리스하면 바로 Renovate가 돈다(아래 "Renovate 실행"). 손으로 받으려면 저장소에서 `uvx copier update`를 실행한다. 갱신으로 `.github/ruleset.json`이 바뀌었으면 병합 뒤 `bash scripts/github-settings.sh`를 다시 돌린다.

### Renovate 실행

Mend 무료 앱은 큐가 느려(무료는 동시 작업 1개, 정기 확인 약 4시간 주기) 릴리스 뒤 몇 분씩 기다린다. 그래서 `.github/workflows/renovate.yml`이 Renovate를 GitHub Actions에서 직접 돌린다.

- **릴리스:** `just release`가 릴리스를 만든 뒤 main에서 바로 부른다. 보통 몇 분 안에 하위 저장소에 갱신 PR이 열리고 필수 검사 뒤 자동 병합된다. 릴리스 이벤트로 돌리지 않는 것은 그 실행이 태그에서 돌아 main 전용 키를 읽지 못하기 때문이다.
- **대시보드:** aind의 Dependency Dashboard 체크박스를 누르면(사람의 이슈 편집) aind만 바로 돈다. Renovate 자신의 편집은 거른다.
- **수동:** 하위 저장소의 대시보드 체크박스를 눌렀거나 지금 돌리고 싶으면 `just renovate`(하위 저장소에서 실행하면 그 저장소만, aind에서는 `just renovate owner/name` 또는 전부).
- **정기:** 매일 07:00과 08:00(KST). 07:00이 놓친 것을 받아 PR을 열고, 08:00이 검사를 통과한 PR을 합친다.
- **하트비트:** `renovate-heartbeat.yml`이 6시간마다 마지막 성공 실행을 본다. 36시간을 넘었거나 renovate 워크플로가 꺼져 있으면(공개 저장소 60일 비활성 포함) 실패해 알림이 간다.

대상은 GitHub App이 설치된 저장소 전부이고(aind 자신 포함), `renovate.json`이 없는 저장소는 건너뛴다. 커밋은 GitHub API로 만들어 App 이름으로 서명된다.

처음 한 번 설정:

1. GitHub App(이름 AIND-Bot)을 만든다(Settings → Developer settings → GitHub Apps). 웹훅은 끈다. Repository 권한: Administration 읽기, Checks 읽기·쓰기, Commit statuses 읽기·쓰기, Contents 읽기·쓰기, Dependabot alerts 읽기, Issues 읽기·쓰기, Pull requests 읽기·쓰기, Workflows 읽기·쓰기(Metadata는 자동으로 읽기).
2. App을 aind와 하위 저장소(vault, maat 등)에 설치한다. 새 프로젝트를 만들면 `scripts/github-settings.sh`가 이 설치 화면을 연다.
3. aind 저장소에 Client ID를 변수 `AIND_BOT_CLIENT_ID`로 넣는다. 내려받은 비공개 키는 `just bot-key <키 파일 경로>`로 environment `aind-bot`의 비밀 `AIND_BOT_PRIVATE_KEY`에 넣는다. 이 environment는 `scripts/github-settings.sh`가 만들고 main에서 도는 실행만 들인다(브랜치에 올린 워크플로는 키를 읽지 못한다, ADR-0017). 키 파일을 확인하고 비밀 넣기가 성공한 뒤에만 키 파일을 지우므로, 경로가 틀리면 아무것도 지우지 않고 멈춘다. 실행마다 1시간짜리 설치 토큰을 새로 받는다.
4. Mend Renovate 앱은 제거한다. Renovate 둘이 같은 저장소를 건드리면 서로 충돌한다.

승인 구역 룰셋(ADR-0017): `review`(코드 소유자 검토, AIND-Bot은 PR로 우회)와 `renovate-branches`(`renovate/**` 브랜치는 AIND-Bot만 갱신)는 `.github/rulesets/`에 있다. 사용자가 자기 터미널에서 저장소 하나씩 켠다. 순서와 확인, 되돌리기는 #112에 있다.

| 명령 | 하는 일 |
| --- | --- |
| `python3 scripts/rulesets.py show dotfiles` | 지금 룰셋 보기 |
| `python3 scripts/rulesets.py apply dotfiles renovate-branches` | 켜고 확인 |
| `python3 scripts/rulesets.py check dotfiles review` | 확인만 |
| `python3 scripts/rulesets.py off dotfiles review` | 지우지 않고 끄기(`on`으로 다시 켠다) |

## 구조

| 경로 | 내용 |
| --- | --- |
| `copier.yml` | 생성 시 묻는 질문 |
| `template/` | 생성되는 파일. 질문 답에 따라 켜지고 꺼진다 |
| `licenses/` | 템플릿이 불러 쓰는 라이선스 원문 |
| `brand/` | 여우 브랜드: 토큰(`tokens.json` 원본, `tokens.css` 생성물), 로고, 아이콘. 라이선스가 따로다(`brand/LICENSE`) |
| `tests/` | 조합별 생성 시험 |
| `repos.txt` | 하위 저장소 목록(GitHub 이름과 로컬 경로). `just new`가 더하고, `just release`와 `just status`가 읽는다 |
| `scripts/` | aind 자신만 쓰는 스크립트(릴리스 이어 달리기 등). 템플릿이 퍼뜨리는 스크립트는 `template/scripts/` |

### 층

| 층 | 켜지는 조건 | 더하는 것 |
| --- | --- | --- |
| 공통 | 항상 | 위생 훅, gitleaks, 커밋 메시지 검사, 도구별 지침 파일 금지(훅·CI, `just check`는 추적 안 된 파일까지), Claude Code 금지 명령 차단(`.claude/settings.json` deny 목록 + PreToolUse 훅), CI(check, pr-title), main 룰셋, 이슈·PR 양식, 저장소 설정 스크립트, Renovate, 커밋·README 규칙, 비밀값 목록(`secrets.txt`, 값 없음)과 키체인 주입(`just secret`), `.env` 비밀값 차단(ADR-0014), 임시 폴더 도구(`scripts/scratch.py`: 일마다 새 `.tmp/` 하위 폴더, `flock`, 끝나면 지움, `just clean`은 잠긴 폴더를 건너뜀, ADR-0022), 캐시·Finder 파일 추적 금지 훅(`no-cache-or-finder-files`) |
| 지식 | `kind=knowledge` | CC BY 4.0, Obsidian 기기별 상태 제외·공유 설정 추적(템플릿 소유 `.obsidian/.gitignore`), 노트 검사기(`schema.yaml` 기준, ADR-0011의 다섯 종류: 머리 정보·제목·링크·이름 중복·용어. 훅·CI는 바뀐 노트의 머리 정보만 막고, 하루 한 번 `notes-daily` 워크플로가 링크·이름 중복·용어를 이슈 하나로 알린다. 링크 검사에 드는 출처 낡음은 따로 도는 `notes-sources`가 하루 5개씩 arXiv·DOI의 새 판과 철회, 웹 문서 수정일을 확인 날짜와 비교해 이슈 하나로 알리고, 노트는 고치지 않는다), `just note <유형> <제목>`(새 노트 뼈대와 쓸 때 검사) |
| 코드 | `kind=code` | MIT, 버그·기능·조사 이슈 양식, 의존성 검토(취약점·GPL 계열 차단), CodeQL, ADR 양식과 기준, 문서 주석 규칙, C4 그림(`docs/c4/*.c4`, LikeC4)을 CI에서 그려 GitHub Pages에 올리는 워크플로(ADR-0015) |
| Python | `python` 선택 | ruff(훅), pyright·pytest(CI), ruff·pyright 설정 |
| Java | `java` 선택 | Spotless·Error Prone·시험(CI, Gradle) |
| Node | `node` 선택 | Biome(훅·CI), tsc·시험(CI). 화면 기본: 여우 테마(`src/fox-theme.css`, brand에서 생성), 글자 대비 훅(`scripts/theme_contrast.py`), `just ui-init`(shadcn/ui 공식 CLI, Base UI·Luma, Pretendard, ADR-0020) |
| 밖에 쓰고 지우기 | `external_writes=true`(기본 끔, `kind=code`) | 저장소 밖에 쓰고 지우는 일이 꺼져도 맞게 끝나게(aind#182, ADR-0022): 안내 `docs/guides/external-writes.md`(원인 넷, 저장·복구 규칙 넷, 설계할 때 채우는 표), 강제 종료 시험 틀 `scripts/crash_test.py`(지점마다 죽이고 다시 켜 기준 결과와 견줌, 비워지는 폴더를 지운 경우도 봄), `just check-crash`와 CI `crash.yml`(`tests/crash/`의 시나리오) |
| 데이터 모델 | `data_model=true`(기본 끔, `kind=code`) | 표를 만들기 전에 모델을 쓰고 승인받는 순서(ADR-0021): 안내 `docs/guides/data-model.md`(개념 → 논리 → 물리 → 사용자 승인 → 마이그레이션 → 코드, 표마다 네 물음), 양식 `docs/db/model.md`(갱신 때 덮지 않음), 훅 `db-model`(`scripts/db_model.py`, sqlglot). 모델 없는 마이그레이션, 표·컬럼·기본 키·외래 키 불일치, 기본 키 없는 표, 빈 「한 행은」, 읽지 못한 SQL을 막는다. SQLite·PostgreSQL·오라클에서 시험했다 |
| 인증 | `auth=true`(기본 끔, `kind=code`, java·node 층 필요) | 인증 스타터 첫 판(aind#78, ADR-0012): Spring Boot BFF(구글·카카오 로그인, (제공자, 번호)로 계정 구분, DB 허용 목록과 `just auth allow\|deny\|list`, Redis 세션 30분·8시간, 로그아웃 무효화, 세션 쿠키 HttpOnly·Secure·SameSite=Lax, state·PKCE, 로그인 기록, 약관 판·동의 기록, 서버 간 ES256 JWT 5분), 로그인·약관 카드 화면(`src/auth/`, 제공자 규정의 버튼), Testcontainers 시험(CI는 서비스 컨테이너), 안내 `docs/guides/auth.md` |
| 판정 | `judge=true`(기본 끔) | LLM 판정 틀(ADR-0018, ADR-0019): 판정 설계 묶음(`judge/tasks/<과제>/`), 러너 `scripts/judge.py`와 `just judge check\|exam\|run`. 판정자는 하나, 바깥 정답 시험(연습·잠근 최종·비교 대상 둘·미리 정한 기준)에 통과해야 판정한다. 인용 검증, 입력 지문 캐시, 호출 상한, PROV 기록. 예시 과제는 가짜 판정자로 돈다 |

### 파일 소유

| 소유 | 파일 | 갱신 시 |
| --- | --- | --- |
| 프로젝트 | README.md, PROJECT.md, .gitignore, .claude/human-only.txt, .claude/outside-allow.txt, schema.yaml(지식) | 처음 한 번만 생성하고 덮어쓰지 않음 |
| 템플릿 | 그 밖의 모든 파일(AGENTS.md 포함) | 템플릿 갱신이 반영됨 |

에이전트 규칙은 둘로 나뉜다. 모든 저장소에 공통인 규칙은 템플릿 소유 `AGENTS.md`에, 그 저장소만의 맥락(목적, 용어, 폴더, 추가 규칙)은 프로젝트 소유 `PROJECT.md`에 둔다. 그래서 템플릿 갱신이 공통 규칙은 바꾸고 프로젝트 맥락은 덮지 않는다. 결정 근거는 [ADR-0001](docs/adr/0001-에이전트-규칙-소유-분리.md).

레시피도 같은 식으로 나뉜다. 공통 레시피는 템플릿 소유 `justfile`에, 그 저장소만의 레시피는 프로젝트가 만드는 `project.just`에 둔다. 템플릿은 `project.just`를 만들지 않고, `justfile` 끝의 `import? 'project.just'`가 파일이 있을 때만 읽는다. 공통 레시피와 같은 이름은 쓰지 않는다(just가 오류를 낸다).

## 버전

태그 하나가 템플릿 버전 하나다. 태그를 붙이면 Renovate가 이 템플릿을 쓰는 모든 저장소에 갱신 PR을 연다. 그래서 다른 저장소에 퍼뜨릴 변경이 모였을 때만 태그를 붙인다. 번호는 [SemVer](https://semver.org/lang/ko/)를 따른다.

| 올리는 자리 | 언제 | 예 |
| --- | --- | --- |
| 주(MAJOR) | 받는 저장소가 손으로 할 일이 생기는 변경 | 질문 이름 변경, 파일 위치 이동, 필수 검사 추가(룰셋 재적용 필요) |
| 부(MINOR) | 받으면 그대로 들어가는 기능 추가 | 새 훅, 설정 스크립트 단계 추가 |
| 수(PATCH) | 동작은 같고 고치기만 | 문구 수정, 버그 수정 |

0.x 동안은 안정 전이라, 주 번호를 올릴 변경도 부 번호로 올린다. 1.0.0은 볼트와 마아트에 적용해 검증한 뒤에 낸다.

태그 규칙은 [ADR-0025](docs/adr/0025-버전-태그-규칙.md)다. 태그는 `v주.부.수`, 시험판은 `v주.부.수-rc.번호`다. `just release`는 설명 있는 태그를 만들고 설명을 변경 목록으로 채운다. 같은 번호가 이미 있으면 멈춘다. 붙인 태그는 옮기거나 지우지 않고, 틀리면 다음 번호를 쓴다. 시험판은 GitHub에 시험판으로만 내고 하위 저장소에 퍼뜨리지 않는다. 다섯 저장소는 GitHub의 변경 불가 릴리스를 켜 두었다.

`just status`는 aind와 `repos.txt`의 하위 저장소마다 열린 PR(작성자, 자동 병합, 검사), main의 실패한 검사(워크플로마다 마지막 실행), `status: proposed` ADR, 라벨 "사람"이 붙은 열린 이슈를 표 하나로 보여 준다. 읽기만 하고, 못 읽은 칸에는 "못 읽음: 이유"를 적는다.

`just inbox`는 aind가 받은 일을 처리할 순서대로 보여 준다. 하위 저장소에도 같은 레시피가 있다. 저장소 주인이 쓴 열린 이슈(라벨 "급함" 먼저, 그다음 오래된 것, 선행이 열린 것은 뒤로), 주인의 초안 PR, 받지 않은 aind 판, 라벨 "사람"이 붙은 이슈(따로)를 보여 준다. 「정리할 후보」에는 할 일 칸이 모두 찼거나, 닫겠다고 적은 PR이 병합됐거나, 선행이 모두 닫힌 열린 이슈를 보여 준다. 닫지는 않는다. 손으로 닫을 때는 `just close <번호>`를 쓴다.

`just proposals`는 일주일에 한 번 돌리는 개선 제안함이다(#115). aind와 하위 저장소의 기록에서 세 번 넘게 되풀이된 실수를 찾는다. 다시 열린 이슈, 실패한 검사 단계, 같은 곳의 fix가 대상이다. 「안 쓰는 것」(`just unused`)과 함께, 많은 것부터 최대 3개를 보여 준다. `--post`일 때만 aind에 「[제안]」 이슈로 올린다. 그 밖에는 아무것도 바꾸지 않는다. 이미 막는 장치가 있는 실수(`scripts/prevented.json`)는 장치가 들어온 뒤에 다시 났을 때만 센다. fix PR은 범위가 아니라 원인(「계기가 된 실패」의 vault 실패 기록)이 같을 때만 묶는다. 「안 쓰는 것」에는 스크립트나 다른 버튼이 부르는 것, 생긴 지 60일이 안 된 것, 드물게 쓰는 것이 정상인 버튼(`scripts/unused_keep.txt`, 까닭과 함께)을 넣지 않는다. 대화 기록이 60일보다 짧으면 버튼과 훅은 제안하지 않는다(#177). 칸마다 상태가 없으면 닫지 않고, 닫은 뒤 실제 상태를 읽는다. 주인이 아닌 사람이 쓴 이슈, 초안 PR, 댓글은 제목과 개수만 「확인 필요」로 보여 준다. GitHub를 읽지 못하면 비었다고 하지 않고 오류로 끝난다(ADR-0016).

`just release <버전>`이 태그와 GitHub Release를 함께 만든다. 열린 작업 PR(`work/` 브랜치)이 있으면 필수 검사와 자동 병합을 기다린 뒤 태그를 붙이고, 검사가 실패하거나 자동 병합이 꺼져 있거나 PR이 닫히면 태그 없이 멈춘다. 태그를 붙이기 전에 `repos.txt`의 하위 저장소를 임시 폴더에 클론해 갱신 예행연습을 하고(충돌 표시, `.rej`, 사라진 레시피, pre-commit, 닫힌 PR의 `renovate/*` 브랜치), 하나라도 어긋나면 태그 없이 멈춘다. 릴리스 뒤에는 그 릴리스로 시작된 Renovate 실행을 지켜보고, 하위 저장소마다 갱신 PR 병합을 기다린 뒤 로컬 폴더에서 `just sync`까지 하고 결과표 하나를 낸다. 커밋하지 않은 파일이 있는 저장소는 sync하지 않고 표에 적는다. 템플릿이 만드는 워크플로의 고정 버전은 aind만 올린다. 하위 저장소의 Renovate는 그 파일들을 건드리지 않는다([ADR-0026](docs/adr/0026-템플릿-워크플로의-고정-버전은-aind만-올린다.md)). 그 액션에 보안 경보가 나오면 aind가 곧바로 수정판을 낸다. 릴리스 노트는 지난 버전 이후 병합된 PR 제목으로 자동 작성되므로, 버전별 변경은 [Releases](https://github.com/CleverAIFox/aind/releases)에서 본다.

## 기여

규칙은 [AGENTS.md](AGENTS.md)에 있다. 템플릿을 바꾸면 `tests/`도 함께 바꾼다.

```sh
uv sync
uv run pytest
```

## 라이선스

[MIT](LICENSE). 예외: `brand/`의 로고와 캐릭터(`logo/`, `icon/`, `glyphs.py`, `build.py`)는 MIT에서 제외하고 모든 권리를 보유한다. `brand/tokens.json`과 `brand/tokens.css`는 MIT다. [NOTICE](NOTICE), [brand/LICENSE](brand/LICENSE).
