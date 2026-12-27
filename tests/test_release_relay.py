"""``just release``의 예행연습(rehearse)과 이어 달리기(follow) 시험.

템플릿은 임시 폴더의 작은 copier 템플릿, 원격은 bare 저장소, GitHub는 가짜 ``gh``다.
진짜 저장소와 원격은 건드리지 않는다.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/release_relay.py"
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}

JUST_V1 = """default:
    @just --list

sync:
    @echo synced

import? 'project.just'
"""
PRE_COMMIT_OK = "repos: []\n"
PRE_COMMIT_FAIL = """repos:
  - repo: local
    hooks:
      - id: always-fails
        name: always fails
        entry: 실패
        language: fail
        files: .*
"""

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
state = json.load(open(os.environ["GH_STATE"]))
repo = args[args.index("-R") + 1]
info = state.get(repo, {})
if info == "FAIL":
    print("HTTP 503: Service Unavailable", file=sys.stderr)
    sys.exit(1)
if args[:2] == ["pr", "list"] and "--head" in args:
    branch = args[args.index("--head") + 1]
    for s in info.get("branches", {}).get(branch, []):
        print(s)
elif args[:2] == ["pr", "list"]:
    print(json.dumps(info.get("prs", [])))
elif args[:2] == ["pr", "checks"]:
    checks = [{"name": n, "bucket": "fail"} for n in info.get("failed", [])]
    print(json.dumps(checks + info.get("checks", [])))
elif args[:2] == ["workflow", "run"]:
    with open(os.environ["GH_STATE"] + ".log", "a") as log:
        log.write(" ".join(args) + "\\n")
"""


def git(path: Path, *args: str) -> str:
    """git을 돌려 출력을 돌려준다."""
    return subprocess.run(
        ["git", *args],
        cwd=path,
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV},
    ).stdout.strip()


def make_template(tmp: Path, just_v2: str, pre_commit_v2: str = PRE_COMMIT_OK) -> Path:
    """v1 태그와 그 뒤 커밋 하나(v2)가 있는 작은 템플릿."""
    tpl = tmp / "tpl"
    (tpl / "t").mkdir(parents=True)
    (tpl / "copier.yml").write_text(
        "_subdirectory: t\nproject_name:\n  type: str\n  default: x\n", "utf-8"
    )
    (tpl / "t/{{_copier_conf.answers_file}}.jinja").write_text(
        "{{ _copier_answers|to_nice_yaml }}", "utf-8"
    )
    (tpl / "t/justfile").write_text(JUST_V1, "utf-8")
    (tpl / "t/.pre-commit-config.yaml").write_text(PRE_COMMIT_OK, "utf-8")
    git(tpl, "init", "-q", "-b", "main")
    git(tpl, "add", "-A")
    git(tpl, "commit", "-q", "-m", "v1")
    git(tpl, "tag", "v1")
    (tpl / "t/justfile").write_text(just_v2, "utf-8")
    (tpl / "t/.pre-commit-config.yaml").write_text(pre_commit_v2, "utf-8")
    git(tpl, "commit", "-q", "-am", "v2")
    return tpl


def make_downstream(
    tmp: Path, tpl: Path, name: str, edit: str | None = None, branch: str | None = None
) -> None:
    """v1로 생성한 하위 저장소를 bare 원격(remotes/<이름>.git)에 올린다."""
    work = tmp / "work" / name
    run_copy(str(tpl), work, vcs_ref="v1", defaults=True, quiet=True)
    (work / "project.just").write_text("mine:\n    @echo mine\n", "utf-8")
    if edit:
        (work / "justfile").write_text(edit, "utf-8")
    git(work, "init", "-q", "-b", "main")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "init")
    remote = tmp / "remotes" / f"{name}.git"
    remote.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True
    )
    git(work, "push", "-q", str(remote), "main")
    if branch:
        git(work, "push", "-q", str(remote), f"main:refs/heads/{branch}")


def env_for(
    tmp: Path, repos: list[str], state: dict, local: dict | None = None
) -> dict:
    """가짜 gh, 목록 파일, 클론 주소를 담은 환경."""
    bin_dir = tmp / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "gh").write_text(FAKE_GH, "utf-8")
    (bin_dir / "gh").chmod(0o755)
    (tmp / "gh.json").write_text(json.dumps(state), "utf-8")
    local = local or {}
    lines = [f"{r} {local.get(r, '')}".rstrip() for r in repos]
    (tmp / "repos.txt").write_text("# 시험\n" + "\n".join(lines) + "\n", "utf-8")
    return {
        **os.environ,
        **GIT_ENV,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "GH_STATE": str(tmp / "gh.json"),
        "AIND_REPOS": str(tmp / "repos.txt"),
        "AIND_CLONE_BASE": str(tmp / "remotes"),
        "AIND_COPIER": f"{sys.executable} -m copier",
        "AIND_POLL": "0.05",
        "AIND_RELAY_TIMEOUT": "1",
    }


