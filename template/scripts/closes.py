#!/usr/bin/env python3
"""PR이 닫을 이슈를 병합 전에 검사하고, 병합 뒤 실제 상태를 읽는다(``just ship``).

PR 본문의 ``Closes #N``은 병합 때 이슈를 닫는다. 그러나 할 일 칸이 빈 이슈는
issue-checklist 워크플로가 곧바로 다시 연다. 병합만 보고 "닫았다"고 보고하면
틀린다(2026-12-28 dotfiles#49, vault#189, ptah#48, maat#100에서 일어났다).

- ``before <본문 파일>``: 본문이 닫을 이 저장소의 이슈마다 issue-checklist와 같은
  규칙(``issue_checklist.missing``)으로 칸을 본다. 빈 칸이 있거나 이슈를 읽지
  못하면 1로 끝나고, PR을 올리지 않는다.
- ``after <브랜치 또는 PR>``: 병합된 PR이 닫은 이슈마다, 병합 뒤의 issue-checklist
  실행이 끝나기를 기다린 다음 실제 상태를 읽어 보인다. 열린 것이 있으면 1.
- ``close <번호> [댓글]``(``just close``): 이슈를 손으로 닫는다. 손으로 닫으면 찍은
  칸만으로는 모자라고 칸마다 상태(``했다 #PR`` 등)가 있어야 한다(issue-checklist와
  같은 규칙). 빈 칸이 있으면 닫지 않고 알린다. 닫은 뒤에는 issue-checklist를 기다려
  실제 상태를 읽는다(aind#166).

표준 라이브러리만 쓴다.

    python3 scripts/closes.py before body.md
    python3 scripts/closes.py after work/20261228-101010
    python3 scripts/closes.py close 12 "#15에서 끝냄"
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import issue_checklist  # noqa: E402

# GitHub가 이슈를 닫는 낱말(공식 문서 "Linking a pull request to an issue").
KEYWORD = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+#(\d+)\b", re.IGNORECASE
)
WORKFLOW = "issue-checklist.yml"
SETTLE = 180
PAUSE = 5


def gh(*args: str) -> str:
    """gh를 부르고 표준 출력을 돌려준다. 실패하면 CalledProcessError."""
    done = subprocess.run(["gh", *args], check=True, capture_output=True, text=True)
    return done.stdout


def closing_numbers(body: str) -> list[str]:
    """본문이 닫을 이 저장소의 이슈 번호. 코드 블록 안은 뺀다."""
    found: list[str] = []
    fenced = False
    for line in body.splitlines():
        if issue_checklist.FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            found += [n for n in KEYWORD.findall(line) if n not in found]
    return found


def before(path: str) -> int:
    """닫을 이슈의 빈 칸을 PR 전에 막는다."""
    numbers = closing_numbers(Path(path).read_text("utf-8"))
    if not numbers:
        return 0
    try:
        owner = json.loads(gh("repo", "view", "--json", "owner"))["owner"]["login"]
    except (subprocess.CalledProcessError, OSError):
        print("저장소 주인을 읽지 못해 닫을 이슈를 검사하지 못했습니다.")
        return 1
    bad = 0
    for n in numbers:
        try:
            issue = json.loads(
                gh("issue", "view", n, "--json", "author,title,body,state,stateReason")
            )
            user_wrote = not issue_checklist.agent_edited(n)
        except (subprocess.CalledProcessError, OSError, KeyError, TypeError):
            print(f"#{n}을 읽지 못했습니다. 번호가 맞는지 보세요.")
            bad += 1
            continue
        if issue_checklist.skip_reason(issue, owner):
            continue
        empty = issue_checklist.missing(issue.get("body") or "", True, user_wrote)
        if empty:
            bad += 1
            print(
                f"#{n}의 할 일 칸 {len(empty)}개가 비어 있어, 병합되면 다시 열립니다:"
            )
            for text in empty:
                print(f"- {text}")
    if bad:
        print(
            "칸을 찍거나(`- [x]`) 상태(`했다 #PR`, `안 한다: 까닭(사용자 결정)`, "
            "`나중에 #이슈`)를 적은 뒤 다시 ship 하세요. 아직 끝나지 않았으면 "
            "Closes 대신 Refs로 적습니다."
        )
        return 1
    return 0


def parse_time(text: str) -> datetime:
    """GitHub의 시각(``...Z``)."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def settled(merged: datetime, count: int) -> bool:
    """병합 뒤 issue-checklist 실행이 이슈 수만큼 생겨 모두 끝났나.

    워크플로가 없거나 읽지 못하면 참(기다릴 것이 없다).
    """
    try:
        runs = json.loads(
            gh(
                *("run", "list", "--workflow", WORKFLOW, "--event", "issues"),
                *("--limit", "20", "--json", "createdAt,status"),
            )
        )
    except (subprocess.CalledProcessError, OSError, ValueError):
        return True
    since = merged - timedelta(seconds=5)
    recent = [r for r in runs if parse_time(r["createdAt"]) >= since]
    return len(recent) >= count and all(r["status"] == "completed" for r in recent)


