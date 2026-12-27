set positional-arguments

default:
    @just --list

# 클론 직후 한 번: 훅 설치, 언어 도구 설치
setup:
    pre-commit install
    mise install

# 커밋 전 검사 전체 실행. 도구별 지침 파일은 git이 추적하지 않는 것까지 찾는다(가드 원본은 template/).
check:
    pre-commit run --all-files
    python3 template/.claude/hooks/guard.py --scan .

# Python 타입 검사와 시험
check-python:
    uv run pyright && uv run pytest

# 변경을 브랜치로 커밋하고 PR을 열어 자동 병합을 켠 뒤, 필수 검사와 병합을 기다려 just sync
# 근거를 두 번째 인자로 주거나 물음에 답한다. 본문을 더 쓰려면 SHIP_BODY_FILE=<파일>.
# 예: just ship "docs: 원칙 7개 초안" "CleverAIFox/vault#38"
ship msg evidence="":
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ -z "$(git status --porcelain)" ]]; then
        echo "커밋할 변경이 없습니다."
        exit 1
    fi
    git status --short
    read -r -p "위 변경을 모두 커밋할까요? [y/N] " ok
    [[ "$ok" == "y" ]] || exit 1
    evidence="$2"
    if [[ -z "$evidence" ]]; then
        read -r -p "근거(출처·링크. 없으면 '없음: 이유'): " evidence
    fi
    # PR 본문: SHIP_BODY_FILE(무엇·왜·갱신 시 영향 등, 선택) + 근거 칸 + 없으면 물어 채운 칸. CI와 같은 규칙으로 먼저 검사한다.
    body="$(mktemp)"
    trap 'rm -f "$body"' EXIT
    if [[ -n "${SHIP_BODY_FILE:-}" ]]; then
        cat "$SHIP_BODY_FILE" > "$body"
        printf '\n\n' >> "$body"
    fi
    printf '## 근거\n\n%s\n' "$evidence" >> "$body"
    # 계기가 된 실패 칸(aind#120)이 본문 파일에 없으면 묻는다.
    if ! grep -q '^## 계기가 된 실패' "$body"; then
        read -r -p "계기가 된 실패(vault 노트 링크, vault 이슈 번호. 아니면 '없음: 까닭'): " cause
        printf '\n## 계기가 된 실패\n\n%s\n' "$cause" >> "$body"
    fi
    # 합의에 없던 것 칸(aind#112)이 본문 파일에 없으면 묻는다.
    if ! grep -q '^## 합의에 없던 것' "$body"; then
        read -r -p "합의에 없던 것(스스로 정한 것. 없으면 '없음'): " unagreed
        printf '\n## 합의에 없던 것\n\n%s\n' "$unagreed" >> "$body"
    fi
    python3 template/scripts/pr_evidence.py < "$body"
    branch="work/$(date +%Y%m%d-%H%M%S)"
    git switch -c "$branch"
    git add -A
    if ! git commit -m "$1"; then
        echo "훅이 파일을 고쳤다면 다시 담아 한 번 더 커밋합니다."
        git add -A
        git commit -m "$1"
    fi
    git push -u origin "$branch"
    gh pr create --title "$1" --body-file "$body"
    gh pr merge --auto --squash --delete-branch
    echo "필수 검사와 병합을 기다립니다(최대 30분). 기다리지 않으려면 Ctrl-C, 나중에 just sync."
    deadline=$(( $(date +%s) + 1800 ))
    while :; do
        state=$(gh pr view "$branch" --json state --jq .state)
        if [[ "$state" == "MERGED" ]]; then
            echo "병합됨."
            break
        fi
        if [[ "$state" != "OPEN" ]]; then
            echo "PR이 병합되지 않고 닫혔습니다. gh pr view $branch 로 확인하세요."
            exit 1
        fi
        # 검사가 아직 등록되지 않았으면 gh가 오류를 내므로 실패 0개로 본다.
        failed=$(gh pr checks "$branch" --required --json bucket --jq '[.[] | select(.bucket == "fail" or .bucket == "cancel")] | length' 2>/dev/null || true)
        if [[ -n "$failed" && "$failed" != "0" ]]; then
            echo "필수 검사가 실패했습니다. 이 브랜치($branch)에서 고쳐 커밋하고 git push 하면 다시 검사합니다."
            gh pr checks "$branch" --required || true
            exit 1
        fi
        if (( $(date +%s) > deadline )); then
            echo "30분 안에 병합되지 않았습니다. 병합되면 just sync를 실행하세요."
            exit 1
        fi
        sleep 15
    done
    just sync

