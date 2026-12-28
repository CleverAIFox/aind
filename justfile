set positional-arguments

# 명령 목록을 보인다
default:
    @just --list

# 클론 직후 한 번: 훅 설치, 언어 도구 설치
[group('가끔')]
setup:
    pre-commit install
    mise install

# 커밋 전 검사 전체 실행. 도구별 지침 파일은 git이 추적하지 않는 것까지 찾는다(가드 원본은 template/). justfile 틀어짐 검사도 한다.
[group('매일')]
check:
    pre-commit run --all-files
    python3 template/.claude/hooks/guard.py --scan .
    python3 template/scripts/just_lint.py justfile template/justfile.jinja

# 시험 전부(언어 층마다의 check-*를 부른다)
[group('매일')]
test: check-python

# Python 타입 검사와 시험
[group('매일')]
check-python:
    uv run pyright && uv run pytest

# 예: just ship "docs: 원칙 7개 초안" "CleverAIFox/vault#38". 본문을 더 쓰려면 SHIP_BODY_FILE=<파일>.
# 변경을 브랜치로 커밋하고 PR을 열어 자동 병합을 켠 뒤 필수 검사와 병합을 기다려 just sync(근거는 두 번째 인자나 물음으로)
[group('매일')]
ship msg evidence="":
    bash template/scripts/ship.sh "$@"

# 예: just renovate CleverAIFox/vault
# Renovate를 지금 돌린다. 저장소를 주면 그 저장소만
[group('가끔')]
renovate repo="":
    gh workflow run renovate.yml -f repo="$1"
    @echo "진행: gh run list --workflow renovate.yml --limit 1"

# 열린 PR, main의 실패한 검사, 보안 경보, proposed ADR, 라벨 "사람" 이슈, 마지막 릴리스 뒤 PR의 「합의에 없던 것」.
# aind와 하위 저장소(repos.txt)의 할 일을 표 하나로 보인다. 읽기만 한다
[group('이 저장소만')]
status:
    python3 scripts/status.py

# 고칠 것이 있을 때만 고치고 다시 돌린다. just release가 먼저 부른다.
# 릴리스 전 점검: 합의에 없던 것, 안 쓰는 스크립트, 크기 변화를 한 번에 보여 준다. 막지 않는다
[group('이 저장소만')]
release-check:
    python3 scripts/release_check.py

# 일주일에 한 번. 보기만 하고, --post일 때만 aind에 「[제안]」 이슈를 최대 3개 올린다. 승인 없이는 아무것도 바꾸지 않는다
# 개선 제안함(aind#115): 세 번 넘게 되풀이된 실수(다시 열린 이슈, 실패한 검사 단계, 같은 곳 fix)와 안 쓰는 것
[group('가끔')]
proposals *args:
    python3 scripts/proposals.py "$@"

# 기준은 60일. 이 기기의 Claude Code 대화 기록과 저장소들의 justfile을 읽기만 한다
# 안 쓰는 것 목록(aind#115): 쓴 기록 없는 버튼, 걸린 적 없는 pre-commit 훅, 시험 기록 없는 스킬. 안전장치는 넣지 않는다
[group('가끔')]
unused *args:
    python3 scripts/unused.py "$@"

# 이슈를 손으로 닫고 실제 상태를 읽는다(template/scripts/closes.py). 하위 저장소의 just close와 같다.
[group('가끔')]
close number note="":
    python3 template/scripts/closes.py close "$@"

# aind가 받은 일(template/scripts/inbox.py). 하위 저장소의 just inbox와 같다. 읽기만 한다.
[group('매일')]
inbox:
    python3 template/scripts/inbox.py

# 예: just milestone 0.8.0 "비밀값과 환경 재현". 이슈 배정은 gh issue edit <번호> --milestone <버전>
# 마일스톤(버전)을 만든다. 이미 있으면 그대로 둔다
[group('가끔')]
milestone version desc="":
    python3 template/scripts/milestone.py "$@"

# 예: just new maat2 ~/dev/maat2, just new notes ~/dev/notes --data kind=knowledge
# 새 저장소 웜스타트: 생성 → 첫 커밋·GitHub 저장소 → setup → 설정 → AIND-Bot 추가 → Renovate 첫 실행과 대상 확인(scripts/new_repo.sh)
[group('이 저장소만')]
new name dir *copier_args:
    bash scripts/new_repo.sh "$@"

# 원격은 work/*·renovate/* 중 PR이 병합·닫혔고 끝 커밋이 그 PR과 같은 것만 지운다. 먼저 보기만: python3 template/scripts/prune_branches.py --dry-run
# 병합 뒤 main 최신화, 끝난 원격 작업 브랜치 삭제, just clean, 원격에서 지워진 로컬 브랜치 삭제(template/scripts/sync.py)
[group('매일')]
sync:
    python3 template/scripts/sync.py

# 먼저 보기만: just clean --dry-run
# git이 무시하는 파일 정리: .tmp/는 묻지 않고 지우고(추적 파일이나 열린 이슈가 가리키는 것은 남긴다), 규칙(.clean-rules)에 없는 것은 묻는다
[group('매일')]
clean *args:
    python3 template/scripts/clean.py "$@"

# 키 값은 화면과 명령줄에 나오지 않는다. 예: just agent-key ~/Downloads/cleverfox-agent.2026-12-27.private-key.pem
# 에이전트 App(CleverFox-Agent)의 비공개 키를 키체인에 넣고, 다시 읽어 맞으면 키 파일을 지운다(ADR-0017)
[group('가끔')]
agent-key path:
    python3 template/scripts/agent_token.py store "$1"

# 키체인의 키로 CleverFox-Agent 설치 토큰을 만들 수 있는지 본다(값은 안 보임)
[group('가끔')]
agent-check:
    python3 template/scripts/agent_token.py check

# 명령 하나를 CleverFox-Agent의 한 시간짜리 설치 토큰(GH_TOKEN)으로 돌린다. 하위 저장소의 just agent와 같다. 예: just agent gh pr list
[group('가끔')]
agent *cmd:
    python3 template/scripts/agent_token.py run "$@"

# 키 파일 확인 → 비밀 넣기 성공 → 그다음에만 삭제. 경로가 틀리면 지우기 전에 멈춘다. 예: just bot-key ~/Downloads/aind-bot.2026-12-23.private-key.pem
# AIND-Bot 비공개 키를 aind의 main 전용 environment(aind-bot) 비밀 AIND_BOT_PRIVATE_KEY에 넣고 키 파일을 지운다(ADR-0017)
[group('이 저장소만')]
bot-key path:
    test -f "$1" && grep -q 'BEGIN .*PRIVATE KEY' "$1" && gh secret set AIND_BOT_PRIVATE_KEY --env aind-bot < "$1" && rm "$1" && echo "비밀을 넣고 키 파일을 지웠습니다: $1"

# 번호 규칙은 README의 "버전" 섹션. 예: just release 0.2.0
# 템플릿 새 버전 공개: 작업 PR 병합 대기 → 예행연습 → 태그와 GitHub Release → Renovate → 하위 저장소 갱신 병합 → 로컬 sync → 결과표(scripts/release.sh)
[group('이 저장소만')]
release version:
    bash scripts/release.sh "$@"
