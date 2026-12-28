#!/usr/bin/env python3
"""``just sync``: 병합 뒤 main을 최신으로 하고 끝난 브랜치와 무시된 파일을 정리한다.

aind와 템플릿이 같은 파일을 쓴다(aind#114). 차례:

1. main으로 바꾸고 ``git pull --ff-only``, ``git fetch --prune``
2. 끝난 원격 작업 브랜치 삭제(``prune_branches.py``. work/*·renovate/* 중 PR이
   병합·닫혔고 끝 커밋이 그 PR과 같은 것만)
3. ``just clean``
4. 템플릿으로 만든 저장소(``.copier-answers.yml``이 있음)면 기대는 vault 노트와
   aind 판이 바뀌었는지 본다(``upstream.py``, 막지 않음)
5. 원격에서 지워진 로컬 브랜치 삭제

하나가 실패하면 거기서 멈춘다. 표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(*cmd: str) -> None:
    """명령 하나를 돌린다. 실패하면 그 종료 코드로 끝낸다."""
    code = subprocess.run(cmd).returncode
    if code != 0:
        sys.exit(code)


def gone_branches() -> list[str]:
    """원격에서 지워진(``[gone]``) 로컬 브랜치."""
    out = subprocess.run(
        ["git", "branch", "--format", "%(refname:short) %(upstream:track)"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [
        p[0] for p in (line.split() for line in out.splitlines()) if p[1:] == ["[gone]"]
    ]


def main() -> int:
    """정리를 한 번 한다."""
    run("git", "switch", "main")
    run("git", "pull", "--ff-only")
    run("git", "fetch", "--prune")
    run("python3", str(HERE / "prune_branches.py"))
    run("just", "clean")
    if Path(".copier-answers.yml").exists() and (HERE / "upstream.py").exists():
        run("python3", str(HERE / "upstream.py"))
    for b in gone_branches():
        run("git", "branch", "-D", b)
    return 0


if __name__ == "__main__":
    sys.exit(main())
