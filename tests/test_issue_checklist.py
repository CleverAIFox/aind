"""issue_checklist.py 시험: 할 일 칸이 비면 닫힌 이슈를 다시 연다.

GitHub는 가짜 ``gh``다. 실제 이슈는 건드리지 않는다.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/scripts/issue_checklist.py"

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
box = os.environ["FAKE_GH"]
with open(os.path.join(box, "log"), "a") as f:
    f.write(json.dumps(a) + "\\n")
if a[:2] == ["issue", "view"]:
    refs = json.load(open(os.path.join(box, "refs.json")))
    print(json.dumps({"closedByPullRequestsReferences": refs}))
if a[:2] == ["repo", "view"]:
    print(json.dumps({"name": "r", "owner": {"login": "o"}}))
if a[:2] == ["api", "graphql"]:
    who = json.load(open(os.path.join(box, "who.json")))
    print(json.dumps({"data": {"repository": {"issue": who}}}))
"""

FILLED = """### 완료 조건

- [x] 다시 열린다 — 했다 #120
- [ ] 화면 시험 — 안 한다: 쓸 화면이 아직 없다(사용자 결정 2026-12-27)
- [ ] OpenAPI 계약 — 나중에 CleverAIFox/maat#90
- [x] 보고 형식 — 했다 https://github.com/o/r/pull/7
"""


