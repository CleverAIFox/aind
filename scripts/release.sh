#!/usr/bin/env bash
# just release <버전>: 템플릿 새 버전 공개(ADR-0010, ADR-0025). aind에만 있다. 인자: 주.부.수 또는 주.부.수-rc.번호
# 열린 작업 PR의 필수 검사와 병합을 기다린 뒤 인증 스타터 실제 빌드 → 하위 저장소 갱신 예행연습 → 태그 + GitHub Release
# (시험판 rc는 여기서 끝난다) → Renovate 실행 지켜보기 → 하위 저장소 갱신 PR 병합 대기 → 로컬 just sync → 결과표 하나.
# 예행연습이 어긋나면(충돌, 닫힌 PR의 renovate 브랜치 등) 태그를 붙이지 않는다. 저장소 목록은 repos.txt.
set -euo pipefail
if [[ ! "${1:-}" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?$ ]]; then
    echo "버전은 주.부.수 또는 주.부.수-rc.번호 형식으로 적습니다. 예: 0.2.0, 0.2.0-rc.1"
    exit 1
fi
# 릴리스 전 점검(보여 주기만 한다). 고칠 것이 있으면 Ctrl-C로 멈추고 고친 뒤 다시 실행한다.
python3 scripts/release_check.py || true
pending=$(gh pr list --state open --json number,headRefName --jq '.[] | select(.headRefName | startswith("work/")) | .number')
for n in $pending; do
    echo "PR #$n: 필수 검사와 병합을 기다립니다."
    python3 template/scripts/wait_pr.py --release "$n"
done
git switch main
git pull --ff-only
git fetch --tags
if existing=$(git describe --exact-match --tags HEAD 2>/dev/null); then
    echo "지금 커밋에는 이미 $existing 태그가 있습니다. 새로 병합된 변경이 없습니다."
    exit 1
fi
# 인증 스타터(auth)를 실제로 빌드하고 시험한다(aind#78). Docker가 없거나 실패하면 태그를 붙이지 않는다.
AIND_AUTH_BUILD=1 uv run pytest -q tests/test_auth.py -k builds_and_passes
python3 scripts/release_relay.py rehearse
sha=$(git rev-parse HEAD)
# 설명 있는 태그를 만들어 올리고 그 태그로 Release를 낸다. 이미 있는 태그면 멈춘다(ADR-0025).
bash scripts/release_tag.sh "$1" "$sha"
git fetch --tags
if [[ "$1" == *-rc.* ]]; then
    echo "시험판 v$1 을 냈습니다. 하위 저장소에는 퍼뜨리지 않습니다."
    exit 0
fi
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
