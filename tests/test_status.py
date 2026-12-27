"""``just status`` 시험. GitHub는 가짜 ``gh``다. 읽기만 하는지도 본다."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/status.py"

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
open(os.environ["GH_LOG"], "a").write(json.dumps(args) + "\\n")
state = json.load(open(os.environ["GH_STATE"]))
if args[:2] == ["repo", "view"]:
    print("o/aind")
    sys.exit(0)
if args[0] == "api" and args[1].startswith("repos/"):
    # 보안 경보: repos/<주인>/<이름>/<종류>/alerts?... 또는 code-scanning/default-setup
    parts = args[1].split("?")[0].split("/")
    repo, kind = parts[1] + "/" + parts[2], parts[3]
    alerts = state.get(repo, {}).get("alerts", {})
    if parts[-1] == "default-setup":
        print(json.dumps({"state": alerts.get("setup", "configured")}))
        sys.exit(0)
    answer = alerts.get(kind, [])
    if isinstance(answer, str):
        print("gh: " + answer, file=sys.stderr)
        sys.exit(1)
    print(json.dumps(answer))
    sys.exit(0)
if args[:2] == ["api", "graphql"]:
    repo = next(a for a in args if a.startswith("owner=")).split("=")[1] + "/" + \\
        next(a for a in args if a.startswith("name=")).split("=")[1]
    kind = "adr"
else:
    repo = args[args.index("-R") + 1]
    kind = {"pr": "prs", "run": "runs", "issue": "issues"}[args[0]]
    if kind == "prs" and "merged" in args:
        kind = "merged"
answer = state.get(repo, {}).get(kind)
if answer == "FAIL":
    print("HTTP 503: Service Unavailable", file=sys.stderr)
    sys.exit(1)
if kind == "adr":
    entries = [{"name": n, "object": {"text": t}} for n, t in (answer or {}).items()]
    tree = {"entries": entries} if answer is not None else None
    print(json.dumps({"data": {"repository": {"object": tree}}}))
else:
    print(json.dumps(answer or []))
"""

ADR = "---\nstatus: {}\ndate: 2026-12-26\n---\n\n# 제목\n"


