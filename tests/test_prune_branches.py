"""``just sync``의 원격 브랜치 정리 시험.

원격은 임시 폴더의 bare 저장소, GitHub는 가짜 ``gh``다. 실제 원격은 건드리지 않는다.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/scripts/prune_branches.py"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}

# 브랜치 이름 → 가짜 gh가 돌려줄 것. "tip"/"old"는 그 브랜치의 끝/이전 커밋으로 바뀐다.
SCENARIO: dict[str, object] = {
    "work/merged": [{"number": 1, "state": "MERGED", "headRefOid": "tip"}],
    "work/closed": [{"number": 2, "state": "CLOSED", "headRefOid": "tip"}],
    "renovate/lodash": [{"number": 3, "state": "MERGED", "headRefOid": "tip"}],
    "work/open": [{"number": 4, "state": "OPEN", "headRefOid": "tip"}],
    "work/reopened": [
        {"number": 5, "state": "CLOSED", "headRefOid": "tip"},
        {"number": 6, "state": "OPEN", "headRefOid": "tip"},
    ],
    "work/nopr": [],
    "work/later": [{"number": 7, "state": "CLOSED", "headRefOid": "old"}],
    "feature/x": [{"number": 8, "state": "MERGED", "headRefOid": "tip"}],
    "main": [{"number": 9, "state": "MERGED", "headRefOid": "tip"}],
}
DELETED = {"work/merged", "work/closed", "renovate/lodash"}

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys, time
args = sys.argv[1:]
branch = args[args.index("--head") + 1]
answer = json.load(open(os.environ["GH_PRS"]))[branch]
if answer == "503":
    print("HTTP 503: Service Unavailable", file=sys.stderr)
    sys.exit(1)
if answer == "hang":
    time.sleep(5)
print(json.dumps(answer))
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


def remote_heads(remote: Path) -> set[str]:
    """bare 원격의 브랜치 이름."""
    out = git(remote, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    return set(out.split())


@pytest.fixture
def setup(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    """원격과 클론을 만들고 브랜치마다 커밋 둘을 올린다.

    돌려주는 값: (클론, 원격, 브랜치별 끝 커밋)
    """
    remote = tmp_path / "remote.git"
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True
    )
    clone.mkdir()
    git(clone, "init", "-q", "-b", "main")
    git(clone, "commit", "-q", "--allow-empty", "-m", "처음")
    git(clone, "remote", "add", "origin", str(remote))
    git(clone, "push", "-q", "origin", "main")
    tips: dict[str, str] = {}
    olds: dict[str, str] = {}
    for b in SCENARIO:
        if b != "main":
            git(clone, "switch", "-q", "-c", b, "main")
            git(clone, "commit", "-q", "--allow-empty", "-m", f"{b} 1")
            olds[b] = git(clone, "rev-parse", "HEAD")
            git(clone, "commit", "-q", "--allow-empty", "-m", f"{b} 2")
            git(clone, "push", "-q", "origin", b)
        tips[b] = git(clone, "rev-parse", b)
        olds.setdefault(b, tips[b])
    git(clone, "switch", "-q", "main")
    resolved = {
        b: [
            {**p, "headRefOid": {"tip": tips[b], "old": olds[b]}[p["headRefOid"]]}
            for p in prs  # type: ignore[union-attr]
        ]
        for b, prs in SCENARIO.items()
    }
    (tmp_path / "prs.json").write_text(json.dumps(resolved), "utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH, "utf-8")
    (bin_dir / "gh").chmod(0o755)
    return clone, remote, tips


def prune(
    clone: Path, *args: str, override: dict[str, object] | None = None
) -> subprocess.CompletedProcess[str]:
    """정리 스크립트를 가짜 gh로 돌린다. override로 브랜치 답을 바꾼다."""
    prs = clone.parent / "prs.json"
    if override:
        data = json.loads(prs.read_text("utf-8"))
        prs.write_text(json.dumps({**data, **override}), "utf-8")
    env = {
        **os.environ,
        **GIT_ENV,
        "PATH": f"{clone.parent / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "GH_PRS": str(prs),
        "AIND_GH_TIMEOUT": "1",
    }
    return subprocess.run(
        ["python3", str(SCRIPT), *args],
        cwd=clone,
        env=env,
        capture_output=True,
        text=True,
    )


def test_deletes_only_finished_work_branches(setup) -> None:
    """병합됨·닫힘만 지우고 열림·PR 없음·닫힌 뒤 새 커밋·대상 밖·main은 둔다."""
    clone, remote, _ = setup
    before = remote_heads(remote)
    res = prune(clone)
    assert res.returncode == 0, res.stdout + res.stderr
    assert remote_heads(remote) == before - DELETED
    out = res.stdout
    assert "work/nopr: 둠 (PR 없음)" in out
    assert "work/open: 둠 (열린 PR 있음)" in out
    assert "work/reopened: 둠 (열린 PR 있음)" in out
    assert "work/later: 둠 (#7 뒤에 새 커밋 있음)" in out
    assert "work/merged: 지움 (#1 병합됨)" in out
    assert "work/closed: 지움 (#2 닫힘)" in out
    assert "main" not in out
    assert "feature/x" not in out


def test_dry_run_deletes_nothing(setup) -> None:
    """--dry-run은 보여 주기만 한다."""
    clone, remote, _ = setup
    before = remote_heads(remote)
    res = prune(clone, "--dry-run")
    assert res.returncode == 0
    assert remote_heads(remote) == before
    assert "work/merged: 지울 것 (#1 병합됨)" in res.stdout


@pytest.mark.parametrize(
    ("answer", "reason"), [("503", "HTTP 503"), ("hang", "1초 안에 답이 없음")]
)
def test_lookup_failure_deletes_nothing(setup, answer: str, reason: str) -> None:
    """PR 상태를 하나라도 못 읽으면 아무것도 지우지 않고 이유를 낸다."""
    clone, remote, _ = setup
    before = remote_heads(remote)
    res = prune(clone, override={"work/open": answer})
    assert res.returncode == 1
    assert remote_heads(remote) == before
    assert "아무것도 지우지 않았습니다" in res.stdout
    assert reason in res.stdout


def test_remote_unreachable_deletes_nothing(setup) -> None:
    """원격 목록을 못 읽어도 멈춘다."""
    clone, _, _ = setup
    git(clone, "remote", "set-url", "origin", str(clone.parent / "없음.git"))
    res = prune(clone)
    assert res.returncode == 1
    assert "아무것도 지우지 않았습니다" in res.stdout


def test_branch_moved_after_lookup_is_kept(setup, monkeypatch) -> None:
    """읽은 뒤 누가 새 커밋을 올리면 그 브랜치는 지우지 않는다(끝 커밋 조건)."""
    clone, remote, tips = setup
    spec = importlib.util.spec_from_file_location("prune_branches", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "prune_branches", mod)
    spec.loader.exec_module(mod)
    monkeypatch.chdir(clone)
    real = mod.remote_branches

    def stale() -> dict[str, str]:
        heads = real()
        git(clone, "switch", "-q", "work/merged")
        git(clone, "commit", "-q", "--allow-empty", "-m", "늦은 커밋")
        git(clone, "push", "-q", "origin", "work/merged")
        git(clone, "switch", "-q", "main")
        return heads

    monkeypatch.setattr(mod, "remote_branches", stale)
    monkeypatch.setenv(
        "PATH", f"{clone.parent / 'bin'}{os.pathsep}{os.environ['PATH']}"
    )
    monkeypatch.setenv("GH_PRS", str(clone.parent / "prs.json"))
    for k, v in GIT_ENV.items():
        monkeypatch.setenv(k, v)
    mod.main([])
    assert "work/merged" in remote_heads(remote)
    assert git(remote, "rev-parse", "work/merged") != tips["work/merged"]


@pytest.mark.parametrize(
    ("justfile", "script"),
    [
        ("justfile", "template/scripts/sync.py"),
        ("template/justfile.jinja", "scripts/sync.py"),
    ],
)
def test_sync_prunes_before_clean(justfile: str, script: str) -> None:
    """aind와 템플릿의 sync가 같은 sync.py를 부르고, 그 안은 prune 다음 clean이다."""
    text = (ROOT / justfile).read_text("utf-8")
    sync = text.split("\nsync:")[1].split("\n\n")[0]
    lines = [line.strip() for line in sync.strip().splitlines()]
    assert lines.count(f"python3 {script}") == 1
    body = (ROOT / "template/scripts/sync.py").read_text("utf-8").split("def main()")[1]
    assert body.count('"prune_branches.py"') == 1
    assert body.count('run("just", "clean")') == 1
    assert body.index('"prune_branches.py"') < body.index('run("just", "clean")')