# Renovate를 지금 돌린다. 저장소를 주면 그 저장소만. 예: just renovate CleverAIFox/vault
renovate repo="":
    gh workflow run renovate.yml -f repo="$1"
    @echo "진행: gh run list --workflow renovate.yml --limit 1"

# aind와 하위 저장소(repos.txt)의 열린 PR, main의 실패한 검사, proposed ADR, 라벨 "사람" 이슈,
# 마지막 릴리스 뒤 PR의 「합의에 없던 것」을 표 하나로. 읽기만 한다.
status:
    python3 scripts/status.py

# 릴리스 전 점검: 합의에 없던 것, 안 쓰는 스크립트, 크기 변화를 한 번에 보여 준다. 막지 않는다.
# 고칠 것이 있을 때만 고치고 다시 돌린다. just release가 먼저 부른다.
release-check:
    python3 scripts/release_check.py

# aind가 받은 일(template/scripts/inbox.py). 하위 저장소의 just inbox와 같다. 읽기만 한다.
inbox:
    python3 template/scripts/inbox.py

# 마일스톤(버전)을 만든다. 이미 있으면 그대로 둔다. 이슈 배정은 gh issue edit <번호> --milestone <버전>
# 예: just milestone 0.8.0 "비밀값과 환경 재현"
milestone version desc="":
    #!/usr/bin/env bash
    set -euo pipefail
    if gh api 'repos/{owner}/{repo}/milestones?state=all' --paginate --jq '.[].title' | grep -qxF "$1"; then
        echo "마일스톤 $1 이 이미 있습니다."
    else
        gh api -X POST 'repos/{owner}/{repo}/milestones' -f title="$1" -f description="$2" --jq '"마일스톤 \(.title) 을 만들었습니다: \(.html_url)"'
    fi

# 새 저장소 웜스타트: 생성 → 첫 커밋·GitHub 저장소 → setup → 설정(룰셋·라벨) → AIND-Bot 추가 → Renovate 첫 실행과 대상 확인
# 빈 폴더(또는 없는 폴더)에서 한 번에 끝난다. 뒤에 copier 인자를 더할 수 있다. 비밀값 주입은 0.8.0(#34)에서 더한다.
# 예: just new maat2 ~/dev/maat2
# 예: just new notes ~/dev/notes --data kind=knowledge
new name dir *copier_args:
    #!/usr/bin/env bash
    set -euo pipefail
    name="$1"; dir="$2"; shift 2
    if [[ -e "$dir" && -n "$(ls -A "$dir")" ]]; then
        echo "폴더가 비어 있지 않습니다: $dir"
        exit 1
    fi
    owner=$(gh api user --jq .login)
    repo="$owner/$name"
    if gh repo view "$repo" >/dev/null 2>&1; then
        echo "GitHub에 이미 $repo 가 있습니다."
        exit 1
    fi
    # 줄임 주소(gh:)로 만들면 Renovate가 새 버전 태그를 찾지 못한다(README).
    src="${AIND_TEMPLATE:-https://github.com/CleverAIFox/aind.git}"
    echo "1/6 템플릿으로 생성: $src → $dir"
    uvx copier copy "$src" "$dir" --data project_name="$name" --data owner="$owner" "$@"
    cd "$dir"
    dir=$(pwd)
    echo "2/6 첫 커밋과 GitHub 저장소($repo, 공개)"
    git init -q -b main
    git add -A
    git commit -q -m "chore: aind 템플릿으로 생성"
    gh repo create "$repo" --public --source . --push
    # 만든 뒤 바로 목록에 넣는다(뒤 단계가 실패해도 남는다). 같은 이름이 있으면 넣지 않는다.
    python3 "{{justfile_directory()}}/scripts/repos.py" add "$repo" "$dir"
    echo "3/6 just setup"
    just setup
    echo "4/6 GitHub 설정(병합 방식, 보안, 라벨, 룰셋)"
    bash scripts/github-settings.sh
    echo "5/6 AIND-Bot: 열린 화면에서 이 저장소($repo)를 추가하세요."
    read -r -p "추가했으면 엔터: " _
    echo "6/6 Renovate 첫 실행"
    since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    gh workflow run renovate.yml -R CleverAIFox/aind -f repo="$repo"
    run=""
    for _ in $(seq 1 40); do
        run=$(gh run list -R CleverAIFox/aind --workflow renovate.yml --event workflow_dispatch --limit 5 --json databaseId,createdAt --jq "[.[] | select(.createdAt >= \"$since\")][0].databaseId // empty")
        [[ -n "$run" ]] && break
        sleep 3
    done
    if [[ -z "$run" ]]; then
        echo "Renovate 실행을 2분 안에 찾지 못했습니다. gh run list -R CleverAIFox/aind --workflow renovate.yml"
        exit 1
    fi
    gh run watch "$run" -R CleverAIFox/aind --exit-status
    # Renovate가 이 저장소를 대상으로 삼았으면 대시보드 이슈가 생긴다.
    found=$(gh issue list -R "$repo" --search "Dependency Dashboard in:title" --json number --jq length)
    if [[ "$found" == "0" ]]; then
        echo "Renovate가 $repo 를 보지 못했습니다. AIND-Bot 설치 화면에서 저장소가 추가됐는지 확인하고 just renovate $repo"
        exit 1
    fi
    echo "웜스타트 완료: $repo ($dir)"

