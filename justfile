set positional-arguments

default:
    @just --list

# 클론 직후 한 번: 훅 설치, 언어 도구 설치
setup:
    pre-commit install
    mise install

# 커밋 전 검사 전체 실행
check:
    pre-commit run --all-files

# Python 타입 검사와 시험
check-python:
    uv run pyright && uv run pytest

# 변경을 브랜치로 커밋하고 PR을 열어, CI 통과 시 자동 병합
# 예: just ship "docs: 원칙 7개 초안"
ship msg:
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ -z "$(git status --porcelain)" ]]; then
        echo "커밋할 변경이 없습니다."
        exit 1
    fi
    git status --short
    read -r -p "위 변경을 모두 커밋할까요? [y/N] " ok
    [[ "$ok" == "y" ]] || exit 1
    branch="work/$(date +%Y%m%d-%H%M%S)"
    git switch -c "$branch"
    git add -A
    if ! git commit -m "$1"; then
        echo "훅이 파일을 고쳤다면 다시 담아 한 번 더 커밋합니다."
        git add -A
        git commit -m "$1"
    fi
    git push -u origin "$branch"
    gh pr create --fill
    gh pr merge --auto --squash --delete-branch
    git switch main

# Renovate를 지금 돌린다. 저장소를 주면 그 저장소만. 예: just renovate CleverAIFox/vault
renovate repo="":
    gh workflow run renovate.yml -f repo="$1"
    @echo "진행: gh run list --workflow renovate.yml --limit 1"

# 병합 뒤 main 최신화, 원격에서 지워진 로컬 브랜치 삭제
sync:
    #!/usr/bin/env bash
    set -euo pipefail
    git switch main
    git pull --ff-only
    git fetch --prune
    for b in $(git branch --format '%(refname:short) %(upstream:track)' | awk '$2 == "[gone]" {print $1}'); do
        git branch -D "$b"
    done

# 템플릿 새 버전 공개: 태그 + GitHub Release(자동 릴리스 노트)
# 번호 규칙은 README의 "버전" 섹션. 예: just release 0.2.0
release version:
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ ! "$1" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        echo "버전은 주.부.수 형식으로 적습니다. 예: 0.2.0"
        exit 1
    fi
    pending=$(gh pr list --state open --json headRefName --jq '[.[] | select(.headRefName | startswith("work/"))] | length')
    if [[ "$pending" != "0" ]]; then
        echo "병합 대기 중인 작업 PR이 있습니다. 병합된 뒤 다시 실행하세요."
        gh pr list --state open
        exit 1
    fi
    git switch main
    git pull --ff-only
    git fetch --tags
    if existing=$(git describe --exact-match --tags HEAD 2>/dev/null); then
        echo "지금 커밋에는 이미 $existing 태그가 있습니다. 새로 병합된 변경이 없습니다."
        exit 1
    fi
    gh release create "v$1" --target "$(git rev-parse HEAD)" --title "v$1" --generate-notes
    git fetch --tags
