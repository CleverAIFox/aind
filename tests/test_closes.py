"""``template/scripts/closes.py``(PR이 닫을 이슈의 병합 전 검사와 병합 뒤 상태) 시험.

gh는 가짜다. 2026-12-28 dotfiles#49, vault#189, ptah#48, maat#100에서 Closes로 닫힌
이슈를 issue-checklist가 빈 칸 때문에 다시 열었는데 "닫았다"로 보고된 일을 재현한다.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/scripts/closes.py"

FAKE_GH = r"""#!/usr/bin/env python3
import json, os, sys
world = json.load(open(os.environ["FAKE_WORLD"], encoding="utf-8"))
a = sys.argv[1:]
if world.get("fail"):
    sys.exit(1)
if a[:2] == ["repo", "view"]:
    print(json.dumps({"owner": {"login": "owner"}, "name": "r"}))
elif a[:2] == ["api", "graphql"]:
    n = [x for x in a if x.startswith("number=")][0].split("=")[1]
    editor = world["issues"][n].get("editor", "owner")
    print(json.dumps({"data": {"repository": {"issue": {
        "author": {"login": "owner"}, "editor": {"login": editor}}}}}))
elif a[:2] == ["issue", "view"]:
    issue = world["issues"].get(a[2])
    if issue is None:
        sys.exit(1)
    if "--jq" in a:
        print(issue["state"])
    else:
        print(json.dumps({"author": {"login": issue.get("author", "owner")},
                          "title": "t", "body": issue["body"],
                          "state": issue["state"], "stateReason": None}))
elif a[:2] == ["pr", "view"]:
    print(json.dumps(world["pr"]))
elif a[:2] == ["issue", "close"]:
    issue = world["issues"][a[2]]
    issue["state"] = issue.get("after_close", "CLOSED")
    world.setdefault("closed", []).append(a[2:])
    json.dump(world, open(os.environ["FAKE_WORLD"], "w", encoding="utf-8"))
elif a[:2] == ["run", "list"] and world.get("runs") == "now":
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(json.dumps([{"createdAt": now, "status": "completed"}]))
elif a[:2] == ["run", "list"]:
    print(json.dumps(world.get("runs", [])))
else:
    sys.exit(1)
"""


def closes(tmp_path: Path, world: dict, *args: str) -> subprocess.CompletedProcess:
    """가짜 gh로 closes.py를 돌린다."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "gh").write_text(FAKE_GH, "utf-8")
    (bin_dir / "gh").chmod(0o755)
    (tmp_path / "world.json").write_text(json.dumps(world), "utf-8")
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "FAKE_WORLD": str(tmp_path / "world.json"),
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )


def body_file(tmp_path: Path, text: str) -> str:
    """PR 본문 파일."""
    path = tmp_path / "body.md"
    path.write_text(text, "utf-8")
    return str(path)


EMPTY = "## 할 일\n\n- [ ] ADR 근거 줄에 vault 노트가 있다\n"


@pytest.mark.parametrize(
    ("issue_body", "code"),
    [
        (EMPTY, 1),
        ("- [x] ADR 근거 줄에 vault 노트가 있다\n", 0),
        ("- [ ] ADR 근거 줄 — 나중에 #9\n", 0),
        ("- [ ] ADR 근거 줄 — 했다 #8\n", 0),
        ("할 일 칸이 없는 이슈\n", 0),
    ],
)
def test_before_blocks_empty_boxes(tmp_path: Path, issue_body: str, code: int) -> None:
    """닫을 이슈에 빈 칸이 있으면 PR을 올리기 전에 멈춘다(병합되면 다시 열린다)."""
    world = {"issues": {"47": {"body": issue_body, "state": "OPEN"}}}
    r = closes(tmp_path, world, "before", body_file(tmp_path, "본문\n\nCloses #47\n"))
    assert r.returncode == code, r.stdout
    if code:
        assert "#47의 할 일 칸 1개가 비어" in r.stdout
        assert "ADR 근거 줄에 vault 노트가 있다" in r.stdout
        assert "Refs" in r.stdout