# 병합 뒤 main 최신화, 원격에서 지워진 로컬 브랜치 삭제, 끝난 원격 작업 브랜치 삭제, just clean
# 원격은 work/*·renovate/* 중 PR이 병합·닫혔고 끝 커밋이 그 PR과 같은 것만 지운다. 먼저 보기만: python3 template/scripts/prune_branches.py --dry-run
sync:
    #!/usr/bin/env bash
    set -euo pipefail
    git switch main
    git pull --ff-only
    git fetch --prune
    for b in $(git branch --format '%(refname:short) %(upstream:track)' | awk '$2 == "[gone]" {print $1}'); do
        git branch -D "$b"
    done
    python3 template/scripts/prune_branches.py
    just clean

# git이 무시하는 파일 정리: .tmp/는 묻지 않고 지우고, 규칙(.clean-rules)에 없는 것은 묻는다
# 먼저 보기만: just clean --dry-run
clean *args:
    python3 template/scripts/clean.py "$@"

# 에이전트 App(CleverFox-Agent)의 비공개 키를 키체인에 넣고, 다시 읽어 맞으면 키 파일을 지운다(ADR-0017).
# 키 값은 화면과 명령줄에 나오지 않는다. 예: just agent-key ~/Downloads/cleverfox-agent.2026-12-27.private-key.pem
agent-key path:
    python3 scripts/agent_token.py store "$1"

# 키체인의 키로 CleverFox-Agent 설치 토큰을 만들 수 있는지 본다(값은 안 보임)
agent-check:
    python3 scripts/agent_token.py check

# 명령 하나를 CleverFox-Agent의 한 시간짜리 설치 토큰(GH_TOKEN)으로 돌린다. 예: just agent gh pr list
agent *cmd:
    python3 scripts/agent_token.py run "$@"

# AIND-Bot 비공개 키를 aind의 main 전용 environment(aind-bot) 비밀 AIND_BOT_PRIVATE_KEY에 넣고 키 파일을 지운다(ADR-0017)
# 키 파일 확인 → 비밀 넣기 성공 → 그다음에만 삭제. 경로가 틀리면 지우기 전에 멈춘다.
# 예: just bot-key ~/Downloads/aind-bot.2026-12-23.private-key.pem
bot-key path:
    test -f "$1" && grep -q 'BEGIN .*PRIVATE KEY' "$1" && gh secret set AIND_BOT_PRIVATE_KEY --env aind-bot < "$1" && rm "$1" && echo "비밀을 넣고 키 파일을 지웠습니다: $1"

