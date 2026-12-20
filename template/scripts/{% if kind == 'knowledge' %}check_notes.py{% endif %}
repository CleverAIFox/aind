"""노트 머리 정보를 schema.yaml에 맞춰 검사한다.

schema.yaml(온톨로지)은 저장소가 소유하고, 이 스크립트는 aind 템플릿이 관리한다.
검사 대상은 schema.yaml의 scope 폴더 아래 모든 .md 노트다.

    python scripts/check_notes.py [저장소 경로]

어긋난 곳을 "파일: 이유" 형식으로 출력하고, 하나라도 있으면 1로 끝낸다.

schema.yaml이 쓸 수 있는 규칙:
    fields.<필드>.kind          enum, date, list, links, url, text, texts
    fields.<필드>.target_types  links 필드가 가리킬 수 있는 노트 유형
    types.<유형>.required_if    {필드: {조건 필드: 값}} 조건이 맞으면 필드 필수
    types.<유형>.require_link_where
                                {링크 필드: {대상 필드: 값}} 조건에 맞는 대상이
                                하나 이상 있어야 한다
    acyclic                     순환하면 안 되는 링크 필드 목록(위계 관계)
    unique_labels               노트 이름과 함께 겹치면 안 되는 texts 필드 목록.
                                대소문자·공백·하이픈·밑줄·가운뎃점은 무시하고 비교한다
"""

from __future__ import annotations

import datetime
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

KINDS = {"enum", "date", "list", "links", "url", "text", "texts"}
WIKILINK = re.compile(r"^\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]$")
IGNORED_DIRS = {".git", ".obsidian", ".trash", "private", "node_modules"}


@dataclass
class Note:
    """검사에 필요한 노트 정보."""

    rel: str
    folder: str | None
    meta: dict[str, Any] | None
    error: str | None = None
    links: dict[str, list[str]] = field(default_factory=dict)


