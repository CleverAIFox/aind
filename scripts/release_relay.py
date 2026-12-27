#!/usr/bin/env python3
"""``just release``의 앞뒤: 태그 전 예행연습(rehearse)과 태그 뒤 이어 달리기(follow).

rehearse [템플릿 폴더]
    하위 저장소마다(repos.txt) 차례로 본다. 하나라도 어긋나면 1로 끝나고
    태그를 붙이지 않는다.
    1. 원격에 닫히거나 병합된 PR의 ``renovate/*`` 브랜치가 남았는가
       (남으면 Renovate가 갱신을 막는다)
    2. 임시 폴더에 새로 클론하고 원격을 뗀다(진짜 저장소와 원격은 건드리지 않는다)
    3. ``_src_path``를 로컬 템플릿으로 바꿔 ``copier update --conflict inline``
    4. 충돌 표시 0, ``.rej`` 0, ``just --summary``가 돌고 갱신 전 레시피가 모두 남음
    5. 작업 브랜치에서 ``pre-commit run --all-files`` 통과

follow <버전>
    하위 저장소마다 Renovate의 템플릿 갱신 PR(제목이 ``to v<버전>``으로 끝남)을
    기다린다. 병합되면 로컬 폴더에서 ``just sync``. 커밋하지 않은 파일이 있으면
    sync하지 않고 알린다.
    한 저장소가 실패해도 나머지는 계속하고, 끝에 결과표 하나를 낸다.
    PR이 GitHub 자동 병합 없이(``platformAutomerge: false``) 열려 있고 필수 검사가
    모두 통과했으면, 병합할 Renovate를 그 저장소에 대해 다시 부른다. Renovate는 다음
    실행에서 스스로 병합 API를 부르기 때문이다(ADR-0017). 같은 PR에는
    ``AIND_NUDGE_EVERY``초(기본 300)에 한 번만 부른다.

성공하면 결과만, 실패하면 멈춘 단계와 이유만 보여 준다(ADR-0010).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repos as rp  # noqa: E402

GIT_ID = ["-c", "user.name=aind-rehearsal", "-c", "user.email=rehearsal@invalid"]
MARKER = re.compile(r"^(<<<<<<<|>>>>>>>) ", re.M)


def clone_url(name: str) -> str:
    """클론 주소. 시험은 AIND_CLONE_BASE로 로컬 폴더를 가리킨다."""
    base = os.environ.get("AIND_CLONE_BASE", "https://github.com")
    return f"{base}/{name}.git"


def copier_cmd() -> list[str]:
    """Copier를 실행하는 명령. 기본은 just new와 같은 ``uvx copier``."""
    return shlex.split(os.environ.get("AIND_COPIER", "uvx copier"))


def recipes(path: Path) -> set[str]:
    """``just --summary``의 레시피 이름."""
    return set(rp.run(["just", "--summary"], cwd=path).split())


def stale_renovate(name: str) -> list[str]:
    """원격에 남은 renovate/* 중 열린 PR이 없고 닫히거나 병합된 PR만 있는 브랜치."""
    out = rp.run(["git", "ls-remote", "--heads", clone_url(name)])
    left = []
    for line in out.splitlines():
        branch = line.partition("\t")[2].removeprefix("refs/heads/")
        if not branch.startswith("renovate/"):
            continue
        states = rp.run(
            [
                "gh",
                "pr",
                "list",
                "-R",
                name,
                "--head",
                branch,
                "--state",
                "all",
                "--json",
                "state",
                "--jq",
                ".[].state",
            ]
        ).split()
        if states and "OPEN" not in states:
            left.append(branch)
    return left


def rehearse_one(name: str, template: Path, work: Path) -> str | None:
    """한 저장소의 예행연습. 통과하면 None, 아니면 '단계: 이유'."""
    step = "renovate 브랜치 조회"
    try:
        if left := stale_renovate(name):
            return f"{step}: 닫힌 PR의 브랜치가 남음 {', '.join(left)}"
        step = "클론"
        path = work / name.replace("/", "__")
        rp.run(["git", "clone", "-q", clone_url(name), str(path)], timeout=300)
        rp.run(["git", "remote", "remove", "origin"], cwd=path)
        step = "갱신 전 레시피"
        before = recipes(path)
        step = "갱신 준비"
        answers = path / ".copier-answers.yml"
        text = answers.read_text("utf-8")
        text = re.sub(r"(?m)^_src_path: .*$", f"_src_path: {template}", text)
        if text != answers.read_text("utf-8"):
            answers.write_text(text, "utf-8")
            rp.run(["git", *GIT_ID, "commit", "-q", "-am", "rehearsal"], cwd=path)
        step = "copier update"
        rp.run(
            [
                *copier_cmd(),
                "update",
                "--defaults",
                "--vcs-ref",
                "HEAD",
                "--conflict",
                "inline",
                "--trust",
            ],
            cwd=path,
            timeout=600,
        )
        step = "충돌 검사"
        # 충돌한 파일은 병합 단계마다 한 번씩 나오므로 한 번으로 줄인다.
        files = sorted(
            set(
                rp.run(
                    ["git", "ls-files", "-co", "--exclude-standard"], cwd=path
                ).splitlines()
            )
        )
        marked = [f for f in files if has_marker(path / f)]
        rej = [f for f in files if f.endswith(".rej")]
        if marked or rej:
            names = ", ".join(marked)
            return f"{step}: 충돌 표시 {len(marked)}개({names}), .rej {len(rej)}개"
        step = "just --summary"
        lost = before - recipes(path)
        if lost:
            return f"{step}: 레시피가 사라짐 {', '.join(sorted(lost))}"
        step = "pre-commit"
        if (path / ".pre-commit-config.yaml").exists():
            rp.run(["git", "switch", "-q", "-c", "work/rehearsal"], cwd=path)
            rp.run(["git", "add", "-A"], cwd=path)
            hooks(path)
    except rp.Failed as e:
        return f"{step}: {e}"
    return None


def has_marker(path: Path) -> bool:
    """충돌 표시가 든 텍스트 파일인가."""
    try:
        return bool(MARKER.search(path.read_text("utf-8")))
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        return False


def hooks(path: Path) -> None:
    """pre-commit 전체. 실패하면 실패한 훅 이름으로 Failed."""
    try:
        res = subprocess.run(
            ["pre-commit", "run", "--all-files"],
            cwd=path,
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=900,
        )
    except subprocess.TimeoutExpired as e:
        raise rp.Failed("pre-commit: 900초 안에 끝나지 않음") from e
    if res.returncode != 0:
        failed = re.findall(r"^- hook id: (\S+)", res.stdout, re.M)
        raise rp.Failed(f"실패한 훅 {', '.join(failed) or '알 수 없음'}")


def rehearse(template: Path) -> int:
    """모든 하위 저장소 예행연습. 하나라도 실패하면 표를 내고 1."""
    results = []
    with tempfile.TemporaryDirectory(prefix="aind-rehearsal-") as tmp:
        for repo in rp.load():
            results.append((repo.name, rehearse_one(repo.name, template, Path(tmp))))
    failed = [(n, r) for n, r in results if r]
    if not failed:
        print(f"예행연습: 하위 저장소 {len(results)}개 모두 통과")
        return 0
    print("예행연습이 실패해 태그를 붙이지 않았습니다.")
    print(rp.table(["저장소", "멈춘 단계와 이유"], [[n, r] for n, r in failed]))
    return 1


@dataclass
class Follow:
    """이어 달리기 중인 저장소 하나의 상태."""

    repo: rp.Repo
    pr: str = "-"
    merged: str = "-"
    sync: str = "-"
    reason: str = ""
    done: bool = False
    nudged: float = float("-inf")


def find_pr(name: str, version: str) -> dict | None:
    """Renovate의 템플릿 갱신 PR."""
    out = rp.run(
        [
            "gh",
            "pr",
            "list",
            "-R",
            name,
            "--state",
            "all",
            "--limit",
            "30",
            "--json",
            "number,state,title,headRefName,autoMergeRequest",
        ]
    )
    for pr in json.loads(out):
        if pr["headRefName"].startswith("renovate/") and pr["title"].endswith(
            f"to v{version}"
        ):
            return pr
    return None


def required_checks(name: str, number: int) -> list[dict]:
    """필수 검사마다 이름과 상태(bucket: pass, fail, pending, skipping, cancel)."""
    try:
        out = rp.run(
            [
                "gh",
                "pr",
                "checks",
                str(number),
                "-R",
                name,
                "--required",
                "--json",
                "name,bucket",
            ]
        )
    except rp.Failed as e:
        # 검사가 아직 하나도 등록되지 않았으면 gh가 오류를 낸다. 기다린다.
        if "no required checks" in str(e) or "no checks" in str(e):
            return []
        raise
    return json.loads(out or "[]")


def nudge(f: Follow, pr: dict, checks: list[dict]) -> None:
    """자동 병합 없이 검사를 통과한 PR이면 Renovate를 그 저장소에 대해 다시 부른다."""
    if pr.get("autoMergeRequest") or not checks:
        return
    if any(c["bucket"] not in ("pass", "skipping") for c in checks):
        return
    every = float(os.environ.get("AIND_NUDGE_EVERY", "300"))
    if time.monotonic() - f.nudged < every:
        return
    rp.run(
        [
            "gh",
            "workflow",
            "run",
            "renovate.yml",
            "-R",
            "CleverAIFox/aind",
            "--ref",
            "main",
            "-f",
            f"repo={f.repo.name}",
        ]
    )
    f.nudged = time.monotonic()


def step(f: Follow, version: str) -> None:
    """저장소 하나를 한 번 본다. 끝나면 f.done."""
    try:
        pr = find_pr(f.repo.name, version)
        if pr is None:
            return
        f.pr = f"#{pr['number']}"
        if pr["state"] == "CLOSED":
            f.merged, f.reason, f.done = "실패", "갱신 PR이 병합되지 않고 닫힘", True
            return
        if pr["state"] == "OPEN":
            checks = required_checks(f.repo.name, pr["number"])
            bad = [c["name"] for c in checks if c["bucket"] in ("fail", "cancel")]
            if bad:
                f.merged, f.done = "실패", True
                f.reason = f"필수 검사 실패: {', '.join(bad)}"
                return
            nudge(f, pr, checks)
            return
        f.merged = "병합됨"
        local_sync(f)
        f.done = True
    except rp.Failed as e:
        # 한 번 못 읽은 것은 다음 차례에 다시 본다.
        # 같은 이유가 마감까지 이어지면 표에 남는다.
        f.reason = f"GitHub 조회 실패: {e}"


def local_sync(f: Follow) -> None:
    """병합된 저장소의 로컬 폴더에서 just sync."""
    path = f.repo.path
    if path is None or not path.is_dir():
        f.sync, f.reason = "건너뜀", f"로컬 폴더 없음: {path or '목록에 경로 없음'}"
        return
    dirty = rp.run(["git", "status", "--porcelain"], cwd=path).splitlines()
    if dirty:
        f.sync = "건너뜀"
        f.reason = f"커밋하지 않은 파일 {len(dirty)}개가 있어 sync하지 않음"
        return
    try:
        rp.run(["just", "sync"], cwd=path, timeout=600)
    except rp.Failed as e:
        f.sync, f.reason = "실패", f"just sync: {e}"
        return
    f.sync, f.reason = "끝남", ""


def follow(version: str) -> int:
    """갱신 PR 병합과 로컬 sync를 기다리고 결과표 하나를 낸다."""
    deadline = time.monotonic() + float(os.environ.get("AIND_RELAY_TIMEOUT", "1800"))
    poll = float(os.environ.get("AIND_POLL", "15"))
    states = [Follow(r) for r in rp.load()]
    while True:
        for f in states:
            if not f.done:
                f.reason = ""
                step(f, version)
        if all(f.done for f in states) or time.monotonic() > deadline:
            break
        time.sleep(poll)
    for f in states:
        if not f.done:
            stage = "병합 대기" if f.pr != "-" else "갱신 PR 대기"
            f.reason = f.reason or f"{stage}: 시간 안에 끝나지 않음"
    rows = [[f.repo.name, f.pr, f.merged, f.sync, f.reason] for f in states]
    print(rp.table(["저장소", "갱신 PR", "병합", "로컬 sync", "멈춘 이유"], rows))
    return 1 if any(f.reason for f in states) else 0


def main(argv: list[str]) -> int:
    """하위 명령을 고른다."""
    if argv[:1] == ["rehearse"]:
        template = Path(argv[1]) if len(argv) > 1 else rp.ROOT
        return rehearse(template.resolve())
    if argv[:1] == ["follow"] and len(argv) == 2:
        return follow(argv[1])
    print("쓰는 법: release_relay.py rehearse [템플릿 폴더] | follow <버전>")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
