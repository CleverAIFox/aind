#!/usr/bin/env python3
"""닫힌 이슈의 할 일 칸이 하나라도 비었으면 다시 연다(요구 누락 막기).

이슈 본문의 할 일 칸(``- [ ]``, ``- [x]``)마다 상태는 셋 가운데 하나다.

- 했다: ``했다 #PR번호``(또는 PR 주소). 칸을 찍고 PR로 닫았으면 그 PR로 본다.
- 안 한다: ``안 한다: 까닭(사용자 결정)``. "사용자"라는 말이 있어야 한다.
- 나중에: ``나중에 #이슈번호``.

하나라도 비었으면 이슈를 다시 열고 빠진 칸을 댓글로 적는다. 봇이나 주인이 아닌 사람이
쓴 이슈, 중복으로 닫힌 이슈, 할 일 칸이 없는 이슈는 건드리지 않는다. 코드 블록 안의 칸은
세지 않는다. 이슈가 닫힐 때 워크플로(issue-checklist)가 부른다. 표준 라이브러리만 쓴다.

에이전트의 App(``AGENT_APP``)이 쓴 이슈는 주인의 것과 똑같이 본다. 다만 본문을
마지막으로 고친 것이 에이전트면 "안 한다(사용자 결정)"는 상태로 치지 않는다.
사용자 결정은 사용자 계정으로 적어야 한다(aind#112, ADR-0017).

    python3 scripts/issue_checklist.py                 # GITHUB_EVENT_PATH의 이슈
    python3 scripts/issue_checklist.py --dry-run 116   # 그 이슈를 보기만
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

BOX = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+(.*\S)")
FENCE = re.compile(r"^\s*(```|~~~)")
REF = r"(?:[\w.-]+/[\w.-]+)?#\d+|https://github\.com/\S+/(?:pull|issues)/\d+"
DONE = re.compile(rf"했다\S*\s*[:：]?\s*(?:{REF})")
DROPPED = re.compile(r"안\s*한다.*사용자")
LATER = re.compile(rf"나중에\S*\s*[:：]?\s*(?:{REF})")
DASHBOARD = "Dependency Dashboard"
# 에이전트의 GitHub App 이름. 주인과 똑같이 검사하고 할 일로 읽는다.
# 사용자 승인의 근거로는 쓰지 않는다. inbox.py와 같다.
AGENT_APP = "cleverfox-agent"
EDITOR_QUERY = """query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) { author { login } editor { login } }
  }
}"""


def is_agent(login: str) -> bool:
    """에이전트 App의 이름인가.

    REST(``x[bot]``), gh(``app/x``), GraphQL(``x``)의 이름 모양을 모두 받는다.
    """
    return login.removeprefix("app/").removesuffix("[bot]") == AGENT_APP


def boxes(body: str) -> list[tuple[bool, str]]:
    """본문의 할 일 칸: (찍었나, 글). 코드 블록 안은 뺀다."""
    found: list[tuple[bool, str]] = []
    fenced = False
    for line in (body or "").splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        m = BOX.match(line)
        if m and not fenced:
            found.append((m[1] != " ", m[2]))
    return found


def missing(body: str, closed_by_pr: bool, user_wrote: bool = True) -> list[str]:
    """상태가 비어 있는 칸의 글.

    user_wrote가 거짓이면(본문을 마지막으로 고친 것이 에이전트) "안 한다"를
    상태로 치지 않는다.
    """
    empty = []
    for checked, text in boxes(body):
        if DONE.search(text) or LATER.search(text):
            continue
        if DROPPED.search(text):
            if user_wrote:
                continue
            empty.append(f"{text}(사용자 결정은 사용자 계정으로 적는다)")
            continue
        if checked and closed_by_pr:
            continue
        empty.append(text)
    return empty


def gh(*args: str) -> str:
    """Gh를 돌려 출력을 돌려준다. 실패하면 CalledProcessError."""
    done = subprocess.run(["gh", *args], check=True, capture_output=True, text=True)
    return done.stdout


def skip_reason(issue: dict, owner: str) -> str | None:
    """건드리지 않을 이슈면 그 까닭."""
    user = issue.get("user") or issue.get("author") or {}
    login = user.get("login", "")
    agent = is_agent(login)
    bot = user.get("type") == "Bot" or user.get("is_bot") or login.startswith("app/")
    if bot and not agent:
        return "봇이 만든 이슈"
    if issue.get("title") == DASHBOARD:
        return "Dependency Dashboard"
    if login != owner and not agent:
        return "주인이 아닌 사람의 이슈"
    if str(issue.get("state_reason") or issue.get("stateReason") or "").lower() in (
        "duplicate",
    ):
        return "중복으로 닫힘"
    return None


def agent_edited(number: str) -> bool:
    """본문을 마지막으로 쓴 것(고친 적이 없으면 작성자)이 에이전트인가."""
    name = json.loads(gh("repo", "view", "--json", "name,owner"))
    data = json.loads(
        gh(
            *("api", "graphql", "-f", f"query={EDITOR_QUERY}"),
            *("-F", f"owner={name['owner']['login']}", "-F", f"name={name['name']}"),
            *("-F", f"number={number}"),
        )
    )
    issue = data["data"]["repository"]["issue"]
    last = issue.get("editor") or issue.get("author") or {}
    return is_agent(last.get("login") or "")


def comment(empty: list[str], total: int) -> str:
    """다시 열며 남길 댓글."""
    lines = "\n".join(f"- {x}" for x in empty)
    return (
        f"할 일 {total}개 가운데 {len(empty)}개의 상태가 비어 있어 다시 열었다.\n\n"
        f"{lines}\n\n"
        "칸마다 셋 가운데 하나를 적은 뒤 닫는다: `했다 #PR번호`, "
        "`안 한다: 까닭(사용자 결정)`, `나중에 #이슈번호`. "
        "`scripts/issue_checklist.py`가 남긴다."
    )


def main(argv: list[str]) -> int:
    """닫힌 이슈 하나를 보고, 비었으면 다시 연다."""
    dry = "--dry-run" in argv
    numbers = [a for a in argv if a.isdigit()]
    if numbers:
        number = numbers[0]
        issue = json.loads(
            gh("issue", "view", number, "--json", "author,title,body,stateReason")
        )
    else:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            issue = json.load(f)["issue"]
        number = str(issue["number"])
    owner = (
        os.environ.get("REPO_OWNER")
        or json.loads(gh("repo", "view", "--json", "owner"))["owner"]["login"]
    )
    why = skip_reason(issue, owner)
    if why:
        print(f"#{number}: 건드리지 않음({why})")
        return 0
    body = issue.get("body") or ""
    total = len(boxes(body))
    if total == 0:
        print(f"#{number}: 할 일 칸이 없다")
        return 0
    refs = gh("issue", "view", number, "--json", "closedByPullRequestsReferences")
    closed_by_pr = bool(json.loads(refs).get("closedByPullRequestsReferences"))
    empty = missing(body, closed_by_pr, not agent_edited(number))
    if not empty:
        print(f"#{number}: 할 일 {total}개 모두 상태가 있다")
        return 0
    print(f"#{number}: 할 일 {total}개 가운데 {len(empty)}개가 비었다")
    for text in empty:
        print(f"- {text}")
    if not dry:
        gh("issue", "reopen", number, "--comment", comment(empty, total))
        print(f"#{number}을 다시 열었다")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
