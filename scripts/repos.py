"""``repos.txt``(하위 저장소 목록)와 결과표를 다루는 공용 도구.

``just release``(release_relay.py)와 ``just status``(status.py)가 같이 쓴다.
저장소 이름은 코드에 적지 않고 ``repos.txt``에서만 읽는다. 표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = float(os.environ.get("AIND_GH_TIMEOUT", "60"))


class Failed(Exception):
    """명령이 실패했거나 답이 없었다. 메시지가 이유다."""


@dataclass
class Repo:
    """하위 저장소 하나."""

    name: str
    path: Path | None


def load(path: Path | None = None) -> list[Repo]:
    """목록 파일을 읽는다. 기본은 저장소 루트의 repos.txt, AIND_REPOS로 바꾼다."""
    path = path or Path(os.environ.get("AIND_REPOS", ROOT / "repos.txt"))
    repos = []
    for raw in path.read_text("utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        name, *rest = line.split()
        local = Path(os.path.expanduser(rest[0])) if rest else None
        repos.append(Repo(name, local))
    return repos


def run(
    cmd: list[str],
    cwd: Path | None = None,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
) -> str:
    """명령을 돌려 표준 출력을 돌려준다. 실패나 시간 초과는 Failed(마지막 오류 줄)."""
    try:
        res = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout or TIMEOUT,
            stdin=subprocess.DEVNULL,
            env=env,
        )
    except subprocess.TimeoutExpired as e:
        raise Failed(f"{' '.join(cmd[:2])}: {e.timeout:g}초 안에 답이 없음") from e
    except FileNotFoundError as e:
        raise Failed(f"{cmd[0]}: 명령이 없음") from e
    if res.returncode != 0:
        lines = [x for x in (res.stderr + "\n" + res.stdout).splitlines() if x.strip()]
        raise Failed(lines[-1].strip() if lines else f"종료 코드 {res.returncode}")
    return res.stdout


def table(header: list[str], rows: list[list[str]]) -> str:
    """마크다운 표. 칸 안의 |와 줄바꿈은 바꿔 쓴다."""

    def cell(x: str) -> str:
        return x.replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)