def wait_checklist(since: datetime, count: int) -> None:
    """시각 since 뒤의 issue-checklist 실행이 count개 끝나기를 SETTLE초까지 기다린다."""
    deadline = time.time() + SETTLE
    while not settled(since, count):
        if time.time() > deadline:
            print("issue-checklist 실행이 3분 안에 끝나지 않아 지금 상태를 읽습니다.")
            return
        time.sleep(PAUSE)


def state_of(n: str) -> str:
    """이슈의 지금 상태. 못 읽으면 "읽지 못함"."""
    try:
        return gh("issue", "view", n, "--json", "state", "--jq", ".state").strip()
    except (subprocess.CalledProcessError, OSError):
        return "읽지 못함"


def close(n: str, note: str | None) -> int:
    """이슈를 손으로 닫는다. 빈 칸이 있으면 닫지 않는다. 닫은 뒤 실제 상태를 읽는다."""
    try:
        owner = json.loads(gh("repo", "view", "--json", "owner"))["owner"]["login"]
        issue = json.loads(
            gh("issue", "view", n, "--json", "author,title,body,state,stateReason")
        )
        user_wrote = not issue_checklist.agent_edited(n)
    except (subprocess.CalledProcessError, OSError, KeyError, TypeError, ValueError):
        print(f"#{n}을 읽지 못했습니다. 번호가 맞는지 보세요.")
        return 1
    if issue.get("state") == "CLOSED":
        print(f"#{n}: 이미 닫혀 있습니다.")
        return 0
    if not issue_checklist.skip_reason(issue, owner):
        empty = issue_checklist.missing(issue.get("body") or "", False, user_wrote)
        if empty:
            print(f"#{n}의 할 일 칸 {len(empty)}개에 상태가 없어 닫지 않았습니다:")
            for text in empty:
                print(f"- {text}")
            print(
                "손으로 닫을 때는 칸마다 `했다 #PR`, `안 한다: 까닭(사용자 결정)`, "
                "`나중에 #이슈` 가운데 하나를 적습니다."
            )
            return 1
    started = datetime.now(UTC)
    try:
        gh("issue", "close", n, *(["--comment", note] if note else []))
    except (subprocess.CalledProcessError, OSError):
        print(f"#{n}을 닫지 못했습니다.")
        return 1
    wait_checklist(started, 1)
    state = state_of(n)
    if state == "CLOSED":
        print(f"#{n}: 닫힘")
        return 0
    print(f"#{n}: 닫히지 않음({state}). 까닭: gh issue view {n} --comments")
    return 1


def after(pr: str) -> int:
    """병합된 PR이 닫은 이슈의 실제 상태를 보인다."""
    try:
        data = json.loads(
            gh("pr", "view", pr, "--json", "mergedAt,closingIssuesReferences")
        )
    except (subprocess.CalledProcessError, OSError, ValueError):
        print("PR을 읽지 못해 닫은 이슈의 상태를 확인하지 못했습니다.")
        return 1
    numbers = [str(i["number"]) for i in data.get("closingIssuesReferences") or []]
    if not numbers or not data.get("mergedAt"):
        return 0
    wait_checklist(parse_time(data["mergedAt"]), len(numbers))
    still_open = 0
    for n in numbers:
        state = state_of(n)
        if state == "CLOSED":
            print(f"#{n}: 닫힘")
        else:
            still_open += 1
            print(f"#{n}: 닫히지 않음({state}). 까닭: gh issue view {n} --comments")
    return 1 if still_open else 0


def main(argv: list[str]) -> int:
    """명령줄 입구."""
    if argv[:1] == ["close"] and len(argv) in (2, 3):
        return close(argv[1].lstrip("#"), argv[2] if len(argv) == 3 else None)
    if len(argv) != 2 or argv[0] not in ("before", "after"):
        print(
            "쓰는 법: closes.py before <본문 파일> | after <브랜치 또는 PR>"
            " | close <번호> [댓글]"
        )
        return 2
    return before(argv[1]) if argv[0] == "before" else after(argv[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
