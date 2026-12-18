"""노트 머리 정보를 schema.yaml에 맞춰 검사한다.

schema.yaml(온톨로지)은 저장소가 소유하고, 이 스크립트는 aind 템플릿이 관리한다.
검사 대상은 schema.yaml의 scope 폴더 아래 모든 .md 노트다.

    python scripts/check_notes.py [저장소 경로]

어긋난 곳을 "파일: 이유" 형식으로 출력하고, 하나라도 있으면 1로 끝낸다.
"""

from __future__ import annotations

import datetime
import re
import sys
from pathlib import Path
from typing import Any

import yaml

KINDS = {"enum", "date", "list", "links", "url", "text"}
WIKILINK = re.compile(r"^\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]$")
IGNORED_DIRS = {".git", ".obsidian", ".trash", "private", "node_modules"}


def load_schema(root: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """schema.yaml을 읽고 스키마 자체의 모순을 찾는다.

    Args:
        root: 저장소 최상위 경로.

    Returns:
        읽은 스키마(읽지 못하면 None)와 스키마 오류 목록.
    """
    path = root / "schema.yaml"
    if not path.is_file():
        return None, ["schema.yaml: 파일 없음"]
    try:
        schema = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        return None, [f"schema.yaml: YAML 오류 {exc}"]

    errs: list[str] = []
    for key in ("scope", "fields", "common", "types"):
        if key not in schema:
            errs.append(f"schema.yaml: {key} 항목 없음")
    if errs:
        return None, errs

    fields = schema["fields"] or {}
    vocabs = schema.get("vocabularies") or {}
    types = schema["types"] or {}
    for name, spec in fields.items():
        if spec.get("kind") not in KINDS:
            errs.append(f"schema.yaml: 필드 {name}의 kind가 {sorted(KINDS)} 밖")
        if spec.get("kind") == "list" and spec.get("vocabulary") not in vocabs:
            errs.append(f"schema.yaml: 필드 {name}의 어휘가 vocabularies에 없음")
    for name in schema["common"] or []:
        if name not in fields:
            errs.append(f"schema.yaml: common 필드 {name}이 fields에 없음")
    for tname, spec in types.items():
        if spec.get("folder") not in (schema["scope"] or []):
            errs.append(f"schema.yaml: 유형 {tname}의 폴더가 scope에 없음")
        for name in spec.get("required", []) + spec.get("optional", []):
            if name not in fields:
                errs.append(f"schema.yaml: 유형 {tname}의 필드 {name}이 fields에 없음")
                continue
            f = fields[name]
            if f["kind"] == "enum" and not (f.get("values") or spec.get(name)):
                errs.append(f"schema.yaml: 유형 {tname}의 {name} 값 목록 없음")
    type_field = fields.get("type", {})
    if set(type_field.get("values") or []) != set(types):
        errs.append("schema.yaml: fields.type.values와 types의 유형이 다름")
    return (None if errs else schema), errs


def note_names(root: Path) -> set[str]:
    """위키링크가 가리킬 수 있는 노트 이름(확장자 뺀 파일 이름) 전체."""
    names: set[str] = set()
    for p in root.rglob("*.md"):
        if not IGNORED_DIRS & set(p.relative_to(root).parts):
            names.add(p.stem)
    return names


def front_matter(text: str) -> dict[str, Any] | None:
    """노트 맨 앞의 YAML 머리 정보. 없으면 None."""
    if not text.startswith("---\n"):
        return None
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        return None
    data = yaml.safe_load(parts[1])
    return data if isinstance(data, dict) else {}


def check_value(
    key: str,
    value: Any,
    field: dict[str, Any],
    type_spec: dict[str, Any],
    schema: dict[str, Any],
    names: set[str],
) -> list[str]:
    """필드 값 하나를 필드 종류에 맞춰 검사한다.

    Args:
        key: 필드 이름.
        value: 머리 정보에 적힌 값.
        field: schema.yaml fields의 해당 항목.
        type_spec: 노트 유형의 types 항목.
        schema: 스키마 전체.
        names: 링크 대상이 될 수 있는 노트 이름.

    Returns:
        이유 목록. 문제가 없으면 빈 목록.
    """
    kind = field["kind"]
    if kind == "date":
        if not isinstance(value, datetime.date):
            return [f"{key}: YYYY-MM-DD 날짜가 아님 ({value!r})"]
    elif kind == "enum":
        allowed = field.get("values") or type_spec.get(key) or []
        if value not in allowed:
            return [f"{key}: {value!r}는 허용 값 {allowed} 밖"]
    elif kind == "url":
        if not str(value).startswith("https://"):
            return [f"{key}: https 주소가 아님 ({value!r})"]
    elif kind == "text":
        if not isinstance(value, str):
            return [f"{key}: 글이 아님 ({value!r})"]
    elif kind == "list":
        if not isinstance(value, list):
            return [f"{key}: 목록이 아님 ({value!r})"]
        vocab = schema["vocabularies"][field["vocabulary"]] or []
        bad = [x for x in value if x not in vocab]
        if bad:
            return [f"{key}: 어휘 {field['vocabulary']} 밖의 값 {bad}"]
    elif kind == "links":
        if not isinstance(value, list):
            return [f"{key}: 목록이 아님 ({value!r})"]
        errs: list[str] = []
        for item in value:
            s = str(item)
            m = WIKILINK.match(s)
            if m:
                if m.group(1).strip() not in names:
                    errs.append(f"{key}: 없는 노트를 가리킴 {s}")
            elif not s.startswith("https://"):
                errs.append(f"{key}: [[노트]]나 https 주소가 아님 ({s!r})")
        return errs
    return []


def check_note(
    path: Path, folder: str, schema: dict[str, Any], names: set[str]
) -> list[str]:
    """노트 하나의 머리 정보를 검사한다.

    Args:
        path: 노트 파일 경로.
        folder: 노트가 속한 scope 폴더.
        schema: 스키마 전체.
        names: 링크 대상이 될 수 있는 노트 이름.

    Returns:
        이유 목록. 문제가 없으면 빈 목록.
    """
    try:
        fm = front_matter(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return ["머리 정보 YAML 오류"]
    if fm is None:
        return ["머리 정보(--- 블록) 없음"]
    t = fm.get("type")
    spec = schema["types"].get(t)
    if spec is None:
        return [f"type: 알 수 없는 유형 {t!r}"]

    errs: list[str] = []
    if spec["folder"] != folder:
        errs.append(f"type: {t} 노트는 {spec['folder']}에 있어야 함")
    required = set(schema["common"]) | set(spec.get("required", []))
    allowed = required | set(spec.get("optional", []))
    for key in sorted(required):
        if fm.get(key) is None or fm.get(key) == "":
            errs.append(f"{key}: 필수 필드가 비었음")
    for key, value in fm.items():
        if key not in allowed:
            errs.append(f"{key}: {t} 유형에 없는 필드")
        elif value is not None and value != "":
            errs += check_value(key, value, schema["fields"][key], spec, schema, names)
    return errs


def check(root: Path) -> list[str]:
    """저장소 전체를 검사해 "파일: 이유" 목록을 돌려준다."""
    schema, errs = load_schema(root)
    if schema is None:
        return errs
    names = note_names(root)
    for folder in schema["scope"]:
        for path in sorted((root / folder).rglob("*.md")):
            rel = path.relative_to(root).as_posix()
            errs += [f"{rel}: {e}" for e in check_note(path, folder, schema, names)]
    return errs


def main(argv: list[str]) -> int:
    """명령줄 진입점."""
    root = Path(argv[1]) if len(argv) > 1 else Path()
    errs = check(root)
    for e in errs:
        print(e)
    if errs:
        print(f"\n노트 검사 실패 {len(errs)}건. 규칙은 schema.yaml에 있다.")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
