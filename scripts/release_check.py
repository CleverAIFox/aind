#!/usr/bin/env python3
"""``just release-check``: 릴리스 전에 볼 것을 한 번에 보여 준다.

읽기만 하고 막지 않는다.

1. 합의에 없던 것: 마지막 릴리스 뒤 병합된 PR(aind와 repos.txt)의 「합의에 없던 것」 칸.
   사용자가 유지나 되돌리기를 고른다.
2. 안 쓰는 것: 템플릿과 aind의 스크립트 가운데 다른 파일이 이름을 부르지 않는 것.
3. 크기 변화: 마지막 버전 태그와 지금의 ``template/`` 파일 수·바이트,
   템플릿 AGENTS.md 줄 수. 보여 주기만 하고 막지 않는다.

고칠 것이 있을 때만 고친 뒤 다시 돌린다(aind#112). ``just release``가 먼저 부른다.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repos as rp  # noqa: E402
import status as st  # noqa: E402

AGENTS = "template/AGENTS.md.jinja"
# 템플릿 파일 이름의 Jinja 조건. {% if … %}name{% endif %} → name
JINJA_NAME = re.compile(r"\{%.*?%\}")
SCRIPT_DIRS = ("template/scripts", "scripts")
# 스크립트 이름을 찾아볼 곳. tests/는 모든 스크립트를 부르므로 보지 않는다.
SKIP_PARTS = {".git", "tests", ".venv", "node_modules", "__pycache__"}


def plain_name(path: str) -> str:
    """Jinja 조건과 .jinja를 뗀 파일 이름."""
    return JINJA_NAME.sub("", Path(path).name).removesuffix(".jinja")


def tracked(root: Path, ref: str = "HEAD") -> dict[str, int]:
    """Ref에서 git이 추적하는 파일과 바이트."""
    out = rp.run(["git", "ls-tree", "-r", "-l", ref], cwd=root)
    files = {}
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        size = meta.split()[3]
        files[path] = int(size) if size.isdigit() else 0
    return files


def unused(root: Path, files: list[str]) -> list[str]:
    """다른 파일이 이름(확장자 포함 또는 없이)을 부르지 않는 스크립트."""
    texts = {}
    for f in files:
        if SKIP_PARTS & set(Path(f).parts):
            continue
        try:
            texts[f] = (root / f).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    found = []
    for f in files:
        if not f.startswith(SCRIPT_DIRS) or not f.endswith((".py", ".sh", ".jinja")):
            continue
        name = plain_name(f)
        others = (t for g, t in texts.items() if g != f)
        if not any(name in t for t in others):
            found.append(f)
    return sorted(found)


def size(files: dict[str, int]) -> tuple[int, int]:
    """template/ 아래 파일 수와 바이트."""
    tpl = [b for p, b in files.items() if p.startswith("template/")]
    return len(tpl), sum(tpl)


def agents_lines(root: Path, ref: str) -> int:
    """Ref의 템플릿 AGENTS.md 줄 수."""
    try:
        return len(rp.run(["git", "show", f"{ref}:{AGENTS}"], cwd=root).splitlines())
    except rp.Failed:
        return 0


def change(old: int, new: int) -> str:
    """'old → new (+d)'."""
    return f"{old} → {new} ({new - old:+d})"


def main() -> int:
    """세 가지를 차례로 보여 준다. 늘 0으로 끝난다."""
    root = rp.ROOT
    print("## 1. 합의에 없던 것(마지막 릴리스 뒤 병합된 PR)")
    since = st.since_release()
    names = [st.self_name(), *(r.name for r in rp.load())]
    for name in dict.fromkeys(names):
        try:
            items = st.unagreed_items(name, since)
        except (rp.Failed, KeyError, TypeError, ValueError) as e:
            print(f"- {name}: 못 읽음: {e}")
            continue
        for item in items:
            print(f"- {name} {item}")
        if not items:
            print(f"- {name}: 없음")
    print("\n## 2. 안 쓰는 것(다른 파일이 부르지 않는 스크립트)")
    now = tracked(root)
    for f in unused(root, list(now)) or ["없음"]:
        print(f"- {f}")
    print("\n## 3. 크기 변화(보여 주기만 한다)")
    try:
        tag = rp.run(["git", "describe", "--tags", "--abbrev=0"], cwd=root).strip()
    except rp.Failed:
        print("- 버전 태그가 없어 견줄 것이 없다")
        return 0
    old_n, old_b = size(tracked(root, tag))
    new_n, new_b = size(now)
    print(f"- 기준: {tag}")
    print(f"- template/ 파일 수: {change(old_n, new_n)}")
    print(f"- template/ 바이트: {change(old_b, new_b)}")
    lines = change(agents_lines(root, tag), agents_lines(root, "HEAD"))
    print(f"- 템플릿 AGENTS.md 줄 수: {lines}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
