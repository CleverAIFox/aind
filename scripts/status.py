#!/usr/bin/env python3
"""``just status``: aind와 하위 저장소(repos.txt)의 상태를 표 하나로. 읽기만 한다.

칸: 열린 PR(작성자, 자동 병합, 검사), main의 실패한 검사(워크플로마다 마지막 실행),
열린 보안 경보(코드 검사, 의존성, 비밀값의 등급별 수, aind#142),
``status: proposed`` ADR, 라벨 "사람"이 붙은 열린 이슈, 마지막 릴리스 뒤 병합된 PR의
「합의에 없던 것」(사용자가 유지나 되돌리기를 고른다, #112).
GitHub를 못 읽은 칸은 "못 읽음: 이유"를 적고 나머지 칸은 그대로 보여 준다(ADR-0010).
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repos as rp  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "template" / "scripts"))
import inbox as ib  # noqa: E402
import pr_evidence as ev  # noqa: E402

HUMAN_LABEL = "사람"
ADR_QUERY = """query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    object(expression: "HEAD:docs/adr") {
      ... on Tree { entries { name object { ... on Blob { text } } } }
    }
  }
}"""
# 칸이 본문 끝에 있으면 따라붙는 이슈 연결 줄과 서명 줄
TRAILER = re.compile(r"^(Closes|Fixes|Resolves|Refs)\b|^🤖|^Co-Authored-By:", re.I)
STATUS = re.compile(r"\A---\s*\n(?:.*\n)*?status:\s*(\S+)", re.M)


def gh_json(*args: str) -> object:
    """Gh를 돌려 JSON을 돌려준다."""
    return json.loads(rp.run(["gh", *args]) or "null")


def gh_list(*args: str) -> list[dict]:
    """JSON 목록을 돌려준다. 목록이 아니면 Failed."""
    data = gh_json(*args)
    if not isinstance(data, list):
        raise rp.Failed("목록이 아닌 응답")
    return data


def checks_word(rollup: list[dict]) -> str:
    """PR 검사 묶음을 한 낱말로."""
    states = {c.get("conclusion") or c.get("state") or c.get("status") for c in rollup}
    if states & {"FAILURE", "CANCELLED", "TIMED_OUT", "ERROR", "ACTION_REQUIRED"}:
        return "검사 실패"
    if states & {"IN_PROGRESS", "QUEUED", "PENDING", "EXPECTED", None}:
        return "검사 중"
    return "검사 통과" if rollup else "검사 없음"


def open_prs(name: str) -> str:
    """열린 PR 칸."""
    prs = gh_list(
        "pr",
        "list",
        "-R",
        name,
        "--state",
        "open",
        "--json",
        "number,title,author,autoMergeRequest,statusCheckRollup",
    )
    items = []
    for p in prs:
        auto = "자동 병합" if p.get("autoMergeRequest") else "자동 병합 꺼짐"
        who = (p.get("author") or {}).get("login", "?")
        word = checks_word(p.get("statusCheckRollup") or [])
        items.append(f"#{p['number']} {p['title']} ({who}, {auto}, {word})")
    return "; ".join(items) or "없음"


def failed_runs(name: str) -> str:
    """Main에서 워크플로마다 마지막 실행이 실패한 것."""
    runs = gh_list(
        "run",
        "list",
        "-R",
        name,
        "--branch",
        "main",
        "--limit",
        "50",
        "--json",
        "workflowName,conclusion,status,databaseId",
    )
    latest: dict[str, dict] = {}
    for r in runs:  # 최신 순으로 온다
        if r.get("status") == "completed" and r["workflowName"] not in latest:
            latest[r["workflowName"]] = r
    bad = [
        f"{w} ({r['conclusion']}, 실행 {r['databaseId']})"
        for w, r in sorted(latest.items())
        if r.get("conclusion") not in ("success", "skipped", "neutral")
    ]
    return "; ".join(bad) or "없음"


def proposed_adrs(name: str) -> str:
    """docs/adr에서 status가 proposed인 ADR."""
    owner, repo = name.split("/", 1)
    data = gh_json(
        "api",
        "graphql",
        "-f",
        f"query={ADR_QUERY}",
        "-F",
        f"owner={owner}",
        "-F",
        f"name={repo}",
    )
    if not isinstance(data, dict):
        raise rp.Failed("객체가 아닌 응답")
    tree = data["data"]["repository"]["object"]
    if not tree:
        return "없음"
    names = []
    for e in tree["entries"]:
        text = (e.get("object") or {}).get("text") or ""
        m = STATUS.search(text)
        # 0000은 ADR 양식이라 결정이 아니다.
        if e["name"].startswith("0000-") or not e["name"].endswith(".md"):
            continue
        if m and m.group(1) == "proposed":
            names.append(e["name"].removesuffix(".md"))
    return "; ".join(sorted(names)) or "없음"


def human_issues(name: str) -> str:
    """라벨 "사람"이 붙은 열린 이슈."""
    issues = gh_list(
        "issue",
        "list",
        "-R",
        name,
        "--label",
        HUMAN_LABEL,
        "--state",
        "open",
        "--json",
        "number,title",
    )
    return "; ".join(f"#{i['number']} {i['title']}" for i in issues) or "없음"


@cache
def since_release() -> str | None:
    """aind의 마지막 버전 태그 날짜(YYYY-MM-DD). 태그가 없으면 None."""
    try:
        tag = rp.run(["git", "describe", "--tags", "--abbrev=0"], cwd=rp.ROOT).strip()
        return rp.run(["git", "log", "-1", "--format=%cs", tag], cwd=rp.ROOT).strip()
    except rp.Failed:
        return None


def unagreed_items(name: str, since: str | None) -> list[str]:
    """마지막 릴리스 뒤 병합된 PR의 「합의에 없던 것」. "없음"이면 건너뛴다."""
    args = ["pr", "list", "-R", name, "--state", "merged", "--limit", "200"]
    if since:
        args += ["--search", f"merged:>={since}"]
    prs = gh_list(*args, "--json", "number,title,body")
    items = []
    for p in sorted(prs, key=lambda p: p["number"]):
        text = ev.section(p.get("body") or "", ev.UNAGREED)
        if not text or text.startswith("없음"):
            continue
        lines = [
            ln.strip(" -*\t")
            for ln in text.splitlines()
            if ln.strip() and not TRAILER.match(ln.strip())
        ]
        if not lines:
            continue
        items.append(f"#{p['number']} " + " / ".join(lines))
    return items


def unagreed(name: str) -> str:
    """「합의에 없던 것」 칸. 사용자가 유지나 되돌리기를 고른다."""
    return "; ".join(unagreed_items(name, since_release())) or "없음"


def alerts(name: str) -> str:
    """보안 경보 칸. 못 읽은 종류는 "못 읽음: 까닭"."""
    return ib.alert_summary(ib.read_alerts(name))


def cell(fn: Callable[[str], str], name: str) -> str:
    """칸 하나. 못 읽으면 이유를 적는다."""
    try:
        return fn(name)
    except (rp.Failed, json.JSONDecodeError, KeyError, TypeError) as e:
        return f"못 읽음: {str(e) or type(e).__name__}"


def self_name() -> str:
    """이 저장소(aind)의 GitHub 이름."""
    return rp.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
        cwd=rp.ROOT,
    ).strip()


def main() -> int:
    """표를 낸다. 읽기 실패가 있어도 0으로 끝난다(쓰기가 없어 멈출 일이 없다)."""
    names = []
    try:
        names.append(self_name())
    except rp.Failed as e:
        print(f"aind 저장소 이름을 못 읽음: {e}")
    names += [r.name for r in rp.load() if r.name not in names]
    cols = (open_prs, failed_runs, alerts, proposed_adrs, human_issues, unagreed)
    rows = [[n, *(cell(fn, n) for fn in cols)] for n in names]
    header = [
        "저장소",
        "열린 PR",
        "실패한 검사(main)",
        "보안 경보",
        "proposed ADR",
        "사람 이슈",
        "합의에 없던 것",
    ]
    print(rp.table(header, rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