def test_before_reads_every_keyword_and_skips_code(tmp_path: Path) -> None:
    """Fixes, resolves:처럼 GitHub의 다른 낱말도 보고, 코드 블록 안은 세지 않는다."""
    world = {
        "issues": {
            "1": {"body": "- [x] a\n", "state": "OPEN"},
            "2": {"body": EMPTY, "state": "OPEN"},
            "3": {"body": EMPTY, "state": "OPEN"},
        }
    }
    text = "fixes #1\nResolves: #2\n```\nCloses #3\n```\nRefs #3\n"
    r = closes(tmp_path, world, "before", body_file(tmp_path, text))
    assert r.returncode == 1
    assert "#2의 할 일 칸" in r.stdout
    assert "#3" not in r.stdout


def test_before_skips_other_people_and_refuses_unreadable(tmp_path: Path) -> None:
    """주인이 아닌 사람의 이슈는 다시 열리지 않으니 넘기고, 못 읽으면 멈춘다."""
    world = {"issues": {"5": {"body": EMPTY, "state": "OPEN", "author": "someone"}}}
    ok = closes(tmp_path, world, "before", body_file(tmp_path, "Closes #5\n"))
    assert ok.returncode == 0, ok.stdout
    missing = closes(tmp_path, world, "before", body_file(tmp_path, "Closes #6\n"))
    assert missing.returncode == 1
    assert "#6을 읽지 못했습니다" in missing.stdout


def test_before_agent_cannot_drop_for_user(tmp_path: Path) -> None:
    """본문을 마지막으로 고친 것이 에이전트면 "안 한다(사용자 결정)"은 상태가 아니다."""
    issue = {
        "body": "- [ ] a — 안 한다: 필요 없음(사용자 결정)\n",
        "state": "OPEN",
        "editor": "cleverfox-agent",
    }
    r = closes(
        tmp_path, {"issues": {"7": issue}}, "before", body_file(tmp_path, "Closes #7\n")
    )
    assert r.returncode == 1
    assert "사용자 계정으로" in r.stdout


def test_before_without_closing_needs_no_gh(tmp_path: Path) -> None:
    """닫을 이슈가 없으면 gh를 부르지 않는다."""
    r = closes(tmp_path, {"fail": True}, "before", body_file(tmp_path, "Refs #29\n"))
    assert r.returncode == 0


MERGED = "2026-12-28T04:57:51Z"


@pytest.mark.parametrize(
    ("state", "code", "message"),
    [
        ("CLOSED", 0, "#47: 닫힘"),
        ("OPEN", 1, "#47: 닫히지 않음(OPEN). 까닭: gh issue view 47 --comments"),
    ],
)
def test_after_reads_real_state(
    tmp_path: Path, state: str, code: int, message: str
) -> None:
    """병합 뒤 issue-checklist가 끝난 다음의 실제 상태를 보인다(다시 열림을 알린다)."""
    world = {
        "pr": {"mergedAt": MERGED, "closingIssuesReferences": [{"number": 47}]},
        "issues": {"47": {"body": EMPTY, "state": state}},
        "runs": [
            {"createdAt": "2026-12-28T04:57:53Z", "status": "completed"},
            {"createdAt": "2026-12-27T01:00:00Z", "status": "in_progress"},
        ],
    }
    r = closes(tmp_path, world, "after", "work/x")
    assert r.returncode == code
    assert message in r.stdout


def test_after_without_closing_is_quiet(tmp_path: Path) -> None:
    """닫을 이슈가 없는 PR은 아무것도 기다리지 않는다."""
    world = {"pr": {"mergedAt": MERGED, "closingIssuesReferences": []}}
    r = closes(tmp_path, world, "after", "work/x")
    assert r.returncode == 0
    assert r.stdout == ""


