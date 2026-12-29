#!/usr/bin/env python3
"""``just clean``: git이 무시하는 파일을 규칙대로 지운다.

- ``.tmp/``는 일회용이라 묻지 않고 지운다(ADR: 폴더 두 종류). 다만 추적하는 파일이나
  열린 이슈 본문이 가리키는 ``.tmp/`` 경로는 지우지 않고 알린다(#119). 이슈를 읽지
  못하면(``gh`` 없음, 인증·네트워크 실패) ``.tmp/``는 하나도 지우지 않는다.
- ``scripts/scratch.py``가 잠근(``flock``) ``.tmp/`` 하위 폴더는 쓰는 중이라 지우지 않고
  알린다(#182). 잠금은 그 프로세스가 끝나거나 죽으면 풀리고, 다음 clean이 지운다.
- 그 밖의 무시된 파일은 "지울 것"과 "둘 것" 두 목록으로 가른다. 기본 목록은
  이 파일에, 프로젝트가 더한 목록은 ``.clean-rules``(프로젝트 소유)에 있다.
  둘 다에 맞으면 둔다.
- 어느 쪽에도 없으면 "미정"이다. 지우지 않고 바로 보여 준 뒤, 터미널이면
  처분(이번만 삭제 / 지울 것에 추가 / 둘 것에 추가)을 묻고 답을 규칙 파일에 적는다.
- ``--dry-run``이면 지울 것과 미정만 보여 주고 아무것도 지우지 않는다.
- 추적하지 않지만 무시되지도 않은 파일(아직 커밋하지 않은 작업)은 건드리지 않는다.
  ``git clean``은 쓰지 않는다.

표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath

RULES_FILE = ".clean-rules"
GH_TIMEOUT = 30
# 백틱 안의 경로(띄어쓰기 포함)와 맨 경로. 맨 경로는 공백·따옴표·괄호에서 끝난다.
QUOTED_REF = re.compile(r"`(\.tmp/[^`\n]+)`")
BARE_REF = re.compile(r"(?<![\w.])\.tmp/[^\s`'\"()<>\[\]]+")
HANGUL_TAIL = re.compile(r"(?<=/)[\uac00-\ud7a3]+$")
TMP_DIR = ".tmp/"
DELETE_HEADER = "[지울 것]"
KEEP_HEADER = "[둘 것]"

DEFAULT_DELETE = [
    "__pycache__/",
    ".pytest_cache/",
    ".ruff_cache/",
    ".mypy_cache/",
    ".coverage",
    ".DS_Store",
]
DEFAULT_KEEP = [
    ".venv/",
    "node_modules/",
    ".gradle/",
    ".env",
    ".env.*",
    ".claude/settings.local.json",
    ".obsidian/",
    ".trash/",
]

RULES_TEMPLATE = f"""# just clean 규칙. 프로젝트 소유(템플릿 갱신이 덮어쓰지 않음).
# 한 줄에 패턴 하나. 끝이 /면 폴더, 중간에 /가 있으면 경로, 아니면 이름.
# 기본 목록은 scripts/clean.py에 있다. 두 목록에 다 맞으면 둔다.

{DELETE_HEADER}