def run_status(tmp: Path, state: dict, repos: list[str]) -> tuple[str, str]:
    """가짜 gh로 status를 돌린다: (출력, gh 호출 기록)"""
    bin_dir = tmp / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH, "utf-8")
    (bin_dir / "gh").chmod(0o755)
    (tmp / "state.json").write_text(json.dumps(state), "utf-8")
    (tmp / "repos.txt").write_text("\n".join(repos) + "\n", "utf-8")
    log = tmp / "gh.log"
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "GH_STATE": str(tmp / "state.json"),
        "GH_LOG": str(log),
        "AIND_REPOS": str(tmp / "repos.txt"),
    }
    res = subprocess.run(
        [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True
    )
    assert res.returncode == 0, res.stderr
    return res.stdout, log.read_text("utf-8")


def row(out: str, name: str) -> list[str]:
    """표에서 저장소 한 줄의 칸들."""
    line = next(x for x in out.splitlines() if x.startswith(f"| {name} |"))
    return [c.strip() for c in line.strip("|").split(" | ")]


def test_status_fills_every_column(tmp_path: Path) -> None:
    """열린 PR, main의 실패한 검사, proposed ADR, 사람 이슈를 칸마다 채운다."""
    state = {
        "o/a": {
            "prs": [
                {
                    "number": 3,
                    "title": "feat: x",
                    "author": {"login": "fox"},
                    "autoMergeRequest": {"mergeMethod": "SQUASH"},
                    "statusCheckRollup": [{"conclusion": "FAILURE"}],
                },
                {
                    "number": 4,
                    "title": "docs: y",
                    "author": {"login": "bot"},
                    "autoMergeRequest": None,
                    "statusCheckRollup": [{"status": "IN_PROGRESS"}],
                },
            ],
            "runs": [
                {
                    "workflowName": "ci",
                    "conclusion": "failure",
                    "status": "completed",
                    "databaseId": 9,
                },
                {
                    "workflowName": "ci",
                    "conclusion": "success",
                    "status": "completed",
                    "databaseId": 8,
                },
                {
                    "workflowName": "renovate",
                    "conclusion": "success",
                    "status": "completed",
                    "databaseId": 7,
                },
                {
                    "workflowName": "renovate",
                    "conclusion": "failure",
                    "status": "completed",
                    "databaseId": 6,
                },
            ],
            "adr": {
                "0000-template.md": ADR.format("proposed"),
                "0001-a.md": ADR.format("accepted"),
                "0002-b.md": ADR.format("proposed"),
            },
            "issues": [{"number": 5, "title": "정할 것"}],
        }
    }
    out, _ = run_status(tmp_path, state, ["o/a"])
    _, prs, runs, _, adrs, issues, _ = row(out, "o/a")
    assert prs == (
        "#3 feat: x (fox, 자동 병합, 검사 실패); "
        "#4 docs: y (bot, 자동 병합 꺼짐, 검사 중)"
    )
    assert runs == "ci (failure, 실행 9)"
    assert adrs == "0002-b"
    assert issues == "#5 정할 것"


def test_status_shows_unreadable_cell_and_keeps_others(tmp_path: Path) -> None:
    """못 읽은 칸만 "못 읽음: 이유"이고, 나머지 칸과 다른 저장소는 그대로 보인다."""
    state = {
        "o/a": {"prs": "FAIL", "issues": [{"number": 1, "title": "x"}]},
        "o/b": {"runs": "FAIL"},
    }
    out, _ = run_status(tmp_path, state, ["o/a", "o/b"])
    a = row(out, "o/a")
    assert a[1] == "못 읽음: HTTP 503: Service Unavailable"
    assert a[5] == "#1 x"
    b = row(out, "o/b")
    assert b[1] == "없음"
    assert b[2].startswith("못 읽음: HTTP 503")
    assert b[3] == "없음"
    assert row(out, "o/aind")[1] == "없음"


def test_status_only_reads(tmp_path: Path) -> None:
    """gh 호출은 읽기뿐이다(만들기, 고치기, 닫기, 병합, 실행 없음)."""
    _, calls = run_status(tmp_path, {}, ["o/a"])
    writes = (
        "create",
        "edit",
        "close",
        "merge",
        "comment",
        "delete",
        "-X",
        "run rerun",
    )
    for line in calls.splitlines():
        words = json.loads(line)
        # REST로 읽는 것은 보안 경보(GET)뿐이다. -X가 없으면 gh api는 GET이다.
        rest = words[0] == "api" and words[1].startswith("repos/")
        if rest:
            assert "/alerts?" in words[1] or words[1].endswith("/default-setup")
        assert rest or words[1] in {"list", "view", "graphql"}, words
        assert not [w for w in writes if w in words], words
        queries = [w for w in words if w.startswith("query=")]
        assert all(q.removeprefix("query=").startswith("query") for q in queries)


def test_status_recipe_and_human_label() -> None:
    """just status가 있고, 설정 스크립트가 "사람" 라벨을 만든다."""
    justfile = (ROOT / "justfile").read_text("utf-8")
    assert "\nstatus:\n    python3 scripts/status.py\n" in justfile
    for script in (
        ROOT / "scripts/github-settings.sh",
        ROOT / "template/scripts/github-settings.sh.jinja",
    ):
        assert "gh label create 사람 " in script.read_text("utf-8"), script


def test_status_collects_unagreed(tmp_path: Path) -> None:
    """병합된 PR의 「합의에 없던 것」을 모은다. "없음", 칸 없음, 끝의 연결 줄은 뺀다."""
    body = "## 합의에 없던 것\n\n- 기본값을 30분으로 정했다\n- 이름은 x\n\nCloses #3\n"
    state = {
        "o/a": {
            "merged": [
                {"number": 9, "title": "b", "body": body},
                {"number": 7, "title": "a", "body": "## 합의에 없던 것\n\n없음\n"},
                {"number": 8, "title": "c", "body": "## 무엇\n\nx\n"},
            ]
        }
    }
    out, calls = run_status(tmp_path, state, ["o/a"])
    assert row(out, "o/a")[6] == "#9 기본값을 30분으로 정했다 / 이름은 x"
    assert row(out, "o/aind")[6] == "없음"
    merged = [json.loads(c) for c in calls.splitlines() if '"merged"' in c]
    # 버전 태그가 있으면 마지막 릴리스 뒤만 본다. 태그가 없는 얕은 클론(CI)은 전부 본다.
    tagged = subprocess.run(
        ["git", "describe", "--tags", "--abbrev=0"], cwd=ROOT, capture_output=True
    )
    assert merged
    assert all(("--search" in c) == (tagged.returncode == 0) for c in merged)


def code_alert(n: int, level: str) -> dict:
    """가짜 코드 검사 경보 하나."""
    return {
        "number": n,
        "rule": {"id": "py/x", "security_severity_level": level},
        "most_recent_instance": {"location": {"path": "a.py", "start_line": n}},
    }


def test_status_counts_security_alerts(tmp_path: Path) -> None:
    """경보가 있는 저장소는 종류와 등급별 수, 없는 저장소는 "없음"(aind#142)."""
    state = {
        "o/a": {
            "alerts": {
                "code-scanning": [
                    code_alert(1, "high"),
                    code_alert(2, "medium"),
                    code_alert(3, "medium"),
                ],
                "dependabot": [{"number": 4, "security_advisory": {"severity": "low"}}],
                "secret-scanning": [{"number": 5, "secret_type": "x"}],
            }
        },
        "o/off": {
            "alerts": {
                "code-scanning": "no analysis found (HTTP 404)",
                "setup": "not-configured",
                "dependabot": "Resource not accessible by integration (HTTP 403)",
            }
        },
    }
    out, _ = run_status(tmp_path, state, ["o/a", "o/clean", "o/off"])
    assert row(out, "o/a")[3] == (
        "코드 검사 high 1, medium 2; 의존성 low 1; 비밀값 비밀값 1"
    )
    assert row(out, "o/clean")[3] == "없음"
    # 못 읽으면 "없음"이 아니라 까닭을 보인다.
    assert row(out, "o/off")[3] == (
        "코드 검사 못 읽음: 코드 검사가 켜져 있지 않다; "
        "의존성 못 읽음: App 권한 없음(저장소 권한 Dependabot alerts 읽기가 필요하다)"
    )