def relay(env: dict, *args: str) -> subprocess.CompletedProcess[str]:
    """release_relay.py를 돌린다."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )


JUST_V2 = JUST_V1.replace("@just --list", "@just --list --unsorted")


def test_rehearse_passes_clean_update(tmp_path: Path) -> None:
    """충돌 없이 갱신되고 레시피와 훅이 그대로면 통과한다."""
    tpl = make_template(tmp_path, JUST_V2)
    make_downstream(tmp_path, tpl, "o/a")
    env = env_for(tmp_path, ["o/a"], {})
    res = relay(env, "rehearse", str(tpl))
    assert res.returncode == 0, res.stdout + res.stderr
    assert "하위 저장소 1개 모두 통과" in res.stdout


def test_rehearse_stops_on_conflict(tmp_path: Path) -> None:
    """하위 저장소가 같은 줄을 고쳐 두면 충돌 표시로 멈춘다(태그 전)."""
    tpl = make_template(tmp_path, JUST_V2)
    make_downstream(tmp_path, tpl, "o/a")
    make_downstream(
        tmp_path, tpl, "o/b", edit=JUST_V1.replace("@just --list", "@just --list -u")
    )
    env = env_for(tmp_path, ["o/a", "o/b"], {})
    res = relay(env, "rehearse", str(tpl))
    assert res.returncode == 1
    assert "태그를 붙이지 않았습니다" in res.stdout
    assert "| o/b | 충돌 검사: 충돌 표시 1개(justfile)" in res.stdout
    assert "o/a" not in res.stdout


def test_rehearse_stops_on_stale_renovate_branch(tmp_path: Path) -> None:
    """닫힌 PR의 renovate 브랜치가 남아 있으면 멈춘다. 열린 PR이 있으면 괜찮다."""
    tpl = make_template(tmp_path, JUST_V2)
    make_downstream(tmp_path, tpl, "o/a", branch="renovate/aind-0.x")
    make_downstream(tmp_path, tpl, "o/b", branch="renovate/other")
    state = {
        "o/a": {"branches": {"renovate/aind-0.x": ["CLOSED"]}},
        "o/b": {"branches": {"renovate/other": ["CLOSED", "OPEN"]}},
    }
    res = relay(env_for(tmp_path, ["o/a", "o/b"], state), "rehearse", str(tpl))
    assert res.returncode == 1
    assert "닫힌 PR의 브랜치가 남음 renovate/aind-0.x" in res.stdout
    assert "o/b" not in res.stdout


def test_rehearse_stops_when_recipe_disappears(tmp_path: Path) -> None:
    """갱신 뒤 전에 있던 레시피가 사라지면 멈춘다."""
    tpl = make_template(tmp_path, JUST_V1.replace("sync:\n    @echo synced\n\n", ""))
    make_downstream(tmp_path, tpl, "o/a")
    res = relay(env_for(tmp_path, ["o/a"], {}), "rehearse", str(tpl))
    assert res.returncode == 1
    assert "레시피가 사라짐 sync" in res.stdout


def test_rehearse_stops_on_failing_hook(tmp_path: Path) -> None:
    """갱신 뒤 pre-commit이 실패하면 실패한 훅 이름을 내고 멈춘다."""
    tpl = make_template(tmp_path, JUST_V2, PRE_COMMIT_FAIL)
    make_downstream(tmp_path, tpl, "o/a")
    res = relay(env_for(tmp_path, ["o/a"], {}), "rehearse", str(tpl))
    assert res.returncode == 1
    assert "pre-commit: 실패한 훅 always-fails" in res.stdout


def test_rehearse_stops_when_github_unreadable(tmp_path: Path) -> None:
    """GitHub를 못 읽으면 통과로 보지 않는다."""
    tpl = make_template(tmp_path, JUST_V2)
    make_downstream(tmp_path, tpl, "o/a", branch="renovate/x")
    res = relay(env_for(tmp_path, ["o/a"], {"o/a": "FAIL"}), "rehearse", str(tpl))
    assert res.returncode == 1
    assert "renovate 브랜치 조회: HTTP 503" in res.stdout


def local_repo(path: Path, dirty: bool = False) -> Path:
    """sync 레시피가 있는 로컬 폴더."""
    path.mkdir(parents=True)
    (path / "justfile").write_text("sync:\n    @echo synced\n", "utf-8")
    git(path, "init", "-q", "-b", "main")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "init")
    if dirty:
        (path / "draft.md").write_text("작업 중\n", "utf-8")
    return path


def pr(number: int, state: str, version: str = "0.8.0") -> dict:
    """Renovate 갱신 PR 하나."""
    return {
        "number": number,
        "state": state,
        "title": f"chore(deps): update dependency aind to v{version}",
        "headRefName": "renovate/aind-0.x",
    }


def test_follow_reports_each_repo_and_keeps_going(tmp_path: Path) -> None:
    """병합됨·검사 실패·PR 없음·닫힘·조회 실패·커밋 안 한 파일·경로 없음을 한 표에."""
    names = ["o/ok", "o/red", "o/none", "o/closed", "o/down", "o/dirty", "o/nopath"]
    state = {
        "o/ok": {"prs": [pr(1, "MERGED")]},
        "o/red": {"prs": [pr(2, "OPEN")], "failed": ["check"]},
        "o/none": {"prs": [pr(3, "MERGED", "0.7.0")]},
        "o/closed": {"prs": [pr(4, "CLOSED")]},
        "o/down": "FAIL",
        "o/dirty": {"prs": [pr(5, "MERGED")]},
        "o/nopath": {"prs": [pr(6, "MERGED")]},
    }
    local = {
        "o/ok": local_repo(tmp_path / "l/ok"),
        "o/dirty": local_repo(tmp_path / "l/dirty", dirty=True),
        "o/nopath": tmp_path / "l/없음",
    }
    res = relay(env_for(tmp_path, names, state, local), "follow", "0.8.0")
    assert res.returncode == 1
    out = res.stdout
    assert "| o/ok | #1 | 병합됨 | 끝남 |  |" in out
    assert "| o/red | #2 | 실패 | - | 필수 검사 실패: check |" in out
    assert "| o/none | - | - | - | 갱신 PR 대기: 시간 안에 끝나지 않음 |" in out
    assert "| o/closed | #4 | 실패 | - | 갱신 PR이 병합되지 않고 닫힘 |" in out
    assert "| o/down | - | - | - | GitHub 조회 실패: HTTP 503" in out
    assert "| o/dirty | #5 | 병합됨 | 건너뜀 | 커밋하지 않은 파일 1개가 있어" in out
    assert "| o/nopath | #6 | 병합됨 | 건너뜀 | 로컬 폴더 없음:" in out
    assert (tmp_path / "l/dirty/draft.md").exists()


def test_follow_nudges_renovate_when_checks_pass_without_automerge(
    tmp_path: Path,
) -> None:
    """자동 병합 없이 검사를 통과한 PR이면 Renovate를 다시 부른다(ADR-0017)."""
    title = "chore(deps): update dependency aind to v0.8.0"
    passed = [{"name": "check", "bucket": "pass"}]
    state = {
        "o/own": {
            "prs": [
                {
                    "number": 1,
                    "state": "OPEN",
                    "title": title,
                    "headRefName": "renovate/aind",
                    "autoMergeRequest": None,
                }
            ],
            "checks": passed,
        },
        "o/gh": {
            "prs": [
                {
                    "number": 2,
                    "state": "OPEN",
                    "title": title,
                    "headRefName": "renovate/aind",
                    "autoMergeRequest": {"m": 1},
                }
            ],
            "checks": passed,
        },
        "o/wait": {
            "prs": [
                {
                    "number": 3,
                    "state": "OPEN",
                    "title": title,
                    "headRefName": "renovate/aind",
                    "autoMergeRequest": None,
                }
            ],
            "checks": [{"name": "check", "bucket": "pending"}],
        },
    }
    env = env_for(tmp_path, ["o/own", "o/gh", "o/wait"], state)
    res = relay(env, "follow", "0.8.0")
    assert res.returncode == 1
    log = (tmp_path / "gh.json.log").read_text("utf-8").splitlines()
    # 한 번 부른 뒤에는 AIND_NUDGE_EVERY(기본 300초) 동안 다시 부르지 않는다.
    assert log == [
        "workflow run renovate.yml -R CleverAIFox/aind --ref main -f repo=o/own"
    ]


def test_follow_succeeds_with_result_only(tmp_path: Path) -> None:
    """모두 끝나면 0으로 끝나고 이유 칸이 비어 있다."""
    state = {"o/ok": {"prs": [pr(1, "MERGED")]}}
    local = {"o/ok": local_repo(tmp_path / "l/ok")}
    res = relay(env_for(tmp_path, ["o/ok"], state, local), "follow", "0.8.0")
    assert res.returncode == 0, res.stdout
    assert "| o/ok | #1 | 병합됨 | 끝남 |  |" in res.stdout


def test_release_rehearses_before_tag_and_follows_after_watch() -> None:
    """release는 태그 전에 예행연습, Renovate 실행을 지켜본 뒤 이어 달리기."""
    text = (ROOT / "justfile").read_text("utf-8")
    body = text.split("\nrelease version:")[1]
    rehearse = body.index("release_relay.py rehearse")
    tag = body.index("gh release create")
    watch = body.index("gh run watch")
    follow = body.index('release_relay.py follow "$1"')
    assert rehearse < tag < watch < follow


def test_repo_list_is_not_in_code() -> None:
    """하위 저장소 이름은 repos.txt에만 있다."""
    names = [
        line.split()[0]
        for line in (ROOT / "repos.txt").read_text("utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert names
    for script in (ROOT / "scripts").glob("*.py"):
        code = script.read_text("utf-8")
        assert not [n for n in names if n in code], script


@pytest.mark.parametrize("args", [[], ["follow"], ["nope"]])
def test_usage(args: list[str]) -> None:
    """잘못 부르면 쓰는 법을 내고 2로 끝난다."""
    res = subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True
    )
    assert res.returncode == 2
    assert "쓰는 법" in res.stdout