{KEEP_HEADER}
"""


def ignored_entries() -> list[str]:
    """git이 무시하는 파일과 폴더. 폴더는 통째로 하나(끝에 /)로 나온다."""
    out = subprocess.run(
        [
            "git",
            "ls-files",
            "--others",
            "--ignored",
            "--exclude-standard",
            "--directory",
            "-z",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return sorted(e for e in out.split("\0") if e)


def matches(entry: str, pattern: str) -> bool:
    """규칙 패턴 하나가 항목(폴더는 끝에 /)에 맞으면 참."""
    is_dir = entry.endswith("/")
    path = entry.rstrip("/")
    want_dir = pattern.endswith("/")
    pat = pattern.rstrip("/")
    if want_dir and not is_dir:
        return False
    if "/" in pat:
        return fnmatch(path, pat)
    return fnmatch(PurePosixPath(path).name, pat)


def read_rules(path: Path) -> tuple[list[str], list[str]]:
    """프로젝트 규칙 파일의 (지울 것, 둘 것). 파일이 없으면 빈 목록."""
    delete: list[str] = []
    keep: list[str] = []
    current: list[str] | None = None
    if not path.exists():
        return delete, keep
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line == DELETE_HEADER:
            current = delete
        elif line == KEEP_HEADER:
            current = keep
        elif current is not None:
            current.append(line)
    return delete, keep


def add_rule(path: Path, header: str, pattern: str) -> None:
    """규칙 파일의 header 목록 끝에 pattern을 더한다. 파일이 없으면 만든다."""
    if not path.exists():
        path.write_text(RULES_TEMPLATE, encoding="utf-8")
    lines = path.read_text(encoding="utf-8").splitlines()
    start = lines.index(header)
    end = start + 1
    while end < len(lines) and not lines[end].startswith("["):
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, pattern)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def refs_in(text: str) -> list[str]:
    """글에 적힌 ``.tmp/`` 경로들. 끝의 문장 부호와 폴더 뒤 조사(예: ``/는``)는 뗀다."""
    found = QUOTED_REF.findall(text) + BARE_REF.findall(text)
    out = []
    for r in found:
        r = HANGUL_TAIL.sub("", r.rstrip(".,;:!?"))
        if len(r) > len(TMP_DIR):
            out.append(r)
    return out


class Unreadable(Exception):
    """열린 이슈를 읽지 못했다. 메시지가 이유다."""


def tracked_refs() -> dict[str, str]:
    """추적하는 파일이 가리키는 ``.tmp/`` 경로 → 가리킨 파일."""
    out = subprocess.run(
        ["git", "grep", "-I", "-F", "-z", "-e", TMP_DIR],
        capture_output=True,
        text=True,
    ).stdout
    refs: dict[str, str] = {}
    for rec in out.split("\n"):
        parts = rec.split("\0", 1)
        if len(parts) != 2:
            continue
        for r in refs_in(parts[1]):
            refs.setdefault(r, parts[0])
    return refs


def issue_refs() -> dict[str, str]:
    """열린 이슈 본문이 가리키는 ``.tmp/`` 경로 → 이슈 번호. 못 읽으면 Unreadable."""
    try:
        p = subprocess.run(
            [
                "gh",
                "issue",
                "list",
                "--state",
                "open",
                "--limit",
                "1000",
                "--json",
                "number,body",
            ],
            capture_output=True,
            text=True,
            timeout=GH_TIMEOUT,
        )
    except FileNotFoundError:
        raise Unreadable("gh가 없다") from None
    except subprocess.TimeoutExpired:
        raise Unreadable(f"gh가 {GH_TIMEOUT}초 안에 답하지 않았다") from None
    if p.returncode != 0:
        raise Unreadable(
            p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "gh 실패"
        )
    try:
        issues = json.loads(p.stdout)
    except json.JSONDecodeError:
        raise Unreadable("gh 답을 읽지 못했다") from None
    refs: dict[str, str] = {}
    for i in issues:
        for r in refs_in(i.get("body") or ""):
            refs.setdefault(r, f"이슈 #{i['number']}")
    return refs


def locked_dirs(root: Path = Path(TMP_DIR)) -> dict[str, str]:
    """잠긴 ``.tmp/`` 하위 폴더 → 까닭. ``scratch.py``의 잠금(``.lock``)을 본다."""
    out: dict[str, str] = {}
    if not root.is_dir():
        return out
    for lock in sorted(root.glob("*/.lock")):
        try:
            fd = os.open(lock, os.O_RDONLY)
        except OSError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
                out[lock.parent.as_posix() + "/"] = "잠김(쓰는 중)"
        finally:
            os.close(fd)
    return out


def files_under(entry: str) -> list[str]:
    """항목 아래의 파일(폴더면 안의 모든 파일, 링크는 파일로 본다)."""
    root = Path(entry.rstrip("/"))
    if root.is_symlink() or not root.is_dir():
        return [root.as_posix()] if root.exists() or root.is_symlink() else []
    out = []
    for d, dirs, files in os.walk(root):
        for name in files + [x for x in dirs if (Path(d) / x).is_symlink()]:
            out.append((Path(d) / name).as_posix())
    return sorted(out)


def split_tmp(
    entries: list[str], refs: dict[str, str]
) -> tuple[list[str], dict[str, str]]:
    """``.tmp/`` 항목을 (지울 파일, 남길 파일 → 까닭)으로 가른다.

    가리키는 경로가 파일 경로의 앞부분이면 남긴다. 폴더를 가리키면 그 안이 다 남는다.
    """
    delete: list[str] = []
    keep: dict[str, str] = {}
    for e in entries:
        for f in files_under(e):
            why = next((src for r, src in refs.items() if f.startswith(r)), None)
            if why:
                keep[f] = why
            else:
                delete.append(f)
    return delete, keep


def prune_empty(entries: list[str]) -> None:
    """``.tmp/`` 항목 안의 빈 폴더를 지운다. 남긴 파일이 든 폴더는 남는다."""
    for e in entries:
        root = Path(e.rstrip("/"))
        if not root.is_dir() or root.is_symlink():
            continue
        for d, _dirs, _files in sorted(os.walk(root), key=lambda t: -len(t[0])):
            with contextlib.suppress(OSError):
                Path(d).rmdir()


def remove(entry: str) -> None:
    """항목 하나를 지운다. 폴더면 통째로."""
    target = Path(entry.rstrip("/"))
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
    elif target.exists() or target.is_symlink():
        target.unlink()


def classify(
    entries: list[str], delete: list[str], keep: list[str]
) -> tuple[list[str], list[str]]:
    """(지울 항목, 미정 항목). 둘 것에 맞는 항목은 빠진다.

    폴더 안에 자체 ``.gitignore``(예: ruff의 ``*``)가 있으면 git이 폴더와 그 안의
    항목을 함께 낸다. 지울 것이나 둘 것으로 이미 정한 폴더 아래의 항목은 그 폴더를
    따르므로 건너뛴다. 미정인 폴더 아래의 항목은 따로 본다.
    """
    to_delete: list[str] = []
    undecided: list[str] = []
    decided: list[str] = []
    for e in sorted(entries):
        if any(e != d and e.startswith(d) for d in decided):
            continue
        if e == TMP_DIR or e.startswith(TMP_DIR):
            to_delete.append(e)
            verdict = True
        elif any(matches(e, p) for p in keep):
            verdict = True
        elif any(matches(e, p) for p in delete):
            to_delete.append(e)
            verdict = True
        else:
            undecided.append(e)
            verdict = False
        if verdict and e.endswith("/"):
            decided.append(e)
    return to_delete, undecided


ASK = (
    "  1) 이번만 삭제  2) 지울 것에 추가하고 삭제  3) 둘 것에 추가  "
    "그 밖) 건너뜀(다음에 다시 물음): "
)


def run(ask: Callable[[str], str] | None, dry_run: bool = False) -> int:
    """정리를 한 번 한다. ask가 None이면 묻지 않고 미정 항목을 보여 주기만 한다."""
    rules = Path(RULES_FILE)
    extra_delete, extra_keep = read_rules(rules)
    to_delete, undecided = classify(
        ignored_entries(), DEFAULT_DELETE + extra_delete, DEFAULT_KEEP + extra_keep
    )
    tmp = [e for e in to_delete if e.startswith(TMP_DIR)]
    to_delete = [e for e in to_delete if not e.startswith(TMP_DIR)]
    tmp_delete: list[str] = []
    tmp_keep: dict[str, str] = {}
    if tmp:
        try:
            refs = {**tracked_refs(), **issue_refs(), **locked_dirs()}
        except Unreadable as e:
            print(f"{TMP_DIR}: 지우지 않음. 열린 이슈를 읽지 못했다({e}).")
            tmp = []
        else:
            tmp_delete, tmp_keep = split_tmp(tmp, refs)
            if not tmp_keep:
                tmp_delete = tmp  # 남길 것이 없으면 지금처럼 폴더째 지운다.
    if dry_run:
        for e in to_delete + tmp_delete:
            print(f"지울 것: {e}")
        for f, why in tmp_keep.items():
            print(f"남길 것(가리키는 곳 있음): {f} ← {why}")
        for e in undecided:
            print(f"미정: {e}")
        return 0
    for e in to_delete + tmp_delete:
        remove(e)
        print(f"지움: {e}")
    if tmp_keep:
        prune_empty(tmp)
        print(f"남김({TMP_DIR}이지만 가리키는 곳이 있어 지우지 않음):")
        for f, why in tmp_keep.items():
            print(f"  {f} ← {why}")
        print("  다 쓴 뒤 가리키는 곳을 고치거나 이슈를 닫으면 다음 clean이 지운다.")
    if not undecided:
        return 0
    print("미정(규칙에 없어 지우지 않음):")
    for e in undecided:
        print(f"  {e}")
    if ask is None:
        print(
            f"터미널에서 just clean을 실행해 처분을 정하거나 {RULES_FILE}에 적으세요."
        )
        return 0
    changed = False
    for e in undecided:
        answer = ask(f"{e}\n{ASK}").strip()
        if answer == "1":
            remove(e)
            print(f"지움: {e}")
        elif answer == "2":
            add_rule(rules, DELETE_HEADER, e)
            remove(e)
            changed = True
            print(f"지울 것에 추가하고 지움: {e}")
        elif answer == "3":
            add_rule(rules, KEEP_HEADER, e)
            changed = True
            print(f"둘 것에 추가: {e}")
    if changed:
        print(
            f"{RULES_FILE}이 바뀌었습니다. "
            "just ship 'chore: clean 규칙 추가'로 올리세요."
        )
    return 0


def ask_line(prompt: str) -> str:
    """한 줄을 묻는다. 입력이 끝났으면 빈 답(건너뜀)."""
    try:
        return input(prompt)
    except EOFError:
        return ""


def main() -> int:
    """저장소 최상위에서 정리한다. 터미널이거나 AIND_CLEAN_ASK=1이면 묻는다."""
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    os.chdir(top)
    if sys.argv[1:] == ["--dry-run"]:
        return run(None, dry_run=True)
    interactive = sys.stdin.isatty() or os.environ.get("AIND_CLEAN_ASK") == "1"
    return run(ask_line if interactive else None)


if __name__ == "__main__":
    sys.exit(main())
