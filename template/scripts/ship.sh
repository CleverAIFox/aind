#!/usr/bin/env bash
# just ship: 변경을 브랜치로 커밋하고 PR을 열어 자동 병합을 켠 뒤, 필수 검사와 병합을 기다려 just sync.
# aind와 템플릿이 같은 파일을 쓴다(aind#114). 인자: <커밋 제목> [근거]
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# .env에 비밀값이 있으면 올리지 않는다. .env는 git이 추적하지 않아 커밋 훅만으로는 못 본다.
python3 "$here/keychain.py" check-env
if [[ -z "$(git status --porcelain)" ]]; then
    echo "커밋할 변경이 없습니다."
    exit 1
fi
git status --short
read -r -p "위 변경을 모두 커밋할까요? [y/N] " ok
[[ "$ok" == "y" ]] || exit 1
evidence="${2:-}"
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
python3 "$here/pr_evidence.py" < "$body"
# 본문이 닫을 이슈의 할 일 칸이 비었으면 올리지 않는다. 병합되면 issue-checklist가 다시 연다.
python3 "$here/closes.py" before "$body"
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
python3 "$here/wait_pr.py" "$branch"
# 닫았다고 보고하기 전에 이슈의 실제 상태를 읽는다(issue-checklist가 다시 열 수 있다).
closed=0
python3 "$here/closes.py" after "$branch" || closed=1
just sync
exit "$closed"