def load_schema(root: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """schema.yaml을 읽고 스키마 자체의 모순을 찾는다.

    Args:
        root: 저장소 최상위 경로.

    Returns:
        읽은 스키마(읽지 못하거나 모순이 있으면 None)와 스키마 오류 목록.
    """
    path = root / "schema.yaml"
    if not path.is_file():
        return None, ["schema.yaml: 파일 없음"]
    try:
        schema = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        return None, [f"schema.yaml: YAML 오류 {exc}"]

    errs = [
        f"schema.yaml: {k} 항목 없음"
        for k in ("scope", "fields", "common", "types")
        if k not in schema
    ]
    if errs:
        return None, errs

    fields = schema["fields"] or {}
    types = schema["types"] or {}
    errs += check_fields(fields, types, schema.get("vocabularies") or {})
    for name in schema["common"] or []:
        if name not in fields:
            errs.append(f"schema.yaml: common 필드 {name}이 fields에 없음")
    for tname, spec in types.items():
        errs += check_type(tname, spec, schema)
    for name in schema.get("unique_labels") or []:
        if fields.get(name, {}).get("kind") != "texts":
            errs.append(f"schema.yaml: unique_labels 필드 {name}가 texts가 아님")
    for name in schema.get("acyclic") or []:
        if fields.get(name, {}).get("kind") != "links":
            errs.append(f"schema.yaml: acyclic 필드 {name}가 links가 아님")
    type_field = fields.get("type", {})
    if set(type_field.get("values") or []) != set(types):
        errs.append("schema.yaml: fields.type.values와 types의 유형이 다름")
    return (None if errs else schema), errs


def check_fields(
    fields: dict[str, Any], types: dict[str, Any], vocabs: dict[str, Any]
) -> list[str]:
    """스키마의 fields 정의가 스스로 맞는지 검사한다."""
    errs: list[str] = []
    for name, spec in fields.items():
        kind = spec.get("kind")
        if kind not in KINDS:
            errs.append(f"schema.yaml: 필드 {name}의 kind가 {sorted(KINDS)} 밖")
        if kind == "list" and spec.get("vocabulary") not in vocabs:
            errs.append(f"schema.yaml: 필드 {name}의 어휘가 vocabularies에 없음")
        if spec.get("target_types") and kind != "links":
            errs.append(
                f"schema.yaml: 필드 {name}는 links가 아닌데 target_types가 있음"
            )
        for t in spec.get("target_types", []):
            if t not in types:
                errs.append(
                    f"schema.yaml: 필드 {name}의 target_types {t}가 types에 없음"
                )
    return errs


def check_type(tname: str, spec: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    """types의 유형 하나가 스스로 맞는지 검사한다."""
    fields = schema["fields"]
    errs: list[str] = []
    if spec.get("folder") not in (schema["scope"] or []):
        errs.append(f"schema.yaml: 유형 {tname}의 폴더가 scope에 없음")
    own = spec.get("required", []) + spec.get("optional", [])
    for name in own:
        if name not in fields:
            errs.append(f"schema.yaml: 유형 {tname}의 필드 {name}이 fields에 없음")
            continue
        f = fields[name]
        if f["kind"] == "enum" and not (f.get("values") or spec.get(name)):
            errs.append(f"schema.yaml: 유형 {tname}의 {name} 값 목록 없음")
    usable = set(own) | set(schema["common"] or [])
    for name, cond in (spec.get("required_if") or {}).items():
        for key in [name, *cond]:
            if key not in usable:
                errs.append(
                    f"schema.yaml: 유형 {tname}의 required_if 필드 {key}를 쓸 수 없음"
                )
    for name in spec.get("require_link_where") or {}:
        if name not in usable or fields.get(name, {}).get("kind") != "links":
            errs.append(
                f"schema.yaml: 유형 {tname}의 require_link_where 필드 {name}"
                "가 links가 아님"
            )
    return errs


def front_matter(text: str) -> dict[str, Any] | None:
    """노트 맨 앞의 YAML 머리 정보. 없으면 None."""
    if not text.startswith("---\n"):
        return None
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        return None
    data = yaml.safe_load(parts[1])
    return data if isinstance(data, dict) else {}


def load_notes(root: Path, scope: list[str]) -> dict[str, Note]:
    """저장소의 모든 .md 노트를 이름(확장자 뺀 파일 이름)으로 색인한다."""
    notes: dict[str, Note] = {}
    for path in sorted(root.rglob("*.md")):
        parts = path.relative_to(root).parts
        if IGNORED_DIRS & set(parts):
            continue
        folder = parts[0] if len(parts) > 1 and parts[0] in scope else None
        rel = path.relative_to(root).as_posix()
        try:
            meta = front_matter(path.read_text(encoding="utf-8"))
            notes[path.stem] = Note(rel, folder, meta)
        except yaml.YAMLError:
            notes[path.stem] = Note(rel, folder, None, "머리 정보 YAML 오류")
    return notes


def link_name(value: Any) -> str | None:
    """위키링크면 노트 이름을, 아니면 None을 돌려준다."""
    m = WIKILINK.match(str(value))
    return m.group(1).strip() if m else None


def check_value(
    key: str, value: Any, note: Note, schema: dict[str, Any], notes: dict[str, Note]
) -> list[str]:
    """필드 값 하나를 필드 종류에 맞춰 검사한다.

    Args:
        key: 필드 이름.
        value: 머리 정보에 적힌 값.
        note: 검사 중인 노트. 링크 필드면 가리킨 노트 이름을 기록한다.
        schema: 스키마 전체.
        notes: 저장소의 모든 노트.

    Returns:
        이유 목록. 문제가 없으면 빈 목록.
    """
    spec = schema["fields"][key]
    kind = spec["kind"]
    type_spec = schema["types"][(note.meta or {})["type"]]
    if kind == "date":
        if not isinstance(value, datetime.date):
            return [f"{key}: YYYY-MM-DD 날짜가 아님 ({value!r})"]
    elif kind == "enum":
        allowed = spec.get("values") or type_spec.get(key) or []
        if value not in allowed:
            return [f"{key}: {value!r}는 허용 값 {allowed} 밖"]
    elif kind == "url":
        if not str(value).startswith("https://"):
            return [f"{key}: https 주소가 아님 ({value!r})"]
    elif kind == "text":
        if not isinstance(value, str):
            return [f"{key}: 글이 아님 ({value!r})"]
    elif kind == "texts":
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            return [f"{key}: 글 목록이 아님 ({value!r})"]
    elif kind == "list":
        if not isinstance(value, list):
            return [f"{key}: 목록이 아님 ({value!r})"]
        vocab = schema["vocabularies"][spec["vocabulary"]] or []
        bad = [x for x in value if x not in vocab]
        if bad:
            return [f"{key}: 어휘 {spec['vocabulary']} 밖의 값 {bad}"]
    elif kind == "links":
        if not isinstance(value, list):
            return [f"{key}: 목록이 아님 ({value!r})"]
        return check_links(key, value, spec, note, notes)
    return []


def check_links(
    key: str, value: list[Any], spec: dict[str, Any], note: Note, notes: dict[str, Note]
) -> list[str]:
    """링크 필드의 각 항목이 있는 노트(또는 https 주소)를 가리키는지 검사한다."""
    errs: list[str] = []
    targets = spec.get("target_types")
    names: list[str] = []
    for item in value:
        s = str(item)
        name = link_name(s)
        if name is None:
            if targets or not s.startswith("https://"):
                want = "[[노트]]" if targets else "[[노트]]나 https 주소"
                errs.append(f"{key}: {want}가 아님 ({s!r})")
            continue
        target = notes.get(name)
        if target is None:
            errs.append(f"{key}: 없는 노트를 가리킴 {s}")
            continue
        names.append(name)
        ttype = (target.meta or {}).get("type")
        if targets and ttype not in targets:
            errs.append(f"{key}: {s}는 {ttype} 노트라 가리킬 수 없음(허용 {targets})")
    note.links[key] = names
    return errs


def matches(meta: dict[str, Any] | None, cond: dict[str, Any]) -> bool:
    """머리 정보가 조건의 모든 값과 같으면 참."""
    return meta is not None and all(meta.get(k) == v for k, v in cond.items())


def check_note(note: Note, schema: dict[str, Any], notes: dict[str, Note]) -> list[str]:
    """노트 하나의 머리 정보를 검사한다.

    Args:
        note: 검사할 노트.
        schema: 스키마 전체.
        notes: 저장소의 모든 노트.

    Returns:
        이유 목록. 문제가 없으면 빈 목록.
    """
    if note.error:
        return [note.error]
    fm = note.meta
    if fm is None:
        return ["머리 정보(--- 블록) 없음"]
    t = fm.get("type")
    spec = schema["types"].get(t)
    if spec is None:
        return [f"type: 알 수 없는 유형 {t!r}"]

    errs: list[str] = []
    if spec["folder"] != note.folder:
        errs.append(f"type: {t} 노트는 {spec['folder']}에 있어야 함")
    required = set(schema["common"]) | set(spec.get("required", []))
    for name, cond in (spec.get("required_if") or {}).items():
        if matches(fm, cond):
            required.add(name)
    allowed = set(schema["common"]) | set(spec.get("required", []))
    allowed |= set(spec.get("optional", []))
    for key in sorted(required):
        if fm.get(key) is None or fm.get(key) == "":
            errs.append(f"{key}: 필수 필드가 비었음")
    for key, value in fm.items():
        if key not in allowed:
            errs.append(f"{key}: {t} 유형에 없는 필드")
        elif value is not None and value != "":
            errs += check_value(key, value, note, schema, notes)
    for key, cond in (spec.get("require_link_where") or {}).items():
        hits = [n for n in note.links.get(key, []) if matches(notes[n].meta, cond)]
        if not hits:
            errs.append(f"{key}: 조건 {cond}에 맞는 대상이 하나 이상 있어야 함")
    return errs


def find_cycles(notes: dict[str, Note], keys: list[str]) -> list[str]:
    """위계 링크(keys)를 따라가다 처음 노트로 돌아오는 순환을 찾는다."""
    graph = {
        n: sorted({t for k in keys for t in note.links.get(k, [])})
        for n, note in notes.items()
    }
    state: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[str] = []

    def visit(n: str) -> None:
        state[n] = 1
        stack.append(n)
        for m in graph.get(n, []):
            if state.get(m) == 1:
                loop = [*stack[stack.index(m) :], m]
                cycles.append(f"{notes[n].rel}: 위계 순환 {' → '.join(loop)}")
            elif m not in state:
                visit(m)
        stack.pop()
        state[n] = 2

    for n in sorted(graph):
        if n not in state:
            visit(n)
    return cycles


LABEL_NOISE = re.compile(r"[\s\-_·]")


def label_key(label: str) -> str:
    """비교용 이름. 대소문자·공백·하이픈·밑줄·가운뎃점을 지운다."""
    return LABEL_NOISE.sub("", label).casefold()


def find_label_clashes(notes: dict[str, Note], keys: list[str]) -> list[str]:
    """노트 이름과 keys 필드의 이름이 두 노트 이상에 걸리면 알린다."""
    owners: dict[str, dict[str, str]] = {}
    for name, note in sorted(notes.items()):
        if note.folder is None:
            continue
        labels = [name]
        for k in keys:
            value = (note.meta or {}).get(k)
            if isinstance(value, list):
                labels += [x for x in value if isinstance(x, str)]
        for label in labels:
            owners.setdefault(label_key(label), {}).setdefault(name, label)
    errs = []
    for found in owners.values():
        if len(found) > 1:
            who = ", ".join(
                f"{notes[n].rel}({lab})" for n, lab in sorted(found.items())
            )
            errs.append(f"이름 충돌: {who}")
    return errs


def check(root: Path) -> list[str]:
    """저장소 전체를 검사해 "파일: 이유" 목록을 돌려준다."""
    schema, errs = load_schema(root)
    if schema is None:
        return errs
    notes = load_notes(root, schema["scope"])
    for note in notes.values():
        if note.folder is not None:
            errs += [f"{note.rel}: {e}" for e in check_note(note, schema, notes)]
    if schema.get("acyclic"):
        errs += find_cycles(notes, schema["acyclic"])
    if schema.get("unique_labels") is not None:
        errs += find_label_clashes(notes, schema["unique_labels"])
    return errs


def main(argv: list[str]) -> int:
    """명령줄 진입점."""
    root = Path(argv[1]) if len(argv) > 1 else Path()
    sys.setrecursionlimit(10000)
    errs = check(root)
    for e in errs:
        print(e)
    if errs:
        print(f"\n노트 검사 실패 {len(errs)}건. 규칙은 schema.yaml에 있다.")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
