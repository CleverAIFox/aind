"""새 노트 뼈대(scripts/new_note.py, `just note`) 시험.

지식 저장소를 생성하고, 생성된 스크립트를 작은 볼트에서 돌린다.
"""

from __future__ import annotations

import datetime
import importlib.util
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]

SCHEMA = """\
version: 1
scope: [30-concepts, 40-decisions, 60-sources]
vocabularies:
  area: [design]
fields:
  type: {kind: enum, values: [concept, decision, source]}
  created: {kind: date}
  area: {kind: list, vocabulary: area}
  alt_labels: {kind: texts}
  definition: {kind: text}
  derives_from: {kind: links, target_types: [source]}
  status: {kind: enum}
  access: {kind: enum, values: [public, private]}
  url: {kind: url}
common: [type, created, area]
unique_labels: [alt_labels]
types:
  concept:
    folder: 30-concepts
    required: [definition, derives_from]
    optional: [alt_labels]
    sections: [정의, 예시]
  decision:
    folder: 40-decisions
    required: [status, derives_from]
    status: [proposed, accepted]
    sections: [맥락, 결정, 결과]
  source:
    folder: 60-sources
    required: [access]
    optional: [url]
    required_if:
      url: {access: public}
"""

EXISTING = """\
---
type: concept
created: 2026-12-26
area: []
alt_labels: [UT]
definition: 코드 한 단위를 따로 시험한다
derives_from: ["[[교안]]"]
---
# 단위 시험
"""

SOURCE = (
    "---\ntype: source\ncreated: 2026-12-26\narea: []\naccess: private\n---\n# 교안\n"
)


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """지식 저장소 하나를 생성한다."""
    dst = tmp_path_factory.mktemp("knowledge") / "repo"
    run_copy(
        str(ROOT),
        dst,
        data={"project_name": "sample", "description": "시험", "kind": "knowledge"},
        defaults=True,
        vcs_ref="HEAD",
        quiet=True,
    )
    return dst


