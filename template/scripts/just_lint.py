#!/usr/bin/env python3
"""justfile이 다시 틀어지지 않게 막는 검사 넷(aind#114). ``just check``가 부른다.

1. 같은 코드가 두 벌이다: 레시피 본문의 연속한 세 줄이 다른 레시피에도 있다.
   파일을 여럿 주면 파일끼리도 본다.
2. 버튼 하나가 10줄을 넘는다: 빈 줄과 주석을 뺀 본문 줄 수. 10은 임시 값이다.
   길어지면 ``scripts/``의 파일로 빼고 버튼은 그 파일을 부른다.
3. 설명 없는 버튼이 있다: 레시피 바로 위(속성 줄 ``[...]``은 건너뜀) 줄이 주석이어야
   ``just --list``에 설명이 나온다.
4. 공통 버튼의 이름이 저장소마다 다르다: 준 파일마다 공통 버튼 다섯이 있어야 한다.

``.jinja`` 파일은 jinja 태그를 지우고 읽는다. 표준 라이브러리만 쓴다.

예:
    python3 scripts/just_lint.py justfile
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

COMMON = ("setup", "check", "ship", "sync", "clean")
MAX_LINES = 10
WINDOW = 3
# 태그 여는 글자를 붙여 쓰면 생성물 검사가 렌더링 안 된 jinja로 본다.
JINJA_TAG = re.compile(r"\{" + "%-?.*?-?%" + r"\}")
HEADER = re.compile(r"^@?([A-Za-z0-9_-]+)(?:\s[^:]*)?:(?!=)(?:\s.*)?$")
# 어느 bash 레시피에나 있는 줄이라 같은 코드로 세지 않는다.
BOILERPLATE = {"#!/usr/bin/env bash", "set -euo pipefail"}


@dataclass
class Recipe:
    """레시피 하나."""

    file: str
    name: str
    line: int
    described: bool
    body: list[str] = field(default_factory=list)

    def code(self) -> list[str]:
        """빈 줄과 주석을 뺀 본문(앞뒤 공백 없앰)."""
        out = []
        for raw in self.body:
            s = raw.strip()
            if s and not s.startswith("#") or s.startswith("#!"):
                out.append(s)
        return out


def read(path: Path) -> list[str]:
    """파일의 줄. ``.jinja``면 jinja 태그를 지운다."""
    text = path.read_text("utf-8")
    if path.suffix == ".jinja":
        text = JINJA_TAG.sub("", text)
    return text.splitlines()


def parse(path: Path) -> list[Recipe]:
    """justfile에서 레시피를 찾는다."""
    lines = read(path)
    recipes: list[Recipe] = []
    current: Recipe | None = None
    for i, raw in enumerate(lines):
        if raw[:1] in (" ", "\t"):
            if current is not None:
                current.body.append(raw)
            continue
        if not raw.strip():
            continue
        current = None
        m = HEADER.match(raw)
        if not m or raw.startswith(("#", "[", "set ", "import", "alias ", "export ")):
            continue
        j = i - 1
        while j >= 0 and lines[j].startswith("["):
            j -= 1
        described = (
            j >= 0 and lines[j].startswith("#") and not lines[j].startswith("#!")
        )
        current = Recipe(str(path), m.group(1), i + 1, described)
        recipes.append(current)
    return recipes


def too_long(recipes: list[Recipe]) -> list[str]:
    """2번: 본문이 MAX_LINES를 넘는 레시피."""
    return [
        f"{r.file}:{r.line} {r.name}: {len(r.code())}줄이다({MAX_LINES}줄 넘음). "
        "scripts/의 파일로 빼고 버튼은 그 파일을 부른다."
        for r in recipes
        if len(r.code()) > MAX_LINES
    ]


def undescribed(recipes: list[Recipe]) -> list[str]:
    """3번: 바로 위에 설명 주석이 없는 레시피."""
    return [
        f"{r.file}:{r.line} {r.name}: 설명이 없다. 레시피 바로 위 줄에 주석으로 적는다."
        for r in recipes
        if not r.described
    ]


def duplicated(recipes: list[Recipe]) -> list[str]:
    """1번: 연속한 WINDOW줄이 두 레시피에 나온다."""
    seen: dict[tuple[str, ...], Recipe] = {}
    out = []
    for r in recipes:
        code = [s for s in r.code() if s not in BOILERPLATE]
        found = set()
        for k in range(len(code) - WINDOW + 1):
            chunk = tuple(code[k : k + WINDOW])
            first = seen.get(chunk)
            if first is None:
                seen[chunk] = r
            elif first is not r and (first.file, first.name) not in found:
                found.add((first.file, first.name))
                out.append(
                    f"{r.file}:{r.line} {r.name}: {first.file}의 {first.name}와 "
                    f"같은 코드가 있다({chunk[0]} …). 스크립트 하나로 모은다."
                )
    return out


def missing_common(by_file: dict[str, list[Recipe]]) -> list[str]:
    """4번: 파일마다 공통 버튼 다섯이 있는지."""
    out = []
    for f, recipes in by_file.items():
        names = {r.name for r in recipes}
        lost = [c for c in COMMON if c not in names]
        if lost:
            out.append(f"{f}: 공통 버튼이 없다: {', '.join(lost)}")
    return out


def lint(paths: list[Path]) -> list[str]:
    """네 검사의 문제 목록. 비면 통과."""
    by_file = {str(p): parse(p) for p in paths}
    every = [r for rs in by_file.values() for r in rs]
    return (
        duplicated(every)
        + too_long(every)
        + undescribed(every)
        + missing_common(by_file)
    )


def main(argv: list[str]) -> int:
    """명령줄 입구. 문제가 있으면 1."""
    if not argv:
        print("쓰는 법: python3 scripts/just_lint.py <justfile>...", file=sys.stderr)
        return 2
    problems = lint([Path(a) for a in argv])
    for p in problems:
        print(f"just 검사: {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
