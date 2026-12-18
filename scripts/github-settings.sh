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
gh label create bug --color D73A4A --description "버그" --force
gh label create feature --color A2EEEF --description "기능" --force
gh label create research --color D4C5F9 --description "조사" --force
gh label create escaped-defect --color B60205 --description "검사를 빠져나간 결함" --force
gh label create dependencies --color 0366D6 --description "의존성 갱신" --force

# Renovate 앱에 이 저장소 등록. gh 로그인 토큰으로 안 되면 수동 추가 안내를 띄운다.
iid=$(gh api /user/installations --jq '.installations[] | select(.app_slug=="renovate") | .id' 2>/dev/null || true)
rid=$(gh api 'repos/{owner}/{repo}' --jq .id)
if [[ -n "$iid" ]] && gh api -X PUT "/user/installations/$iid/repositories/$rid" >/dev/null 2>&1; then
  echo "Renovate 등록 완료"
else
  echo "Renovate 자동 등록 실패: GitHub 설정 → Applications → Renovate → Configure에서 이 저장소를 추가하세요."
fi

# main 룰셋(이미 있으면 갱신)
id=$(gh api 'repos/{owner}/{repo}/rulesets' --jq '.[] | select(.name=="main") | .id')
if [[ -n "$id" ]]; then
  gh api -X PUT "repos/{owner}/{repo}/rulesets/$id" --input .github/ruleset.json >/dev/null
else
  gh api -X POST 'repos/{owner}/{repo}/rulesets' --input .github/ruleset.json >/dev/null
fi
echo "설정 완료"
