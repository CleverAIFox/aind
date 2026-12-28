"""guard.py의 에이전트 계정 검사(#112 5단계) 시험. 켜기 전에는 아무것도 바꾸지 않는다.

켜는 값은 Claude Code 설정 env의 ``AIND_AGENT_ACCOUNT=app``이다
(``python3 scripts/agent_token.py env``가 보여 준다). 이 시험은 켜지 않은 상태와
켠 상태를 모두 본다.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "template/.claude/hooks/guard.py"

BLOCKED_WHEN_ON = [
    "gh auth token",
    "gh auth login --with-token < t.txt",
    "gh auth switch -u CleverAIFox",
    "gh auth refresh -s repo",
    "gh auth setup-git",
    "GH_TOKEN=ghx gh pr merge 3",
    "export GH_CONFIG_DIR=~/.config/gh",
    "env GITHUB_TOKEN=x git push",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=credential.helper git push",
    "git -c credential.helper=osxkeychain push -u origin work/x",
    "git config --global credential.helper osxkeychain",
    "security find-internet-password -s github.com -w",
    "security find-generic-password -s cleverfox-agent-private-key -w",
    "cd x && gh auth token | pbcopy",
]

ALLOWED_WHEN_ON = [
    "just agent gh pr list",
    "just agent just ship 'feat: x'",
    "gh auth status",
    "gh pr list",
    "git push -u origin work/x",
    "git config user.name",
    "python3 scripts/keychain.py run just test",
    'gh issue comment 3 --body "gh auth token 은 막힌다"',
]


def guard(command: str, on: bool, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    """guard.py에 Bash 호출 하나를 넣는다."""
    env = {k: v for k, v in os.environ.items() if k != "AIND_AGENT_ACCOUNT"}
    env["CLAUDE_PROJECT_DIR"] = str(tmp_path)
    if on:
        env["AIND_AGENT_ACCOUNT"] = "app"
    event = {
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(tmp_path),
    }
    return subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


@pytest.mark.parametrize("command", BLOCKED_WHEN_ON)
def test_blocked_only_when_on(command: str, tmp_path: Path) -> None:
    """켜면 사용자 토큰과 자격 증명에 닿는 명령을 막고, 켜기 전에는 그대로 둔다."""
    on = guard(command, True, tmp_path)
    assert on.returncode == 2, f"막지 않음: {command}"
    assert "에이전트 계정(CleverFox-Agent)" in on.stderr
    assert "just agent" in on.stderr
    off = guard(command, False, tmp_path)
    assert off.returncode == 0, off.stderr


@pytest.mark.parametrize("command", ALLOWED_WHEN_ON)
def test_allowed_when_on(command: str, tmp_path: Path) -> None:
    """켜도 just agent, 읽기, 따옴표 안의 글은 통과한다."""
    assert guard(command, True, tmp_path).returncode == 0


def test_other_values_do_not_turn_it_on(tmp_path: Path) -> None:
    """app이 아닌 값으로는 켜지지 않는다."""
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path), "AIND_AGENT_ACCOUNT": "1"}
    event = {"tool_name": "Bash", "tool_input": {"command": "gh auth token"}}
    r = subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert r.returncode == 0
