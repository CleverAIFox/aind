#!/usr/bin/env bash
# 저장소 설정을 코드로 남긴다. 저장소 루트에서 실행: bash scripts/github-settings.sh
set -euo pipefail

# 병합 방식: 스쿼시만, PR 제목이 커밋 제목, 자동 병합 허용, 병합 후 브랜치 삭제
gh repo edit \
  --description "저장소 생성·갱신용 AIND 플랫폼 템플릿" \
  --enable-squash-merge --enable-merge-commit=false --enable-rebase-merge=false \
  --enable-auto-merge --delete-branch-on-merge --enable-wiki=false
gh api -X PATCH 'repos/{owner}/{repo}' \
  -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=PR_BODY >/dev/null

# 보안: 비밀값 스캔과 푸시 차단, 취약점 알림, 비공개 취약점 신고
gh api -X PATCH 'repos/{owner}/{repo}' \
  -f 'security_and_analysis[secret_scanning][status]=enabled' \
  -f 'security_and_analysis[secret_scanning_push_protection][status]=enabled' >/dev/null
gh api -X PUT 'repos/{owner}/{repo}/vulnerability-alerts' >/dev/null
gh api -X PUT 'repos/{owner}/{repo}/private-vulnerability-reporting' >/dev/null

# CodeQL 기본 설정. 분석할 코드가 아직 없으면 실패하므로, 코드가 생긴 뒤 다시 실행한다.
gh api -X PATCH 'repos/{owner}/{repo}/code-scanning/default-setup' -f state=configured >/dev/null \
  || echo "CodeQL: 분석할 코드가 생긴 뒤 이 스크립트를 다시 실행하세요."

# 라벨
gh label create task --color 0E8A16 --description "작업" --force
gh label create 사람 --color FBCA04 --description "사람이 정할 일(just status가 모아 보여 준다)" --force
gh label create bug --color D73A4A --description "버그" --force
gh label create feature --color A2EEEF --description "기능" --force
gh label create research --color D4C5F9 --description "조사" --force
gh label create escaped-defect --color B60205 --description "검사를 빠져나간 결함" --force
gh label create dependencies --color 0366D6 --description "의존성 갱신" --force

# Renovate를 돌리는 GitHub App(AIND-Bot)에 이 저장소 추가. 개인 계정의 gh 토큰으로는 앱 설치 API를 쓸 수 없어서 사람이 한 번 누른다.
# 터미널에서 직접 실행했을 때만 기본 브라우저로 설정 화면을 연다.
url="https://github.com/settings/installations"
echo "Renovate: 열린 화면에서 AIND-Bot → Configure → 이 저장소 추가(이미 있으면 건너뜀). $url"
if [[ -t 1 ]]; then
  if command -v open >/dev/null 2>&1; then
    open "$url"
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$url" >/dev/null 2>&1 || true
  fi
fi

# AIND-Bot 키를 담는 environment. main에서 도는 실행만 들어온다(ADR-0017).
# 브랜치에 올린 워크플로가 키를 읽지 못하게 한다. 비밀은 just bot-key로 넣는다.
gh api -X PUT 'repos/{owner}/{repo}/environments/aind-bot' --input - >/dev/null <<'JSON'
{"deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
JSON
if ! gh api 'repos/{owner}/{repo}/environments/aind-bot/deployment-branch-policies' --jq '.branch_policies[].name' | grep -qx main; then
  gh api -X POST 'repos/{owner}/{repo}/environments/aind-bot/deployment-branch-policies' -f name=main -f type=branch >/dev/null
fi
envs=$(gh api 'repos/{owner}/{repo}/environments/aind-bot/deployment-branch-policies' --jq '[.branch_policies[] | "\(.type):\(.name)"] | join(",")')
if [[ "$envs" != "branch:main" ]]; then
  echo "environment 확인 실패: aind-bot에 main 말고 들어올 수 있는 곳이 있습니다($envs)."
  exit 1
fi
echo "environment 확인: aind-bot은 main에서만 열림"

# main 룰셋(이미 있으면 갱신)
id=$(gh api 'repos/{owner}/{repo}/rulesets' --jq '.[] | select(.name=="main") | .id')
if [[ -n "$id" ]]; then
  gh api -X PUT "repos/{owner}/{repo}/rulesets/$id" --input .github/ruleset.json >/dev/null
else
  id=$(gh api -X POST 'repos/{owner}/{repo}/rulesets' --input .github/ruleset.json --jq .id)
fi

# 확인: 필수 검사를 관리자도 우회하지 못한다(우회 목록이 비었고, 지금 사용자도 우회할 수 없음)
bypass=$(gh api "repos/{owner}/{repo}/rulesets/$id" --jq '"\(.bypass_actors | length) \(.current_user_can_bypass)"')
if [[ "$bypass" != "0 never" ]]; then
  echo "룰셋 확인 실패: 우회할 수 있는 사람이 있습니다(우회 목록 수, 지금 사용자: $bypass)."
  exit 1
fi
echo "룰셋 확인: 관리자도 필수 검사를 우회할 수 없음"
echo "설정 완료"
