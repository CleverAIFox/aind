#!/usr/bin/env bash
# just new <이름> <폴더> [copier 인자...]: 새 저장소 웜스타트. aind에만 있다.
# 생성 → 첫 커밋·GitHub 저장소 → setup → 설정(룰셋·라벨) → AIND-Bot 추가 → Renovate 첫 실행과 대상 확인.
# 빈 폴더(또는 없는 폴더)에서 한 번에 끝난다. 뒤에 copier 인자를 더할 수 있다.
set -euo pipefail
aind="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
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
python3 "$aind/scripts/repos.py" add "$repo" "$dir"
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