def test_ship_runs_both_checks() -> None:
    """ship은 PR 전에 before를, 병합 뒤 sync 전에 after를 부르고 그 결과로 끝난다."""
    ship = (ROOT / "template/scripts/ship.sh").read_text("utf-8")
    assert ship.index('closes.py" before') < ship.index("gh pr create")
    assert (
        ship.index("wait_pr.py")
        < ship.index('closes.py" after')
        < ship.rindex("just sync")
    )
    assert ship.rstrip().endswith('exit "$closed"')


def world_after(tmp_path: Path) -> dict:
    """가짜 gh가 고친 뒤의 세계."""
    return json.loads((tmp_path / "world.json").read_text("utf-8"))


@pytest.mark.parametrize(
    ("issue_body", "closed"),
    [
        (
            "- [ ] 했다 #8\n- [ ] 나중에 #9\n- [ ] 안 한다: 필요 없음(사용자 결정)\n",
            True,
        ),
        ("할 일 칸이 없는 이슈\n", True),
        # 손으로 닫을 때는 찍은 칸만으로는 모자라다(issue-checklist와 같은 규칙).
        ("- [x] 찍기만 한 칸\n", False),
        (EMPTY, False),
    ],
)
def test_close_refuses_boxes_without_state(
    tmp_path: Path, issue_body: str, closed: bool
) -> None:
    """칸마다 상태가 있을 때만 닫고, 아니면 빈 칸을 보이고 닫지 않는다."""
    world = {"issues": {"7": {"body": issue_body, "state": "OPEN"}}, "runs": "now"}
    r = closes(tmp_path, world, "close", "#7", "#8에서 끝냄")
    after = world_after(tmp_path)
    if closed:
        assert r.returncode == 0, r.stdout
        assert after["closed"] == [["7", "--comment", "#8에서 끝냄"]]
        assert "#7: 닫힘" in r.stdout
    else:
        assert r.returncode == 1
        assert "closed" not in after
        assert "닫지 않았습니다" in r.stdout


def test_close_reports_reopened_issue(tmp_path: Path) -> None:
    """닫은 뒤 issue-checklist가 다시 열면 닫혔다고 하지 않는다."""
    issue = {"body": "- [ ] 했다 #8\n", "state": "OPEN", "after_close": "OPEN"}
    r = closes(tmp_path, {"issues": {"7": issue}, "runs": "now"}, "close", "7")
    assert r.returncode == 1
    assert "#7: 닫히지 않음(OPEN)" in r.stdout
    assert world_after(tmp_path)["closed"] == [["7"]]


def test_close_already_closed_and_agent_drop(tmp_path: Path) -> None:
    """이미 닫힌 것은 그대로 두고, 에이전트가 쓴 "안 한다"로는 닫지 않는다."""
    world = {"issues": {"7": {"body": "x", "state": "CLOSED"}}}
    assert closes(tmp_path, world, "close", "7").returncode == 0
    assert "closed" not in world_after(tmp_path)
    drop = "- [ ] 안 한다: 필요 없음(사용자 결정)\n"
    world = {
        "issues": {
            "7": {"body": drop, "state": "OPEN", "editor": "app/cleverfox-agent"}
        }
    }
    r = closes(tmp_path, world, "close", "7")
    assert r.returncode == 1
    assert "사용자 결정은 사용자 계정으로" in r.stdout


def test_close_recipe_and_rule() -> None:
    """just close가 aind와 템플릿에 있고, AGENTS.md가 열린 이슈 훑기를 둔다."""
    tpl = (ROOT / "template/justfile.jinja").read_text("utf-8")
    assert '\nclose number note="":\n    python3 scripts/closes.py close "$@"\n' in tpl
    own = (ROOT / "justfile").read_text("utf-8")
    assert (
        '\nclose number note="":\n    python3 template/scripts/closes.py close' in own
    )
    for path in ("AGENTS.md", "template/AGENTS.md.jinja"):
        agents = (ROOT / path).read_text("utf-8")
        assert "`just close <번호>`" in agents
        assert "열린 이슈를 모두 훑는다" in agents
        assert "지금 할 수 있음 / 막힘: 까닭 / 사용자가 정할 것" in agents
