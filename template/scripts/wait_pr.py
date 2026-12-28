#!/usr/bin/env python3
"""PR 하나가 필수 검사를 지나 병합될 때까지 기다린다(``just ship``, ``just release``).

병합되면 0, 닫혔거나 필수 검사가 실패했거나 30분이 지나면 1로 끝난다.
``--release``이면 자동 병합이 꺼진 PR도 멈추고, 메시지 앞에 PR 번호를 붙인다.
표준 라이브러리만 쓴다.

예:
    python3 scripts/wait_pr.py work/20261228-101010
    python3 scripts/wait_pr.py --release 152
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time

DEADLINE = 1800
PAUSE = 15
FAILED_JQ = '[.[] | select(.bucket == "fail" or .bucket == "cancel")] | length'


def gh(*args: str) -> str:
    """gh를 부르고 표준 출력을 돌려준다. 실패하면 빈 문자열."""
    p = subprocess.run(["gh", *args], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def failed_checks(pr: str) -> str:
    """실패하거나 취소된 필수 검사 수. 검사가 아직 없으면 gh가 오류를 내 빈 값이다."""
    return gh("pr", "checks", pr, "--required", "--json", "bucket", "--jq", FAILED_JQ)


def show_checks(pr: str) -> None:
    """필수 검사 표를 그대로 보인다."""
    subprocess.run(["gh", "pr", "checks", pr, "--required"])


def wait_ship(pr: str) -> int:
    """``just ship``의 기다림. pr은 브랜치 이름이다."""
    deadline = time.time() + DEADLINE
    while True:
        state = gh("pr", "view", pr, "--json", "state", "--jq", ".state")
        if state == "MERGED":
            print("병합됨.")
            return 0
        if state != "OPEN":
            print(f"PR이 병합되지 않고 닫혔습니다. gh pr view {pr} 로 확인하세요.")
            return 1
        failed = failed_checks(pr)
        if failed and failed != "0":
            print(
                f"필수 검사가 실패했습니다. 이 브랜치({pr})에서 고쳐 커밋하고 "
                "git push 하면 다시 검사합니다."
            )
            show_checks(pr)
            return 1
        if time.time() > deadline:
            print("30분 안에 병합되지 않았습니다. 병합되면 just sync를 실행하세요.")
            return 1
        time.sleep(PAUSE)


def wait_release(pr: str) -> int:
    """``just release``(aind)의 기다림. pr은 번호이고, 자동 병합이 꺼지면 멈춘다."""
    deadline = time.time() + DEADLINE
    while True:
        out = gh(
            "pr",
            "view",
            pr,
            "--json",
            "state,autoMergeRequest",
            "--jq",
            '"\\(.state) \\(.autoMergeRequest != null)"',
        )
        state, _, auto = out.partition(" ")
        if state == "MERGED":
            print(f"PR #{pr}: 병합됨.")
            return 0
        if state != "OPEN":
            print(f"PR #{pr} 이 병합되지 않고 닫혔습니다. 확인한 뒤 다시 실행하세요.")
            return 1
        failed = failed_checks(pr)
        if failed and failed != "0":
            print(f"PR #{pr} 의 필수 검사가 실패했습니다.")
            show_checks(pr)
            return 1
        if auto != "true":
            print(
                f"PR #{pr} 에 자동 병합이 켜져 있지 않습니다. "
                "병합할지 정한 뒤 다시 실행하세요."
            )
            return 1
        if time.time() > deadline:
            print(
                f"PR #{pr} 이 30분 안에 병합되지 않았습니다. "
                f"gh pr view {pr} 으로 확인하세요."
            )
            return 1
        time.sleep(PAUSE)


def main(argv: list[str] | None = None) -> int:
    """명령줄 입구."""
    p = argparse.ArgumentParser(description="PR 병합을 기다린다.")
    p.add_argument("pr", help="브랜치 이름(ship) 또는 PR 번호(--release)")
    p.add_argument("--release", action="store_true", help="aind just release의 방식")
    a = p.parse_args(argv)
    return wait_release(a.pr) if a.release else wait_ship(a.pr)


if __name__ == "__main__":
    sys.exit(main())
