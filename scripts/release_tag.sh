#!/usr/bin/env bash
# 설명 있는 태그(annotated)를 만들어 올리고, 그 태그로 GitHub Release를 낸다(ADR-0025). just release가 부른다.
# 인자: <버전(주.부.수 또는 주.부.수-rc.번호)> <커밋>
# 태그 설명은 GitHub의 변경 목록(generate-notes)에서 만든다. 이미 있는 태그는 옮기거나 지우지 않고 멈춘다.
set -euo pipefail
version="$1"
sha="$2"
tag="v$version"
if git ls-remote --exit-code --tags origin "refs/tags/$tag" > /dev/null 2>&1 \
    || git rev-parse -q --verify "refs/tags/$tag" > /dev/null; then
    echo "$tag 태그가 이미 있습니다. 붙인 태그는 옮기거나 지우지 않습니다. 다음 번호를 쓰세요."
    exit 1
fi
notes=$(gh api "repos/{owner}/{repo}/releases/generate-notes" \
    -f tag_name="$tag" -f target_commitish="$sha" --jq .body)
# --cleanup=verbatim: 기본 정리는 #으로 시작하는 줄을 주석으로 보고 지워 「## What's Changed」 같은 제목 줄이 빠진다.
git tag -a --cleanup=verbatim "$tag" -m "$tag" -m "$notes" "$sha"
if [[ "$(git cat-file -t "$tag")" != "tag" ]]; then
    echo "$tag 가 설명 있는 태그가 아닙니다. 올리지 않습니다."
    exit 1
fi
git push origin "refs/tags/$tag"
pre=()
if [[ "$version" == *-rc.* ]]; then
    pre=(--prerelease)
fi
gh release create "$tag" --verify-tag --title "$tag" --notes-from-tag ${pre[@]+"${pre[@]}"}
