#!/usr/bin/env python3
"""스킬 원본은 ``.agents/skills/<이름>/SKILL.md``, Claude Code용은 스킬별 심볼릭 링크.

``.claude/skills/<이름>`` → ``../../.agents/skills/<이름>``. 원본을 한 곳에 두고
도구마다 링크만 둔다.

- ``--link``: 빠진 링크를 만든다(``just setup``).
- ``--check``: 링크가 빠졌거나, 틀린 곳을 가리키거나, ``.claude/skills``에 링크가
  아닌 스킬이 있으면 실패한다(``just check``).

표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SOURCE = Path(".agents/skills")
LINKS = Path(".claude/skills")


def expected_target(name: str) -> str:
    """링크가 가리켜야 할 상대 경로."""
    return f"../../{SOURCE.as_posix()}/{name}"


def skill_names(root: Path) -> list[str]:
    """SKILL.md가 있는 원본 스킬 이름."""
    base = root / SOURCE
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if (p / "SKILL.md").is_file())


def problems(root: Path) -> list[str]:
    """규칙에 어긋난 곳의 설명."""
    out: list[str] = []
    names = skill_names(root)
    for name in names:
        link = root / LINKS / name
        if not link.is_symlink():
            what = "링크가 아닌 폴더" if link.exists() else "링크 없음"
            out.append(f"{(LINKS / name).as_posix()}: {what}")
        elif os.readlink(link) != expected_target(name):
            out.append(
                f"{(LINKS / name).as_posix()}: {os.readlink(link)}를 가리킴"
                f"({expected_target(name)}이어야 함)"
            )
    base = root / LINKS
    if base.is_dir():
        for entry in sorted(base.iterdir()):
            if entry.name not in names:
                if entry.is_symlink():
                    out.append(f"{(LINKS / entry.name).as_posix()}: 원본 없는 링크")
                else:
                    out.append(
                        f"{(LINKS / entry.name).as_posix()}: 원본은 "
                        f"{SOURCE.as_posix()}/{entry.name}/SKILL.md에 둔다"
                    )
    return out


def link(root: Path) -> None:
    """빠진 링크를 만든다. 이미 있는 것(틀린 것 포함)은 건드리지 않는다."""
    for name in skill_names(root):
        target = root / LINKS / name
        if not target.exists() and not target.is_symlink():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(expected_target(name))
            print(f"링크를 만들었습니다: {(LINKS / name).as_posix()}")


def main() -> int:
    """``--link`` 또는 ``--check``. 저장소 최상위에서 실행한다."""
    root = Path.cwd()
    if sys.argv[1:] == ["--link"]:
        link(root)
        return 0
    if sys.argv[1:] == ["--check"]:
        found = problems(root)
        for p in found:
            print(f"스킬: {p}", file=sys.stderr)
        if found:
            print(
                "python3 scripts/skills.py --link 로 빠진 링크를 만든다.",
                file=sys.stderr,
            )
        return 1 if found else 0
    print("쓰는 법: python3 scripts/skills.py --link | --check", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