@pytest.fixture(scope="module")
def maker(generated: Path) -> ModuleType:
    """생성된 new_note.py를 모듈로 가져온다."""
    path = generated / "scripts" / "new_note.py"
    spec = importlib.util.spec_from_file_location("new_note", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["new_note"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def vault(tmp_path: Path, generated: Path) -> Path:
    """노트 둘이 든 작은 볼트. 스크립트도 생성된 것을 복사해 둔다."""
    (tmp_path / "schema.yaml").write_text(SCHEMA, encoding="utf-8")
    shutil.copytree(generated / "scripts", tmp_path / "scripts")
    for rel, text in [
        ("30-concepts/단위 시험.md", EXISTING),
        ("60-sources/교안.md", SOURCE),
    ]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    return tmp_path


def run(vault: Path, *args: str) -> subprocess.CompletedProcess:
    """볼트에서 new_note.py를 돌린다."""
    return subprocess.run(
        [sys.executable, "scripts/new_note.py", *args],
        cwd=vault,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("kind", ["concept", "decision", "source"])
def test_skeleton_has_every_required_field(
    maker: ModuleType, vault: Path, kind: str
) -> None:
    """유형별 뼈대가 check_notes.py가 필수로 보는 필드를 모두, 그것만 담는다."""
    checker = maker.check_notes
    schema, errs = checker.load_schema(vault)
    assert errs == []
    text = maker.skeleton(schema, kind, "새 노트", "2026-12-26")
    meta = checker.front_matter(text)
    spec = schema["types"][kind]
    assert set(meta) == set(schema["common"]) | set(spec.get("required", []))
    note = checker.Note(f"{spec['folder']}/새 노트.md", spec["folder"], meta, body=text)
    empty = [
        e for e in checker.check_note(note, schema, {}) if "필수 필드가 비었음" in e
    ]
    # type·created는 채우고 목록 필드는 []. 나머지 필수 필드는 빈 칸이라 알려 준다.
    lists = {"list", "links", "texts"}
    blank = {k for k in meta if schema["fields"][k]["kind"] not in lists}
    assert sorted(e.split(":")[0] for e in empty) == sorted(blank - {"type", "created"})
    assert all(meta[k] == [] for k in set(meta) - blank)
    assert meta["type"] == kind
    assert meta["created"] == datetime.date(2026, 12, 26)
    assert checker.check_title("새 노트", note) == []
    for section in spec.get("sections") or []:
        assert f"\n## {section}\n" in text


def test_creates_note_and_tells(vault: Path) -> None:
    """뼈대를 유형의 폴더에 만들고, 그 노트 하나의 쓸 때 검사를 알려만 준다."""
    res = run(vault, "concept", "통합 시험")
    assert res.returncode == 0, res.stdout
    path = vault / "30-concepts/통합 시험.md"
    assert path.read_text("utf-8").startswith("---\ntype: concept\ncreated: ")
    assert res.stdout.splitlines()[0] == "만들었다: 30-concepts/통합 시험.md"
    assert "30-concepts/통합 시험.md: definition: 필수 필드가 비었음" in res.stdout
    assert "단위 시험.md" not in res.stdout


@pytest.mark.parametrize("title", ["단위 시험", "단위-시험", "단위시험", "ut"])
def test_rejects_duplicate_name(vault: Path, title: str) -> None:
    """같은 이름이나 다른 이름(alt_labels)이 있으면 만들지 않고 그 노트를 알린다."""
    res = run(vault, "decision", title)
    assert res.returncode == 1
    assert (
        res.stdout.strip() == "이미 있다: 30-concepts/단위 시험.md. 새로 만들지 않았다."
    )
    assert not (vault / f"40-decisions/{title}.md").exists()


@pytest.mark.parametrize(
    ("args", "code", "said"),
    [
        (["memo", "x"], 1, "유형 'memo'가 없다"),
        (["concept", "a/b"], 1, "쓸 수 없는 글자"),
        (["concept", "[[x]]"], 1, "쓸 수 없는 글자"),
        (["concept", " "], 1, "쓸 수 없는 글자"),
        (["concept"], 2, "쓰는 법"),
    ],
)
def test_bad_input(vault: Path, args: list[str], code: int, said: str) -> None:
    """모르는 유형, 경로가 되는 제목, 인자 수가 틀리면 아무것도 만들지 않는다."""
    before = sorted(vault.rglob("*.md"))
    res = run(vault, *args)
    assert res.returncode == code
    assert said in res.stdout
    assert sorted(vault.rglob("*.md")) == before


def test_under_one_second(vault: Path) -> None:
    """노트 1000개에서도 1초 안에 만들고 검사한다(상한 경고 없음)."""
    for i in range(1000):
        (vault / f"30-concepts/개념 {i}.md").write_text(
            EXISTING.replace("단위 시험", f"개념 {i}").replace("[UT]", "[]"),
            encoding="utf-8",
        )
    start = time.perf_counter()
    res = run(vault, "concept", "새 개념")
    assert time.perf_counter() - start < 1.0 + 0.5  # 인터프리터 시작 몫
    assert res.returncode == 0
    assert "경고" not in res.stdout, res.stdout


def test_sections_must_be_texts(maker: ModuleType, vault: Path) -> None:
    """sections가 글 목록이 아니면 스키마 오류."""
    path = vault / "schema.yaml"
    path.write_text(SCHEMA.replace("[정의, 예시]", "정의"), encoding="utf-8")
    _, errs = maker.check_notes.load_schema(vault)
    assert errs == ["schema.yaml: 유형 concept의 sections가 글 목록이 아님"]


def test_recipe_only_in_knowledge(generated: Path, tmp_path: Path) -> None:
    """`just note`는 knowledge 층 버튼이다. code 저장소에는 없다."""
    text = (generated / "justfile").read_text("utf-8")
    assert "\nnote type title:\n" in text
    assert "scripts/new_note.py" in text
    code = tmp_path / "code"
    run_copy(
        str(ROOT),
        code,
        data={"project_name": "c", "description": "시험", "kind": "code"},
        defaults=True,
        vcs_ref="HEAD",
        quiet=True,
    )
    assert "note type title" not in (code / "justfile").read_text("utf-8")
    assert not (code / "scripts/new_note.py").exists()


def test_script_lints(generated: Path) -> None:
    """생성된 스크립트가 aind의 ruff·pyright 규칙을 통과한다."""
    script = generated / "scripts" / "new_note.py"
    config = ["--config", str(ROOT / "ruff.toml")]
    subprocess.run(["ruff", "check", *config, script], check=True)
    subprocess.run(["ruff", "format", "--check", *config, script], check=True)
    subprocess.run(["pyright", script], cwd=ROOT, check=True)