@pytest.fixture(scope="module")
def ic() -> ModuleType:
    spec = importlib.util.spec_from_file_location("issue_checklist", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_three_states_are_filled(ic):
    assert ic.missing(FILLED, closed_by_pr=False) == []


def test_empty_and_half_filled_boxes(ic):
    body = (
        "- [ ] 메달리온\n"
        "- [x] 데이터 계약\n"
        "- [ ] 화면 — 안 한다: 귀찮다\n"  # 사용자 결정이 없다
        "- [ ] 계약 — 나중에\n"  # 이슈 번호가 없다
        "```\n- [ ] 코드 블록 안은 세지 않는다\n```\n"
    )
    assert ic.missing(body, closed_by_pr=False) == [
        "메달리온",
        "데이터 계약",
        "화면 — 안 한다: 귀찮다",
        "계약 — 나중에",
    ]
    # 찍은 칸은 이슈를 닫은 PR이 있으면 했다로 본다. 안 찍은 칸은 그래도 비었다.
    assert ic.missing(body, closed_by_pr=True) == [
        "메달리온",
        "화면 — 안 한다: 귀찮다",
        "계약 — 나중에",
    ]


def run_event(
    tmp: Path, issue: dict, refs: list, editor: str | None = None
) -> tuple[str, list[list[str]]]:
    """가짜 gh로 닫힘 이벤트 하나를 처리한다: (출력, gh 호출).

    editor는 본문을 마지막으로 고친 계정(GraphQL 이름). 없으면 고친 적 없음.
    """
    box = tmp / "gh"
    box.mkdir()
    (box / "refs.json").write_text(json.dumps(refs), "utf-8")
    author = {"login": issue["user"]["login"].removesuffix("[bot]")}
    who = {"author": author, "editor": {"login": editor} if editor else None}
    (box / "who.json").write_text(json.dumps(who), "utf-8")
    tool = tmp / "bin/gh"
    tool.parent.mkdir()
    tool.write_text(FAKE_GH, "utf-8")
    tool.chmod(0o755)
    event = tmp / "event.json"
    event.write_text(json.dumps({"issue": issue}), "utf-8")
    env = {
        **os.environ,
        "PATH": f"{tool.parent}{os.pathsep}{os.environ['PATH']}",
        "FAKE_GH": str(box),
        "GITHUB_EVENT_PATH": str(event),
        "REPO_OWNER": "o",
    }
    res = subprocess.run(
        [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
    )
    assert res.returncode == 0, res.stderr
    log = box / "log"
    calls = (
        [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    )
    return res.stdout, calls


def issue(body: str, login: str = "o", kind: str = "User", **more: str) -> dict:
    return {
        "number": 5,
        "title": more.get("title", "일"),
        "body": body,
        "user": {"login": login, "type": kind},
        "state_reason": more.get("reason", "completed"),
    }


def test_empty_box_reopens_with_comment(tmp_path):
    _, calls = run_event(tmp_path, issue("- [ ] 메달리온\n- [x] 계약 — 했다 #3"), [])
    reopen = [c for c in calls if c[:2] == ["issue", "reopen"]]
    assert len(reopen) == 1 and reopen[0][2] == "5"
    text = reopen[0][reopen[0].index("--comment") + 1]
    assert "할 일 2개 가운데 1개" in text and "- 메달리온" in text


def test_filled_issue_stays_closed(tmp_path):
    out, calls = run_event(tmp_path, issue(FILLED), [])
    assert not [c for c in calls if c[1] == "reopen"]
    assert "모두 상태가 있다" in out


def test_checked_boxes_closed_by_pr_stay_closed(tmp_path):
    _, calls = run_event(tmp_path, issue("- [x] 하나\n- [x] 둘"), [{"number": 9}])
    assert not [c for c in calls if c[1] == "reopen"]


@pytest.mark.parametrize(
    ("who", "kind", "more", "why"),
    [
        ("app/aind-bot", "Bot", {}, "봇"),
        ("renovate", "Bot", {"title": "Dependency Dashboard"}, "봇"),
        ("stranger", "User", {}, "주인이 아닌"),
        ("o", "User", {"reason": "duplicate"}, "중복"),
    ],
)
def test_bot_stranger_and_duplicate_are_left_alone(tmp_path, who, kind, more, why):
    out, calls = run_event(tmp_path, issue("- [ ] 빈 칸", who, kind, **more), [])
    assert calls == [] and why in out


def test_issue_without_boxes_is_left_alone(tmp_path):
    out, calls = run_event(tmp_path, issue("할 일 칸이 없는 본문"), [])
    assert calls == [] and "칸이 없다" in out


def test_workflow_runs_on_close_with_issue_write() -> None:
    import yaml

    for path, script in (
        (ROOT / "template/.github/workflows/issue-checklist.yml", "scripts/"),
        (ROOT / ".github/workflows/issue-checklist.yml", "template/scripts/"),
    ):
        doc = yaml.safe_load(path.read_text("utf-8"))
        assert doc[True] == {"issues": {"types": ["closed"]}}
        job = doc["jobs"]["checklist"]
        assert job["permissions"]["issues"] == "write"
        assert job["if"] == (
            "github.event.issue.user.type != 'Bot' || "
            "github.event.issue.user.login == 'cleverfox-agent[bot]'"
        )
        assert any(
            s.get("run") == f"python3 {script}issue_checklist.py" for s in job["steps"]
        )
    a = (ROOT / "template/.github/workflows/issue-checklist.yml").read_text("utf-8")
    b = (ROOT / ".github/workflows/issue-checklist.yml").read_text("utf-8")
    assert a.replace("scripts/", "template/scripts/") == b


AGENT = "cleverfox-agent[bot]"


def test_agent_issue_is_checked_like_owner(tmp_path):
    """에이전트 App이 연 이슈는 봇이라도 건너뛰지 않고 주인의 것처럼 검사한다."""
    _, calls = run_event(tmp_path, issue("- [ ] 메달리온", AGENT, "Bot"), [])
    assert [c for c in calls if c[:2] == ["issue", "reopen"]]


def test_other_bots_are_still_left_alone(tmp_path):
    """이름이 비슷해도 다른 봇은 지금처럼 건너뛴다."""
    for i, who in enumerate(("cleverfox-agent-x[bot]", "app/aind-bot")):
        (tmp_path / str(i)).mkdir()
        out, calls = run_event(tmp_path / str(i), issue("- [ ] 칸", who, "Bot"), [])
        assert calls == [] and "봇" in out


@pytest.mark.parametrize(
    ("author", "editor", "reopened"),
    [
        ("o", None, False),  # 주인이 쓰고 고친 적 없음
        ("o", "CleverAIFox-not", False),  # 다른 사람이 마지막으로 고침: 상태는 본다
        (AGENT, None, True),  # 에이전트가 쓰고 고친 적 없음
        ("o", "cleverfox-agent", True),  # 주인의 이슈를 에이전트가 마지막으로 고침
        (AGENT, "o", False),  # 에이전트의 이슈를 주인이 고쳐 결정을 적음
    ],
)
def test_agent_cannot_write_user_decision(tmp_path, author, editor, reopened):
    """에이전트가 마지막으로 쓴 본문의 "안 한다(사용자 결정)"는 상태로 치지 않는다."""
    body = "- [ ] 화면 — 안 한다: 쓸 화면이 없다(사용자 결정 2026-12-27)"
    kind = "Bot" if author == AGENT else "User"
    _, calls = run_event(tmp_path, issue(body, author, kind), [], editor)
    reopen = [c for c in calls if c[:2] == ["issue", "reopen"]]
    assert bool(reopen) == reopened
    if reopened:
        assert "사용자 계정으로" in reopen[0][reopen[0].index("--comment") + 1]


def test_is_agent_accepts_every_spelling(ic):
    """REST, gh, GraphQL의 이름 모양을 모두 받고 다른 이름은 받지 않는다."""
    for name in ("cleverfox-agent[bot]", "app/cleverfox-agent", "cleverfox-agent"):
        assert ic.is_agent(name)
    for name in ("CleverAIFox", "aind-bot[bot]", "cleverfox-agent2", ""):
        assert not ic.is_agent(name)
