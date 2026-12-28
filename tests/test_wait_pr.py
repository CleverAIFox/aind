"""``template/scripts/wait_pr.py``(ship과 release의 병합 대기) 시험. gh는 가짜다."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/scripts/wait_pr.py"

FAKE_GH = """#!/usr/bin/env bash
case "$*" in
  "pr view "*state,autoMergeRequest*) echo "$PR_STATE $PR_AUTO" ;;
  "pr view "*) echo "$PR_STATE" ;;
  "pr checks "*--json*) echo "$PR_FAILED" ;;
  "pr checks "*) echo "검사 표" ;;
esac
"""


def wait(tmp_path: Path, *args: str, state: str, failed: str = "0", auto="true"):
    """가짜 gh로 기다림을 돌린다."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "gh").write_text(FAKE_GH, "utf-8")
    (bin_dir / "gh").chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "PR_STATE": state,
        "PR_FAILED": failed,
        "PR_AUTO": auto,
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], env=env, capture_output=True, text=True
    )


@pytest.mark.parametrize(
    ("state", "failed", "code", "message"),
    [
        ("MERGED", "0", 0, "병합됨."),
        ("CLOSED", "0", 1, "PR이 병합되지 않고 닫혔습니다. gh pr view work/x 로"),
        ("OPEN", "1", 1, "필수 검사가 실패했습니다. 이 브랜치(work/x)에서"),
    ],
)
def test_ship_wait(
    tmp_path: Path, state: str, failed: str, code: int, message: str
) -> None:
    """ship: 병합이면 0, 닫혔거나 필수 검사가 실패하면 1과 그 까닭."""
    r = wait(tmp_path, "work/x", state=state, failed=failed)
    assert r.returncode == code
    assert message in r.stdout


@pytest.mark.parametrize(
    ("state", "failed", "auto", "code", "message"),
    [
        ("MERGED", "0", "true", 0, "PR #7: 병합됨."),
        ("CLOSED", "0", "true", 1, "PR #7 이 병합되지 않고 닫혔습니다."),
        ("OPEN", "2", "true", 1, "PR #7 의 필수 검사가 실패했습니다."),
        ("OPEN", "0", "false", 1, "PR #7 에 자동 병합이 켜져 있지 않습니다."),
    ],
)
def test_release_wait(
    tmp_path: Path, state: str, failed: str, auto: str, code: int, message: str
) -> None:
    """release: 자동 병합이 꺼진 PR에서도 멈춘다."""
    r = wait(tmp_path, "--release", "7", state=state, failed=failed, auto=auto)
    assert r.returncode == code
    assert message in r.stdout
