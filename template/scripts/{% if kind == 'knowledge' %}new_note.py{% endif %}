"""schema.yaml의 유형으로 새 노트 뼈대를 만들고 쓸 때 검사를 붙인다.

    python scripts/new_note.py <유형> <제목>

뼈대에는 꼭 필요한 것만 넣는다: 머리 정보는 공통 필드(common)와 그 유형의
필수 필드(required)를 빈 칸으로, 본문은 '# 제목'과 그 유형의 필수 절
(types.<유형>.sections)이다. 선택 필드와 조건부 필수(required_if)는 넣지 않는다.

같은 이름(대소문자·공백·하이픈·밑줄·가운뎃점 무시)의 노트나 다른 이름(unique_labels)이
이미 있으면 만들지 않고 그 노트를 알려 준다. 만든 뒤에는 그 노트 하나를 쓸 때 검사로
보고 알려만 준다(ADR-0011).
"""

from __future__ import annotations

import datetime
import importlib.util
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any


def load_checker() -> ModuleType:
    """옆에 있는 check_notes.py를 불러온다. 검사 규칙은 그쪽 하나만 둔다."""
    path = Path(__file__).resolve().with_name("check_notes.py")
    spec = importlib.util.spec_from_file_location("check_notes", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_notes"] = module
    spec.loader.exec_module(module)
    return module


check_notes = load_checker()

BAD_CHARS = set('/\\[]|#^:*?"<>')


def empty_value(spec: dict[str, Any]) -> str:
    """필드 종류에 맞는 빈 값. 목록은 [], 나머지는 빈 칸."""
    return " []" if spec["kind"] in {"list", "links", "texts"} else ""


def skeleton(schema: dict[str, Any], kind: str, title: str, today: str) -> str:
    """유형의 뼈대 글.

    Args:
        schema: 읽은 schema.yaml.
        kind: 노트 유형(types의 이름).
        title: 노트 제목. 파일 이름이 된다.
        today: created에 넣을 날짜(YYYY-MM-DD).

    Returns:
        머리 정보와 본문을 담은 노트 글.
    """
    spec = schema["types"][kind]
    names = list(dict.fromkeys([*schema["common"], *spec.get("required", [])]))
    lines = ["---"]
    for name in names:
        if name == "type":
            lines.append(f"type: {kind}")
        elif schema["fields"][name]["kind"] == "date":
            lines.append(f"{name}: {today}")
        else:
            lines.append(f"{name}:{empty_value(schema['fields'][name])}")
    lines += ["---", f"# {title}", ""]
    for section in spec.get("sections") or []:
        lines += [f"## {section}", ""]
    return "\n".join(lines).rstrip("\n") + "\n"


def existing(root: Path, schema: dict[str, Any], title: str) -> str | None:
    """같은 이름이나 다른 이름을 가진 노트가 있으면 그 경로."""
    notes = check_notes.load_notes(root, schema["scope"])
    key = check_notes.label_key(title)
    for name, note in sorted(notes.items()):
        if check_notes.label_key(name) == key:
            return note.rel
    owner = check_notes.alt_owners(notes, schema.get("unique_labels") or []).get(key)
    return notes[owner].rel if owner else None


def main(argv: list[str]) -> int:
    """명령줄 진입점."""
    start = time.perf_counter()
    if len(argv) != 3:
        print("쓰는 법: new_note.py <유형> <제목>")
        return 2
    kind, title = argv[1], argv[2].strip()
    root = Path()
    schema, errs = check_notes.load_schema(root)
    if schema is None:
        print("\n".join(errs))
        return 1
    if kind not in schema["types"]:
        print(f"유형 {kind!r}가 없다. 쓸 수 있는 유형: {', '.join(schema['types'])}")
        return 1
    if not title or BAD_CHARS & set(title) or title.startswith("."):
        print(f"제목에 쓸 수 없는 글자가 있다: {''.join(sorted(BAD_CHARS))}")
        return 1
    if found := existing(root, schema, title):
        print(f"이미 있다: {found}. 새로 만들지 않았다.")
        return 1
    rel = f"{schema['types'][kind]['folder']}/{title}.md"
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        skeleton(schema, kind, title, datetime.date.today().isoformat()),
        encoding="utf-8",
    )
    print(f"만들었다: {rel}")
    for e in check_notes.check(root, check_notes.WHEN["write"], {rel}):
        print(e)
    if warn := check_notes.slow_warning("write", time.perf_counter() - start):
        print(warn)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
