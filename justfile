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

# 템플릿 버전 태그를 붙여 공개. 각 저장소에 Renovate가 갱신 PR을 연다.
# 예: just release 1.0.0
release version:
    #!/usr/bin/env bash
    set -euo pipefail
    git switch main
    git pull --ff-only
    git tag -a "v$1" -m "v$1"
    git push origin "v$1"
