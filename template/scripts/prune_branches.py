#!/usr/bin/env python3
"""``just sync``의 원격 브랜치 정리: 끝난 작업 브랜치를 origin에서 지운다.

- 대상은 ``work/*``와 ``renovate/*``뿐이다. ``main``은 어떤 경우에도 지우지 않는다.
- 지우는 조건: 그 브랜치의 PR이 병합되었거나 닫혔고, 열린 PR이 없고,
  브랜치 끝 커밋이 마지막 PR의 마지막 커밋과 같다. 닫힌 뒤 새 커밋이 있으면 둔다.
- PR이 없는 브랜치는 보여 주기만 한다.
- 원격 브랜치 목록이나 PR 상태를 하나라도 못 읽으면(503, 시간 초과 등)
  아무것도 지우지 않고 이유를 출력한 뒤 1로 끝난다.
- 지울 때는 읽은 끝 커밋을 조건으로 건다(``--force-with-lease=<ref>:<커밋>``).
  그 사이 누가 새 커밋을 올렸으면 git이 지우지 않는다.
- ``--dry-run``이면 보여 주기만 한다.

표준 라이브러리만 쓴다. GitHub는 ``gh``로 읽는다.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass

PREFIXES = ("work/", "renovate/")
PROTECTED = {"main"}
TIMEOUT = float(os.environ.get("AIND_GH_TIMEOUT", "30"))


class LookupFailed(Exception):
    """GitHub나 원격 상태를 읽지 못했다."""


@dataclass
class Verdict:
    """브랜치 하나의 판정."""

    branch: str
    delete: bool
    reason: str


def run(cmd: list[str]) -> str:
    """명령을 돌려 표준 출력을 돌려준다. 실패나 시간 초과는 LookupFailed."""
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise LookupFailed(f"{' '.join(cmd[:3])}: {TIMEOUT:g}초 안에 답이 없음") from e
    if res.returncode != 0:
        msg = (res.stderr or res.stdout).strip().splitlines()
        raise LookupFailed(f"{' '.join(cmd[:3])}: {msg[-1] if msg else res.returncode}")
    return res.stdout


def remote_branches() -> dict[str, str]:
    """origin의 대상 브랜치와 끝 커밋."""
    out = run(["git", "ls-remote", "--heads", "origin"])
    heads: dict[str, str] = {}
    for line in out.splitlines():
        sha, _, ref = line.partition("\t")
        name = ref.removeprefix("refs/heads/")
        if name.startswith(PREFIXES) and name not in PROTECTED:
            heads[name] = sha
    return heads


def pulls(branch: str) -> list[dict]:
    """그 브랜치를 머리로 한 PR 전부(열림·닫힘·병합)."""
    out = run(
        [
            "gh",
            "pr",
            "list",
            "--state",
            "all",
            "--head",
            branch,
            "--limit",
            "100",
            "--json",
            "number,state,headRefOid",
        ]
    )
    try:
        data = json.loads(out)
    except json.JSONDecodeError as e:
        raise LookupFailed(f"{branch}: PR 목록을 해석하지 못함") from e
    if not isinstance(data, list):
        raise LookupFailed(f"{branch}: PR 목록 형식이 다름")
    return data


def judge(branch: str, sha: str, prs: list[dict]) -> Verdict:
    """지울지 정한다."""
    if branch in PROTECTED:
        return Verdict(branch, False, "보호 브랜치")
    if not prs:
        return Verdict(branch, False, "PR 없음")
    if any(p["state"] == "OPEN" for p in prs):
        return Verdict(branch, False, "열린 PR 있음")
    last = max(prs, key=lambda p: p["number"])
    if last["headRefOid"] != sha:
        return Verdict(branch, False, f"#{last['number']} 뒤에 새 커밋 있음")
    word = "병합됨" if last["state"] == "MERGED" else "닫힘"
    return Verdict(branch, True, f"#{last['number']} {word}")


def main(argv: list[str]) -> int:
    """정리를 한 번 돌린다."""
    dry = "--dry-run" in argv
    try:
        heads = remote_branches()
        verdicts = [judge(b, sha, pulls(b)) for b, sha in sorted(heads.items())]
    except LookupFailed as e:
        print(f"원격 브랜치 정리: 아무것도 지우지 않았습니다. 상태를 못 읽음 — {e}")
        return 1
    if not verdicts:
        return 0
    doomed = [v for v in verdicts if v.delete]
    for v in verdicts:
        mark = "지움" if v.delete and not dry else "지울 것" if v.delete else "둠"
        print(f"원격 브랜치 {v.branch}: {mark} ({v.reason})")
    if dry or not doomed:
        return 0
    leases = [
        f"--force-with-lease=refs/heads/{v.branch}:{heads[v.branch]}" for v in doomed
    ]
    refs = [f":refs/heads/{v.branch}" for v in doomed]
    res = subprocess.run(["git", "push", "--quiet", *leases, "origin", *refs])
    return res.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
