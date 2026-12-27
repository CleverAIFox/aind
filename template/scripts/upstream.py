#!/usr/bin/env python3
"""이 저장소가 기대는 vault 노트와 aind 템플릿이 그사이 바뀌었는지 본다.

vault 노트는 추적하는 마크다운 안의 GitHub 링크로 찾는다.

- 링크가 깨졌으면(노트가 없어졌거나 이름이 바뀜) 이슈 하나로 알린다. 이미 열려
  있으면 본문만 고치고, 다 고쳐지면 닫는다.
- 노트 내용만 바뀌었으면 목록에만 보여 준다. 노트의 마지막 커밋이 그 링크를 담은
  문서의 마지막 커밋보다 새로우면 바뀐 것으로 본다. 문서를 다시 보고 고치면 빠진다.
- 받지 않은 aind 판이 있으면 목록에 보여 준다.

두 저장소는 옆 폴더에서 찾아 원격만 새로 받는다(git fetch). 작업 중인 파일은
건드리지 않는다. 무엇을 찾아도 막지 않고 0으로 끝난다. ``just sync``가 부른다.

    python3 scripts/upstream.py            # 보고, 깨진 링크는 이슈로
    python3 scripts/upstream.py --dry-run  # 이슈는 건드리지 않고 보기만
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote

OWNER = "CleverAIFox"
TITLE = "vault 노트 링크 깨짐"
REF = "origin/main"
LINK = re.compile(rf"https://github\.com/{OWNER}/vault/blob/main/([^\s)#>\"]+)")


class Notes(NamedTuple):
    """vault 노트를 본 결과. 각각 사람이 읽을 한 줄이다."""

    broken: list[str]
    changed: list[str]


def run(*args: str, cwd: Path, stdin: str | None = None) -> str:
    """명령의 출력. 실패하면 오류를 올린다."""
    done = subprocess.run(
        args, cwd=cwd, input=stdin, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def git(repo: Path, *args: str) -> str:
    """Git 명령의 출력. 한글 경로를 그대로 낸다."""
    return run("git", "-c", "core.quotepath=off", *args, cwd=repo)


def changed_at(repo: Path, ref: str, path: str) -> int:
    """그 파일을 마지막으로 바꾼 커밋의 시각. 기록이 없으면 0."""
    return int(git(repo, "log", "-1", "--format=%ct", ref, "--", path) or 0)


def renames(vault: Path) -> dict[str, str]:
    """옛 이름과 그다음 이름."""
    log = git(vault, "log", "--format=", "--name-status", "-M", "--diff-filter=R", REF)
    rows = [line.split("\t") for line in log.splitlines() if line]
    return {old: new for _, old, new in rows}


def new_name(path: str, moved: dict[str, str], alive: set[str]) -> str | None:
    """이름을 여러 번 바꿨어도 지금 있는 이름까지 따라간다."""
    seen = set()
    while path in moved and path not in seen:
        seen.add(path)
        path = moved[path]
        if path in alive:
            return path
    return None


def look_at_notes(here: Path, vault: Path) -> Notes:
    """이 저장소의 문서가 링크한 vault 노트를 본다."""
    git(vault, "fetch", "--quiet", "origin", "main")
    alive = set(git(vault, "ls-tree", "-r", "--name-only", REF).splitlines())
    moved: dict[str, str] | None = None
    found = Notes([], [])
    for doc in git(here, "ls-files", "*.md").splitlines():
        text = (here / doc).read_text(encoding="utf-8")
        for path in sorted({unquote(p) for p in LINK.findall(text)}):
            if path not in alive:
                moved = renames(vault) if moved is None else moved
                now = new_name(path, moved, alive)
                hint = f"지금 이름: `{now}`" if now else "지금 이름을 찾지 못함"
                found.broken.append(f"`{doc}`: `{path}` ({hint})")
            elif changed_at(vault, REF, path) > changed_at(here, "HEAD", doc):
                what = git(vault, "log", "-1", "--format=%cs %s", REF, "--", path)
                found.changed.append(f"{doc}: 「{Path(path).stem}」 {what}")
    return found


def look_at_template(here: Path, aind: Path) -> str | None:
    """받지 않은 aind 판이 있으면 그 말."""
    git(aind, "fetch", "--quiet", "--tags", "origin")
    answers = (here / ".copier-answers.yml").read_text(encoding="utf-8")
    mine = re.search(r"^_commit: (\S+)$", answers, re.M)
    latest = git(aind, "tag", "--sort=-version:refname").split("\n")[0]
    if mine and latest and mine[1] != latest:
        return f"aind {latest}이 나왔다(지금 {mine[1]}). Renovate PR을 확인한다"
    return None


def report_broken(here: Path, broken: list[str]) -> str | None:
    """깨진 링크 이슈를 하나로 유지한다. 한 일을 돌려주고, 할 일이 없으면 None."""
    query = f'"{TITLE}" in:title'
    listed = run(
        *("gh", "issue", "list", "--state", "open", "--search", query),
        *("--json", "number,title,body"),
        cwd=here,
    )
    issue = next((i for i in json.loads(listed) if i["title"] == TITLE), None)
    if not broken:
        if issue is None:
            return None
        number = str(issue["number"])
        comment = "깨진 링크가 남아 있지 않다."
        run("gh", "issue", "close", number, "--comment", comment, cwd=here)
        return f"이슈 #{number}을 닫았다"
    body = (
        "이 저장소의 문서가 링크한 vault 노트가 없어졌거나 이름이 바뀌었다. "
        "링크를 고치면 다음 `just sync`가 이 이슈를 닫는다.\n\n"
        + "\n".join(f"- {line}" for line in broken)
        + "\n\n`scripts/upstream.py`가 만들고 고친다."
    )
    if issue is None:
        create = ("gh", "issue", "create", "--title", TITLE, "--body-file", "-")
        return "이슈를 만들었다: " + run(*create, cwd=here, stdin=body)
    number = str(issue["number"])
    if issue["body"].strip() == body:
        return f"이슈 #{number}이 이미 열려 있다"
    run("gh", "issue", "edit", number, "--body-file", "-", cwd=here, stdin=body)
    return f"이슈 #{number}을 고쳤다"


def main(argv: list[str]) -> int:
    """옆 폴더의 aind와 vault를 보고 알린다."""
    here = Path(git(Path.cwd(), "rev-parse", "--show-toplevel"))
    aind, vault = here.parent / "aind", here.parent / "vault"
    notes: Notes | None = None
    lines: list[str] = []
    missed = False
    for repo in (aind, vault):
        if repo == here:
            continue
        if not (repo / ".git").exists():
            print(f"! {repo} 폴더가 없어 보지 못했다")
            missed = True
            continue
        try:
            if repo == aind:
                newer = look_at_template(here, aind)
                lines += [newer] if newer else []
            else:
                notes = look_at_notes(here, vault)
        except (subprocess.CalledProcessError, OSError, ValueError) as e:
            # 막지 않는다: git 실패, 답변 파일 없음, UTF-8이 아닌 문서도 알리기만 한다.
            why = (
                e.stderr.strip() if isinstance(e, subprocess.CalledProcessError) else e
            )
            print(f"! {repo.name} 저장소를 보지 못했다: {why}")
            missed = True

    for line in lines:
        print(f"- {line}")
    if notes and notes.changed:
        print("나중에 바뀐 vault 노트(결정에 영향이 있는지 본다):")
        for line in notes.changed:
            print(f"- {line}")
    if notes and notes.broken:
        print("깨진 vault 링크:")
        for line in notes.broken:
            print(f"- {line}")
    # vault를 보지 못했으면 이슈를 건드리지 않는다. 못 본 것은 고쳐진 것이 아니다.
    if notes is not None and "--dry-run" not in argv:
        try:
            did = report_broken(here, notes.broken)
        except FileNotFoundError:
            did = "gh가 없어 이슈를 보지 못했다"
        except subprocess.CalledProcessError as e:
            did = f"이슈를 다루지 못했다: {e.stderr.strip()}"
        if did:
            print(did)
    if not lines and not missed and notes in (None, Notes([], [])):
        print("aind와 vault에 새로 볼 것이 없다")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