# 템플릿 새 버전 공개: 열린 작업 PR의 필수 검사와 병합을 기다린 뒤 하위 저장소 갱신 예행연습 → 태그 + GitHub Release
# → Renovate 실행 지켜보기 → 하위 저장소 갱신 PR 병합 대기 → 로컬 just sync → 결과표 하나(ADR-0010).
# 예행연습이 어긋나면(충돌, 닫힌 PR의 renovate 브랜치 등) 태그를 붙이지 않는다. 저장소 목록은 repos.txt.
# 번호 규칙은 README의 "버전" 섹션. 예: just release 0.2.0
release version:
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ ! "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        echo "버전은 주.부.수 형식으로 적습니다. 예: 0.2.0"
        exit 1
    fi
    # 릴리스 전 점검(보여 주기만 한다). 고칠 것이 있으면 Ctrl-C로 멈추고 고친 뒤 다시 실행한다.
    python3 scripts/release_check.py || true
    pending=$(gh pr list --state open --json number,headRefName --jq '.[] | select(.headRefName | startswith("work/")) | .number')
    for n in $pending; do
        echo "PR #$n: 필수 검사와 병합을 기다립니다."
        deadline=$(( $(date +%s) + 1800 ))
        while :; do
            read -r state auto < <(gh pr view "$n" --json state,autoMergeRequest --jq '"\(.state) \(.autoMergeRequest != null)"')
            if [[ "$state" == "MERGED" ]]; then
                echo "PR #$n: 병합됨."
                break
            fi
            if [[ "$state" != "OPEN" ]]; then
                echo "PR #$n 이 병합되지 않고 닫혔습니다. 확인한 뒤 다시 실행하세요."
                exit 1
            fi
            # 검사가 아직 등록되지 않았으면 gh가 오류를 내므로 실패 0개로 본다.
            failed=$(gh pr checks "$n" --required --json bucket --jq '[.[] | select(.bucket == "fail" or .bucket == "cancel")] | length' 2>/dev/null || true)
            if [[ -n "$failed" && "$failed" != "0" ]]; then
                echo "PR #$n 의 필수 검사가 실패했습니다."
                gh pr checks "$n" --required || true
                exit 1
            fi
            if [[ "$auto" != "true" ]]; then
                echo "PR #$n 에 자동 병합이 켜져 있지 않습니다. 병합할지 정한 뒤 다시 실행하세요."
                exit 1
            fi
            if (( $(date +%s) > deadline )); then
                echo "PR #$n 이 30분 안에 병합되지 않았습니다. gh pr view $n 으로 확인하세요."
                exit 1
            fi
            sleep 15
        done
    done
    git switch main
    git pull --ff-only
    git fetch --tags
    if existing=$(git describe --exact-match --tags HEAD 2>/dev/null); then
        echo "지금 커밋에는 이미 $existing 태그가 있습니다. 새로 병합된 변경이 없습니다."
        exit 1
    fi
    python3 scripts/release_relay.py rehearse
    sha=$(git rev-parse HEAD)
    gh release create "v$1" --target "$sha" --title "v$1" --generate-notes
    git fetch --tags
    # Renovate는 main에서 수동 실행으로 부른다(AIND-Bot 키가 main 전용 environment에 있다, ADR-0017).
    # 부른 뒤의 수동 실행 가운데 main 커밋이 태그와 같은 것을 이번 실행으로 본다.
    since=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    gh workflow run renovate.yml --ref main
    run=""
    for _ in $(seq 1 40); do
        run=$(gh run list --workflow renovate.yml --event workflow_dispatch --limit 10 --json databaseId,headSha,createdAt --jq "[.[] | select(.headSha == \"$sha\" and .createdAt >= \"$since\")][0].databaseId // empty")
        [[ -n "$run" ]] && break
        sleep 3
    done
    if [[ -z "$run" ]]; then
        echo "v$1 릴리스 뒤 부른 Renovate 실행을 2분 안에 찾지 못했습니다. gh run list --workflow renovate.yml 로 확인하세요."
        exit 1
    fi
    echo "Renovate 실행 $run 을 지켜봅니다."
    if ! gh run watch "$run" --exit-status > /dev/null; then
        echo "Renovate 실행 $run 이 실패했습니다. gh run view $run --log-failed"
        exit 1
    fi
    python3 scripts/release_relay.py follow "$1"
